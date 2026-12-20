# A persistent game-state store (design audit, 2026-10-25)

Keshav (10-25): "the bot currently does a lot of redundant checking which could be skipped if it had a
database to know its exact game state".

This is research only. No code was changed, nothing was sent to the game, and the live tap wasn't read
(at 20:5x the tap reported no hooked load, while another script held the game). Server-message facts below come from
the 10-22/23 tap recording (`.claude/worktrees/funny-curran-6ee9b5/logs/tap/*.jsonl`, 15,037 messages,
28 logins) and from `docs/speed-polling.md` (10-23), which this plan builds on.

## Summary

- **Where the time goes.** Per 24 h of bot running, modules hold the game for about **21 h**. About
  **3.4 h (206 min)** of that is runs that did nothing or failed. The top 10 modules make up 2.7 h of it.
- **Why the 10-23 `ready()` work didn't remove it.** Most `ready()`s now read the state tap, but the tap
  lives in the page's memory. **36 page reloads on 10-24** (35 by health, about every 37 min) empty it. After
  a reload, any message that comes only when a window opens is gone, and so is any
  number that arrives only on a change. The `ready()` then answers "unknown, so look". The ramen shop's info,
  the realm counts and the Login Points are all lost like this. Some modules have no server-side
  `ready()` at all: hokage, bagclock and online (whose online run is itself a screenshot check).
- **The fix.** The bot process records every tap message into `data/state.db` (SQLite) as it arrives,
  and keeps what it learns: the latest message of each kind, a short history of the feature
  messages, derived per-feature facts ("done today", "next ready at"), and a memory of failed
  attempts. `state.latest()` is a drop-in for `statehook.latest()` that survives reloads and
  restarts. Modules declare which messages wake them (`WAKE`), so the loop calls `ready()` only when
  something changed or a timer ran out.
- **Saving: about 2 h of game time a day** (about 1.9 h without the uncertain tournament part), plus prompter claims.
  For example, the 10-23 online packs were claimed 1.2-2.4 h after the server's counter said they were full.
  The first three steps cover about 1.5 h/day: a persisted `latest()`, four small decoders, and the quiz rule.

## 1. Measured waste

**Method.** In `logs/bot.log`, a run lasts from its `== name` line to its `   name: result` line. If a
run has no result line, it ends at its own last log line. Two periods were measured:
- 10-24 00:19-21:44, the old code, 20.9 h of bot time;
- 10-25 09:08-20:50, after the 10-25 speed pass and Lv100, 9.4 h of bot time.

Not counted: the outage from 10-24 21:43 to 10-25 09:08, and the gaps of a minute or more while Keshav played.
Each result was classed by its text:
- **idle:** "nothing …", "not ready", "no … to …", "0 answered", "0 matches started", "done today (…)",
  "not running", "registered", "already where they belong", "fortified 0 times";
- **failed:** "not found", "stuck", "not confirmed", "couldn't …", and so on, with no work word in the same result;
- **work:** everything else.

Figures are per 24 h of bot running. The 2-day columns pool both periods.

| # | Module | Runs/day | Game s/day | Idle runs/day | Idle s/day | Failed s/day | **Wasted s/day** | Wasted, 10-24 only | Wasted, 10-25 only |
|---|---|---|---|---|---|---|---|---|---|
| 1 | jades | 40 | 3,738 | 11 | 2 | 2,819 | **2,821** | 3,968 | 285 |
| 2 | tournament | 420 | 2,857 | 416 | 2,060 | 0 | **2,060** | 1,825 | 2,580 |
| 3 | ramen | 47 | 1,211 | 39 | 790 | 228 | **1,018** | 1,127 | 776 |
| 4 | loginpoints | 38 | 805 | 35 | 714 | 48 | **762** | 757 | 773 |
| 5 | treasuretree | 45 | 1,023 | 34 | 727 | 17 | **744** | 996 | 186 |
| 6 | quiz | 27 | 635 | 26 | 612 | 0 | **612** | 29 | 1,900 |
| 7 | bagclock | 23 | 615 | 22 | 595 | 0 | **595** | 522 | 755 |
| 8 | hokage | 23 | 523 | 22 | 488 | 34 | **522** | 500 | 574 |
| 9 | wheeloffate | 13 | 456 | 10 | 379 | 0 | **379** | 225 | 719 |
| 10 | realm | 6 | 2,116 | 1 | 78 | 287 | **365** | 0 | 1,173 |
| 11 | online | 96 | 562 | 84 | 254 | 94 | 348 | 278 | 502 |
| 12 | mail | 55 | 573 | 42 | 173 | 115 | 288 | 321 | 215 |
| 13 | arena | 26 | 770 | 2 | 65 | 201 | 266 | 327 | 130 |
| 14 | elite | 25 | 750 | 22 | 263 | 0 | 263 | 356 | 59 |
| 15 | fortify | 244 | 1,654 | 143 | 99 | 97 | 196 | 90 | 432 |
| 16 | freebies | 13 | 590 | 11 | 156 | 0 | 156 | 0 | 501 |
| 17 | bag | 2 | 402 | 1 | 132 | 0 | 132 | 0 | 423 |

