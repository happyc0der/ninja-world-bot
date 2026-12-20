# Level-up dynamics (Lv.95 → 110)

Researched 2026-10-22 from the client code (`TApplication.swf`), the game database
(`01000000.bin`) and the state-hook recordings (`logs/tap/2026-10-22.jsonl`, 14:19–18:00).
Pajeet: Lv.95, hero id 11100001, **19,131,599 / 36,688,128 EXP** at the 17:39 login.
Per-level details are in `data/level_unlocks.json`.

## What the bot should do on a level-up

| When | Action | Why |
|---|---|---|
| every level | **fortify** right away | the fortify cap is the character level: every gear piece gets +1 headroom (8 ninjas × 6 pieces). The cooldown, not silver, limits it (below). |
| every level | **quiz** | Sakura's Q&A opens new questions per level ("no question until next level"). Pays silver. |
| every level | **fights**: clear the 2 new story stages once | each level opens 2 stages and a main quest, "clear stage X once" (~25–40k EXP + silver). |
| 98, 100, 103, 108, 109, 110 | **fights**: switch the replay target to the new 1-army stage | 2× faster EXP than the 3-army stage, same EXP per clear (see EXP). |
| 100, 105, 110, 120 | **freebies main_level** | a free Main Level chest becomes claimable (coupons + item). |
| 100, 110 | **realm** (new page) and **trials** (new trial) | Water Realm and Samsara Trial at 100; Lotus Realm and Mentor's Trial at 110. |
| 100 | tell Keshav; then the new dailies | 4 new Activity-bar icons, none automated yet: Forbidden Jutsu Lab, Six Paths Arcanum, Samsara Land, Jinchuriki Awakening. Their free daily actions, gold traps and messages are in `docs/lv100-functions.md`. Ninja Wings at 110. |

There is nothing level-gated in events: every rotating event has the same Lv.30 floor
(`TProcessorActivityLevelManager.ACTIVITY_LEVEL`).

## The level-up message

`SC_Account_CharUpgradeNtf` (TProcessorAccount.PacketPerform_SC_CharUpgradeNtf), confirmed in the client:

```
u16 n, then n × [u32 hero id][u32 level][u32 exp high][u32 exp low]
```

- **It lists any hero that levelled, not only the main one.** The client acts only when the
  hero `IsMain`. Ninjas level separately and can't pass the character's level, so a message
  holding only ninjas would make "highest level in the message" wrong.
- `statehook.level_up(since)` returns `{"level", "exp", "_t"}` only when the main hero is in a
  level-up message since `since`. The main hero is the first hero of the login's
  `SC_Account_CharInfoNtf`, 11100001 for Pajeet. It returns None when only ninjas levelled.
  `exp` is the progress inside the new level, and the EXP bar resets each level.
- No level-up happened during today's recording (Pajeet stayed at Lv.95), so the layout is from
  the client code. The login message's level/EXP field is confirmed live (95 / 19,131,599).
- What the client itself does on a main-hero level-up (`TProcessorLobby.ProcessorAccountOnUserLevelUp`):
  - Quest `RoleLevelUp`, so new main/side quests become acceptable.
  - Pop tips `OnCheckLevelUp`. The "Level Gift Pack" tip only fires at levels 10–70 (config 60113001).
  - Shortcut icons: `CheckUnlockSeverStar` and `MainHeroUpLevel`, so new function icons appear.
  - Daily Benefit `LevelUpCheckRewardType`, Senjutsu data, Tournament icon, Naruto Helper icons.
  - Naruto Road `CS_ObligatoryCourses_Req`, then `TProcessorActivityLevelManager.levelChange`.
  - It also sends `CS_TongLingCheck` (spiritual beasts).

`SC_Account_CharBaseInfoUpdate` type 11 ("exp") is each EXP gain, which is what the EXP figures below add up.

## What opens, 96–110

Every level, from TBlockPoint.Level and TTask.Accept:

- **2 story stages.** Lv.96 opens Konoha Battlefield (10)/(11), Lv.100 Akatsuki's Cave (2)/(3), Lv.101 Five Kage Summit…
- **A main quest:** clear the first new stage once. Rewards run from 6,960 silver + 25,400 EXP at Lv.96 to 11,310 + 40,300 at Lv.110.
- **2 side quests:** clear each new stage 10 times, for the same reward each.

Also by level:

