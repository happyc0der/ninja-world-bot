# Auto progression: every difficulty ladder

Keshav, 2026-10-22: *"we also need auto progression: if we are strong enough to tackle a harder
stage/trial/realm/anything else it should go ahead and do that"*. Account: Pajeet, Lv.95, F2P,
**585,042 Battle Points** (PVE fighting power, from the state tap at 19:18 on 10-22).

This page audits each ladder in the game: the next harder step, what it requires (from the game
database `01000000.bin` where the game has a number), what the bot does now, and what was missing.
The shared rule lives in `progression.py`; the requirement tables are in `data/progression.json`,
which `experiments/progression_data.py` builds from the database.

## The rule (`progression.py`)

1. **A recommended power is known** (only Trials have one, and Endless Trial shows one on screen):
   the step is tried only when our Battle Points are at or above it.
2. **No number:** the step is simply tried. The modules try once a day and stop for the day on a loss.
3. **After a loss** the step waits until the next server day, or until our Battle Points are 5%
   above what they were at the loss (`GROWTH`). Where a loss costs something (a trial's one run a
   day, a Lost Tower day), `retry="growth"`: it waits for the 5% only, or for a week.
4. Every result goes to `data/progression_state.json` and one line per result to
   `logs/progression.csv`. A wall falling (the first win of a step that was lost before) sends a toast.

**Our power** (`progression.power()`): the tap's `SC_Account_UserFightVauleRet`, decoded by
`statehook` since this change: `[u64 PVE][u64 PVP][u32]`. The client sets the avatar's Battle Points
from it (`TWindowAvatar.UpdateCharacterFightingPower` → `TCharacter.GetFightingPowerPVE`). It
arrives at login (three 0s first, then the value) and on every change: 187 times on 10-22, 583,085
at 14:36 and 585,042 at 19:18. If the tap is missing, the fallbacks are the Elite record's
`pvp_power`, then the town avatar by OCR, then the last value kept in the state file.

## The ladders

| Ladder | Next harder step | Requirement (game data) | Bot before | Now |
|---|---|---|---|---|
| Story stages | 2 new stages + a main quest per level | character level (TBlockPoint `Level`; no power) | follows the main quest and the Current Stage tag, then replays the newest 1-army stage (`fights.ONE_ARMY`) | unchanged: level-gated, not mine to touch (proposal below) |
| Trials | Hard instead of Normal; Samsara Lv.100, Mentor's Lv.110 | **TSingle `RecommendForce`** (table below). Hard opens once Normal has stars (`TCampChoose.UpdataUI`) | always pressed Hard first | Hard only when it is open (server camp stars) **and** power ≥ Hard's recommended power; else Normal. A lost Hard waits for +5% power or a week |
| Realms | next page (Water Lv.100, Lotus Lv.110) and its rounds | round level only (realm round table) | pages forward and fights every round; a loss stops it for the day | the same, plus each first clear / loss is recorded, and a lost round is retried the same day once power is +5% |
| Lost Tower | the next tower (Ghostdom Lv.95, Sand Binding Land Lv.105 …) | tower level only (`Lotus Land 75, Ice Mirage 85, Ghostdom 95, Sand Binding Land 105, Nirvana Ruins 115, Sacred Realm 125`, 30 stages each) | jumped to the newest tower by level; stops on a lost life | newest tower first; if it costs a life before a single stage is cleared that day, it is recorded (waits for +5% power or a week) and the next tower down is used, in the same run if lives are left |
| Mount Myoboku | the next stage of the next mountain | stage level only (TMewBattle `NeedLevel`); no power | one try a day, stops for the day on a loss | records each result; a lost stage is tried the next day, or the same day at +5% power (`EVERY` 1 h + `ready()`) |
| Ninja Training | Stage N+1 of 10 (weekly attempts) | none in the data | one try a day on the first uncleared stage | records per stage; after a win the next stage is tried an hour later; a lost stage the next day or at +5% power |
| Top Kages | challenge the next Kage stage (Mizukage boss, 82000006, after Kirigakure Vanguard/Elite) | Kage stage level 70 (TSevenHeroArmy); no power. 1-v-1 duel with the main hero (`TProcessorWindowHeroSelect`: default `GetMainHero`) | Practice only | **Challenge automated**: once a day the next stage (server `progress`) is challenged with Pajeet, the duel waited out (no SKIP), the result read from the server (the next stage moves on after a win); a win goes on to the next stage in the same run (up to 3); a loss waits for the next day (the module is DAILY) |
| Ninja Crusade | One-tail Capture Plan (Lv.80), then Against Akatsuki (Lv.100) | **TLeagueMapPve** `Level` (unlock) and `Recommendlevel` (table below); the "recommended BP" warning string exists in the client but is never used | fixed: Valley of The End, 5 Normal + 5 Hard | each mode runs on the hardest plan open at our level that progression allows (5 Normal + 5 Hard kept); one lost battle there records the loss, quits the room and falls back a plan; a plan whose Hard isn't open yet (the room stays Normal) is skipped for the day. Valley is the floor |
| Eight Gates | the next node | Vigor (TEightInnerGates_Attr `Consumption`), not power | opens the pink node whenever Vigor covers it, 20 Gentle Guides a day | nothing missing |
| Elite Match | which rival to challenge | rival cards ("PVP Combat Power Rating") | weakest non-RI rival first | nothing missing |
| Arena | which rank to challenge | the board's heroes carry rank and level only (`TUnstreamizerArena.UnstreamizeArena_FightHero`: country, ranking, military, hero, nick, level), no power | the rank just above, the next one up after two losses to it | nothing to add without a power number (proposal below) |
| Global Arena | which rank to challenge | none | the closest rank above, next up after a win | nothing missing (every fight pays a token) |
| Treasure Hunt | a higher map tier (Death Coffin … Golem Treasure) | none; the 5 silver refreshes only ever moved the offered map up or kept it (10-22 log: 0→1→2→2→2, 0→0→0→1→1) | uses all 5 silver refreshes, then Start | nothing missing (Gold Refresh never) |
| Endless Trial | Chounin Trial / Six Path Trial stage 1-1 | **on screen: Recommended BP 14,000,000 / 20,000,000** (10-20 shots) | not automated | out of reach (24× our power): nothing to build until power gets near it |
| Ninja Clash | challenge up to 5 ranks higher | only the Elite Match's top 50 can enter, the next day | not automated (rank rewards come by mail) | out of reach until Pajeet makes the Elite top 50 |
| Jinchuriki Battle (Lv.90) | none: a PvP territory map (the "1" is a page number, Skip jumps to it; docs/jinchuriki-battle.md) | | modules/jbattle.py holds an empty beast | not a ladder |
| Ultimate Challenge | none: a weekly boss for damage ranking, 3 challenges, only the "Recommended Ninjas" may be sent | | not automated | not a ladder |