**Reading the table:**
- **Already fixed on 10-25:**
  - **jades:** 27 identical "removal … not confirmed (result 3)" retries on 10-24, from 04:19 to 21:36, 2-4 min each.
  - **treasuretree:** the run decided the inject on a stale snapshot. Fixed by `c01858b`.
  - **elite:** "registered" every 30 min on 10-24, 05:30-12:07.
  - **sellstale:** couldn't read the level. Fixed by `d104c16`.
- **Worse on 10-25:**
  - **quiz:** since Lv100 it reopens Help every 10 min for an unreadable question.
  - **wheeloffate / freebies:** the Wheel of Fate event ended 10-24, but they still open the events panel to find "not running", 47 s each.
  - **realm:** Lv100 pages, and stuck on the way back.
  - **bag:** a 166 s "nothing to open or use" right after `ready()` said yes.
  - **fortify:** click mode after a reload walks all 8 ninjas to find the caps it already knows.
- **tournament is waiting, not checking.** 517 "not tournament time" runs take 0 s. The cost is 7
  queue waits on 10-24/25, about 400 s each with no opponent, at least one in each of the 4 windows. Once a
  match came, the room kept going (10-24 12:49: 12 matches started).
- **Between runs (`ready()` calls, watches, lap sleeps):** 53 min/day on 10-24, and 16-27 min/day
  on 10-25. The 10-25 timing pass (`be596f3` and `fc0fd28`) filtered the server reads in the page and cut the
  gap between laps that ran something from 5 s to 1 s. Each `statehook.latest()` is still a DevTools
  round trip. Four `ready()`s take a screenshot every lap while they're due:
  - quiz: the town level, by OCR;
  - arena: the sidebar;
  - chakra;
  - fortify: when direct mode isn't available.
- **Not waste:**
  - fights: 18,500 s/day of replays, now 56 s each instead of 93 s since `2e0c250`;
  - timed: event attendance;
  - trials, losttower, yggdrasil, dailytask.

## 2. The offenders: what they look at and what the server already says

"Arrives" says when the message reaches the client:
- **login:** in every page load's login burst, 25-36 times a day;
- **push:** sent by the server unprompted;
- **window:** only when that window opens;
- **reply:** the answer to an action.

"Decoded" means `statehook.DECODERS` has it.

### 1. jades (2,821 s/day; ~285 now)
- **Now:** opens the Jade window, then removes and inlays jades, checking each one by its reply. A failure
  rolls everything back and retries 30 min later, with the same plan and the same failure.
- **Signal:** the replies `SC_JadeEquipUnMount` / `SC_JadeEquipMount` (`result` byte; decoded) and
  `statehook.equipment()`.
- **What the store adds:** an **attempts memo**. `(feature, action, target)` gives the result, count and
  inputs hash (the gear uid and the jade template). An identical action that failed with the same code
  isn't retried until its inputs change (equipment, bag or day). On 10-24 that is 1 failure instead of 27.

### 2. tournament (2,060 s/day)
- **Now:** holds the game for the whole window. After 5 min of "Matching..." with no opponent it leaves,
  and re-queues 10 min later. The state comes from screenshots polled every 0.5-1 s.
