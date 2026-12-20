# Faster Trials, Lost Tower and Crusade through the client's own senders (research, 2026-10-23)

Offline research only: `abcfile.py` on the cached `%TEMP%\nwswf\TApplication.swf`, the bot's code and
logs, and the incoming-message recordings in `.claude/worktrees/funny-curran-6ee9b5/logs/tap/` (timings
and message kinds only). Nothing touched the game.

Time per module over the 24 h before this note: trials 146 min (460 s per run), losttower 32 min
(650 s per run, 3 stages), crusade 29 min.

## 0. Found on the way: Crusade is stuck in a losing loop (10-23, 00:05 onwards)

- **What's happening.** The 10-23 tap shows 20+ battles on **One-tail Capture Plan, Normal, solo (1/3)**,
  each answered with `SC_GroupBattlt_BatttleResult_Ret` = `01 0000`. That is WinType 1 = **lost**, with
  0 rewards: in `TGroupBattleStage.EndFight`, WinType 0 opens the win window and anything else opens
  the lost one.
  - The room still read "Battles left today: 10" at 00:06 and at 00:19 (`logs/crusade/1023-001924-room.jpg`).
  - So none of these battles counted, and the run will spend its full 40-minute budget for nothing.
- **Why the guard never fires.** `modules/crusade.py` counts `battles_started` only in the `prep`
  state, and only if `room_start_t` is still set.
  - Pressing Start now always passes through `room_auto` (the "Ninja Crusade is about to start…5"
    countdown), and that state sets `room_start_t = None`.
  - So `battles_started` stays 0, and neither "lost on a harder plan → fall back" nor "two fights
    didn't use a battle → stop" can trigger.
- **The fix is small (not made; this was read-only).**
  - Count a battle on `room_auto` → `prep` too.
  - Better: read `SC_GroupBattlt_BatttleResult_Ret` (WinType) and `SC_GroupBattlt_LeagueInfoNtf_Ret`
    (PVE times left) from the tap (layouts in §3).

## 1. How battles work in this client (applies to all three)

- **The server computes a battle completely as soon as it is requested.** The reply carries the whole
  report and the result together, before any animation:

  | Module | Request → result arrival | Recorded |
  |---|---|---|
  | Stages and Trials (hurdle scene) | `SC_LOBBY_Hurdle_FightOk`, then 0.06-0.16 s later `SC_Battle_StartReportDataReq` (the full report) and `SC_SingleBattleResult` (`i32 error, i8 win>0, rewards…`) in the same frame | 10-22 tap |
  | Lost Tower | `SC_Tower_Challenge_Ret` already holds `isWin` and the new HP; the same report/result pair follows | — |
  | Crusade | `StartFightPVE_Ret`, then within ~1 s `BattleUsers_Ret`, every turn's `BattleProcess_Ret` and `BatttleResult_Ret` | 10-23 tap |

- **No ack or "battle over" request exists.**
  - The battle module's only client request is `CS_BattleStart` (22315008).
  - Crusade has `CS_GroupBattlt_BattlePveReturnRoom_Req` in CONST_NETWORK, but no client code sends it,
    and the handler for its reply is empty.
  - The way back after a battle is purely client-side:
    - `TBattleHandle.TurnBack` calls `FTurnBackBattleScene`, `FTurnBackTower` (→ `TProcessorLobby.TurnBackTower`)
      and the like;
    - Crusade uses `TGroupBattleStage.OnReturnRoom`.
- **So playback gates the next request only on the client.** The next fight can't be started from the
  UI until playback ends and the result window is closed. Starting one anyway mid-playback is unsafe:
  - `TBattleHandle.PacketPerform_SC_BattleStartReportData` and `_SC_SingleBattleResult` return early
    while `TBattleHandle.IsInBattle` is set, so a second report is dropped.
  - `FOnInitBattle` would re-enter a running battle.
  - Every loop below therefore waits for the client to come back, or ends playback through a path the
    game itself offers.
