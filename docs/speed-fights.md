# Faster story-stage replays by direct sends (research, 2026-10-23)

Read-only research. Sources: the client code (`TApplication.swf`, disassembled offline with
`abcfile.py`) and the 10-22 tap recording (`.claude/worktrees/funny-curran-6ee9b5/logs/tap/2026-10-22.jsonl`:
158 story-stage entries, 340 story battles). Nothing was sent to the game.

## Summary

- **A stage is five requests.** Enter (`CS_Enter_Hurdle`), one `CS_BattleStart` per enemy army, the
  free chest card (`CS_LOBBY_Hurdle_ReceiveChest`), then back to town (`CS_LOBBY_Enter_Town`).
  Multi-layer stages also have `CS_LOBBY_Hurdle_EnterNextLayer`, but no story stage used it on 10-22.
- **The server decides the battle the moment it starts.** Within about 0.1 s of `CS_BattleStart`, three things
  arrive together: the battle report, the result (win/loss, EXP, silver) and, after the last army,
  `SC_LOBBY_Hurdle_Assessment` (stage cleared, stars). EXP, silver, quest counts and the
  Vitality charge are all booked before the animation starts. So the bot knows win or loss at once.
- **No message goes out after the battle animation.** The Confirm button (`TBattleHandle.TurnBack`) is
  purely client-side. The server can only judge playback by the clock. Error 514, "Not before the end
  of battle report and next start" (listed next to 515 "Auto playing the stage"), says it does. It
  very likely refuses a next battle start that comes before the previous report would have finished
  playing. **Never cut the playback short.** That is the one thing the normal client can do only
  with VIP5 or a Skip Card, and the server sees both.
- **Where the time goes.** Today a 1-army replay (15110007) takes a median of **17 s** from stage
  entry back to town (min 12.9 s). After that come **at least 32 s** (median 69 s, other modules
  included) between returning to town and the next entry: town, quests, Maps, area, picker, OCR,
  page turns, card. Direct sends remove that navigation. The playback (about 7-12 s) and a little
  pacing remain. A replay should then take about **15-20 s** door to door: about 3-4x as many
  replays per hour, or 60-70% less time spent in fights.
- **Nothing free skips story fights.** Story stages have no sweep. The client's "skip battle"
  toggle doesn't apply to them. The client has no battle-speed setting. SKIP needs VIP5 (Pajeet is
  VIP0) or a Skip Card, which Keshav keeps. Auto-battle is a fixed 180 s per run, and its speed-up
  costs gold.

## 1. The request sequence

All times below are arrival times from the 10-22 recording.