| Level | Opens | Where |
|---|---|---|
| 100 | **Water Realm** (realm page 6, rounds 15306001–005) | top bar Realm, after Greenspring |
| 100 | **Samsara Trial**: simple 15200011, recommended power 490,680. Hard 15200012 (726,120) after simple. | World Map → Trials |
| 100 | **Main Level chest**: 140 coupons + S Weapon Box V | town icon "Jiraiy.Main Level" |
| 100 | Forbidden Jutsu Lab ("Blood Soul Purgatory"), Six Paths Arcanum (六道秘境), Samsara Land (轮回之境), Jinchuriki Awakening (人柱力觉醒) | Activity-bar icons (unlock config, group 2 slots 24/25/26/36); see `docs/lv100-functions.md` |
| 105 | Main Level chest: 160 coupons + 5 Super Potency Pill | town |
| 110 | **Lotus Realm** (page 7), **Mentor's Trial** (745,200 / 1,136,400), **Ninja Wings** (Firewing Cave daily), Main Level chest (180 coupons + 10 pills) | Realm, Trials, new icon, town |
| 120 | Reanimation Trial, Main Level chest, Ninja Growth's next free tier | |
| 1001 (1 RI) | Aqua Realm, Blood Limit, Epic Equip, Taboo, Undertown, Alien Invasion…; the Juubi beast transform | reincarnation |

Pajeet's power was about 583k on 10-22 (the elite log). So Samsara Trial simple (490k
recommended) should be winnable at 100, and hard (726k) probably not yet.

## What a level-up gives and asks for

- **Fortify cap.** "Equipment's fortify level cannot surpass character level" (STRING_SMITHY).
  Seen live: one piece went 19→95 and the next press moved on to another piece. Each press
  adds about 118 s of fortify cooldown, and runs stop at about 1,300 s. That makes about 11
  levels per run, one run every ~22 min (`SC_SmithyStrengthenResponse` = `[u32 result][u16 new
  level][u32 cooldown s]`, now decoded). A level-up adds up to 48 piece-levels, so about
  1.5 h of fortify cooldown.
- **S.Ability points (General Star):** not level-gated, and they need **only soul**
  (corrected; details in `docs/sability.md`).
  - The "Now you have enough S. Abilities to light S. Points" toast is a client pop tip
    (`TProcessorGeneralStar.CheckPopTip`). It fires when the soul balance (GeneralsSoul,
    46,012 at the 17:39 login) covers the next point's cost.
  - `ServenStarLevelLimit` is not a requirement: it is the Chakra Practice level cap the
    point gives (+20). Pajeet is at 17113002 "Kou 2" (Chakra cap 54). The next point, Kou 3,
    costs 26,000 soul, **so it can be lit now**, raising the cap to 56. It is lit with
    `CS_GeneralStar_PointReq` (no payload, no dialog); `SC_GeneralStar_PointRet` confirms it.