### Trials (TSingle)

| Trial | Level | Normal | Hard | Pajeet (585k) |
|---|---|---|---|---|
| Genin's | 30 | 15,300 | 28,700 | Hard |
| Akatsuki's | 50 | 60,000 | 93,720 | Hard |
| Kage's | 70 | 151,200 | 176,400 | Hard |
| Warlord's | 80 | 221,520 | 262,800 | Hard |
| God's | 90 | 356,880 | 557,280 | Hard (5% margin) |
| Samsara | 100 | 490,680 | 726,120 | Normal until 726k (first clear must be Normal anyway) |

**Samsara Land's own difficulty (not the Trials mode above), since 12-17:** the recommended power is
useless (the main character fights alone). The bot took Scary on Battle Points from 11-09 and lost its
stage 1 for 39 days running (0 stones), where Normal paid stages 1-6 at 900k. `samsara._choose` now
takes the difficulty whose last result pays most (stones per stage + a full clear's Wheel of Fate spin
counted as 100), moves up only after the easier one is fully cleared, retries a failed harder one at
+5% Battle Points, falls back to the easier one the same day when the harder loses stage 1, and fights
every day (the stages reset daily; no 3-day wall wait). Results: `data/samsara_diffs.json`.
| Mentor's | 110 | 745,200 | 1,136,400 | not yet |
| Reanimation | 120 | 1,132,680 | 2,354,880 | |
| Nine Tails | 130 | 1,946,160 | 4,200,000 | |

A trial has one run a day whichever mode is picked ("Challenged 0/1" counts both), so a Hard that
is lost costs the day's trial. The server's `SC_Enter_WorldMap` now also gives `camp_stars` (the
modes ever cleared, 5 stars each for all ten Genin–God modes on 10-22); `difficulty` in its trial
list is today's mode (1 = Hard).

### Ninja Crusade (TLeagueMapPve)

| Plan | Unlock | Normal: rec. level, EXP + silver per win | Hard: rec. level, EXP + silver |
|---|---|---|---|
| Konoha Destruction Plan | 40 | 40, 100k | 50, 150k |
| Battle of Valley of The End | 60 | 60, 200k | 70, 250k |
| One-tail Capture Plan | 80 | 80, 300k | 90, 350k |
| Against Akatsuki | 100 | 100, 400k | 110, 450k |
| Battle of Thunder Gorge | 120 | 120, 500k | 130, 550k |
| The Five Kage Summit | 140 | 140, 600k | 145, 650k |

