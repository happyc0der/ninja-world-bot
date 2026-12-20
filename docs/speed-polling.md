# Speed: answering "ready?" from server messages (research, 2026-10-23)

Goal: stop modules from opening windows only to find nothing to do. Instead, `ready()` answers from
messages the state tap already receives, with no clicks. Where the action is a single request,
its client sender is listed too.

This is research only. No module was changed and nothing touched the game.

## Sources

- **Run costs:** `logs/bot.log`, every `== module` start to its result line, for 10-22 00:00-24:00 (ET = laptop time).
- **What the server says:** the hook session's tap recording
  `.claude/worktrees/funny-curran-6ee9b5/logs/tap/2026-10-22.jsonl`:
  - 10,644 messages from 14:19 to 24:00, plus `2026-10-23.jsonl` (the midnight reset and the 00:02 login).
  - The 22 page loads that afternoon (health reloads) give 22 complete login snapshots.
  - Messages were matched to module runs by time.
- **Layouts:** the client's handlers, via `abcfile.py` on `%TEMP%\nwswf\TApplication.swf`.
  - Every layout below was decoded against the recorded payloads.
  - "Lines up" means the reads end at most 1-4 bytes before the end of the payload (cipher word padding).

## Summary (ordered by time saved per day)

| Module | 24 h cost | Wasted on "nothing to do" | Server state that answers it | Arrives |
|---|---|---|---|---|
| treasuretree | 37 min | **~30 min** | `SC_Organization_ShowRet` (tree part) + `PickUserFruitRet` / `AddExpRet` | every login + every guild open |
| masterslave | 23 min | **~20 min** (all of it while there's no slave) | `SC_Mentorship_LoadBaseDataRet` | every login |
| claims | 22 min | **~18 min** | `SC_MilitaryRank_MilitaryRankInfoRet`, `SC_ConsumeVip_InfoRet`, `SC_Arena_Update` | login; the arena chest is pushed at 19:30 |
| bag | 14 min | **~12 min** | `statehook.bag()` (already decoded) | login + deltas |
| ramen | 20 min | **~9-14 min** | `SC_Ramen_QueryInfoRet` + `SC_Counter_CounterRet` key 6 + the module's own day state | only when the shop opens |
| dailytask | 45 min | **~8-15 min** | `SC_DailyTask_*` (already decoded) + the points-ladder rule | login, midnight push, pushes |
| tournament | 52 min | **2-29 min** | `SC_TopTeam_Left_Btl_Cnt_Ret` (attempts left), `SC_TopTeam_Sys_Open_Ret` | login, push at 0 left, open/close pushes |
| elite | 21 min | **~6 min** | `SC_CrossServerWar_EliteRecRet` (decoded), `SC_CrossServerWar_EntrantStatus` | login, midnight push, 22:00 push |
| realm | 19 min | **~4-5 min** | `SC_Enter_KillHeros` / `SC_LOBBY_KillHeros_Notify` + `statehook.vitality()` | realm open; midnight push |
| yggdrasil | 80 min | **~4 min** (the rest is the hour Keshav asked for) | `S2C_World_Tree_Get_Info` | every login |
| timed | 137 min | **~0-1 min** (the rest is event attendance) | `SC_Organization_ActivityStatusRet` / `ChangeActivityRet` | login + pushes at each phase |
| freebies | 14 min | a few min | per-event `*_LoadInfoRet` (only the Wheel of Fate is decoded) | event window open |
| health | 17 min | - (not a window check) | - | - |

Total: about 1.8-2.5 hours a day of holding the game for nothing. Most of it comes from five modules
(treasuretree, masterslave, claims, bag, ramen), and the server already tells the client their state at every login.

**Side findings: the server data shows module bugs.**
- **claims:** the salary step logged "salary received" 30 times on 10-22 and never got a reply.
  - Every login from 14:36 to 23:39 said the salary was already taken (`SalaryState` byte 0xFF).
  - There isn't a single `SC_MilitaryRank_ReceiveSalaryRet` in either recording.
- **claims:** the arena chest was ready from 19:30:01, when the server pushed `box_type 1`.
  - The 19:57, 21:53 and 22:36 runs still said "not ready" (OCR miss). It was only taken at 23:21.
- **treasuretree:** all 121 fruit clicks after 14:19 were refused, and so were all 23 Inject Chakra clicks.
  - Fruit: error 881, "Each player can pick only 10 personal fruits a day".
  - Inject: error 894, "Today's infusing limit has been reached".
  - The module still logged "picked N ripe fruit; injected chakra".
- **dailytask:** from 14:48 to 19:03, 16 runs logged "couldn't accept refine ninja tool (card read '')".
  - The OCR name check blocked an accept that the server's offer order already identified.
  - Accepting by the server's card position and confirming with `SC_DailyTask_TaskRet` (op 1, `current_id`) would have worked.
- **elite:** from 01:13 to 05:45 it logged "joined tomorrow's match" six times.
  - `ApplyStatus` was 1 all afternoon and right after the 10-23 midnight reset, so it was most likely 1 then too.
    That means the Join button was disabled ("HasJoin"). The recording doesn't cover 01:00-05:45.

## How `ready()` is called, and the general rule

- `bot.py` calls `m.ready(bot)` before `run_module`, without the game lock.
- If it returns False, the module is skipped and its `ts` isn't updated, so `ready()` runs again every lap (5-30 s).
- Each `statehook.latest()` is one DevTools evaluate on the tap's own connection: milliseconds, no clicks.
- **No tap means run.** If `latest()` returns None (tap down, page just reloaded, or no message yet), `ready()` returns True and the module behaves as today.
- **The midnight reset (00:00 ET).** At 00:00:06 the server pushed these:
  - Pushed: `SC_DailyTask_InfoRet`, `SC_Arena_Update`, `SC_CrossServerWar_EliteRecRet` and `SC_LOBBY_KillHeros_Notify`, plus others not used here.
  - Not pushed: the tree (`ShowRet`), salary, SVIP, master/slave and tournament attempts. Those are only refreshed by the next login or window open.
  - So any day counter read from a message older than today's 00:00 ET is stale. Treat it as reset and return True.
  - Suggested helper for `statehook`:

```python
def day_start():
    """Unix time of today's 00:00 US Eastern (the game's daily reset)."""
    import datetime as dt
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo("America/New_York"))
    return now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
```

- **Login snapshots are frequent.** health reloaded the page 19 times on 10-22, and each load brings the full login set
  (91 kinds, listed below). So state "from the last login" is rarely more than an hour old.
  Replies to the bot's own clicks (and to Keshav's) update it in between.