| # | What | Client sender (class.method) | Request (id) and layout | Reply (id) and layout | Decoder |
|---|---|---|---|---|---|
| 1 | Enter the stage (a card's picture in Choose Stages) | `Processors.Game.Lobby.WorldMap::TNodalMission.OnEnter(MouseEvent)` | `CS_Enter_Hurdle` 25231874: `[i32 city][i32 stage]` (8 B). The city is `TNodalMission.FCurCityID`, and the card index comes from `event.currentTarget.parent.name` ("mission_<i>") | `SC_Enter_Hurdle` 18350594: `[u32 err][i32 city][i32 stage][i8 layer][i8 enemy index]` (16 B; on 10-22 always `0, 15100010, <stage>, 0, 0`) | none yet |
| 2 | Fight the first army (touching it) | `Processors.Game.Lobby.Campaign::TProcessorBattleScene.FightMonster(int)`, called only from `UpdataMonster` when the player's group hits army 0 | `CS_BattleStart` 22315008: `[i16 0]`. The argument is the army's index, and the client only ever sends 0: it always fights the first remaining army | `SC_LOBBY_Hurdle_FightOk` 18351621: `[u32 err]` (8 B), +0.10 s `SC_Battle_StartReportDataReq` 21331968 (the whole battle, 0.4-4.7 KB), +0.00 s `SC_SingleBattleResult` 21331969 | none yet |
| 2a | (result) | - | - | `SC_SingleBattleResult`: `[i32 err][i8 win > 0][u16 n] x [i16 type][i32 id][i32 count]` (type 2 = EXP, 0 = silver, 1 = item; e.g. EXP 10,166 and silver 1,807 per army) | none yet |
| 2b | (last army only) | - | - | `SC_LOBBY_Hurdle_Assessment` 18351616 in the same batch (0.00-0.01 s after the result): `[u32 err][u32 city][u32 stage][u8 stars]` | `statehook._hurdle_assessment` |
| 3 | Confirm on the win/loss window | `Processors.Game.Battle::TBattleHandle.TurnBack()` (the `ClickCallBack` of `TBattleWinWindow` / `TBattleResultWindow` / `TBattleLostWindow`) | **nothing is sent** | - | - |
| 4 | Next army (3-army stages) | as in 2 | as in 2 | as in 2 | - |
| 5 | The "Ultimate Completion" card | `Processors.Game.Lobby.Campaign::TPassNodalWindow.OnGetReward(MouseEvent)` | `CS_LOBBY_Hurdle_ReceiveChest` 25232898: `[u8 box 0-2]`. A null event makes the client pick at random (`Math.random()*3`) | `SC_LOBBY_Hurdle_ReceiveChestRet` 18351618: `[u32 err][u8 picked][i16 boxes] x ([u16 n] x [i16 type][i32 id][i32 count])`, then `[i16 k]` and, if k > 0, `[u32 icon][u32 count]` (all three boxes are listed; only the picked one is paid: EXP 9.2-10.6k, silver 4.6-5.3k, sometimes type 3 x1) | none yet |
| 6 | "Click anywhere to return to the city" | `TPassNodalWindow.OnReturnCity(MouseEvent)` → `TProcessorBattleScene.EnterCityScene` → `TProcessorLobby.ProcessorsOnEnterTown` → `TProcessorAccount.ProcessorOnEnterTown()` | `CS_LOBBY_Enter_Town` 25231872: `[u32 FCharacter.TownID]` | `SC_Enter_Town` 18350592 (8 B) | none yet |

**Other senders of `CS_Enter_Hurdle`.** All of them write the same 8-byte `[i32 city][i32 mission]`:
`TCampChoose.OnEnterBattle` (Trials) and `TProcessorWindowKillHeros.StartFight`. The exception is
`TNodalChoose.EnterHurdleRequest(stage, hero)`, which writes a 12-byte `[city][stage][hero]`. Its
only callers are the guide-hero window (`OnSelectHero`) and `ReadyEnterHurdle`. Nothing references
`ReadyEnterHurdle`, so the live client never sends the 12-byte form.

**Not used by story stages:**
- `CS_LOBBY_Hurdle_EnterNextLayer` (empty; sent when the player's group touches the door of a
  multi-layer stage) → `SC_LOBBY_Hurdle_MoveToNextLayerRet`. Zero on 10-22.
- `CS_LOBBY_Hurdle_QueryChest`, "look at the boxes". It costs gold unless VIP `FreeLook`. Its
  button shows only for Trials (`PASSTYPE_FB`), never in story stages.

**Measured on 10-22:**

| Gap | Min | Median |
|---|---|---|
| Enter_Hurdle → first FightOk (scene load + bot click + walk) | 1.73 s | 2.70 s |
| FightOk → report | 0.06 s | 0.11 s |
| Report → result → Assessment | 0.00 s | 0.00 s |
| Result → next FightOk (3-army; playback + Confirm + walk) | 13.98 s | 15.60 s |
| Assessment → ReceiveChestRet (last playback + Confirm + card screen) | 8.27 s | 12.67 s |
| ReceiveChestRet → Enter_Town | 1.37 s | 3.19 s |
| 1-army 15110007, Enter → Town (68 runs) | 12.86 s | 17.06 s |
| 3-army 15110008/10, Enter → Town (90 runs) | 46.5 s | 51.6 s |
| Town → next Enter (navigation, plus modules between laps) | 32.0 s | 69.4 s |

No reply carried an error in 158 entries, 340 FightOks and 156 chests. All 340 story battles were wins.

**Vitality, EXP and quest counts:**
- `military_orders` drops by 1 in the `SC_Account_CharBaseInfoUpdate` that arrives with the
  **first** battle's result, not at `SC_Enter_Hurdle`. On four entries in a row it read 1,335,
  1,334, 1,333 and 1,332, each about 3 s after entering.
- EXP and silver arrive with each result.
- The chest's EXP and silver arrive with `ReceiveChestRet`.
- The client counts the clear toward quests in `PacketPerform_SC_StarInfo` (via `FOnCheckTask`)
  when the Assessment arrives, before the last battle is even shown.

## 2. What the playback gates

- **The client sends nothing after a battle.**
  - `TBattleHandle` and its windows contain no packet sends.
  - `TurnBack` only hands back to the lobby: `FOnQuit`, then `TurnBackBattleScene(won)`, then
    unload. `TProcessorBattleScene.TurnBackBattleScene` removes the beaten army from
    `FGroupMonsterVect` and re-enables the scene.
  - After the last army, the scene shows the pass window, after an end-of-stage plot if one exists.
  - So nothing tells the server that the animation finished.
- **The only thing the playback holds back is the next request.** The next battle start, the card
  and the return to town all come from user clicks the UI allows only after the animation:
  - The next battle needs the scene re-enabled by `TurnBackBattleScene`.
  - The card and the return need the pass window, which `ShowPassWindow` shows from `TurnBackBattleScene`.
- **The server very likely enforces the playback time itself.** Error 514 "Not before the end of
  battle report and next start" sits next to 515 "Auto playing the stage" in `TErrorCode`
  (`data/error_codes.json`; 614 is the same text for guild battles). It was never seen on 10-22,
  because the bot always waited.
  - It's unknown whether the server also holds back `ReceiveChest`, `Enter_Town` or the next
    `Enter_Hurdle` until the report's time has passed. Not worth probing: probing is exactly the
    suspicious behaviour.
- **The result is known before the animation.** `SC_SingleBattleResult.win` and (for the last
  army) the Assessment's stars arrive about 0.1 s after `FightOk`. A loss shows up as `win = 0`.
- **The only legitimate ways to end a playback early, as the server sees them:**
  - **SKIP at VIP >= `VipOpenLevel_SkipBlock`** (VIP5, "Stage battle skip"). It is client-side,
    and the server can see the account's VIP level.
  - **A Skip Card.** `TBattleHandle.ButtonSkipOnClick` → the confirm dialog → `ConfirmationOnOk` →
    `TProcessorGameRoot.ProcessorUseSkipCardReq` → `CS_Backpack_UseAppliance`
    `[i16 1][u32 14107065][i16 1][u32 0]`. The server's `SC_Backpack_UseAppliance` then calls
    `TBattleHandle.EndBattle`, so the server knows about every skipped battle.
  - **Pajeet has neither** (VIP0), and Keshav forbids SKIP in story stages.
  - **An early next start without one of these is impossible for a real client.** It is the
    clearest sign of a modified client. This is the ban risk Keshav should weigh, so the proposal
    below never does it.

## 3. Scene and window dependencies

| Sender | Needs | If called in town / at the wrong time |
|---|---|---|
| `TNodalMission.OnEnter` | A `MouseEvent` from a card named `mission_<i>`. `FCurCityID`, `FMissionAgv` (all of the area's stages) and `FMaxMission` (= `TNodal.CurMissionID`) are set by `SetMissionID`. That happens only when the area's picker opens: `TProcessorWorldMap.PlayComplete` → `TNodalChoose.SetCityID`. Its own checks: vitality > 0 (`CreditMilitaryOrders + CreditMilitaryOrdersBuff`), card index <= `FMaxMission` | Can't be called from the page at all: ExternalInterface can't pass a MouseEvent |
| `TNodalChoose.EnterHurdleRequest(stage, hero)` | `FCurCityID` (0 until the first picker opens this load; afterwards the last story area opened). No vitality or stage checks | Sends the 12-byte variant the live client never sends. With a stale city it sends a city/stage mismatch |
| `CS_Enter_Hurdle` in general | **Not the world map.** `TProcessorWorldMap.Mount` sends `CS_Enter_WorldMap` only at the first map open of a load (18 on 10-22, one per load). **146 of the 158 entries had no world-map message since the last `SC_Enter_Town`.** The server sees "town, then Enter_Hurdle" in normal play | From town it works on the client too. `TProcessorLobby.PacketPerform_SC_Enter_Hurdle` switches the active plate (town → battle scene) from whatever is active, and `TProcessorBattleScene.Mount` → `OnEnterScene` / `ProcessorEnterHurdle` sets `RoleSencePosition = 2`. **Open windows aren't closed** (`ProcessorPlateSwitch` changes plates only), so close them first. Errors (86 "Not enough Orders", 84 "Prerequisite stage not cleared", 515 auto-play) show as floating text, and the client stays in town |
| `TProcessorBattleScene.FightMonster(0)` / `SetGotoTarget()` | The battle scene mounted (`FSceneModel`, `FControlGroupRole`, `FGroupMonsterVect` from `SC_Enter_Hurdle`). `LogicsPerform` runs collisions only while the scene is visible and `FOutBattleScene` is false | `SetGotoTarget` only sets a walk target, so it sends nothing by itself. Called in town or with no armies left, it's a no-op or throws a null error inside the callback; either way **no packet**. Calling `FightMonster` directly in town would send `CS_BattleStart` with no stage, and a FightOk without an error would then open a battle over the town. **Never expose `FightMonster`** |
| `TBattleHandle.TurnBack()` | A finished playback (the result window showing) | Early, it cuts the playback short: the "impossible" skip of section 2. Outside a battle, it runs `ProcessorOnSwitchLobbyFromBattle`, which re-mounts the battle scene with no data and breaks the client state. **Don't expose it**; click Confirm by vision as now |
| `TPassNodalWindow.OnGetReward` / `OnReturnCity` | `FPassNodalWindow` exists from the first Assessment of the load. The client's own gates: `OnGetReward` only when `FStatus == Status_CanGet` (set at the Assessment), and it moves to `Status_CanReturn`, so only one card is ever opened. `OnReturnCity` only when `Status_CanReturn` | `FStatus` is `Status_Init` after a return, so both are no-ops in town. **The trap:** `Status_CanGet` is already set while the last battle is still playing (the window exists, hidden). `OnGetReward` would send the card request mid-animation, which the UI can't do. Call it only after the last Confirm |
| `TProcessorAccount.ProcessorOnEnterTown()` | `FCharacter.TownID` | From a stage it skips the battle scene's own cleanup (`EnterCityScene`: unload, `FOutBattleScene`, unmount). Use `OnReturnCity` instead |

## 4. Free skips, sweeps and speed settings: none for story stages

- **Sweep / mop-up (`SaoDang`)** exists only for Alien/Plane (`TProcessorAlien.OnClickSaodang`,
  `SC_Plane_CleanRet`) and Undertown (`TProcessorUndertownFighting.C_S_SaoDang`).
- **The "skip battle" toggle** (`TUIWindowBattleSkip.BattleSkipStatus`, read by
  `TBattleHandle.CheckBattleSkip`) is set only by Arena, Kill Heroes, Challenge, Cross-Server War,
  Global Battle, Alien and World Match. Nothing ever sets it for `BattleType_Nodal` (1).
- **No battle-speed setting.**
  - `TBattleStage.NextCommand` paces the fight with fixed `setTimeout`s (200 / 500 / 1,000 / 1,500 ms;
    1,000 ms after the last command) plus MovieClip animations.
  - fpsboost's 60 fps already affects only the frame-based part.
  - Shortening the timeouts would be a client that plays faster than allowed. With error 514 the
    server would refuse it, and the attempts would show. Not proposed.
- **Auto-battle** (`CS_LOBBY_WorldMap_AutoBattle [i32 city][i32 stage][i16 count]`) is a fixed
  180 s per run and costs 1 Vitality. Its Accelerate (`CS_LOBBY_WorldMap_GoldFastAutoBattle`) is
  gold. See `docs/autoplay.md`.
- **SKIP:** VIP5 or a Skip Card (section 2). Keshav: never in story stages.

## 5. Proposal

### Methods to expose

The mechanism is the same as the 10-22 `SEND_TEST`: `ExternalInterface.addCallback(name, this.Method)`
inserted at the top of a handler that runs on the right instance. The packets stay the client's own
and so does the cipher. No generic sender is exposed.

| Callback | Bound to | Arguments | Registered in | Sends | Gates |
|---|---|---|---|---|---|
| `__nwEnterStage(city, stage)` | **new** method on `TProcessorLobby`, an exact copy of `TNodalMission.OnEnter`'s write | two ints | `TProcessorLobby.PacketPerform_SC_Enter_Town` (runs at login and at every return to town) | `CS_Enter_Hurdle [i32 city][i32 stage]`, byte-identical to a card click | All checked inside, using the client's own data. Returns 0 = sent, or the number of the failing check. See the list below |
| `__nwStageGo()` | `TProcessorBattleScene.SetGotoTarget` (existing, no args; also called by the lobby's `ProcessorsShortcutsOnActivityChoose`) | none | `TProcessorBattleScene.Mount` | Nothing itself. It walks the player's group to army 0 with `SetMove`, the same callback each army gets as its `SetControlGroupRole` in `SetMonster`. On contact the client's own `UpdataMonster` → `FightMonster(0)` sends `CS_BattleStart [i16 0]` and sets `StopUpdata`, so it can't send twice | Client-side. With no armies left, or outside a stage, nothing is sent |
| `__nwStageChest(null)` | `TPassNodalWindow.OnGetReward` (existing) | `null` (the client then picks a random box) | `TPassNodalWindow.SetPassNodalWindow` (runs at each Assessment) | `CS_LOBBY_Hurdle_ReceiveChest [u8 0-2]` | The client's `FStatus == Status_CanGet`, so one card per stage. The bot calls it only after the last Confirm |
| `__nwStageReturn(null)` | `TPassNodalWindow.OnReturnCity` (existing) | `null` | same | `CS_LOBBY_Enter_Town [u32 TownID]` via the scene's own `EnterCityScene` | The client's `FStatus == Status_CanReturn` |
| `__nwBattleActive()` (optional, read-only) | `TProcessorLobby.BattleQueryActive` (existing, returns a Boolean) | none | with `__nwEnterStage` | nothing | - |

**The checks inside `__nwEnterStage`, in order:**
1. `RoleSencePosition == 0` (town).
2. `BattleQueryActive()` is false.
3. Vitality: `CreditMilitaryOrders + CreditMilitaryOrdersBuff > 0` (OnEnter's own check).
4. `TCity(city)` exists and `Start <= stage <= Last` (the picker's `GetCityMission` rule).
5. The stage is cleared: `TNodal.GetMissionStarByID(stage) > 0` (replays only).
6. `stage <= TNodal.CurMissionID` (OnEnter's `FMaxMission` check).
7. Main level >= `TBlockPoint(stage).LevelCopy` (the card's enable rule in `SetMissionID`).
8. Story auto-play is not running (`TProcessorWorldMap.FAutoMission.IsAutoBattle`).

**Why a new method for entering.** The existing `OnEnter` can't take a page call; it needs a MouseEvent.
`EnterHurdleRequest` would send a 12-byte form with `hero = 0` that the live client never sends,
and it takes its city from whatever story area the picker last showed, a value the page can't read.
The new method needs `abcfile` to grow an "add method + trait" step; today it can only insert code
into existing bodies. It must pass `check_body` the same way.

**If Keshav wants unmodified client methods only,** keep entering by clicks. The second-best
option is opening the area's picker once and clicking the card (the current code). The other three
callbacks already save the in-stage and post-stage time.

**Not exposed:** `FightMonster`, `TurnBack`, `ProcessorOnEnterTown` and `EnterHurdleRequest`
(section 3 says why), and of course `ButtonSkipOnClick`, `ConfirmationOnOk` (the Skip Card) and the
auto-battle senders.

### "Replay stage S once"

S must be cleared, with city C. Observed: 15110007/8/10 → 15100010.

0. **Preconditions (bot side):**
   - The tap is live (`statehook.hooked()`), and the callbacks exist (`typeof el.__nwEnterStage == 'function'`).
   - `fights.replays_allowed()`.
   - `statehook.vitality() >= 1`.
   - No auto-play: no recent `SC_LOBBY_WorldMap_AutoBattleInfo` with `seconds_left > 0`.
   - `fights.state(shot) == "town"` and no window open (`ui.to_town`).
   - The newest `SC_Enter_Town` is newer than the newest `SC_Enter_Hurdle`.
   - At least 2-4 s (random) have passed since `SC_Enter_Town`.
1. **Enter.** `t = time.time()`; `__nwEnterStage(C, S)` must return 0.
   - Wait for `SC_Enter_Hurdle` (5 s): err 0, city C, stage S, layer 0, enemy index 0.
   - Then wait until `fights.state()` is "stage" (the scene loads in about 1 s).
2. **Fight.** `__nwStageGo()`, then wait for `SC_LOBBY_Hurdle_FightOk` (5 s; the walk takes about 1 s): err 0.
   - Read `SC_SingleBattleResult` (same batch): err 0, `win`, EXP and silver.
   - After the last army, read `SC_LOBBY_Hurdle_Assessment`: stage S, stars.
   - If there's no FightOk, call `__nwStageGo()` once more, then fall back to `fights.fight_once`.
3. **Wait out the playback** by vision: `fights.state()` is "victory" or "failure", polling every
   0.3-0.4 s, with a 90 s timeout. The report length (0.4-4.7 KB for 15110007) varies the playback,
   so never use a fixed timer and never shortcut. Then click Confirm as `fight_once` does.
4. **On a loss** (`win == 0`, known since step 2): Confirm the failure window, leave by the stage's
   Back + confirm (as now), call `progression.record("story", ..., "loss")` and stop.
5. **More armies left** (no Assessment yet): go back to 2.
6. **After the last army,** wait until the pass window shows: the `ultimate_evaluation` template, or
   at least 0.5 s after the Confirm.
   - `__nwStageChest(null)`, then wait for `SC_LOBBY_Hurdle_ReceiveChestRet` (3 s): err 0. Log the
     picked box's rewards.
   - `__nwStageReturn(null)`, then wait for `SC_Enter_Town` (5 s), then the `town_bar` template.
   - Quest counts follow on their own (`statehook.quests()`).

Expected: about 1 s scene + 1 s walk + playback (about 7-12 s) + 0.5 s Confirm + 0.5 s card +
1-2 s town = **about 13-17 s**, plus pacing.

### "Replay stage S N times"

- Loop "once" with a random 2-5 s pause in town between replays.
- Recheck vitality and `replays_allowed()` every time.
- Hand quests in through the normal path when `quests.todo()`.
- **Stop at:**
  - any non-zero error (show `statehook.error_text`; for 379 "Too frequently operation", back off
    for minutes);
  - any timeout, or a loss;
  - Vitality 0;
  - a level-up (`statehook.level_up`: new stages and quests belong to the normal flow);
  - a reload (the callbacks vanish with it);
  - the module's time budget.
- **Pacing.** Keep one cycle at or above what a fast player manages through the UI: the 13 s
  in-stage floor plus Maps → area → card with the world-map walk animation, about **20 s per
  replay**. Also consider a per-hour cap that Keshav sets. About 3 replays a minute is about
  180 Vitality an hour (1,335 in stock on 10-22).

### Fallback

The current click flow: `fights.run`, with its `enter_stage` / `fight_once` / `post_stage`. Use it:
- whenever the tap isn't live or the callbacks are missing (an unpatched load);
- after any unexpected reply or screen (snapshot to `logs/` as now);
- when a stage is new (plots, quests, the Current Stage tag).

Direct mode is for replays of cleared stages only.

### Ban-risk notes for Keshav

Every packet above is byte-for-byte what the UI sends. Only timing can differ, so:
1. **Never start the next battle, open the card or return before the playback has ended**
   (section 2). This is the one speed-up a real client can't produce, and the server has the
   report's length to compare against.
2. **The UI can't go from town to a stage entry in 0.1 s.** That is why the 2-5 s pause is there.
   The walk to the army stays real, because `SetGotoTarget` walks the group.
3. **Sustained volume.** Hours at the floor rate look like no human player. The cap is Keshav's call.
4. **The SWF is patched,** as it has been since 10-21 (tap, fps). No integrity check was found, but
   the client can't rule one out on the server.

## 6. Decoders to add to `statehook.DECODERS`

The layouts were checked against the 10-22 recording (only story replies decoded).

- `SC_Enter_Hurdle` (TProcessorLobby → `TUnstreamizerNodalScene` / `TUnstreamizerNodalSceneMonster`):
  `[u32 err][i32 city][i32 stage][i8 layer][i8 enemy_index]`.
- `SC_LOBBY_Hurdle_FightOk` (`TProcessorBattleScene.PacketPerform_SC_FightOk`): `[u32 err]`. On an
  error the client shows army 0 and the player's group again and re-enables the scene.
- `SC_SingleBattleResult` (`TBattleHandle.PacketPerform_SC_SingleBattleResult`,
  `TUnstreamizerRewards` → `TUnstreamizerItem`): `[i32 err][i8 win][u16 n]` x `[i16 type][i32 id][i32 count]`.
  - Master Road battles read more fields after this.
  - 7 trailing bytes are never read.
- `SC_LOBBY_Hurdle_ReceiveChestRet` (`TPassNodalWindow.PacketPerform_SC_GetBoxInfo`): `[u32 err][u8 picked]`
  `[i16 boxes]` x `([u16 n] x [i16 type][i32 id][i32 count])`, then `[i16 k]` and, if k > 0, `[u32 icon][u32 count]`.

## 7. To check in the first supervised run

- `__nwEnterStage` from town gives `SC_Enter_Hurdle` err 0 with the right city and stage, and the
  client draws the stage normally.
- `SetGotoTarget` makes the group walk and fight with no click.
- The card and the return go through with the window untouched.
- Vitality drops by exactly 1 per replay, and gold doesn't change.

Don't test what happens when the playback is cut short.