10 battles won a day: Valley gives 5×200k + 5×250k = 2.25M EXP and 2.25M silver; One-tail would give
3.25M of each. The recommended level is for 3 players; the bot plays alone (plus any friends'
shadow clones). On 10-21 at 00:00–00:08 solo One-tail Normal was lost every time at 553,253 Battle
Points (`logs/crusade`: battle → back in the room, nothing counted). At 585k (+5.7%) it gets a try
a day; a loss costs only the minutes of one battle (a lost battle doesn't use one of the 10).

### Top Kages (TSevenHeroArmy, SC_Enter_SevenKing)

7 Kages × 3 stages (Vanguard, Elite, the Kage), open at Lv.70, then RI ones. The server's
`SC_Enter_SevenKing` (now decoded) gives `progress` = **the next stage to fight**: 82000006, the
Mizukage, on 10-22 (Kirigakure Vanguard and Elite show red X's: beaten by Keshav), plus
`battles` today and the per-Kage practice flags. Mapped live 10-22 19:54: the yellow "Challenge"
label under the next stage (OCR reads it only at scale 2) opens a "Challenge" window: "Select
Ninja" with Pajeet selected (the game's default `GetMainHero`), Pajeet against the Mizukage,
**Start**, Best Kill / First Kill. No cost shown. Start sends `CS_SevenKing_FightReq [u8 1][u32
hero]`: a 1-v-1 fight, then `TProcessorWindowFightResult` ("Stage cleared"; its Continue fights
the next stage at once, so the bot never presses it). Beating a Kage unlocks his free daily
Practice (another Kage's Soul).

## Not built, and why

- **Endless Trial / Ninja Clash:** out of reach (above). Ultimate Challenge (weekly boss damage)
  and the Lv.100 functions have no ladder to climb yet (Samsara Land, Six Paths Arcanum and the Forbidden
  Jutsu Lab stages are fought daily by their modules).
- **Practice of a second Kage:** `topkages` presses Practice only under the Kazekage (a fixed
  spot). Once the Mizukage falls, his Practice (another free soul a day) needs its spot added.

## Proposals for the main session

1. **fights.py (story stages):** `fights.run` counts a lost stage as cleared (`fight_once` returns
   "lost", which is neither "stop" nor "post-stage", so `cleared += 1` and "stage 1 cleared" is
   logged). When a *new* stage is lost, it should call `progression.record("story", stage_id, "loss")`
   and replay the 1-army stage instead until `progression.can_try("story", stage_id)` (next day or +5%
   power). Today a lost new stage would be entered again every lap at 1 Vitality each.
   `fights.all_passed()` already tells new stages from replays.
2. **Lost Tower gear tier:** Ghostdom (Lv.95) drops enchant items for Lv.95–104 gear, but the worn
   gear is the Lv.90 tier until the Lv.100 set (sellstale's floor(Lv/10)*10 rule). Whether Ice Mirage's
   85–94 items are worth more than Ghostdom's is Keshav's call; the module now falls back to Ice
   Mirage only when Ghostdom gives nothing.
3. **Top Kages:** the duel uses one ninja; the game preselects Pajeet. If the Mizukage keeps
   winning, trying the other ninjas (Reanimated Madara Lv.94, Uzumaki Naruto Lv.94) is a choice
   for Keshav.
4. **Arena:** the board has no power per rival. A loss streak could stop the climb for the day
   (losses still pay prestige, so nothing is lost by continuing).
5. **Bot status:** `uv run python progression.py` prints our power, level and every remembered step;
   `report.py` now lists the day's progression results ("Progression (harder steps tried)").
6. **Registration:** no new module; `topkages`, `myoboku`, `ninjatraining` changed their schedule
   (`myoboku` and `ninjatraining` are now `EVERY` 1 h + `ready()`, no longer `DAILY`). After the merge
   both may run once more on the merge day (their new day-state files start empty).

## Live checks (10-22)

- **Power:** `progression.power()` read 585,042 from the tap (same as the avatar).
- **Trials:** `_modes` gives Hard for Genin–God, Normal for Samsara/Mentor's (power below Hard's
  recommended). All five trials were already done today, so no trial was fought.
- **Crusade:** the lobby's "One-tail Capture Plan" row was found by OCR at (212, 146) and selected
  (the panel then read "One-tail Capture Plan", "Recommended: Lv.80"); no team was created (no
  battles left today).
- **Trials (21:32, after the lock fix):** `SC_Enter_WorldMap.camp_stars` decoded live: all ten
  Genin–God modes 5 stars; Samsara/Mentor's not listed, so they'd start on Normal.
- **Top Kages:** `SC_Enter_SevenKing` decoded live (`progress` 82000006, `battles` 0, practice flag
  set for the Kazekage). 21:42: challenged the Mizukage with Pajeet (586,367 Battle Points): the
  duel ran 20/20 combat rounds (~5 min) and ended in FAILURE ("Challenge failed, please boost your
  power and come back"); reopening showed `progress` still 82000006, so the loss was recorded
  (`kages/82000006`: retried tomorrow). That run waited for the panel until its 300 s timeout and
  left it to `ui.to_town`; `_fight_out` now confirms the VICTORY/FAILURE panel itself (checked on
  the saved screen) and waits up to 8 min. Two earlier tries stopped before Start on an OCR miss of
  the window's words; the check now retries and accepts "Select Ninja" or "Kill".
- **Mount Myoboku (21:33):** fought Wood Stone stage 1 at 585,686 Battle Points: lost (4.5 min,
  nothing pressed); recorded as `myoboku/next` loss, so it waits for tomorrow or 615k.
