# Alt accounts: does a second account help Pajeet?

Research done 2026-10-25, read-only, for Pajeet (Lv100, server 527, VIP0, F2P, never gold).
Keshav's questions: does the bot work with a level-1 account, and does a second account help on the same server
or on a different one?

Nothing was posted, reacted to, joined or changed on Discord. The game client and the game
server were not touched. Client facts come from the decompiled `TApplication.swf` (`abcfile.py`)
and a local copy of the game database `01000000.bin` (`%TEMP%\opencode\01000000.bin`, 2026-10-23).
Code facts come from this repo at commit 42297b9 plus the working tree.

**The Discord sweep is incomplete.** Claude in Chrome lost the Edge browser (where Keshav is signed
in to Discord) after the first search, and it hadn't reconnected by the end. The only Discord
evidence below is that search plus the earlier sweep in `docs/discord-intel.md`. The searches
still to run are listed at the end.

## Short answer

| Question | Answer |
|---|---|
| Does the bot run a level-1 account? | **No, not as it is.** Character creation and the tutorial have no module. About 40 of the 63 modules open functions that unlock at Lv18-110. No module checks the level, so at low level the "3 modules not found → reload" rule would reload the game over and over. The code also assumes server 527, port 9333, one client window and Pajeet's name and state files. Details and a change list are below. |
| Same server (527)? | **Only a small gain.** No resources can move between accounts: no trading, mail is text only, and the ToS forbids transfers. An alt can only help through the social systems. The one that works for a low-level alt is **friend Vitality gifts: +2 Vitality a day per alt**, at most 20 a day across 10 givers. Guild membership helps too (DSS has 1 member), but by an amount not measured. Slaves, Crusade help and Elite wins all need an alt at **Lv90 or higher**, and Pajeet's 3 slave slots are already full of real players. |
| Different server? | **Nothing for Pajeet.** New-server packs, the 7-day login and fresh rankings pay the alt only. Cross-server modes (Elite Match, Global Arena, Global Master&Slave) pick opponents themselves, and a weak alt pays the lowest rewards. Invite-code rewards scale with the invitee's gold top-ups, so an F2P alt gives nothing. |
| Ban risk | The EULA has **no clause on how many accounts a player may have**. It bans transferring accounts, characters or valuables, and any use "not part of the regular process of playing" (4.2.6, which botting already breaks). It reserves suspension for any violation and logs IP addresses. Players on Discord talk openly about their F2P alts. No ban report was found, but the search was cut short. |

## The rules

### Plaync100 Terms of Service (End User License Agreement, in force since 2018-07-30)

Source: `https://www.plaync100.net/support/termsofservice` (linked from the sign-up page), read 2026-10-25.

- **Number of accounts:** not addressed. 4.1.1 only says the user plays by creating an account and a character.
- **Transfers:** 4.2.4 bars distributing in-game valuables and transferring the right to play, including a
  character or an account. 4.2.5 bars transferring it to other users "by any other means".
- **Botting:** 4.2.6 bars any use not provided for in the agreement and outside regular play. This is the clause the bot
  already breaks (memory note, 2026-10-20). A second botted account doubles that exposure.
- **Penalties:** 6.4 (suspend, limit or block access), 10.4.2 and 10.5 (end or suspend the agreement on any
  violation, "including first-time"), 9.8 (exploits of a game error: action without notice).
- **IP addresses:** 6.5 lets the operator collect IP addresses and cookies "to identify the Licensee". Two accounts
  from this laptop share one IP and machine, so the operator can link them.
- **Game Rules:** 1.12 says separate Game Rules ("Appendices") apply and are "available online at Plaync100.net".
  No such page was found: the home page links only the sign-up, password and Facebook pages. A multi-account
  rule may exist there. *Unverified.*

The Russian original (ninjaworld.ru) links only opogame.com's terms. A web search (English and Russian) found
no rule or ban report about multiple accounts in this game.

### Community (Discord, read-only)