- **Main Level chests** (TLeadLevelGifts, the town's "Jiraiy.Main Level"):
  - Free chests come at 20/40/60/80/90/100/105/110/120/1 RI…, and Lv.20–90 are all claimed.
  - The per-row "Claim" is the recharge tier (400–4,000 gold recharged): never.
  - `SC_LeadLevelGifts_Info` arrives when the window opens and is now decoded: `claimable`
    lists the levels whose free chest is ready, and `next_level` is the next one (100).
- **freebies' "main level: window didn't open" was a false alarm.** On 10-22 at 14:28 the
  window did open: the server's `SC_LeadLevelGifts_Info` arrived at 14:28:18, mid-step. The
  OCR title check is what failed. `freebies.main_level` now waits for that message instead
  (OCR stays as the fallback without the tap). With nothing claimable it logs "no chest ready
  (server; next at Lv.100)" and counts as done for the day. **Not yet run live.**
- **Ninja Growth** (THeroLevelGifts):
  - An event, "receive rewards for ninja upgrades". Its tiers are Lv.1, Lv.120, 1 RI Lv.20…
  - The rewards also need the event's specified ninja. The recharge tier needs 2,000 gold.
  - Nothing new for 96–119.
- **Summoned Beast** (Pet window; "every 10 Level" isn't a string in the game data; this is the mechanic behind it):
  - Each tailed-beast form has stars 0–10, and each star needs beast EXP (TBasePet.NeedExp).
  - At star 10 the window says "Transformation is available at Lv.%0". The Change button
    shows only when character level ≥ that form's LevelLimit: 20, 30, 50, 70, 70, 70, 80, 90,
    90, then 1 RI for the Juubi.
  - Pajeet's beast is **Devil·7-Tailed Chomei, star 4, 32,388 / 1,129,920 EXP**
    (`SC_PetInfoResponse`, now decoded).
  - A silver boost costs 150,000 silver for 1,500 EXP. Star 10 of this form needs ~11.1M EXP,
    about 7,400 boosts or 1.1 billion silver. Pajeet holds about 3.17 billion silver (10-22),
    so this is affordable; whether to spend it is Keshav's call.
  - Levels are not the bottleneck here. Gold boosts and Refine (Soul Refining Pills, else
    gold) are out.

## EXP

EXP to the next level (THeroExp `need`; the full table is in `data/level_unlocks.json` `_exp_to_next`):

| Level | To next | Cumulative from Lv.95 start |
|---|---|---|
| 95 | 36,688,128 | 36.7M |
| 96 | 38,185,923 | 74.9M |
| 97 | 39,738,316 | 114.6M |
| 98 | 41,351,575 | 156.0M |
| 99 | 43,025,049 | 199.0M |
| 100 | 44,759,820 | 243.7M |
| 101 | 61,458,714 | 305.2M |
| 105 | 100,275,966 | 643.9M |
| 109 | 154,089,237 | 1,174.3M |
| 110 | 162,716,148 | 1,337.0M |

Measured (`experiments/exp_by_module.py`, 14:19–17:59):

- Overall: 4.32M EXP in 220 min, **19.6k/min (~28M/day)**. Every bit of it came from `fights`.
- During that window `fights` ran 139 of the 220 minutes, at 31k EXP per minute of fighting.
- Daily tasks, quiz, freebies, claims and fortify pay no EXP. Masterslave gave 2,478 once on
  10-21. A Yggdrasil comprehension gave 5,778 (04:00).
- Realms: main measured ~103k per round, with 25 rounds a day at Lv.95 (≈2.6M/day). Today's
  realm/trial/elite/arena runs were before the recorder started, so re-run the script after a
  full day of recordings to rank them by EXP per minute.
- At ~28M/day:
  - Lv.96 in ~15 h (tomorrow morning).
  - **Lv.100 in ~6.4 days** (179.9M to go).
  - Lv.110 in ~41 days. Lv.101+ costs 61M+ per level.

**These rates only hold while vitality lasts** (`docs/vitality.md`). Each stage entry costs 1 and
each realm round costs 3. Regen is +1 per 30 min, but only below 80, and the 1,223 stock (10-22
18:49) runs down to 80 in about 30 h. After that, story stages give ~2.4M EXP a day.

**Story stages are paid per fight, by army** (one stage entry costs 1 military order, whatever the fights):

| Stage | Armies | EXP per entry | Time per run | EXP/min |
|---|---|---|---|---|
| Konoha Battlefield (6), 15110007 (Lv.94) | 1 (boss) | 29,664 fight + 10,248 chest ≈ **39,250** | ~50 s | **~47k** |
| Konoha Battlefield (9), 15110010 (Lv.95, "the latest") | 3 | 3 × 10,166 + 9,235 chest ≈ 40,430 | ~90 s | ~27k |

Today `fights` replayed 15110010 76 times and 15110007 31 times. Replaying only the newest
1-army stage would raise fights' EXP per minute by about 1.7×, for the same military orders
per EXP. 1-army stages by level: 94 15110007, 98 15110015, 100 15110019, 103 15111005,
108 15111015, 109 15111017, 110 15111019.

## Sources

| Data | Where |
|---|---|
| Realm rounds | `[u32 id][u32 level][u32 next][hero json][army json][award json][name][u32]`, 95 rows: Purplewind 30, Time 50, Frost 70, Magicwind 80, Greenspring 90, **Water 100**, **Lotus 110**, Aqua 1001, then RI realms (Unreal path 1025 … Death of Sage 3032). |
| Trials | TSingle `[name][campaign][simple/hard][desc][Level][Prev][StartId][EndId][RecommendForce][BigImage][Award]`. |
| Story stages | TBlockPoint `[name][campaign][last][Level][TransLevel][NextPoint][army json]…`. |
| Quests | TTask `[type][event][point][rewards][cancel][name][pre][Accept][TransLevel]…`. Main quests are type 1; side quests are type 2, with "Collect …" = clear ×10. Reward type 0 code 0 = silver, type 2 = EXP. |
| Reward currencies | type 0: code 0 silver, 1 gold, 2 coupons ("Vouchers", TUIWindowGainRamen). |
| Function unlocks | config 60130001–60130074 `[group, slot, 1 quest / 2 level, value, name]`. |
