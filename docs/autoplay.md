# Story-stage auto-play ("Auto-battle")

Researched 2026-10-22 from the client code only (Processors.Game.Lobby.WorldMap::TAutoNodal,
TNodalMission, TProcessorWorldMap, TWindowAvatar; Logics.Streamization.Campaign::
TUnstreamizerAutoBattleInfo). No auto-play message has been recorded yet, so the server side
(when vitality is taken, whether the rewards match manual runs) still needs a live capture.
Keshav's rule (10-22): use it only for stages whose manual run takes more than 3 minutes.

## The button and the window

- **Button:** "Auto-battle" (`btn_auto`) under a stage card in Choose Stages. It shows only on a
  **cleared** stage (stars > 0) whose level the character has reached (`TNodalMission.SetMissionID`).
  The client has no VIP gate for it.
- **Already running:** a second auto-play is refused on the client with the floating text
  "Stage auto-play in progress" (`TProcessorWorldMap.OpenAutoInfo`).
- **The window** (`TAutoNodal`, art `autoBattle_UI`) lists the stage's enemies, then moves
  through three states:

| State | Visible | What they do |
|---|---|---|
| Open | count box (digits only), **Max**, **Fight**, VIP note | Max = `military_orders + military_orders_buff` (vitality). The count can't exceed it. Total time = count × **180 s** (`CostTime`; the same for every stage). Fight sends the request. |
| Begin (running) | **Stop**, **Accelerate**, **Minimize**, VIP note, a run counter "n/count" | Stop asks "Are you sure you want to stop battle?", then sends Stop (free). Minimize hides the window and keeps it running; the avatar area then shows "Stage auto-play in progress mm:ss". **X (close) while running opens the same stop confirmation.** |
| End | **Back** ("Reset"), the totals | Back returns to Open for another round. X closes and returns to the world map. |

- **Nothing to collect:** there is no claim or collect request. Rewards are paid by the server
  run by run, and the window only shows them, with EXP and silver totals.
- **Daily quests count:** each run calls `FOnCheckTask(stage, 1)`, so "clear stage X" quests advance.
- **When it ends:** the avatar text changes to "Stage auto-play ended".

## Money: never press Accelerate

Accelerate (`btn_fast`, `OnFastFight`) speeds up the remaining time:
- It uses **Auto-Play Speed-Up / Fast Auto-Play Cards** first, then **gold**: minutes left × the
  per-minute gold price.
- The confirm reads "Are you sure you want to use %0 Fast Auto-Play Cards and %1 Gold to speed up?".
  With too little gold it opens the **Recharge** window.
- It sends `CS_LOBBY_WorldMap_GoldFastAutoBattle` (25232646) `[u8 battle type]`. **Never press it.**
- With VIP `BlockTime` the run is already "Speeding up auto-play" and Stop/X are refused. Pajeet
  is VIP0, so this doesn't apply.

Nothing else in the window costs anything.

## Vitality

- The window's maximum count is the vitality total, so each run costs **1 vitality**, the same as
  a manual entry (`docs/vitality.md`).
- Whether the server takes it all up front or run by run isn't in the client. Watch
  `military_orders` in the first live capture.
- **Stopping early** most likely refunds the runs not played, but that needs checking live.

## Messages

| Message | Layout |
|---|---|
| `CS_LOBBY_WorldMap_AutoBattle` (25232644) | `[i32 city][i32 stage id][i16 run count]` (Fight) |
| `CS_LOBBY_WorldMap_StopAutoBattle` (25232645) | `[u8 battle type]` (Stop; free) |
| `CS_LOBBY_WorldMap_GoldFastAutoBattle` (25232646) | `[u8 battle type]`: **gold speed-up, never** |
| `SC_LOBBY_WorldMap_AutoBattleInfo` (18351365) | `[i32 seconds left][i8 world level][i16 runs]`, then per run: `[i16 waves]` × rewards, the end reward, `[i16 k]` + `[u32 type][u32 count]` (TTurnResult wave/end/extra rewards). statehook decodes the header (`seconds_left`, `runs`). |

- **Reloads:** `SC_LOBBY_WorldMap_AutoBattleInfo` comes at the start and again after a reload
  while auto-play runs. `TProcessorWorldMap` caches it when the window doesn't exist yet and
  resumes the display (`ContinueAutoBattle`) when the world map opens.
- **The runs carry on on the server through a reload.** The health module's reloads don't stop
  it, and nothing needs re-pressing.
- **Trials have their own auto-play** (`TAutoNodalFB`, `CS_LOBBY_WorldMap_AutoBattleFB`,
  `SC_LOBBY_WorldMap_AutoBattleFBInfo`), with the same Stop and gold speed-up. Not mapped here.

## What it blocks

- **Battles:** while a story stage auto-plays, the server refuses other fights with
  **error 515 "Auto playing the stage"**.
  - Seen live for realms (realm.py's notes). Expect the same for manual story stages, trials and
    other PvE.
  - Arena and elite are unverified.
  - Every battle module should treat 515 as "auto-play running: try again after it ends", not as
    a failure. The avatar's "Stage auto-play in progress mm:ss" gives the time left.
- **Non-battle windows** are safe meanwhile: fortify, daily-task accept/claim, claims, freebies,
  ramen, quiz, bag/sell, treasure tree, Yggdrasil (not a fight), S.Ability, Chakra practice.

## A recipe for the bot

1. **Only use it** for a stage whose manual run takes over 3 minutes. Today none does (fights take
   about 8 s each); auto-play costs 180 s per run.
2. **Start:**
   1. Choose Stages → that stage's Auto-battle.
   2. Type the count (≤ vitality, and leave vitality for realms if wanted). Don't use Max blindly.
   3. Press Fight, then confirm with `SC_LOBBY_WorldMap_AutoBattleInfo` (runs = 0,
      seconds_left ≈ count × 180).
   4. Press Minimize.
3. **Never press** Accelerate, and never press anything in a dialog that mentions cards, Gold or
   Recharge.
4. **While it runs:**
   - Skip battle modules, or let them stop on error 515.
   - Run the non-battle modules.
   - Leave Keshav's own auto-play alone: if the avatar shows "Stage auto-play in progress" and the
     bot didn't start it, don't touch it.
5. **When it ends** ("Stage auto-play ended", or seconds_left reaching 0): open the window if it's
   up and press X to close it. Nothing to collect.
6. **To stop early:** press Stop, then OK in "Are you sure you want to stop battle?". It is free.