- **Signals:**
  - `SC_TopTeam_Left_Btl_Cnt_Ret`: battles left. Decoded; at login, pushed 0 after the 20th.
  - `SC_TopTeam_Sys_Open_Ret`: open / closed. Decoded; pushed at 20:29:59 and 20:59:00.
  - `SC_TopTeam_Match_Ret`: queued. Then `BattleInit_Ret` / `BattleReward_Ret`: matched / finished. All replies or pushes, not decoded.
  - Possibly `SC_TopTeam_Hall_Users_Ret` / `Hall_Data_Ret`: the hall's occupancy, 26 each on 10-22. Not decoded yet: needs a capture.
- **What the store adds:** each window's history (queue start, `Match_Ret`, `BattleInit` delay,
  battles). From that, the wait can be fitted to the queue that actually happens, for example 2 min
  instead of 5, with no re-queue after two empty waits in a window. A match can also be noticed from the
  messages instead of screenshots. Partial saving; tuning it needs a week of history.

### 3. ramen (1,018 s/day)
- **Now:** `ready()` reads `SC_Ramen_QueryInfoRet` "since today's 00:00". That message comes **only when the
  shop opens** (16 times in the recording, all at shop opens). After any reload it's gone, so
  `ready()` falls back to "sends < 3 or 30 min since the last look". Result: 39 opens a day ending
  "nothing free right now", 20 s each.
- **Signals:**
  - `SC_Ramen_QueryInfoRet`: sends, bowls, send cooldown and the friend shops. Decoded; window only.
  - `SC_Counter_CounterRet` key 6: makes today. Decoded; frequent.
  - Our own replies: `SC_Ramen_SendMaterialRet`, `SC_Ramen_MakeNooldeRet`.
- **What the store adds:** today's last QueryInfoRet **persisted across reloads**, with our own replies
  applied on top. Bowls change only through our own Send/Receive (docs/speed-polling.md), so after
  3 sends, the free make and the friend shops, nothing happens until 00:00. That leaves 3-5 useful opens a day.
- **Refresh request:** none safe. `CS_Ramen_QueryInfoReq`'s reply handler calls the window without a null check.

### 4. loginpoints (762 s/day)
- **Now:** `ready()` takes the points from `statehook.wallet()["integral"]`. `integral` is **not in the
  login `SC_Account_CharInfoNtf`**: it only appears in `SC_Account_CharBaseInfoUpdate` (type 13) when it
  changes. So after a reload `ready()` defaults to 1, opens Check-in → Redeem, reads 0 and logs
  "no Login Points to spend (0)". That's 73 times in the log, 35 a day.
- **Signal (new, verified on the recording):** **`SC_Sign_Load` bytes 12-15 are the Login Points.** It is sent
  at every login (32 B).
  - It read 15 at 14:36 on 10-22, then 0 at 23:37 after the 23:06-23:11 buys.
  - It read 5 at 01:06 on 10-23, after the 00:52:40 check-in (`SC_Sign_Commit`), then 0 at 03:11 after the 02:37 buys.
  - That matches every `integral` update in the same recording.
- **What the store adds:** the last known points, from `Sign_Load` or `integral`, persisted. Points only
  rise at the daily check-in, so the module runs once a day, right after `daily` checks in.
  `WAKE = {SC_Sign_Commit, SC_Account_CharBaseInfoUpdate}`.
- **Refresh request:** `CS_Sign_Load` exists. Its client sender and reply handler aren't checked.

### 5. treasuretree (744 s/day; ~186 now)
- **Now:** `ready()` works from `SC_Organization_ShowRet` plus `PickUserFruitRet` / `AddExpRet`. Decoded.
  ShowRet arrives at login and on every guild open (197 times on 10-22). The 10-24 waste came from the
  run deciding on a stale snapshot. That's fixed.
- **What the store adds:**
  - a timer, `next_ready = min(the fruit mature times while picks_left > 0, inject_cd while injects_left > 0)`, so `ready()` isn't asked every lap;
  - a **miss counter:** when `ready()` predicted work and the run did nothing, count it, and after 3 misses in a day log it and fall back to `EVERY`. This would have flagged the 10-24 bug in its first hour instead of after 43 runs.