- **New decoders.** Their layouts are given in "Decoders" at the end. They go into `statehook.DECODERS`, so `latest()` returns dicts.

---

## treasuretree (37 min/day, ~30 saved)

**Now:** every 10 min, it opens the Guild, opens the Treasure Tree tab and OCRs "Ripe" labels.
It clicks those fruits, then OCRs the inject counter and clicks Inject Chakra.
The 10-22 runs (60 × 35 s) broke down as:
- 42 runs "picked N ripe fruit" (most of them refused, see above);
- 10 runs "Treasure Tree not found" (57 s each);
- 6 runs "nothing ripe".

**Server state:** `SC_Organization_ShowRet` (1,776 B) arrives at every login and on every guild open.
- Handler: `TProcessorOrganization.PerformPacket_SC_Organization_ShowRet` → `TUnstreamizerOrganization.UnstreamizationPerformTreasureTree`.
- It carries the whole `TBasicTreasureTree`:
  - each personal fruit's `FruitMatureTime` (0 = ripe);
  - `UserFruitPickCount` (picks left today, 10 at reset);
  - `PushChakaraCount` (injects left today, 5 at reset);
  - `PushChakaraCDTime` (the inject cooldown's end).
- **Recorded:** from 14:20 to 23:39, every ShowRet had `picks_left 0` and `injects_left 0` (the last inject cooldown ended 15:44:36).
  The 00:02:55 login had `picks_left 10` and `injects_left 5`.
- **Deltas:**
  - `SC_Organization_PickUserFruitRet` = `[u32 error][u32 fruit index][u32 new fruit id][u32 new mature time][u32 x2 guild exploit]`. The client decrements picks on error 0.
  - `SC_Organization_AddExpRet` = `[u32 error]`, then on 0 `[u32 tree exp][u32 inject cooldown end][u32 x2 exploit]`. The client decrements injects.
  - Pushes `SC_Organization_NotifyGuildFruit_Ret` / `NotifyTreeInfoRet` concern the guild (mystic) fruit and the tree log. Not needed.

**ready():**
```python
def ready(bot):
    import statehook as S
    t = S.latest("SC_Organization_ShowRet", since=S.day_start())
    if not t or "picks_left" not in t:
        return True                                   # no tap, or not seen since the reset: look
    picks, injects, cd = t["picks_left"], t["injects_left"], t["inject_cd"]
    mature = {i + 1: f["mature"] for i, f in enumerate(t["fruits"])}    # fruit index 1..4
    for _t, name, d, _p in S.messages(t["_t"], {"SC_Organization_PickUserFruitRet",
                                                 "SC_Organization_AddExpRet"}) or []:
        if not d or d.get("error"):
            continue                                  # 881 / 894 = refused, nothing changed
        if name.endswith("PickUserFruitRet"):
            picks -= 1
            mature[d["index"]] = d["mature"]
        else:
            injects -= 1
            cd = d["inject_cd"]
    now = time.time()
    return (picks > 0 and any(m <= now for m in mature.values())) or (injects > 0 and cd <= now)
```
`run()` can use the same state: it clicks only the fruit indexes that are ripe, and presses Inject only when `injects > 0 and cd <= now`.
OCR is then just a fallback.

**Saving:** 10 picks plus 5 injects means about 6-8 useful runs a day, so ~30 of 37 min is saved, plus the "not found" retries.

**Senders (single requests, if direct sends are ever wanted):**
- Pick: `TProcessorOrganization.ProcessorPickFruitOnClick(obj, index)` sends `CS_Organization_PickUserFruitReq [u32 index]`.
  Index 1-4 are personal fruits; 0 takes the guild-fruit path. Never send 0.
- Inject: `TProcessorOrganization.ProcessorPushChakraOnClick(obj)` sends `CS_Organization_AddExpReq`, which is empty.
- Refresh (read-only): `TProcessorOrganization.PerformPacket_CS_Organization_ShowReq()` sends `CS_Organization_ShowReq [u32 0]`.
  - The reply handler touches the window only after `FIsResourcesLoadCompleted`, so it's safe without the window.
  - It isn't needed: logins and the deltas already keep the state current.

## masterslave (23 min/day, ~20 saved)

**Now:** every 15 min, it opens Master/Slave and OCRs "Working". On 10-22:
- 37 runs (23 s each) found "no slave";
- 5 runs (62 s each) ended "Master/Slave not found".

**Server state:** `SC_Mentorship_LoadBaseDataRet` (60 B) arrives at every login and on window open.
- Handler: `TProcessorMentorship.PacketPerform_SC_LoadBaseDataRet` → `TUnstreamizerMentorship` (no error field).
- Layout:
  - `[u8 identity]`, then six u32 day counters: arrests, rescues, EXP today, interactions, SOS, resists;
  - the master: `[u32 x2 id][str name][u32 level][u32 hero][str guild][u32 interaction cooldown]`;
  - `[i16 n]` slaves (`TUnstreamizerDisciple`), each `[u32 x2 id][str name][u32 level][u32 hero][str guild][u32 InteractionCDTime][u32 StartWorkTime][u32 DrawTime][u32 AddUpExp]`;
  - then `[u32 StartWorkTime]`.
- **Recorded:** all 51 messages on 10-22/23 had `slaves: []`.
- Whether the six counters are "used" or "left" is unverified. The `ready()` below doesn't need them.

**ready():**
```python
def ready(bot):
    m = statehook.latest("SC_Mentorship_LoadBaseDataRet")
    if not m or "slaves" not in m:
        return True
    if statehook.latest("SC_Mentorship_ArrestDiscipleRet", since=m["_t"]):
        return True                     # a catch since the snapshot (slavecatch): look
    return bool(m["slaves"])            # with a slave: today's behaviour (every 15 min)
```
**Saving:** the whole module while there's no slave (~20 min/day). With a slave, `interact_cd <= now or exp > 0`
from the same record can narrow it further.

**Senders:**
- Refresh: `TProcessorMentorship.PacketPerform_CS_LoadBaseDataReq()` sends `[u32 0]`. Its handler updates the window only when it's visible, so it's safe.
- Actions (Interact, Extract): `TProcessorMentorship.ProcessorOnCMDReq(obj, cmd, id0, id1, arg)` sends `CS_Mentorship_CommandReq`. The command codes aren't mapped.

## claims (22 min/day, ~18 saved)

**Now:** every 30 min it does three things:
1. Avatar → Character Info → OCR "Receive" (salary).
2. SVIP → Wealth (once a day by its own flag).
3. Arena → OCR the chest label.

On 10-22 there were 30 runs (~35 s each). 23 of them ended "salary received …; arena chest: not ready".

**Server state (all at every login):**
- **Salary:** `SC_MilitaryRank_MilitaryRankInfoRet` (12 B) = `[u32 rank][u32 credit][i8 state]`.
  - `TProcessorProtagonist.PerformPacket_SC_MilitaryRankInfoRet` sets `SalaryState = (byte == 0)`, and the button reads Enable while true.
  - **Claimable = byte 0.** 10-22 14:36-23:39: 0xFF at all 33 logins/opens. 10-23 00:02: 0x00.
  - The claim's reply is `SC_MilitaryRank_ReceiveSalaryRet` = `[i8 result]`, then on 0 `[u32 x2 silver][u32 spirit]`.
- **SVIP daily:** `SC_ConsumeVip_InfoRet` (already decoded): `daily_award` 1 = claimable. 10-22: 0. 10-23 00:02: 1.
- **Arena chest:** `SC_Arena_Update` (already decoded) at login. The same layout comes as `SC_Enter_Arena` when the Arena opens.
  - `box_type` 1 = chest ready (`box_ranking` = the settled rank, `box_level` 95).
  - `box_type` 2 = counting down (`box_ranking` 1000, `box_level` 1).
  - The server **pushed** `SC_Arena_Update` with `box_type 1` at 19:30:01.
  - The claim's reply is `SC_Arena_GetReward_Ret` `[u32 error]`. After it, the next `SC_Enter_Arena` shows type 2.

**ready():**
```python
def ready(bot):
    S, day = statehook, statehook.day_start()
    rank = S.latest("SC_MilitaryRank_MilitaryRankInfoRet")
    vip = S.latest("SC_ConsumeVip_InfoRet")
    arena = max((d for d in (S.latest("SC_Arena_Update"), S.latest("SC_Enter_Arena")) if d),
                key=lambda d: d["_t"], default=None)
    if not (rank and vip and arena):
        return True
    salary = (rank["_t"] < day or rank["salary_ready"]) and \
        not S.latest("SC_MilitaryRank_ReceiveSalaryRet", since=max(rank["_t"], day))
    svip = (vip["_t"] < day or vip["daily_award"]) and not _state().get("svip")
    chest = arena.get("box_type") == 1 and not S.latest("SC_Arena_GetReward_Ret", since=arena["_t"])
    return bool(salary or svip or chest)
```
`run()` should do only the steps whose flag is true. That also fixes the two bugs above: the false "salary received"
and the missed chest.

**Saving:** 3 useful runs a day instead of ~30, so ~18 min.

**Senders (single requests):**
- Salary: `TProcessorProtagonist.PerformPacket_CS_ReceiveSalaryReq()`, which is the empty `CS_MilitaryRank_ReceiveSalary` (25233410).
- Arena chest: the empty `CS_Arena_GetReward_Req` (25237761). Its sender is the window instance's `TProcessorWindowArena.OnGetReward(MouseEvent)`,
  so a direct send would go through `TUtilityTransmitEmptyInfor.TransmitEmptyPacket(25237761)`.
- SVIP: `TProcessorConsumeVip.PacketPerform_CS_ConsumeVip_Award(u32, u32)`. Its arguments aren't mapped.
- Refresh (read-only, safe):
  - `PerformPacket_CS_MilitaryRankInfoReq()`: empty. The handler updates the window only if it's visible.
  - `TProcessorConsumeVip.PacketPerform_CS_ConsumeVip_Info()`: empty.

## bag (14 min/day, ~12 saved)

**Now:** every 4 h, it opens the bag and hovers every slot on two pages for its tooltip name.
5 of 7 runs on 10-22 were "nothing to open or use" (148 s each).

**Server state:** `statehook.bag()` already rebuilds the bag from the login `SC_Backpack_LoadBagResult` plus
`InventoryNtf` / `SendThings` / `ReduceThings`, with item names.
- Checked offline: the 23:39 login bag (134 stacks) had **no** item that `modules.bag.wanted()` accepts.

**ready():**
```python
def ready(bot):
    b = statehook.bag()
    if b is None:
        return True
    return any(wanted(it.get("name") or "") for it in b.values())
```
Optional: remember the template ids of pick-one boxes the module leaves for Keshav, so they don't keep it ready.
`run()` could also skip the tooltip scan: it knows the wanted items' names, and an item's position follows its order in the bag.

**Saving:** ~12 min/day (the module then runs only when loot arrives).

## ramen (20 min/day, ~9-14 saved)

**Now:**
- Every 5 min until 3 sends are done.
- After that, it reopens the shop every 30 min ("shop checked within the half hour").
- On 10-22, 24 runs of "nothing free right now" (22 s each) and 5 runs of "Ramen Shop not found" (67 s each).
- All 3 sends and the free make were done by 01:27.

**Server state:** `SC_Ramen_QueryInfoRet` (68 B) arrives **only when the shop opens**. It isn't sent at login.
- Handler: `TProcessorRamen.PerformPacket_SC_Ramen_SetLiftView` → `TUnstreamizerRamen`.
- Layout: `[u32 error][u32 shop level][u32 exp][u32 SendGoodsCount][u32 RewardCount][u32 SendCD]`,
  then `[u16 n]` friends of `[u32 x2 id][u32 sends][u32 level][u32 exp]`.
- **Recorded:** all 12 opens on 10-22 afternoon showed sends 3, bowls 0, cooldown 0.
- `RewardCount` (bowls waiting) only changes in the client's handlers for **your own** Send (`SendGoods`) and Receive (`GainRamen`).
  So after the day's sends and receipt, nothing changes until midnight.
- The free make: `SC_Counter_CounterRet` = `[u16 n] x [u32 key][u32 value]`. Key 6 is `CONST_COUNTER.KEY_MAKE_RAMEN`,
  the makes today. It read 3 at every shop open on 10-22 (one free make and two coupon makes).

**ready():**
```python
def ready(bot):
    st = load()
    q = statehook.latest("SC_Ramen_QueryInfoRet", since=statehook.day_start())
    if q is None or "sends" not in q:
        return st["sends"] < 3 or time.time() - st["checked"] >= 1800    # today's fallback
    makes = _counter(6, since=statehook.day_start())     # from SC_Counter_CounterRet, None if unseen
    return q["sends"] < 3 or q["bowls"] > 0 or not makes
```
Don't direct-send the refresh. `TProcessorRamen.NoodleShop_C2S_InfoReq()` (empty `CS_Ramen_QueryInfoReq`) is read-only,
but its reply handler calls `FProcessorWindowRamen.BackMyShop()` and `OnOpenFriend()` without a null check,
so it can throw when the shop was never opened in this load.

**Saving:** the ~24 half-hourly re-checks after the day's work (~9 min), plus the "not found" retries.

**Senders:** `TProcessorRamen.SendGoods` (Send), `MakeRamen` (Make; `safety` rules apply), `ReceiveAwards` (bowls).

## dailytask (45 min/day, ~8-15 saved)

**Now:** every 15 min it **always** opens the Daily Task window, even when `_server_state()` already knows the quest.
Much of the cost is real work (janken games, beast boosts, refines), which doesn't need the window.

**Server state (all decoded already):**
- `SC_DailyTask_InfoRet`: at login and pushed at 00:00:06.
- `TaskRet`, `FinishCountRet`, `FreshRet`, `TargetTaskFreshRet` and `RewardRet`: as things happen. The quest's progress is pushed by the server even when another module does the work.
- **Points ladder** (`TProcessorWindowPoint.ListUpdate`, `GRADE` 15, 10 chests):
  - chest *i* (0-9) needs `15*(i+1)` points;
  - it is claimable when `i <= (point-15)//15` and bit *i* of `is_award` is clear.
  - Checked against the recording: 14:36 point 34, `is_award` 0b1 → chest 1 claimable, claimed 14:48 (`RewardRet` 3).
    23:37 point 76, 0b111 → chest 3 claimed 23:53 (15).
  - Points rise on a hand-in without a new InfoRet, by the task's points plus Target Task bonuses (42 → 76 on 10-22). So treat any hand-in since the last run as "ladder may be ready".

**ready():**
```python
def ready(bot):
    import statehook as S
    srv = _server_state()
    info = S.latest("SC_DailyTask_InfoRet")
    if srv is None or not info or "point" not in info:
        return True
    q = srv["quest"]
    if q and q["need"] and q["have"] >= q["need"]:
        return True                                           # hand in
    rew = S.latest("SC_DailyTask_RewardRet", since=info["_t"])
    award = rew["is_award"] if rew else info["is_award"]
    reach = (info["point"] - 15) // 15 if info["point"] >= 15 else -1
    if any(not (award >> i) & 1 for i in range(min(reach, 9) + 1)):
        return True                                           # a ladder chest is waiting
    rets = [d for _t, _n, d, _p in S.messages(info["_t"], {"SC_DailyTask_TaskRet"}) or [] if d]
    if any(d.get("op") in (3, 4) and d["_t"] > _last_run() for d in rets):
        return True                                           # handed in since: points moved
    done = info["finish_count"] + sum(d.get("op") in (3, 4) for d in rets)
    if q is None:
        return done < 10
    kind = DOABLE.get(q["name"])
    if kind in ("fortify", "arena"):
        return False      # their own modules do the work; FinishCountRet flips "have >= need"
    return can_do(q["name"])                                  # janken / beast / refine / fights / coupons
```
**`run()` change:** open the window only to hand in, accept, claim or give up. For work-only runs, call `_work()` directly.

**Accept bug:** accept by the server's card order (`srv["offers"][i]["pos"]`), and check the result with
`SC_DailyTask_TaskRet` (`op 1`, `current_id == pick["id"]`) instead of the OCR name, which read '' 16 times.

**Saving:**
- Window round trips on work-only runs: ~10 s × ~20.
- No-op opens while a fortify task is pending (including the 19:54/20:11 "not found" runs).
- The accept-bug loop.

**Senders:**
- Accept / hand in / give up: `TProcessorDailyQuest.OnTaskReq(task, op)` sends `CS_DailyTask_TaskReq [u32 task][u8 op]`.
- Refresh: `DailyQusetInfoReq()` / `InfoReq()` send nothing after the first time in a load (`FIsInfo` guard).
  A refresh would need `TUtilityTransmitEmptyInfor.TransmitEmptyPacket(25239552)` (the empty `CS_DailyTask_InfoReq`).
  Its handler plays effects but doesn't need the window.

## tournament (52 min/day, 2-29 saved)

**Now:**
- `urgent()` makes it hold the game for the whole 12:30-12:59 and 20:30-20:59 windows.
- It polls screenshots every 0.5-1 s.
- On 10-22:
  - 12:30 window: 0 matches (empty queue);
  - 20:30 window: 20 battles from 20:30 to 20:57.

**Server state:**
- `SC_TopTeam_Left_Btl_Cnt_Ret` = `[u32 error][u32 RestPlayCount]` (`TProcessorTopTeam.PerformPacket_SC_Left_Btl_Cnt_Ret`).
  - It's in every login snapshot (20 = 0x14 all day until the evening).
  - The server **pushed 0 at 20:57:13**, one second after the 20th `SC_TopTeam_BattleReward_Ret`.
  - The 00:02 login is back to 20, but nothing is pushed at midnight, so before the first login of the day treat it as reset.
- `SC_TopTeam_Sys_Open_Ret` = `[u32 status]`:
  - 2 = opened (pushed 20:29:59);
  - 3 = closed (pushed 20:59:00);
  - 1/4 = the reply to opening the window;
  - 0 = not open.
- In a room: `SC_TopTeam_Match_Ret` (queued) → `BattleInit/BattleInfo` → `BattleReward_Ret` (48 B, one per battle).
  These could replace the screenshot state machine (a CPU saving).

**Changes:**
```python
def _left():
    c = statehook.latest("SC_TopTeam_Left_Btl_Cnt_Ret", since=statehook.day_start())
    return None if not c or c.get("error") else c["rest"]      # None = unknown -> play

def urgent():
    return in_window() and time.time() >= _retry_at and _left() != 0

def ready(bot):
    return _left() != 0
```
In `run()`, use `while in_window() and _left() != 0:`, and leave the room when it hits 0.
Note: `bot.py` runs `urgent()` modules **without** calling `ready()`, so the check must be in `urgent()`.

**Saving:**
- 10-22: ~2 min.
- On any day the 12:30 window uses all 20 attempts, the whole 29-min evening window (52 min/day → ~25).

**Don't direct-send the refresh.** `PerformPacket_CS_Left_Btl_Cnt_Req()` is empty, but its reply handler can show the
Tournament window (status 3/4) or send `CS_In_Hall_Req` (status 1/2).

**Senders:** `TProcessorPlateTopTeamRoomUI.PerformPacket_CS_Match_Req` (Match).

## elite (21 min/day, ~6 saved)

**Now:** every 30 min until the day's flags are set, it opens Elite Match.

**Waste on 10-22:**
- 6 "joined tomorrow's match" runs from 01:13 to 05:45 (2.8 min);
- 2 "Elite Match not found" runs (3.5 min).

**Server state:** `SC_CrossServerWar_EliteRecRet` is decoded already. It comes at every login and is pushed at 00:00:06.
- `applied` is the client's `ApplyStatus`. While it's true the Join button is disabled ("HasJoin", `TProcessorWindowCrossServerWar.UpdateApply`).
- `toasts` is `ToastTimes`: 1 after the toast, 0 at reset.
- `challenges_left` is `CurFightTimes`: 18 at reset.

`SC_CrossServerWar_EntrantStatus` = `[u8 TodayIsJoin]`:
- 1 while today's match is on;
- pushed 0 at 21:59:59;
- 0 at the 00:02 login.

**ready():**
```python
def ready(bot):
    rec = statehook.latest("SC_CrossServerWar_EliteRecRet", since=statehook.day_start())
    ent = statehook.latest("SC_CrossServerWar_EntrantStatus")
    if not rec or "applied" not in rec:
        return True
    h = dt.datetime.now(SERVER_TZ).hour
    join = not rec["applied"] and (h, dt.datetime.now(SERVER_TZ).minute) >= (5, 30)
    toast = rec["toasts"] == 0
    noon = dt.datetime.now(SERVER_TZ).replace(hour=12, minute=0, second=0).timestamp()
    fight = 12 <= h < 22 and rec["challenges_left"] > 0 and (
        ent is None or ent["_t"] < noon or ent.get("today_is_join"))
    return join or toast or fight
```
Whether `EntrantStatus` is pushed at 12:00 isn't recorded. Before a post-noon message arrives, the code above looks once.

**Senders:**
- Refresh: `TProcessorCrossServerWar.PacketPerform_CS_EliteRecReq()` sends `[u32 0]`. The client sends it itself after `EntrantStatus`, and its handler is guarded.
- Actions: `ProcessorOnEliteApply(obj)` (Join), `ProcessorOnToast(obj, TGSPVP_DailyAward)`, `PerformPacket_CS_Fight()`.

## realm (19 min/day, ~4-5 saved)

**Now:** every 30 min:
1. It takes a town screenshot and OCRs the level.
2. It skips the run if this level was already scanned today.
3. Otherwise it opens Realms and walks the pages.

**Waste on 10-22:**
- 3 "Realms not found" runs (74 s each);
- 6 "Challenge not available" runs (17 s each).

**Server state:**
- `SC_Enter_KillHeros` arrives when Realms opens (`TProcessorKillHeros.PacketPerform_SC_EnterKillHero` → `TUnstreamizerKillHero`).
  - Layout: `[i32 error][i16 n] x [u32 round][i8 EnterCount][i8 ResetCount]`, then `[i16 n] x [u32 round][str x4 first/best clear]`.
  - Lines up (2 bytes left).
  - At 20:25: 25 rounds (15301001-15305005), 24 entered once and 15301001 not entered. At 21:30: all 25 entered.
- The midnight push `SC_LOBBY_KillHeros_Notify` (156 B) = `[i16 n] x [u32 round][i8 EnterCount][i8 ResetCount]`. It resets the counts.
- Vitality: `statehook.vitality()`. A realm round costs 3.

**ready():**
```python
def ready(bot):
    st = load()
    if st.get("lost_day") == server_day() and st.get("lost_step"):
        return progression.can_try(NAME, st["lost_step"])[0]
    vit = statehook.vitality()
    if vit is not None and vit < 3:
        return False
    kh = max((d for d in (statehook.latest("SC_Enter_KillHeros", since=statehook.day_start()),
                          statehook.latest("SC_LOBBY_KillHeros_Notify", since=statehook.day_start())) if d),
             key=lambda d: d["_t"], default=None)
    return kh is None or any(r["entered"] == 0 for r in kh["rounds"])
```
A new level (new rounds at Lv.100) shows as new round ids at the next open. `statehook.level_up()` can force one look.

**Sender:** `TProcessorKillHeros.Mount` sends `CS_Enter_KillHeros`. That enters the realm scene, so it isn't a pure info request: don't direct-send it.

## yggdrasil (80 min/day, ~4 saved)

**Now:** outside 03:00-04:00, every run takes a screenshot and OCRs whether the scene is still open
(214 × 1.2 s = 4.2 min on 10-22). The rest (49 min) is the hour Keshav asked for.

**Server state:** `S2C_World_Tree_Get_Info` (52 B) arrives at every login.
- Handler: `TProcessorWindowTheWorldTree.PACKETID_S2C_World_Tree_Get_Info`.
- Layout:
  - `[u32 online time][u32 offline time][u32 server time][u32 online-bonus end][u32 PenetrateBeginTimes]`;
  - `[u32 x]`, where `CanWuAllTime = x - begin`;
  - `[u32 props bonus][u32 tree exp][u32 tree level][u32 watering][u32 rain][u32 CurPenetrateState][i16 n] x [u32 gift claimed]`.
- **Recorded:** on 10-22/23, begin 0 and state 0 (not comprehending), tree Lv.1 with 59 EXP.

**ready():**
```python
def ready(bot):
    if in_window():
        return True
    w = statehook.latest("S2C_World_Tree_Get_Info")
    return w is None or w.get("state") or w.get("begin")      # comprehending: settle and leave
```
**Senders:** Start is `TProcessorWindowTheWorldTree.QianBackFunction` → `C2S_World_Tree_Start_World_Tree`, and Stop is `HouBackFunction`.
Both are window methods.

## timed (137 min/day, ~0-1 saved)

**Now:** 234 of 240 runs on 10-22 took 0.0 s ("no event open"). The 137 min is **attendance**:
- the beast 12:59-13:30 (31.7 min);
- Konoha Conquest 19:30-19:50 (19.9 min) and its battle 20:00-20:20;
- Defense 20:59-21:30 (31.3 min);
- Rebels 21:59-22:30 (31.1 min).

The 13:29:50 beast frame shows fights still running at the end, so there's no early exit to win there.

**Server state:**
- `SC_Organization_ActivityStatusRet` (login): 7 × `i8` status, in type order `[2, 4, 5, 6, 7, 8, 9]` (`TProcessorOrganization.PerformPacket_SC_Organization_ActivityStatusRet`).
- `SC_Organization_ChangeActivityRet` (push) = `[i8 type][i8 status]`.
- **Types** (`CONST_ORGANIZATION`):
  - 2 = Konoha Defense (MUYEGUARD);
  - 3 = beast battle;
  - 4 = Konoha Conquest (MUYEBATTLE);
  - 5 / 6 / 7 = the three clan beasts (YUZHIBO Uchiha, RIXIANG, QIANSHOU Senju; the tab order in `timed.EVENTS`);
  - 8 = Rebels (TRAITORATTACK);
  - 9 = AnimalSeal.
- **Status:** 0 not open, 1 sign-up, 2 battle, 3 end, 4 added, 5 sign-up closed.
- **Recorded pushes (10-22):**

| Time | Event | Status |
|---|---|---|
| 19:30:01 | Conquest | sign-up |
| 19:49:59 | Conquest | sign-up closed |
| 19:58:59 | Conquest | battle |
| 20:29:59 | Conquest | end |
| 20:59:00 | Defense | battle |
| 21:58:59 | Rebels | battle |
| 22:30:00 | Rebels | end |

The 21:30 login showed Defense = 3 (end).

**Changes:**
- In `due_events()`, once any of types 5/6/7 reads 1 or 2 today, drop the other two beasts. Today it opens Activities for each wrong beast tab and retries every 5 min.
- In `record_scene()`, stop when the event's type reads 3 (or 5 for the Conquest sign-up).
- The 12:59 beast push itself isn't in any recording (the tap started 14:19), so check it once live.

**Saving:** ~10-20 s a day, plus fewer Activities opens if a beast's Join is late.
The 20-min Conquest sign-up stay could only be dropped if the server doesn't require presence until 19:58 (status 2), which needs a live test.

## freebies (14 min/day)

Already cheap on finished days ("nothing left today", 0 s). The time is 4 runs a day that open each event window.
- `SC_Activity_LoadActivityInfoRet` (login, 2,640 B) and `SC_Activity_ActivityStatusRet` list the running events and their times.
  A decoder would let the module skip events that aren't running.
- Per-event state comes only when an event opens:
  - `SC_FateRoulette_LoadInfoRet` (decoded: `chances`);
  - `SC_CapsuleToys_LoadInfoRet` (1,676 B);
  - `SC_LoginGift_LoadInfoRet` (2,380 B);
  - `SC_LeadLevelGifts_Info` (decoded).
  - None of these arrives at login.

**Saving:** a few minutes. It needs one decoder per event, which is lower value than the rest.

## health (17 min/day)

Not a window check:
- 43 checks × 5.2 s, which is mostly `perf.sample(5)` sampling for 5 s;
- 19 reloads × 41 s.

The reloads are what refresh all the login snapshots above. A 1-2 s sample would save ~3 min/day (outside this scope).

---

## Direct sends (read-only info requests), if Keshav ever wants them

None of the `ready()`s above needs a send: logins (~20 a day) and the replies to clicks keep the state current.
`statehook.SEND_TEST` is the only send path today, approved by Keshav for Chakra only. Anything more is his call.
The generic sender is `Foundation.Utilities::TUtilityTransmitEmptyInfor.TransmitEmptyPacket(id)` (static): `PacketAcquire` → `PacketTransmit`.
If it's exposed, it must be whitelisted by ID.

| Request (id) | Client sender | Safe without the window? |
|---|---|---|
| `CS_Organization_ShowReq` [u32 0] | `TProcessorOrganization.PerformPacket_CS_Organization_ShowReq()` | yes (UI update guarded) |
| `CS_Mentorship_LoadBaseDataReq` [u32 0] | `TProcessorMentorship.PacketPerform_CS_LoadBaseDataReq()` | yes (UI only if visible) |
| `CS_MilitaryRank_MilitaryRankInfoReq` (empty) | `TProcessorProtagonist.PerformPacket_CS_MilitaryRankInfoReq()` | yes |
| `CS_ConsumeVip_InfoReq` (empty) | `TProcessorConsumeVip.PacketPerform_CS_ConsumeVip_Info()` | likely (it runs at every login) |
| `CS_CrossServerWar_EliteRecReq` [u32 0] | `TProcessorCrossServerWar.PacketPerform_CS_EliteRecReq()` | yes (the client sends it itself) |
| `CS_DailyTask_InfoReq` 25239552 (empty) | `TransmitEmptyPacket(25239552)` (the client's own sender is once per load) | likely |
| `CS_Ramen_QueryInfoReq` (empty) | `TProcessorRamen.NoodleShop_C2S_InfoReq()` | **no**: unguarded window calls |
| `CS_TopTeam_Left_Btl_Cnt_Req` (empty) | `TProcessorTopTeam.PerformPacket_CS_Left_Btl_Cnt_Req()` | **no**: can open the window / enter the hall |
| `CS_Enter_KillHeros` | `TProcessorKillHeros.Mount` | **no**: enters the scene |

**Single-request actions:**

| Action | Request | Client sender |
|---|---|---|
| tree pick | `CS_Organization_PickUserFruitReq [u32 index 1-4]` | `ProcessorPickFruitOnClick(obj, index)` |
| tree inject | `CS_Organization_AddExpReq` (empty) | `ProcessorPushChakraOnClick(obj)` |
| salary | `CS_MilitaryRank_ReceiveSalary` 25233410 (empty) | `PerformPacket_CS_ReceiveSalaryReq()` |
| arena chest | `CS_Arena_GetReward_Req` 25237761 (empty) | `TProcessorWindowArena.OnGetReward` (window) / `TransmitEmptyPacket` |
| daily task | `CS_DailyTask_TaskReq [u32 task][u8 op]` | `TProcessorDailyQuest.OnTaskReq(task, op)` |
| elite join / toast / fight | `EliteApplyReq` / `EliteToastReq` / `EliteFightReq` | `ProcessorOnEliteApply`, `ProcessorOnToast`, `PerformPacket_CS_Fight` |

## Decoders (layouts checked against the 10-22 recording)

```python
def _tree(r):
    """SC_Organization_ShowRet -> TUnstreamizerOrganization.UnstreamizationPerformTreasureTree."""
    err = r.u32()
    if err:
        return _error_or(err)
    water = [dict(member=(r.u32(), r.u32()), next_water=r.u32()) for _ in range(r.i16())]
    fruits = [dict(fruit=r.u32(), level=r.u32(), mature=r.u32(), evolve=r.u32()) for _ in range(r.i16())]
    out = dict(water=water, fruits=fruits, guild_fruit_mature=r.u32(), guild_fruit_picks=r.u32(),
               picks_left=r.u32(), waters_left=r.u32(), injects_left=r.u32(), guild_fruit_update=r.u32(),
               tree_exp=r.u32(), inject_rest=r.u32())
    out["online"] = [(r.u32(), r.u32()) for _ in range(r.i16())]
    for _ in range(r.i16()):                       # the tree log (TOperatingShowInfo), skipped
        r.u32(); r.u32(); _str(r)
        for _k in range(7):
            r.u32()
    out.update(inject_cd=r.u32(), picked_guild_fruit=r.u32())
    return out

def _fruit_pick(r):     # SC_Organization_PickUserFruitRet
    err = r.u32()
    return _error_or(err) if err else dict(index=r.u32(), fruit=r.u32(), mature=r.u32())

def _tree_inject(r):    # SC_Organization_AddExpRet
    err = r.u32()
    return _error_or(err) if err else dict(tree_exp=r.u32(), inject_cd=r.u32())

def _mentorship(r):     # SC_Mentorship_LoadBaseDataRet (no error field)
    out = dict(identity=r.u8(), arrests=r.u32(), rescues=r.u32(), exp_today=r.u32(),
               interactions=r.u32(), sos=r.u32(), resists=r.u32(), master=(r.u32(), r.u32()),
               master_name=_str(r), master_level=r.u32(), master_hero=r.u32(), master_guild=_str(r),
               interact_cd=r.u32())
    out["slaves"] = [dict(uid=(r.u32(), r.u32()), name=_str(r), level=r.u32(), hero=r.u32(),
                          guild=_str(r), interact_cd=r.u32(), work_start=r.u32(), draw_time=r.u32(),
                          exp=r.u32()) for _ in range(r.i16())]
    out["work_start"] = r.u32()
    return out

DECODERS.update({
    "SC_Organization_ShowRet": _tree,
    "SC_Organization_PickUserFruitRet": _fruit_pick,
    "SC_Organization_AddExpRet": _tree_inject,
    "SC_Mentorship_LoadBaseDataRet": _mentorship,
    # SalaryState = (byte == 0): 0 = claimable (0xFF all 10-22 afternoon, 0x00 at the 10-23 00:02 login)
    "SC_MilitaryRank_MilitaryRankInfoRet": lambda r: dict(rank=r.u32(), credit=r.u32(), salary_ready=r.i8() == 0),
    "SC_MilitaryRank_ReceiveSalaryRet": lambda r: dict(result=r.i8()),
    "SC_Enter_Arena": _arena_update,                       # same layout as SC_Arena_Update
    "SC_Arena_GetReward_Ret": lambda r: _error_or(r.u32(), done=True),
    "SC_CrossServerWar_EntrantStatus": lambda r: dict(today_is_join=r.u8()),
    "SC_CrossServerWar_SeasonStatusRet": lambda r: dict(status=r.u32(), start=r.u32(), end=r.u32(),
                                                        next_start=r.u32(), battle=r.u32()),
    "SC_TopTeam_Left_Btl_Cnt_Ret": lambda r: (lambda e: _error_or(e) if e else dict(rest=r.u32()))(r.u32()),
    "SC_TopTeam_Sys_Open_Ret": lambda r: dict(status=r.u32()),     # 2 opened, 3 closed, 1/4 window, 0 no
    "S2C_World_Tree_Get_Info": lambda r: dict(online=r.u32(), offline=r.u32(), server_time=r.u32(),
        bonus_end=r.u32(), begin=r.u32(), x=r.u32(), props=r.u32(), tree_exp=r.u32(), tree_level=r.u32(),
        watering=r.u32(), rain=r.u32(), state=r.u32()),
    "SC_Organization_ChangeActivityRet": lambda r: dict(type=r.i8(), status=r.i8()),
    "SC_Organization_ActivityStatusRet": lambda r: dict(status={t: r.i8() for t in (2, 4, 5, 6, 7, 8, 9)}),
    "SC_Ramen_QueryInfoRet": lambda r: (lambda e: _error_or(e) if e else dict(level=r.u32(), exp=r.u32(),
        sends=r.u32(), bowls=r.u32(), send_cd=r.u32()))(r.u32()),
    "SC_Counter_CounterRet": lambda r: dict(counters={k: v for k, v in ((r.u32(), r.u32()) for _ in range(r.u16()))}),
    "SC_Enter_KillHeros": lambda r: (lambda e: _error_or(e) if e else dict(rounds=[
        dict(round=r.u32(), entered=r.i8(), resets=r.i8()) for _ in range(r.i16())]))(r.i32()),
    "SC_LOBBY_KillHeros_Notify": lambda r: dict(rounds=[
        dict(round=r.u32(), entered=r.i8(), resets=r.i8()) for _ in range(r.i16())]),
})
```
`ramen.ready()` needs the newest `SC_Counter_CounterRet` that **contains** key 6. Key 15 (value 4,145,000) arrived 185 times on the 10-22 afternoon alone,
so `latest()` alone would usually return a message without key 6. Read it with `messages(day_start(), {"SC_Counter_CounterRet"})`
and keep the newest one that has key 6.

**The login set** (91 kinds on 10-22, in the tap after every load), for future `ready()`s:
- `SC_Arena_ColdTime_Ret`, `SC_Arena_Update`;
- `SC_BigDipper_StartsInfoRet`;
- `SC_ConsumeVip_InfoRet`;
- `SC_CrossServerWar_EliteRecRet`, `EntrantStatus`, `SeasonStatusRet`;
- `SC_DailyTask_InfoRet`;
- `SC_Mail_InitDataRep`;
- `SC_Mentorship_LoadBaseDataRet`;
- `SC_MilitaryRank_MilitaryRankInfoRet`;
- `SC_Organization_ShowRet`, `GetGulidInfoRet`, `GetCampRet`, `ActivityStatusRet`;
- `SC_PetInfoResponse`, `SC_TongLingAnimal_Back`;
- `SC_Sign_Load`, `SC_DailyWelfare_LoadInfo_Ret`, `SC_DailyGetBackRecordRet`;
- `S2C_OnLineLiBao_InforMation`;
- `SC_TopTeam_Left_Btl_Cnt_Ret`, `SC_TopTeam_Icon_Ret`;
- `S2C_World_Tree_Get_Info`;
- `SC_TransmigrationTrial_BaseInfo_Ret`, `SC_Challenge_LoadInfoRet`;
- `SC_WorldMatch_*`, `SC_Magic_Init*`, `S2C_Dungeons_Get_BaseInfo`;
- `SC_Activity_LoadActivityInfoRet`, `SC_Activity_ActivityStatusRet`, about 20 `SC_BaseActivity_OpenActivityRet`;
- plus the bag, character, quests and daily tasks.