- A search for `alt account` across the whole server returned **140 results** (2026-10-25). The first five,
  all from stew5111 in #general-chat:
  - 2026-10-14: he does the thing under discussion "with my f2p alt accounts".
  - 2026-09-20: he doesn't need the silver on his alt.
  - 2026-09-17: a strong player turned up in his alts' **Elite Match** lists, so alts of one person do see the same
    cross-server rivals.
  - 2026-07-19 and 07-22: he holds **3 of his alts as slaves** and enslaves nobody else. Another player kept
    re-catching him, fighting him 4 times to take his slaves.
- From the 10-22 sweep (`docs/discord-intel.md`): one player keeps an alt at VIP0 through the Anniversary
  (2026-10-22). On regression servers, "your highest vip account on any plat" sets the VIP level (2025-02-04).
- Not found yet: any mod or rule post about alts, multi-accounting, same-IP play or bans. The sweep stopped
  before those searches (see "Still to search").

So players openly keep several F2P accounts and use them as slaves, which suggests the operator tolerates it.
That is an inference, not a rule.

## Same server: what an alt could give Pajeet

Unlock levels below come from the game's function-unlock config 60130001-60130074
(`[group, slot, 2 = level, level, name]`; rows marked 1 open by quest instead).

| Feature (unlock) | How an alt helps Pajeet | Size for Pajeet | Alt level needed | Cost / risk |
|---|---|---|---|---|
| **Friend Vitality gifts** (no unlock row; likely open from the start, *unverified*) | Each friend's "Send All" gives Pajeet one 2-Vitality gift a day. Pajeet can claim 10 a day (client config 60111005 GiveCountMax 30, 60111007 GetCountMax 10, 60111006 = 2 per gift; `modules/friends.py`). | **+2 Vitality/day per alt**, at most 20/day with 10 alts. Vitality is the EXP limit: a Lv95-100 story stage costs 1 and pays ~40k EXP (`docs/level-up.md`), so one alt ≈ +80k EXP/day and ten ≈ +0.8M/day. Pajeet earns ~28M EXP/day while his Vitality stock lasts, but only ~2.4M/day from stages once it runs low. At that point 10 alts would add about a third. **Right now Pajeet gets 0 gifts**: 2-3 friends, "0/10 claimed" all day on 10-25, and Recommends showed "no recommended players" at 17:27 (logs). | low (Vitality appears early) | Each alt has to log in daily. Smallest cost: Keshav logs in by hand for a minute. |
| **Guild DSS** (Clan Lv26) | Members donate silver toward the guild's level. Members' trees count for the Treasure Tree's "Water All". Guild events (beasts, Konoha Conquest, Defense) count participants. | Not measured. DSS has 1 member (`docs/feature-sweep.md`), and Guild Camp attribute Lv10 waits for the camp to reach Lv10 (`modules/guildcamp.py`). Treasure Tree fruit is tiny (18.6k silver/EXP each). DSS was already guild rank 1 in Konoha Conquest on 10-20 with one member, so rank isn't the problem. | 26 | Low. Guild-level EXP needs aren't researched. |
| **Ramen sends** (Ramen Shop Lv18) | The alt sends ramen to Pajeet's shop (3 a day). Each bowl Pajeet receives = 450,000 silver at VIP0 (`modules/ramen.py`). | ~1.35M silver/day against 2.87 billion held (audit 10-25): **nothing that matters**. | 18 | — |
| **Master&Slave, local** (Lv24) | The alt as Pajeet's slave. Slaves make EXP for the master; "EXP got from slaves increase with your level" (game help Slave_Tips_01); max 3 slaves; 24 h each. | Pajeet's slaves made ~10k EXP per 15 min on 10-25 (logs/bot.log: 10,020-13,410 a run), ~1M/day for the 3 slots. **The slots are already full** (slavecatch 10-23 "all slots full"), so an alt adds nothing unless a real slave leaves. | **≥ Lv90**: a target must be one Pajeet beat in the Arena and **within 10 levels** (game text NO_DEFEATED_HERO, UNCATCH_HIGHLEVEL) | Months of levelling (EXP table below). |
| **Master&Slave, GLOBAL** (Lv40) | The alt, on any server, as a global slave. | Rewards are items, and "the higher your slave's PVE rank, the greater rewards you get" (GvgSlave_STRING_001). A weak alt pays the least. | Catch only someone beaten in the cross-server **rank challenge** (Global Arena, Lv90), and the level gap must be ≤ 50 | Months. |
| **"Mentorship"** | `SC_Mentorship_*` is the packet family of Master&Slave (catch list, arrest, rescue, SOS, slave EXP). The client has **no teacher/apprentice system**. | — | — | — |
| **Invitation Code** (panel at Lv1) | Pajeet's code entered by a new account. | **Nothing for F2P.** Inviter rewards are tiers of the invitees' **total top-up gold**: 1,000 / 5,000 / ... / 200,000 gold (config 92000006; the panel reads "Total Top-up %0 golds"; `SC_InviteCode_ListRet` carries each invitee's `Recharge_gold`). The code must be used "within 7 days after server start", and your own code is refused. A separate rotating "Invite Friend" event (`TInviteFriend`: TotalInvite + reward boxes) exists, but its box conditions weren't decoded. *Unverified.* | 1 | — |
| **Crusade teams** (Lv40) | A room seats 3 ("Players 1/3"). Friends' shadow clones already fill seats (`modules/crusade.py`). A strong alt's shadow could carry Pajeet onto a harder plan. | Plans pay 200k/250k (Valley), 300k/350k (One-tail, Lv80), 400k/450k (Akatsuki, Lv100) EXP per win, 10 battles a day. A harder plan is worth ~+1-2M EXP/day, **but only from an ally stronger than Pajeet**. A low alt can't help, and a strong stranger added as a friend does the same. | ≥ Pajeet's power | — |
| **Tournament** (Lv40, cross-server teams) | A teammate. | Pajeet's queue sat in "Matching..." with 0 matches on 10-22 (memory notes). A teammate doesn't create opponents. | 40 | — |
| **Trading / gifting items** | **There is no channel.** A player's mail carries only name, subject and text (`TProcessorMail.ProcessorOnSendMail` → `CS_Mail_SendMailReq`); only system mail has attachments. No auction or trade classes exist (only NPC shops: Persian Trader, Black Market, exchanges). ToS 4.2.4 bans passing valuables anyway. | 0 | — | — |
| **Arena / Elite rank manipulation** | The local Arena has you challenge ranks above you, so an alt would have to rank above Pajeet. Elite Match (Lv72, cross-server) pays 20 points per win against ~2 per loss, and rivals are drawn by the game; the alts above saw the same lists. Players do sandbag: they enter a weak team at season start to be seeded lower (`docs/discord-intel.md`, chat 2026-10-22). | At most a few guaranteed Elite wins, and only if the game draws the alt into Pajeet's list. | ≥ 72 | Deliberate win-trading is the riskiest kind of "irregular play" (4.2.6). Not recommended. |
| **Marriage** (client data only) | `CS_Married_MarryReq`, roses, a wedding ring that "will also send the EXP to your partner via mail", and marriage levels with a bonus (`addOther` type 91, 0.08-0.17). "Same sex cannot marry"; only the main character can change gender. | Unknown. It isn't in the function-unlock list and wasn't seen in Pajeet's UI, so it may not be live on this server. **Unverified.** | ? | Ring price unknown (it may cost gold). |

## Different server: what reaches Pajeet

**Nothing that can be counted on.**

- **No transfer path:** no trading, text-only mail, ToS 4.2.4/4.2.5, and invite rewards need top-up gold (above).
- **New-server benefits go to the alt only:**
  - the 7-day login (a free Naruto) and Warm Hinata on day 2 (`docs/discord-intel.md`);
  - the Level Gift Pack tips (Lv10-70), Main Level chests (Lv20/40/60/80/90/100…, coupons);
  - CDK codes, one per account;
  - fresh rankings, where Arena, Conquest and Elite tops are easier on a new server. Servers keep opening (s1319 by 10-20).
- **Cross-server modes:** Elite Match (Lv72), Global Arena (Lv90), Global Master&Slave (Lv40, but catching needs a
  Global Arena win), cross-server Tournament (Lv40), Strongest Guild finals. The game picks the opponents, and a weak
  alt pays the lowest rewards.
- **Regression servers:** they copy the highest VIP across accounts. Every account here is VIP0, so this gives nothing.

A different-server alt is a separate game for Keshav, not a boost for Pajeet.

## Can the bot run a level-1 account?

**Not without changes.** Some parts would work as they are: the state hook, `fpsboost`, `direct.py`'s senders and
the server-state quest logic patch or read the client and don't depend on the account. The problems:

1. **Start of the game:** character creation (`TProcessorCreateRole`) and the tutorial (`TProcessorFreshGuide`,
   `TUIArrow` pointers, `TNewGuide` steps) have no module. Keshav would do both by hand.
2. **Functions open by level** (config 60130001-074): Ramen 18; Realm and Master&Slave 24; Clan 26; Trials and
   Collections 30; Daily Task and Treasure Map 31; Spiritual Beast and Potency 32; Daily Activities 33; Crusade,
   Tournament, Gacha and Global Master&Slave 40; Daily Benefit 44; Strongest Guild 45; Yggdrasil 50; Top Kages 70;
   Elite Match and Ninja Clash 72; Lost Tower 75; Senjutsu and Myoboku 80; Global Arena, Eight Gates, Occult,
   World War, Jinchuriki Battle and Ninja Training 90; the Lv100 set; Ninja Wings 110. Rotating events start at Lv30.
   Formation, fortify, Arena and similar features open by quest (rows marked 1).
3. **No module checks the level.** All 63 modules in `modules.ALL` run at any level. At low level most return
   "not found". `bot._run_module` then reloads the game after any 3 different "not found" results in a row, and it
   sends a toast after 4 failures of one module. The result is a reload loop and a stream of toasts. Fix: a
   `MIN_LEVEL` per module, taken from the table above, checked against `statehook.level()`.
4. **Levelling:** `quests` + `fights` follow the server's quest state, so in principle they can level from Lv1. They
   were only built and tested at Lv93-100: the stage picker's CurrentStage tag, `fights.ONE_ARMY` (starts at Lv94),
   and templates cut on Pajeet's screens. Early quests (talk-to-NPC steps, quest-gated unlocks such as 16200210
   "Kakashi turned school") and the low-level purchase popups are unmapped. Unknown screens stop the cycle.
   *Unverified at low level.*