- **Skipping playback costs differently per module.**
  - **Trials and Lost Tower** (`TBattleHandle.ButtonSkipOnClick`): SKIP is free only at
    `VipLevel ≥ VipOpenLevel_SkipBlock`. Both enter types, Camp (Trials) and Tower, map to SkipBlock in
    its lookupswitch; per docs/vip.md that is VIP5 "Stage battle skip". Otherwise SKIP asks to use a
    Skip Card:
    - `ConfirmationOnOk` → `FUseSkipCardReq(this, CONST_BATTLE.BattleSkipCard, 1)`
      → `TProcessorGameRoot.ProcessorUseSkipCardReq`;
    - that sends `CS_Backpack_UseAppliance [i16 1][u32 BattleSkipCard][i16 1][u32 0]`;
    - the reply is `SC_UseAppliance` → `TProcessorBackpack.FEndBattle` → `TBattleHandle.EndBattle`, which
      calls each stage's `ButtonSkipOnClick`.
  - **Crusade**: SKIP is `TGroupBattleWindow.OnSkipGroupBattle` → `TGroupBattleStage.OnSkipBattle`
    → `TBattleLine.SkipBattle` → `TBattleStage.ButtonSkipOnClick`. It sends no request and checks no
    VIP level or card, which is why Keshav saw it was free.
- **Never use the card-free route to skip Trials or Lost Tower playback.** The skip itself is
  client-only in every case. Calling `TBattleHandle.EndBattle` or a stage's `ButtonSkipOnClick`
  directly, without the card request, would get round the VIP/Skip-Card gate. The server would probably
  never see it, but nothing here proves that. This note does not propose it.

## 2. Auto-fight / sweep / paid requests: free or not

| Request | Sender | Client-side gate / cost | Verdict |
|---|---|---|---|
| `CS_Tower_AutoBattle_Req` [u32 FIndex] | `TProcessorTower.PacketPerform_CS_AutoBattle_Req` ← `TProcessorWindowTowerLevel.ButtonAutoChallengeOnClick` | Returns early unless `VipLevel ≥ VipOpenLevel_TowerDiscover`; the button is greyed (`UpdateBTNChallenge`), hover says "VIP%0 Opens". The reply starts a timer (`PlayAutoTime`, "Automatically challenge to Stage %0"). No gold string. | VIP-gated; Pajeet is VIP0, so **not usable**. Don't send it to get round the gate. |
| `CS_Tower_BuyPlayerHP_Req` | `PacketPerform_CS_BuyPlayerHP_Req` | "Cost %0 Gold to add one point HP", VipOpenLevel_TowerLife (VIP3) | **Gold: never** |
| `CS_LOBBY_WorldMap_AutoBattleFB` [i32 camp, i32 mission] | `TCampChoose.OnAutoBattle` (Trials "Auto-Battle") | `btn_auto` is a button only at `VipLevel ≥ VipOpenLevel_AutoSingle` (docs/vip.md: VIP5 trial auto-play); a timed sweep (`TAutoNodalFB`) | VIP-gated; **not usable** (Keshav: never Auto-Battle) |
| `CS_LOBBY_WorldMap_GoldFastAutoBattle` [u8 BattleType_Camp] | `TAutoNodalFB.OnSureFastFight` | Finishing the sweep early with gold (`AUTO_TIME_GOLD_ID`) | **Gold: never** |
| `CS_LOBBY_WorldMap_ResetFB` [i32 camp] | `TCampChoose.ConfirmOnOk` (Reset Trials) | VipOpenLevel_DailySingleReset (VIP1); `CheckGoldIsEnough` = FNeedCost vs gold+coupons; the first reset doesn't even show a confirm | **Gold: never** |
| `CS_LOBBY_Hurdle_QueryChest` | `TPassNodalWindow.OnLookAtBoxs` ("look at" the completion cards) | FLookCost gold unless VIP3 FreeLook | **Gold: never** |
| `CS_LOBBY_Hurdle_ReceiveChest` [u8 0-2] | `TPassNodalWindow.OnGetReward` | One pick per completion (FStatus CanGet → CanReturn). A null event picks a random card. | Free (what the bot does now) |
| `CS_Backpack_UseAppliance` (Skip Card ×1) | `TBattleHandle.ConfirmationOnOk` | Costs one Skip Card; the template is hard-coded, so no gold path | Cards only, under Keshav's card rule |
| `CS_TransmigrationTrial_AutoFight_Req` [u32 CampaignId] | `TransmigrationTrial.Component::TUICampaign.OnAutoBattle` | **Samsara Land**, not the Trials module; the button needs `buttonMode` (Kaguya Power Lv3 perk per docs/vip.md) | Out of scope; paid perk: never |
| Crusade "Auto Battle" tick | `TProcessorGroupBattleRoomUI.MCAutoStartOptionOnClick` → `AutoStartMatch` | Client-only: presses Start again when the room comes back (`TProcessorLobby.TurnBackRoom` → `CheckAutoStart`) | Free, but adds nothing over a direct send |
| `CS_GroupBattlt_AutoReward_Req` | none (no sender, no registered reply handler) | unknown | Don't |