### 6. quiz (612 s/day; 1,900 s/day since Lv100)
- **Now:** `ready()` takes a screenshot **every lap** and OCRs the town level. It runs when that differs from
  `data/quiz_level.json`. That file is written only once no question is left. On 10-25 a question the bot
  couldn't read kept it ready all day: 81 opens a day, each ending "0 answered; new question
  saved … ('')" or "("Sakura's reply is over—")".
- **Signal:** `SC_NarutoHelper_Progress_Ret` = `[u32 error][u32 question level][u32 waiting]`. Decoded,
  at every login (28 of 28: level 95, waiting 0 on 10-22/23). The level comes from
  `SC_Account_CharInfoNtf` / `CharUpgradeNtf`.
- **What the store adds:** `ready = waiting and attempts(level) < 3`, with no screenshot. Unanswered
  attempts are kept per question level (the attempts memo). After 3 tries the question waits for
  new quiz code (the module's mtime) or the next day, and the audit lists it.
  `WAKE = {SC_Account_CharUpgradeNtf, SC_NarutoHelper_Progress_Ret}`.

### 7. bagclock (595 s/day)
- **Now:** every hour it opens the bag, clicks both claim icons blind, and compares the OCR'd "130/208" before and
  after. One claim a day (10-22 23:45, 10-23 18:17, 10-24 13:42); 22 other opens a day.
- **Signal (new):** `SC_Backpack_OnlineExtendInforMation_Ret` (16 B) = `[u32 next slot][u32 online seconds
  toward it][u32 17]`. Sent at every login and 24 more times on 10-22.
  - The seconds climbed 21,346 → 54,170 on 10-22.
  - `SC_Backpack_OnlineExtend_Ret` (error 0) came at 23:45:20, then slot 12 started from 0. The bot logged "bag 130/208 -> 130/209" at 23:45:37.
  - The seconds each slot needs: from the game database, or learned from the claim moments (about 18-19 h of online time now).
  - The level-up icon moves on a level-up, so `SC_Account_CharUpgradeNtf` wakes it.
- **What the store adds:** `next_ready = snapshot time + need - seconds`, counting connected time only,
  and re-synced at each login. One open a day.
- **Refresh request:** `CS_Backpack_OnlineExtendInforMation_Req` exists. Its sender isn't checked.

### 8. hokage (522 s/day)
- **Now:** every hour it opens Road to Hokage and OCRs the row tags for "Receivable". Over 5 days that
  gave 4 receives against 60 "nothing receivable".
- **Signal (new):** Road to Hokage is `TProcessorNarutoRoad`.
  - `SC_NarutoRoad_LoadTaskRet` (32 B, every login) = `[u32 task][u32 n][flags…]`.
  - `SC_NarutoRoad_NotifyCompleteTask` (push) = `[u32 task][u32 n]`.
  - `SC_NarutoRoad_GetRewardRet` (reply) = `[u32 error][u32 task]`.
  - `SC_NarutoRoad_TaskDataRet`: the full list, window only.
  - `SC_NarutoRoad_ObligatoryCoursesRet`: the Daily Course.
  - In the recording: NotifyCompleteTask came 10-23 00:52:40 `[12004, 4]`, GetRewardRet `[0, 12004]` at 00:56:11, and the bot logged "received Keep Check-in Ill" at 00:56:24.
  - The flags in LoadTaskRet need the handler disassembled (`abcfile.py … dis TProcessorNarutoRoad PerformPacket_SC_LoadTaskRet`).
- **What the store adds:** `pending = a NotifyCompleteTask after the last successful GetRewardRet`, or the
  login flag once it's decoded. `WAKE = {SC_NarutoRoad_NotifyCompleteTask, SC_NarutoRoad_LoadTaskRet}`. That's about one
  open per completed task.

### 9. wheeloffate (379 s/day; 719 since the event ended) and freebies (156; 501 on 10-25)
- **Now:** opens More Events and recognises each event window by OCR. "Not running" costs about 47 s.
  freebies stops after 3 misses a day per event. wheeloffate has no such limit and opens it every 2 h.
- **Signals:**
  - `SC_Activity_LoadActivityInfoRet` (2,640 B) and `SC_Activity_ActivityStatusRet`: the running events and their times. At every login, plus a push at 00:01:27. Not decoded; handler `TProcessorActivityData.PacketPerform_SC_LoadActiviesInfoRet`.
  - `SC_BaseActivity_OpenActivityRet`: about 20 per login.
  - `SC_FateRoulette_LoadInfoRet`: chances and quests. Decoded; window only.
- **What the store adds:**
  - an events table (id, open, close), so a step whose event isn't running costs nothing;
  - per-event "done today";
  - the last FateRoulette state, which says whether a quest is submittable or a chance is left.
  - Until the decoder exists, the same "not seen in the panel today" observation as freebies works,
    invalidated by the 00:01 push.

### 10. realm (365 s/day; 1,173 on 10-25)
- **Now:** `ready()` uses `SC_Enter_KillHeros` (realm open only; 4,128 B) and the midnight
  `SC_LOBBY_KillHeros_Notify`. Both are lost on a reload, so the module looks again. Most of the 10-25 cost
  is new-page failures ("couldn't get back to the page", "no-enemy").
- **What the store adds:**
  - today's round counts persisted;
  - "scanned at level L today" (it's already in `realm_state.json`, keep it);
  - the attempts memo for a round that keeps failing the same way.
- **Refresh request:** none safe. `CS_Enter_KillHeros` enters the scene.

### Below the top 10
- **online (348 s/day):**
  - **Now:** `to_town` plus a screenshot template check every 10 min, 3 s each, 84 "not ready" runs a day.
  - **Signal (new):** `S2C_OnLineLiBao_InforMation` (16 B, login and after each claim) = `[u32][u32 tier 20000001-05][u32 seconds in the tier]`. The seconds stop at the tier's need: 600 s for tier 1, 1,800 s for tier 2, … 14,400 s for tier 5. After the fifth claim it reads `[…, 0, 0]`.
  - **What it suggests on 10-23:** tier 1 was full from about 00:10, but the 00:51 and 01:11 runs said "not ready" and it was claimed at 02:36. Tier 2 was full from about 03:06 and claimed at 04:19.
    Confirm the per-tier needs against the game data before relying on them.
  - **With the store:** `next_ready` from the tier and its seconds gives on-time claims and about 5 looks a day.
- **mail (288):** already tap-driven: `SC_Mail_InitDataRep` at login plus the `MailRecNtf` push; its "nothing" runs take about 1 s. The waste is Receive failures, so the store only adds the attempts memo.
- **arena (266):** mostly "arena not found" failures. `SC_Arena_Update` / `SC_Enter_Arena` (fight_times, cooldown) are decoded.
  Persisted, they make the sidebar screenshot in `ready()` unnecessary.
- **elite (263; 59 now):** `SC_CrossServerWar_EliteRecRet` comes only at login and midnight, so the join stays
  invisible until the next login. Fix: the run's own confirmed "joined" goes into the store as a fact.
- **fortify (196; 432 on 10-25):** `fortify_caps.json` and the cooldown (`strengthen_cd`, `CharBaseInfoUpdate` type 6)
  should also answer the click fallback, which walked 8 ninjas to learn "cap Lv99".
- **bag (132; 423 on 10-25):** `ready()` (the bag from the tap) said yes, and `run()` found nothing to open
  ("server lists Lv.N Silver card…"). The miss counter, plus the attempts memo for each template, catches this kind of mismatch.

### Read-only requests the client itself sends (refresh without a reload)

None of the steps below needs them: 25-36 logins a day plus pushes and replies keep the store current.
Every one needs Keshav's OK and an entry in `direct.py`'s allowlist.

| Request | Refreshes | Status |
|---|---|---|
| `__nwSmithyCD` (CS_StrengthenColdTime) | fortify cooldown | already exposed |
| `__nwDipInfo`, `__nwRecruitInfo`, `__nwFriendRecommend` | chakra, gacha, friends | already exposed |
| `CS_Organization_ShowReq`, `CS_Mentorship_LoadBaseDataReq`, `CS_MilitaryRank_MilitaryRankInfoReq`, `CS_CrossServerWar_EliteRecReq` | tree, master/slave, salary, elite | safe (speed-polling.md) |
| `CS_ConsumeVip_InfoReq`, `CS_DailyTask_InfoReq` | SVIP, daily tasks | likely safe (speed-polling.md) |
| `CS_Sign_Load`, `CS_NarutoRoad_LoadTaskReq`, `CS_NarutoHelper_Progress_Req`, `C2S_OnLineLiBao_InforMation`, `CS_Backpack_OnlineExtendInforMation_Req`, `CS_Activity_LoadActivityInfoReq`, `CS_Counter_CounterReq`, `CS_Inspector_QuertServerTimeReq` | login points, hokage, quiz, online pack, bag clock, events, counters, clock | exist; sender and reply handler not checked |
| `CS_Ramen_QueryInfoReq`, `CS_TopTeam_Left_Btl_Cnt_Req`, `CS_Enter_KillHeros` | ramen, tournament, realm | **not safe** (window calls / enters the scene) |

## 3. Design

```
game page (tap: __nwq / __nwlast)
    │  every 2 s, and right before health reloads the page: entries with seq > last seen
    ▼
state.Recorder (thread in bot.py, beside DirectWorker; also runs while Keshav plays: read-only)
    │  decode (statehook.decode) → upsert latest, append history, update derived facts
    ▼
data/state.db (SQLite, WAL)  ◄──── state.py API ────  modules' ready()/run(), bot.py scheduler, audit.py
                                                      (--once runs and experiments read the same file)
```

### 3.1 The recorder
- Reads with the existing shared `statehook._get_tap()` connection, which is thread-safe.
- Asks for `(window.__nwq || []).filter(e => e[0] > lastSeq)`. **Nothing is drained**, so `statehook.messages()` callers are unaffected.
- **A new page load** shows up as `window.__nwn` going backwards. It starts a new `load_id`.
- **A bot restart** (54 on 10-25) loses nothing: on start, the recorder back-fills from the queue (up to 20,000 entries).
- **A page reload** would lose what arrived since the last poll. So `health.reload_game()`, `client.reopen_game()` and
  `netwatch` call `state.sync()` just before they reload.
- **Gaps** are recorded as coverage breaks:
  - a jump in `seq` (the queue overflowed);
  - an unhooked load;
  - time while the bot wasn't running but the game was.
  A fact derived from deltas is trusted only while coverage is unbroken since its base snapshot.
- **In-memory mirror:** a dict of the latest decoded message per name. `ready()` in the bot process is then a dict
  lookup, not a DevTools round trip. That also cuts the 16-27 min/day spent between runs.

### 3.2 Schema (`data/state.db`)

| Table | Columns | Holds |
|---|---|---|
| `loads` | load_id, started, first_seq, last_seq, hooked | one row per page load (each brings a login snapshot) |
| `latest` | name PK, t, day, load_id, seq, decoded JSON, raw BLOB | the newest message of each kind: a persisted `__nwlast` |
| `history` | id, t, day, load_id, seq, name, decoded JSON, raw BLOB | feature messages only (allowlist), kept 3 days |
| `facts` | feature, key, value JSON, t, day, source, expires | derived state and module observations ("done today", "next_ready", "seen not running") |
| `attempts` | feature, action, inputs, day, result, count, first_t, last_t | the failure memo |
| `coverage` | load_id, from_t, to_t | unbroken recording intervals |

- `day` is `bot.server_day()`: the US Eastern date. `statehook.day_start()` is its 00:00.
- **History allowlist.** Bag deltas, daily tasks, quests, every message named in section 2,
  replies to the bot's own actions, and pushes.
- **Never stored:** chat, rankings, other players' lists (hall users, friends' details beyond uids). `docs/state-hook.md`
  says not to write payloads to disk wholesale.
- `raw` is kept only for allowlisted names without a decoder, so a decoder written later can
  replay them.
- `data/state.db*` goes in `.gitignore`. Unlike the tracked `data/*_state.json` files, it holds account data.
- Size: about 15,000 messages a day. With the allowlist and 3-day retention it stays a few MB.

### 3.3 Staleness rules and the daily reset

| Class | Examples | Trusted | Then |
|---|---|---|---|
| **Login snapshot** | Sign_Load, Progress_Ret, LoadTaskRet, OnLineLiBao, OnlineExtend, ShowRet, Arena_Update, EliteRecRet | until a newer one; a day counter only if `t >= day_start()` | before today's first login: the known reset values (tree 10 picks / 5 injects, tournament 20, ramen 0 sends…), else unknown |
| **Window only** | Ramen_QueryInfoRet, Enter_KillHeros, FateRoulette, TaskDataRet | the server day, with unbroken coverage since (own replies applied) | unknown → one look refreshes it |
| **Push event** | MailRecNtf, NotifyCompleteTask, Arena box_type 1, ChangeActivityRet, Sign_Commit | "pending since t" until the matching claim reply | after a coverage gap, the next login snapshot settles it |
| **Timer** | cooldown_until, inject_cd, fruit mature, online seconds | absolute end times as they are; online-time counters advance only while connected (the tap is live and netwatch saw no loss), re-synced at every login | — |
| **Observation** (written by a module) | "Hokage: nothing receivable", "wheel of fate not in panel" | until a `WAKE` message for that feature, the day changes, or `max_age` (default 6 h) | look again |

**Two safety nets keep a wrong decoder from silencing a module:**
- **Max age.** Every derived "nothing to do" expires after `max_age`, so the module looks at least that often. That's
  far less than today's `EVERY`, but never zero.
- **Miss counter.** When the store said "ready" and the run did nothing, the miss is counted in `facts`. After
  3 misses in a server day, the module falls back to plain `EVERY` for the rest of the day, and `audit.md`
  lists it. A `ready()` that said "not ready" while a run found work can be caught the same way when
  its `max_age` look finds something.

**Midnight.** At 00:00:06 the server pushes these:
- `SC_DailyTask_InfoRet`, `SC_Arena_Update`, `SC_CrossServerWar_EliteRecRet`, `SC_LOBBY_KillHeros_Notify` and `SC_DailyWelfare_LoadInfo_Ret`;
- `SC_Activity_*` at 00:01:27.

These are not pushed: the tree, salary, SVIP, master/slave, tournament attempts, ramen and Sign. Facts are day-scoped,
so `state.fact(..., today=True)` simply returns None after 00:00 until a new message or run sets them.

### 3.4 API (`state.py`, beside statehook.py / progression.py / equipped.py)

```python
state.sync()                                   # pull the tap now (cheap); called before decisions that matter
state.latest(name, since=None, today=False)    # statehook.latest() that survives reloads and restarts
state.history(after, names)                    # like statehook.messages(), from the store
state.fact(feature, key, default=None, today=True)
state.set_fact(feature, key, value, max_age=None)        # a module records what it saw / did
state.next_ready(feature) -> float | None      # Unix time; 0 = now; None = unknown -> look
state.pending(feature) -> bool                 # a push arrived since the last confirmed claim
state.failed_before(feature, action, inputs) -> dict | None
state.attempt(feature, action, inputs, result) # result None/0 = success (clears it)
state.miss(feature)                            # ready() predicted work, run() did none
```

**How the parts fit:**
- **Reading:** if the store has nothing, `state.latest()` falls back to `statehook.latest()`. So modules can switch
  one at a time, and the `--once` / experiment processes read the same file.
- **Rules:** each module's own rule stays in its `ready()`, as now. The store only stops the facts from vanishing.
  For example, ramen's `ready()` keeps its logic and swaps `statehook.latest` for `state.latest`.
- **Per-module JSON files** (`ramen_state.json`, `elite_state.json`…) keep working. They can move into `facts` later,
  but nothing forces it.

### 3.5 The scheduler (`bot.py`)

`EVERY`, `DAILY`, `ready()` and `urgent()` stay. Two optional module attributes are added:
- **`WAKE = {"SC_NarutoRoad_NotifyCompleteTask", ...}`.** `due()` is also true when one of these arrived after the
  module's last run, even before `EVERY` has passed. A claim is then taken minutes after the push, not up to
  an hour later.
- **`state.next_ready(NAME)`.** When it returns a future time, the loop doesn't call `ready()` until then.
  The lap's 30 s sleep becomes `min(30, the soonest next_ready)`.

A module without either behaves exactly as today.

### 3.6 What it doesn't do
- No sends. Every request in the table above stays Keshav's call.
- It doesn't replace `statehook`. Decoders, `wait_for()` after a click, `bag()` / `equipment()`
  and the gold watch stay on the live tap. `equipped.py` and `progression`'s last-known power and level are
  early versions of this idea. They can read the store later.

## 4. Estimated saving per day

These use the current code's rate where 10-25 changed a module, and the pooled 2-day rate otherwise.

| Module | Waste now (s/day) | Recoverable | How |
|---|---|---|---|
| quiz | ~1,900 | ~1,850 | Progress_Ret + attempts memo, no screenshot in ready() |
| tournament | ~2,060 | ~1,000 (uncertain) | window history, shorter/fewer queue waits |
| ramen | ~780-1,000 | ~700 | persisted QueryInfoRet |
| loginpoints | ~760 | ~700 | Sign_Load points, persisted |
| wheeloffate + freebies | ~1,200 | ~900 | event list / "not running today" |
| bagclock | ~600-750 | ~600 | OnlineExtend timer |
| hokage | ~520-570 | ~480 | NotifyCompleteTask |
| online | ~350-500 | ~300 | OnLineLiBao timer (and on-time packs) |
| jades, bag, realm, fortify | ~2,300 | ~1,000 | attempts memo, persisted caps (most of realm's cost is new-page bugs) |
| treasuretree, elite, arena, mail | ~600 | ~300 | timers, own facts, miss counter |
| between-run `ready()` reads | 16-27 min | ~10-15 min | in-memory mirror, WAKE / next_ready |
| **Total** | | **~2.2 h/day** (~1.9 h without the tournament guess) | |

This time goes back to the modules that use it: fights replays, fortify presses and urgent events.
Story EXP is capped by Vitality (about 60 entries a day once the stock is spent, `docs/vitality.md`). So expect
more of it to show up as idle laps and on-time claims than as extra EXP. It also means fewer
clicks and screenshots.

## 5. Implementation steps, smallest win first

1. **`state.py` with the recorder and the `latest` table, and `state.latest()` as a drop-in.**
   - Start the recorder in `bot.main()`, and call `state.sync()` before every reload (health, client, netwatch).
   - Switch the `ready()`s that lose window-only facts on a reload: ramen (`SC_Ramen_QueryInfoRet`), realm (`Enter_KillHeros` / Notify), elite, arena.
   - Add `data/state.db*` to `.gitignore`.
   - *About 15 min/day saved (ramen), plus no lost facts after reloads.*
2. **Decoders, each checked against the 10-22/23 recording, plus three `ready()`s:**
   - `SC_Sign_Load`, for loginpoints;
   - `S2C_OnLineLiBao_InforMation` / `Get_Award`, for online (which then needs no screenshot to know it's not ready);
   - `SC_Backpack_OnlineExtendInforMation_Ret` / `OnlineExtend_Ret`, for bagclock;
   - `SC_NarutoRoad_LoadTaskRet` / `NotifyCompleteTask` / `GetRewardRet`, for hokage (disassemble the LoadTaskRet flags).
   - Also take each tier's / slot's need from the game database if it's there, else learn it from the claims.
   - *About 35 min/day.*
3. **quiz `ready()` from `SC_NarutoHelper_Progress_Ret` and the level, with no screenshot**, plus the `attempts` table
   (quiz levels, jades, bag templates, realm rounds). *About 40 min/day.*
4. **`facts` and the miss counter**, with `audit.py` reading them. "Done today / next ready" per module would
   replace parsing `bot.log`.
5. **Scheduler: `WAKE` and `next_ready`** in `due()` and the lap sleep. Start with hokage, mail, loginpoints, online and
   bagclock. *About 10-15 min/day of `ready()` calls, and prompt claims.*
6. **The `SC_Activity_LoadActivityInfoRet` / `ActivityStatusRet` decoder** and an events table for
   wheeloffate / freebies / timed. *About 15 min/day while no event runs.*
7. **Tournament history, and decoding `SC_TopTeam_Match_Ret` / `BattleInit_Ret` / `Hall_*`** (needs one
   window's capture). Then tune `MATCH_WAIT` from a week of data. *Up to about 15 min/day.*
8. Optional, with Keshav's OK per request: read-only refresh requests from the table in section 2, only for facts
   that stay unknown too long between logins.