5. **EXP needed to reach a level** (THeroExp, cumulative): Lv30 0.13M, Lv40 1.5M, Lv50 7.7M, Lv70 54M,
   **Lv90 316M**, Lv100 682M. Story stages cost 1 Vitality each, and Vitality regenerates slowly (`docs/vitality.md`),
   so reaching Lv90 (needed for slaves and Global Arena) takes weeks to months. That's an estimate: low-level
   stages weren't measured.
6. **Assumptions tied to Pajeet:**
   - `client.GAME_URL` is `/play/527/psrc/joyfun`.
   - `modules/jbattle.CHAR_NAME` = "Pajeet".
   - `bot._level_watch` says "Pajeet reached Lv…" and would toast at every level.
   - `data/level_unlocks.json` covers Lv96+ only.
   - The tracked `data/*.json` files hold Pajeet's state: fortify order and caps, equipped gear, plans, CDK state
     and others.
   - Modules that use list row 0 mean "the main character", which works for any account.

## Two accounts at once on this laptop: what would have to change

| # | Change | Where | Rough effort |
|---|---|---|---|
| 1 | **A second client with its own login:** `www.plaync100.net.exe --remote-debugging-port=9334 --user-data-dir=<alt dir>` plus the bot-mode switches, through its own Start-menu shortcut. The client keeps its login under `%APPDATA%\plaync100.net\Partitions\<hash>`, so two accounts need two data dirs, and Keshav types the alt's password once. No single-instance check shows up in `app.asar`'s plain text, but the archive is obfuscated. *Whether two instances run side by side, and whether this Electron honours `--user-data-dir`, is unverified (a 30-min test).* | shortcut, `client.SHORTCUT` | 0.5-1 h |
| 2 | **Per-account settings** (e.g. an `NW_ACCOUNT` env var): CDP port (`cdp.PORT` 9333), game URL / server (`client.GAME_URL`), shortcut, lock directory (`~/.ninjaworldbot` in `game.py`, `bot.py`, `supervisor.py`), scheduled-task name (`supervisor.TASK`), character name (`jbattle.CHAR_NAME`, `bot._level_watch`). Without a per-account lock the two bots share `game.lock` and take turns, one module at a time between them. | cdp.py, client.py, game.py, bot.py, supervisor.py, modules/jbattle.py | 1-2 h |
| 3 | **Separate `data/` and `logs/`:** about 60 files build paths from `HERE/data`. Cheapest: run the alt from a second git worktree (its own `data/` and `logs/`) and reset Pajeet's tracked state files there. Cleaner: one `DATA_DIR` helper and ~60 mechanical edits. | repo-wide | 0.5 h (worktree) / 2-3 h (helper) |
| 4 | **Tell the two clients apart:** `window.client_window()` and `safety._watch_game_clicks()` match the window title "plaync100.net" and take the first match. `perf.flash_process()` returns the first Flash process, so `health.recover()` **could kill the other account's Flash**. `supervisor._ours()` matches any command line containing "NinjaWord", so a hang kill could take out the other bot. Fix: find each client's process tree from the `--remote-debugging-port` in its command line, and match windows by PID. | window.py, safety.py, perf.py, modules/health.py, supervisor.py | 2-3 h |
| 5 | **Level gating** (`MIN_LEVEL` per module; no "not found → reload" for gated modules) | modules/*, bot.py | 2-3 h |
| 6 | **Low-level play** (tutorial by hand, then mapping early quests, popups and templates live) | fights.py, quests.py, ui.py, tpl/ | days, open-ended |
| 7 | **Load:** a second Flash client (~1 GB and a busy core after a few hours; health reloads it) plus a second bot's OCR and template matching. 64 GB RAM and the i9 can take it, but it competes with Ollama and ComfyUI jobs. | — | — |

**Minimal version for Vitality gifts only:** one alt on server 527 that logs in once a day and runs `friends` (Send All),
plus `ramen` and the guild donation if it's in DSS. That still needs rows 1-4 (about 1 day with tests). Zero-code
alternative: Keshav logs into the alt by hand for a minute a day.

## Recommendation

- **Don't build a second bot account now.** For Pajeet the payoff is small:
  - A low-level alt can only add **+2 Vitality a day**, or ~0.8M EXP a day with ten alts. That is about 3% of
    Pajeet's current EXP, rising to about a third only on days his Vitality stock is empty.
  - It also adds a guild member.
  - The bigger levers (a slave, a Crusade carry, Elite wins) need an alt at **Lv90+**, and the slave slots are
    already full.
- **Best setup if Keshav still wants one: the same server (527).**
  - Level the alt by hand past the tutorial to Lv26.
  - Add Pajeet as a friend and join DSS.
  - Each day: Send All Vitality, send ramen to Pajeet, donate silver.
  - Keep it unbotted, or run only `friends`/`ramen`/`guildcamp` after rows 1-4 above.
- **A different server is only worth it as a second game for fun.** Nothing it earns reaches Pajeet.
- **Risks:**
  - Both accounts sit on one IP and one machine (ToS 6.5).
  - A second *botted* account doubles the 4.2.6 exposure, and if the operator bans linked accounts it could take
    Pajeet with it (no report of this found; the Discord search was incomplete).
  - Win-trading between the two (Elite/Arena) or feeding resources is the riskiest use. Don't.

## Still to search on Discord (left undone when the browser disconnected)

Server-wide search, read-only, in the Edge session:
`alts`, `second account`, `multi account`, `multiple accounts`, `multi-accounting`, `farm account`, `mule`,
`ban`, `banned`, `same IP`, `server merge`, `new server`, `transfer`, `marry` / `married` (is marriage live?),
`invite code`.

Also read #read-this (1379381599359205437), #announcement (606792953771589633) and the pinned messages for rules.
Then read the remaining 135 `alt account` results (6 pages). Method: `docs/discord-intel.md` "How the sweep was done".
**Gotcha seen today:** `get_page_text` and `read_page` waited forever for `document_idle` on the Discord tab, while
`javascript_tool` still worked but cut its output at ~1,000 characters. Open a fresh tab before a long sweep.