The Kaguya Power requests (`CS_Dark_Bright_*`) are never exposed.

## 3. Requests, senders, replies per module

### Trials (Functions → Trials; `TCampChoose` window, then the hurdle scene `TProcessorBattleScene`, EnterType = BattleType_Camp)

| Action | Request (payload) | Sender | Args / state | Reply (decoder?) |
|---|---|---|---|---|
| Battle (enter or resume a trial) | `CS_Enter_Hurdle` [i32 FCityid = trial 1511000x][i32 FCurMissionID = TSingle 152000xx Normal / +1 Hard] | `TCampChoose.OnEnterBattle(MouseEvent)` | Window state: `SetCityID(trial)` sets FCityid and Normal/Hard ids; `OnSelectNormal/Hard` sets the mission. **Reads `event.currentTarget.buttonMode`, so a null event throws: not callable as is.** It also adds 1 to `EnterCount` the first time (Diffculty < 0). | `SC_Enter_Hurdle` [u32 error] + scene (`TProcessorLobby.PacketPerform_SC_Enter_Hurdle` → BattleScene plate). **No decoder.** |
| Fight the next group | `CS_BattleStart` [i16 group = always 0] | `TProcessorBattleScene.FightMonster(int)` | Called from `UpdataMonster` when the role touches group 0; that also sets StopUpdata and hides the group and role. Calling it directly skips that bookkeeping. | `SC_LOBBY_Hurdle_FightOk` [u32 error], then `SC_Battle_StartReportDataReq` and `SC_SingleBattleResult` [i32 error][i8 win][TUnstreamizerRewards]. **No decoders.** |
| Walk to the next group or the door | none: it moves the role, and the collision sends `CS_BattleStart` or `CS_LOBBY_Hurdle_EnterNextLayer` | `TProcessorBattleScene.SetGotoTarget()` | **0 args.** For EnterType 1 (Camp) it walks to group 0, or to the door when no groups are left: the game's own "go" shortcut (`ProcessorsShortcutsOnActivityChoose`). | as above |
| Next layer | `CS_LOBBY_Hurdle_EnterNextLayer` (empty) | `TProcessorBattleScene.EnterNextLayer()` (0 args) | Called by `CheckEnterDoor` when the role touches the door | `SC_LOBBY_Hurdle_MoveToNextLayerRet` [u32 error + the new layer's monsters]. **No decoder.** |
| Close the result window | none (client) | `TBattleHandle.TurnBack(Object)` (its argument is never read) | after playback | `TurnBackBattleScene` drops the beaten group, adds 1 to EnemyIndex and shows the door when the layer is clear |
| Stage cleared | — | — | — | `SC_LOBBY_Hurdle_Assessment` (decoded: city, stage, stars) |
| Completion card | `CS_LOBBY_Hurdle_ReceiveChest` [u8 idx] | `TPassNodalWindow.OnGetReward(null)` = random card | once | `SC_LOBBY_Hurdle_ReceiveChestRet` (used by fights.py) |
| Long fight: Skip Card | `CS_Backpack_UseAppliance` (card ×1) | `TBattleHandle.ConfirmationOnOk(null)` | only while a battle plays | `SC_UseAppliance` → `EndBattle` |

**Recorded (10-22 tap, story stages; the same hurdle scene and the same code as Trials):**
- From one `FightOk` to the next took 16-18 s, while the server's part of a fight took 0.1 s.
- The bot's own "won in" times for trial fights are 6-14 s (10-22 01:19 and 01:46), up to 30-150 s on
  the hard ones. The rest of each cycle is walking, retries and detection.

### Lost Tower (`TProcessorTower`; windows `TProcessorWindowTower` (map) and `TProcessorWindowTowerLevel`)

| Action | Request | Sender | Args / state | Reply |
|---|---|---|---|---|
| Tower info | `CS_Tower_LoadInfo_Req` (empty, read-only) | `TProcessorTower.PacketPerform_CS_LoadInfo_Req()` | **0 args, no window needed.** FTowerData and the unstreamizers are built in the constructor; `Mount` sends this itself when the window opens. | `SC_Tower_LoadInfo_Ret`: [u32 PlayerHP][u32 FreeExploreTimes][u32 BuyHPTimes][i16 n] n × [u32 tower index 1-9][u32 TowerID]. The TowerID encodes tower and stage: 10001001 + (index−1)·1000 + (stage−1); 0 = none. The 10-23 00:00 push read HP 3, free explores 1, all 9 towers at 0. **No decoder.** |
| Pick the tower | none (client) | `ProcessorEnterLevelOnClick(Object, int i)` | FIndex = i+1 and FTower = OpenTowers[i]; it updates the level window, so the window must have been built (opened once) | — |
| Challenge | `CS_Tower_Challenge_Req` [u32 FIndex] | `TProcessorTower.PacketPerform_CS_Challenge_Req()` (what `ProcessorChallengeOnClick` calls) | **0 args; uses FIndex** (selection state from the tower click). No client check on HP or cost. | `SC_Tower_Challenge_Ret` [u32 error][u32 isWin][u32 tower index][u32 TowerID][u32 PlayerHP][u32 FreeExploreTimes] → `FSetStatusType(BattleType_Tower)` and `FOnInitBattle`, then the report and result. **No decoder.** |
| After the battle | none | `TProcessorLobby.TurnBackTower` | Back to the main scene **and reopens the Tower window** (`ProcessorWindowsSwitch(FProcessorTower)`, PlayTextEffect "Congratulations! you won %0 *%1") | — |

**The four progress chests are not requests.**
- `TProcessorWindowTowerLevel` only has hover handlers (`MCBoxOnOver/Out`), and the Tower has no
  chest packet.
- The bot's four chest clicks per stage (`modules/losttower.py` CHESTS) do nothing. Stage rewards come
  with the win.

### Crusade (Ninja Crusade = `GroupBattle`, not TopTeam; room plate `TProcessorGroupBattleRoomUI`, battle `TGroupBattleStage`)

| Action | Request | Sender | Args / state | Reply |
|---|---|---|---|---|
| Open Ninja Crusade | `CS_GroupBattlt_EnterLeagueBattle_Req` then `…_PVE_Req` (empty) | `TProcessorGroupBattle.PerformPacket_CS_EnterLeagueBattle_PVE_Req()` | 0 args | `SC_…EnterLeagueBattle_Ret` / `_PVE_Ret` [u32 error] |
| Create a Team | `CS_GroupBattlt_CreatePlayerRoom_Req` [u8 1 = PVE][u32 mission, e.g. 16100201][u8 0] | `TProcessorGroupBattle.ProcessorCreateRoomOnClick(Object, uint, uint)` ← `TProcessorWindowNijiaBattle.MCCreateTroopsOnClick` (client checks IsOpenLevel and PVETimes > 0 first) | **Explicit args** (1, mission id) | `SC_…CreatePlayerRoom_PVE_Ret` [u32 error], `SC_…EnterPlayerRoom_Ret` |
| Start (host) | `CS_GroupBattlt_ReadyTimeStatus_Req` [u32 (status+1)%2], then after a client countdown (`LogicsPerform`: ReadyTimeTick + FCountdown) `CS_GroupBattlt_StartGame_Req` (empty) | `MCStartOnClick` → `ProcessorOnReadyTime`; then `ProcessorOnReadyBattle()` | **`ProcessorOnReadyBattle`: 0 args**, room state on the server | `SC_…ReadyTimeStatus_Ret` [u32 error][u32 status]; `SC_…StartGame_Ret` [u32 error + monsters] → Preparation window |
| Begin to Fight | `CS_GroupBattlt_StartFightPVE_Req` (empty) | `TProcessorGroupBattleRoomUI.ProcessorOnStartBattle()` | **0 args** | `SC_…StartFightPVE_Ret` [u32 error]; then `BattleUsers_Ret` (→ FOnInitBattle), n × `BattleProcess_Ret` [i16 n][i8 FightResult][u32 DefNpcId][u32 AtkHp][u32 DefHp][UTF reportId][report]…, `BatttleResult_Ret` [i8 WinType 0 = win][i16 n rewards…] |
| SKIP (free) | none | `TGroupBattleStage.OnSkipBattle(Object)` | client | — |
| Confirm (back to room) | none | `TGroupBattleStage.OnReturnRoom(Object)` (the win and lost windows' OnClose) | client | — |
| Battles left | — | — | — | `SC_GroupBattlt_LeagueInfoNtf_Ret` [i16 PVPTimes][i16 PVETimes = "Battles left today"][u32 HonorPoint]… (10-22 14:36 PVE 0; 10-23 00:02 PVE 10) |

**Recorded (10-23 tap; one battle every 43-46 s):**

| Step | Time |
|---|---|
| `ReadyTimeStatus_Ret` (Start pressed) → `StartGame_Ret` | 3.7-4.7 s (the countdown) |
| `StartGame_Ret` → `StartFightPVE_Ret` | 1.7-3.1 s (prep load + the click) |
| `StartFightPVE_Ret` → everything else | 0.1-1.0 s |
| Playback, result window, back to the room, the next Start | ~35 s |

None of the crusade senders needs a window argument. They act on the room the server already holds.

## 4. Proposals

### How to expose the senders

- **Same mechanism as the 10-22 `SEND_TEST`.** Register `ExternalInterface.addCallback(name, this.method)`
  for exactly the methods below, at a point where `this` is the right instance:

  | Instance | Where to register |
  |---|---|
  | `TBattleHandle` | `PacketRegisterRoutines` |
  | `TProcessorBattleScene` | `Mount` |
  | `TProcessorTower` | `PacketRegisterRoutines` (or the end of `<init>`) |
  | `TProcessorGroupBattle` | `PacketRegisterRoutines` |
  | `TProcessorGroupBattleRoomUI` | `InitWindows` |
  | `TGroupBattleStage` | `ResourcesPerform_UIDispatch` |

  Each one is the 5-instruction sequence that `_patch_send_test` already emits, inside one try/catch,
  and must pass `abcfile.check_body`.
- **Calling conventions.** Call a 0-argument method with no arguments, because extra JS arguments make
  AS3 throw an ArgumentError. Call an `(Object)` method with `null`.
- **Validated arguments.** `abcfile` can't add new methods yet, so arguments can't be checked in a
  wrapper. Do this instead:
  - Expose 0-argument methods wherever possible; they take their state from the client's own model.
  - For the one sender with numeric arguments (`ProcessorCreateRoomOnClick`), insert a **guard prologue
    in the sender itself** that the game's own call always passes: `arg2 == 1`, and `arg3` one of the
    crusade plan ids in `data/progression.json`: `161001xx`-`161006xx`, with `xx` 01 = Normal and
    02 = Hard. Anything else returns without sending.
  - Validate again in Python before every call.
- **Never expose a generic sender.** `ProcessorUseSkipCardReq` takes any template and is a general
  "use item" sender, so expose only `ConfirmationOnOk`, which is fixed to one Skip Card.
- **New decoders** (statehook `DECODERS`), all layouts above:

  | Module | Messages |
  |---|---|
  | Trials | `SC_Enter_Hurdle`, `SC_LOBBY_Hurdle_FightOk`, `SC_SingleBattleResult` (error, win), `SC_LOBBY_Hurdle_MoveToNextLayerRet` (error) |
  | Lost Tower | `SC_Tower_LoadInfo_Ret`, `SC_Tower_Challenge_Ret` |
  | Crusade | `SC_GroupBattlt_StartGame_Ret`, `StartFightPVE_Ret`, `BatttleResult_Ret`, `LeagueInfoNtf_Ret`, `ReadyTimeStatus_Ret` |
  | Skip Card | `SC_Backpack_UseAppliance` |

### Crusade: biggest and safest win

- **Expose:**
  - `__nwCrusadeStart` = `TProcessorGroupBattleRoomUI.ProcessorOnReadyBattle`
  - `__nwCrusadeFight` = `ProcessorOnStartBattle`
  - `__nwCrusadeSkip` = `TGroupBattleStage.OnSkipBattle`
  - `__nwCrusadeBack` = `TGroupBattleStage.OnReturnRoom`
  - later, optionally: `__nwCrusadeEnter` = `TProcessorGroupBattle.PerformPacket_CS_EnterLeagueBattle_PVE_Req`
    and `__nwCrusadeRoom` = `ProcessorCreateRoomOnClick` (guarded).
- **Loop**, once the room is open (by clicks as now, or by the two lobby senders):
  1. Read `LeagueInfoNtf` PVETimes. Stop at 0.
  2. Call `__nwCrusadeStart` → `StartGame_Ret` error 0. This skips the client's 4-5 s countdown; it is
     what that countdown fires.
  3. Call `__nwCrusadeFight` → `StartFightPVE_Ret` error 0 → `BatttleResult_Ret` within about 2 s.
  4. Read WinType: 0 counts a win. Any other value is a loss: record the loss and fall back a plan
     (§0), or stop.
  5. Wait until the battle stage is showing (screenshot `battle`, or ~1-2 s). Then call `__nwCrusadeSkip`
     until the win/lost window appears (`EndFight` runs 2 s after the last line), then `__nwCrusadeBack`.
     The room is back. Repeat.
  6. If `StartGame_Ret` errors without the ReadyTimeStatus step, fall back to clicking Start, which
     costs ~4 s.
- **Verify** on the first battles: the error codes, PVETimes going down by one per win, the room shown
  again, and silver/gold (`statehook.wallet()`) with gold unchanged.
- **Fallback:** today's click loop. Any non-zero error, or a missing reply within 5 s, falls back to it.
- **Never:**
  - the Purchases dialog;
  - `CS_GroupBattlt_InviteAllPlayer_Req` (World Invite);
  - Quit while a battle runs (`__nwCrusadeBack` is only called once the result is in).
- **Saving:** from ~45 s to ~5-8 s per battle. 10 battles take ~1-1.5 min instead of ~7.5 min.
  Crusade's 29 min/day should drop to ~5 min. The losing loop in §0 has to be fixed either way.

### Trials

- **Expose:**
  - `__nwTrialGo` = `TProcessorBattleScene.SetGotoTarget` (walk to the next enemy or door; the game's
    collision sends the request);
  - `__nwBattleBack` = `TBattleHandle.TurnBack` (closes the result window, only after playback);
  - `__nwSkipCard` = `TBattleHandle.ConfirmationOnOk`.
- **Entry stays by clicks**: window, row, mode, Battle, once per trial.
  - `OnEnterBattle` needs a real MouseEvent.
  - A later wrapper could send `CS_Enter_Hurdle(trial, mission)` with the mission checked against the
    client's own `TCampaign.NormalCampId/HardCampId`. That needs `abcfile` to support adding a method.
- **Loop** in the scene:
  1. Call `__nwTrialGo` → `FightOk` (error 0) within ~1-3 s of walking. No `FightOk` within 6 s and a
     `MoveToNextLayerRet` instead means it walked to the door; call `__nwTrialGo` again for the new layer.
  2. Read `SingleBattleResult.win` at once. A loss → `progression.record` (as now).
  3. If the fight passes `LONG_FIGHT` (90 s) and Keshav's card rule applies, call `__nwSkipCard` once.
     First check that the bag holds Skip Cards (tap bag) and that the battle is still running.
  4. When playback ends (the existing `victory` screenshot state), call `__nwBattleBack`, or click
     Confirm as now.
  5. Repeat until `SC_LOBBY_Hurdle_Assessment`.
  6. Completion: `OnGetReward(null)` or the existing card click. Never `OnLookAtBoxs`.
- **Verify:**
  - `FightOk` error codes;
  - `EnemyIndex`/`LayerIndex` in the next `SC_Enter_WorldMap`;
  - no extra `EnterCount` (still "Challenged 1/1");
  - Skip Card count −1 per card use, gold unchanged.
- **Fallback:** `fights.fight_once` (click enemy/walk).
- **Saving:**
  - Removes the click-enemy/walk retries, the 3 s and 10 s state polls and the Confirm search: ~5-8 s
    of each fight's ~16-18 s cycle.
  - A 20-22 fight trial goes from ~460 s to ~300-330 s, so 146 min/day becomes ~100 min.
  - Playback is the rest. It goes away only with Skip Cards: about 20 per trial and ~140 a day, against
    a stock of ~1,380 (only ~10 days of stock). That would bring a trial to ~90-120 s. It's Keshav's
    call; today's rule is cards only for fights over 90 s.

### Lost Tower

- **Expose:**
  - `__nwTowerInfo` = `TProcessorTower.PacketPerform_CS_LoadInfo_Req` (read-only; no window needed);
  - `__nwTowerChallenge` = `TProcessorTower.PacketPerform_CS_Challenge_Req`;
  - optionally `__nwSkipCard` as above.
- **Loop:**
  1. `__nwTowerInfo` → HP, free explores and each tower's current stage. HP 0 → done for the day, with
     no OCR. Pick the tower with `_tower()` as now.
  2. The first challenge of a run is by clicks, as now: Functions → Lost Tower → tower picture (that
     click sets FIndex) → title OCR → Challenge.
  3. Its `SC_Tower_Challenge_Ret` must show the intended tower index. Otherwise stop.
  4. Every later stage: call `__nwTowerChallenge` straight away when the client is back from the battle.
     `TurnBackTower` reopens the Tower window by itself, so `_open_tower` and the four chest clicks go.
  5. Each reply gives isWin and the new HP. An HP drop → the existing rules (record, drop a tower or
     stop). A reply with a different tower index → stop.
- **Never:** `PacketPerform_CS_BuyPlayerHP_Req`, `PacketPerform_CS_AutoBattle_Req`.
- **Verify:**
  - the reply's tower index equals the clicked tower;
  - HP is unchanged after a win;
  - TowerID increases by 1 per cleared stage;
  - gold is unchanged.
- **Fallback:** today's `_open_tower` + Challenge click.
- **Saving:**
  - Removes two window navigations (each `open_function` + 3 s + tower click + 3 s), the four no-op chest
    clicks and two HP OCRs: ~20-25 s of each ~217 s stage. 650 s per run becomes ~580 s, so
    32 min/day becomes ~28 min.
  - The rest is multi-wave playback, which goes away only with a Skip Card per stage (Keshav's call).
    With cards: ~20 s per stage, about 3 min/day.

## 5. Risks and open questions to check live

- **Playback must finish, or be ended by the game's own SKIP/Confirm, before the next request.**
  The client ignores a second report while `IsInBattle`. Every loop above waits for that.
- **Calling `ProcessorOnReadyBattle` without the ReadyTimeStatus step is untested.** The server may
  insist on it.
- **The tower indices in OpenTowers versus the bot's `TOWERS` order, and the meaning of LoadInfo's
  TowerID (current or next stage), need one live read.**
- **Fixing §0 comes first.** At 601,884 BP, One-tail Normal (Lv80) is lost solo every time, as on 10-21
  at 553k.
- **Live sends follow the 10-22 test's rules.** That test was Keshav's, in Manual permission mode;
  every live send needs his OK. Start with the read-only ones (`__nwTowerInfo`) and one crusade battle.
