# Attention rings (the golden circles on icons)

Researched 2026-10-25 from the client code (`TApplication.swf`, `abcfile.py dis`/`xref`) and the live
tap (read-only: `statehook.messages`/`latest`, nothing drained, nothing sent). "Unverified" marks what
the client code alone can't prove.

## 1. How the ring is drawn and switched

**One switch for every icon:** `TProcessorLobby.ProcessorShortcutEffectNotification(position, type, show)`.
It only calls `TProcessorShortcuts.ShowEffectNotification(position, type, show)`, which routes by
`position` (`CONST_SHORTCUTS.POSITION_*`):

| position | window | what it is |
|---|---|---|
| 1 Function | `TWindowFunction` | bottom bar (Heros, Star, Tactical, Backpack, Treasure, SummonPet, Strengthen, **Mail**, TongLing, **Organization**, InheritPractice, Return = types 0-11). Mail (type 7) is mirrored to the map-panel Mail button (`TWindowMap`, `TYPE_Map_Mail`) |
| 2 Activity | `TWindowActivity` | **top row** types 0-9, and the **Functions panel** for types ≥ 10 |
| 3 Active_Special | `TWindowActiveSpecial` | CDK / gift-code button |
| 4, 5 ActiveList(+Secondary) | `TWindowActiveList` | Recharge, 1st Top-Up, Wonderful, Receive Packs, gift bags (Online Pack, 7-Day...) |
| 6 Avatar | `TWindowAvatar` | Military (`FMC_EffectNinjaLevel` clip, not the ring) |
| 10 NewActiveList, 11 ActiveListThird | `TWindowNewActiveList` / `...Third` | the event row and More Events |
| 777 Others | `TWindowMap.ShowEffectNotificationCopy(TYPE_Map_Friend)` | Friend button |
| 7, 8, 9, 12 | none (lookupswitch default) | ignored |

**Drawing.** Each window owns a `Components.Shortcuts::TUIShortcut`. `SetIsEffectByIndex(show, i)` sets
`FIsEffects[i]` and makes the overlay bitmap `FLayerEffects[i]` visible; every frame
`LogicsPerform_UpdataEffects` swaps that bitmap to the current frame of the animation
`CONST_LOBBY.RESOURCESID_Textures_ShortcutEffect` (the pulsing golden ring; `FSpecialEffects` is a
second animation used only for 1st Top-Up). The bottom bar adds a `TEffectBaseGlow` glow filter
(colour 0xF2CA4D) in `TWindowFunction.OpenButtonEffect`.

**Top row vs Functions panel** (`TWindowActivity.ShowEffectNotification`): types 0-9 are the top-row
buttons; for a type > `CONST_SHORTCUTS.TARGET_Index` (9) the flag goes to
`TWindowActivitySecondary` (the Functions panel, button index = type − 10), and then the **Functions
button itself (type 0, `TYPE_Activity_More`) is set to `CheckTypeMore()`** = any `FIsEffects[10..]`
true **whose panel button is visible**. So a lit sub-entry that this character can't see (e.g.
Taboo, which needs a reincarnation) does not light Functions.

**Rules that matter for a reader of the data:**
- State is last-write-wins per (position, type). Nothing expires; a ring changes only when some
  handler calls the switch again.
- `TWindowActivity.ProcessorShortcutShowEffect` drops a notification while `FIsEffects` is empty
  (before the window's UI is built), and `Resources_UIDispatch` resets every flag to false when it is
  built. The login push below arrives before `SC_Enter_Town`; that it survives is **unverified from
  code**, but consistent with Keshav seeing Treasure Map lit today (only the login push lit it).
- Clicking a top-row icon does **not** clear its ring. Pressing a bottom-bar button does
  (`TWindowFunction.BtnOnDown` → false, client-only, no message).

## 2. The data behind each ring

### 2a. The server's own push: `SC_COMMON_ChangeStatusRet` (id 18377472)

Handler `TProcessorLobby.PacketPerform_ProcessorCommon`, registered with
`RegisterRange(SC_COMMON_Base 18377472, SC_COMMON_End 18377727)` (every id in that range is read the
same way; only 18377472 has a name in `data/packet_ids.json`).

```
[i16 n] x ( [u32 position] [u32 type] [i32 status] )      status 1 = ring on, anything else = off
```

There is no client request for it (`CS_COMMON_Base` has no members): it is a server push. Today it
came once, at login (11:40:26, seq 41, 52 B). It is the **only** source for icons with no client-side
rule (Arena, Realms, Transform, Ninja Club, Mall, Lost Tower, Trial, Ninja Clash...). Whether the
server also pushes it mid-session (daily reset, event start) is unverified.

### 2b. Rules the client computes itself (each feature's processor → the switch)

Wiring is in `TProcessorLobby.ConstructProcessorsWindows/Plate/LogicModule` (53 callbacks, listed
complete). Base classes call it via `ProcessorOnCheckIconStatus(pos, type, flag)`.
Position 2 unless noted.

| type | icon (in-game) | messages | ring on when | client method |
|---|---|---|---|---|
| 0 | **Functions** | (derived) | any visible panel entry is lit | `TWindowActivity.CheckTypeMore` |
| 3 | **Check In** | `SC_Sign_Load`; `SC_Sign_Commit` turns it off | today's bit of the signed-days mask is 0 | `TProcessorDailySign.PacketPerform_SC_SignLoad` |
| 5 | **Treasure Map** | `SC_TreasureMap_StartRet` / `FastRet` only | not hunting and hunts used < 5 (`TConfigValue 60150014` = 5) | `TTreasureMapData.CheckStatus` |
| 8 | **Daily Task** | `SC_DailyTask_InfoRet`, `FinishCountRet` (on), `TaskRet` (off) | accepted task's progress == its `KillTime` (`daily_tasks.json` need); else the server flag `icon_lit` | `TProcessorDailyQuest.PerformPacket_SC_DailyTask_*` |
| 9 | **Activity** | `SC_Organization_ActivityStatusRet` / `ChangeActivityRet` | any org activity (Konoha Defense 2, Conquest 4, clan beasts 5-7, Rebels 8) is Join (1) or Open (2) | `TProcessorDailyActivity.SetActivityStatus` / `GetDailyActivity` |
| 1, 2, 4, 6, 7 | Arena, Realms, Transform, Ninja Club, Mall | — | **server push only** (no client rule) | — |
| 10 | Road to Hokage | `SC_NarutoRoad_LoadTaskRet` | the shown task's status == 2 with its reward unclaimed (VIP-gated tiers excluded) | `TNarutoRoadMission.HasRewardCanGet` |
| 12 | Top Kages | `SC_SevenKing` Fight/Respect replies only | `TSevenKingData.CheckStatus` (not read further) | — |
| 13 | Elite Match | `SC_CrossServerWar_EliteRecRet`, `EliteToastRet` | `toasts` (ToastTimes) == 0 | `TProcessorCrossServerWar.PlayEffectNewSign` |
| 15 / 16 | Senjutsu / **Mount Myoboku** | `SC_Magic_InitEnergyRet`, `InitStageRet`, `LevelupRet`, `EnergyResetNotify` | silver Senjutsu trainings used < 5 (`TConfigValue 60280001`); type 15 = used == 0 and a stage > 0 | `TMagicData.CheckStatus` |
| 18 | Daily Benefit | `SC_DailyWelfare_LoadInfo_Ret`, `SC_DailyGetBackRecordRet` | a daily tier unclaimed within the VIP limit, or a Retrieve item claimable; needs the window's update to run (unverified without opening) | `TProcessorDailyWelfare.CheckEffectSign` |
| 21 | Ramen Shop | `SC_Counter_CounterRet` key 6 | no ramen made today (key 6 == 0); computed in the Ramen window's `LogicsPerform` (unverified while closed) | `TProcessorWindowRamen.LogicsPerform` |
| 23 | Ninja Crusade | `SC_GroupBattlt_LeagueInfoNtf_Ret` | `pve_times` > 0 | `TProcessorGroupBattle.PerformPacket_SC_LeagueInfoNtf_Ret` |
| 24, 25, 26, 34, 37, 40, 33, 36, 35 | Lab, Six Paths, Samsara, Reincarnation Trial, Sage Heirloom, Dungeon, Bloodline, Awakening, Taboo | their own messages | daily tries left / reward unclaimed | (reincarnation-gated; hidden for this character) |
| 27 | Occult Techniques | `SC_NijiaMystic` CollectRecord/Reset replies only | `CheckStatus` (not read further) | — |
| 28 | Tournament | `SC_TopTeam_Icon_Ret`, `Left_Btl_Cnt_Ret`, `Sys_Open_Ret` | state == 2 (open) and rest > 0 | `TProcessorTopTeam.PerformPacket_SC_Icon_Ret` |
| 29 | **Help** (Sakura's Q&A) | `SC_NarutoHelper_Progress_Ret`, `Answer_Ret` | `has_question` != 0 | `TProcessorNarutoHelper.CheckIconEffect1` |
| 38 | **Eight Gates** | `S2C_Eight_Inner_Gates_*` replies only (window open) | Vigor ≥ next node's cost and level OK, or guide attempts left | `TEightDoorLogicData.CheckStatus` |
| 47 | Ninja World War | KingWar | `CheckSignUpEnable` | `TProcessorKingWar.ProcessorCheckEffect` |
| 53 | Global Arena (mapping unverified) | `SC_WorldMatch_UserInfo` | reward condition during the award period | `TProcessorWorldMatch.PerformPacket_SC_UserInfo` |
| 57 | Endless Trial | `SC_GlobalBoss` Rank_Ret | rank reward status == 0 | `TProcessorGlobalBoss.PerformPacket_SC_Rank_Ret` |

Bottom bar (position 1), avatar (6), map:

| button | messages | ring on when | method |
|---|---|---|---|
| **Mail** (type 7; mirrored to map Mail) | `SC_Mail_InitDataRep`, `MailRecNtf`, `DelMailRep`, `GetAttachmentRep` (marks read) | any inbox mail with read == 0. Opening a mail marks it read client-side (`CS_Mail_FirstReadMailReq` is outgoing, so the tap can't see it) | `TProcessorMail.CheckMailHasRead` |
| Organization (9) | `SC_Organization_ShowRet`, `NotifyUserRipeRet`, `PickUserFruitRet`... | picks left > 0 and a fruit with mature time 0 and level ≥ 5, guild level ≥ 5; or a donate flag from the donate window | `TBasicTreasureTree.HasMatureFruit`, `CheckOrganizationIconEffect` |
| Heros (0) | `SC_AddTitle_Ret` | a new title | `TProcessorTitle.PerformPacket_SC_AddTitle_Ret` |
| Avatar Military | `SC_MilitaryRank_MilitaryRankInfoRet` | credit ≥ next rank's need, or salary ready | `TProcessorProtagonist.CheckIfCanUpgrade` |
| Friend (map) | friend present/share messages | presents to collect | `TProcessorFriend.IsShowEffect` |

Not rings, but the same idea: the green links under the minimap ("Able to fortify", "Able to
challenge", "Free Practice") are `TWindowConstantly` text from cooldown messages.

## 3. What is lit right now (tap, login 11:40:26, read at 12:22)

Login push: `00 04 | 2,5,1 | 2,16,1 | 2,35,1 | 2,38,1` = Treasure Map, Mount Myoboku, Taboo, Eight Gates.

| ring | lit? | why |
|---|---|---|
| **Daily Task** | **on** since 11:54:53 | "Refine Ninja Tool" 3/3 (`FinishCountRet` progress 3 == need 3), not handed in yet |
| **Functions** | **on** | panel entries Mount Myoboku (16), Help (29), Eight Gates (38) are lit and visible. Taboo (35) is lit but hidden |
| Functions → Mount Myoboku | on | login push; silver trainings used 0 of 5 |
| Functions → Help | on | `SC_NarutoHelper_Progress_Ret`: answer level 95, has_question 1; no `Answer_Ret` since |
| Functions → Eight Gates | on | login push; no Eight Gates message since |
| **Mail** (bottom bar + map) | **on** | 2 unread "Treasure Tree fruit reward" mails (12:02:08, 12:02:11), each with an attachment. The decoder lines up byte for byte (836/840, 128/132 B) |
| **Treasure Map** | **off since 12:07:40** | lit by the login push (2 of 5 hunts used); the bot started hunt 3 (`StartRet`), and `CheckStatus` is false while hunting. It stays off until the next login even after the hunt ends, though 2 free hunts remain |
| Check In | off | signed-days mask 0x01F80000: days 20-25 signed |
| Activity | off | all org activities status 0 |
| Elite Match, Tournament, Crusade, Ramen, Daily Benefit, Road to Hokage | off | toasts 1; Tournament state 3 (opens 12:30); pve_times 0; ramen key 6 = 3; tiers 1-2 received, tier 3 needs VIP 3 (`TConfigValue 60300013`); task status 1 |
| Organization, Military | off (Military: probably) | fruits level 1; credit 29,449 vs 30,000 for Jonin·Secret (exact threshold computed in `FlushMilitaryData`, unverified) |
| Arena, Realms, Ninja Club, Mall | off | not in today's push |

A read-only screenshot at 12:22 showed the bot in a fight, so the rings weren't visible to compare.

## 4. Actions behind the rings, and cost

| ring | action | free? |
|---|---|---|
| Daily Task | open Daily Task, select the task, **Finish** (op 3). Never "Finish Now" (gold) | free |
| Mail | Mail → Select All → Receive (`modules/mail.py`) | free |
| Help | Help → Sakura's Q&A (`modules/quiz.py`); answers pay silver | free |
| Mount Myoboku | Senjutsu → Silver Training (5 a day). **Locked until Wood Stone stage 1 is cleared** (`modules/myoboku.py`), and the rule doesn't check the lock, so this ring points at nothing usable yet | spends silver |
| Eight Gates | open the next node with Vigor; or guide attempts (Gentle Guide costs silver). Never Double / 100% Double (gold), never buying attempts | silver/vigor |
| Treasure Map | Treasure Hunt → Start (silver refresh optional); never Robbery / gold refresh | free |
| Check In | sign today | free |
| Activity | join the open clan activity | free |
| Tournament, Crusade, Elite Match (toast), Ramen, Road to Hokage, Daily Benefit (free tier, Retrieve All), guild fruit, Military promote/salary | the module of the same name | free (Daily Benefit's Supreme Retrieve costs gold) |

**Ignore (paid only):** Mall (top row 7); Recharge, 1st Top-Up, Recharge Rebates (ActiveList 0-2).
`TProcessorFirstRecharge.PlayEffectFirstRecharge` turns 1st Top-Up's *special* ring on whenever VIP
is 0, so it is always on for an F2P account. Also VIP Shop, VIP Free Buy, Consume/Recharge Rank,
Dice, Frog Wallet, Ten Tail, Seventh Evening, Day Recharge Gift, Kaguya Power (500-gold pass; its
trial ended 10-25 00:00). Free event-row rings: Online Pack (`TProcessorGiftBag`, on when its
timer runs out), and the free parts listed in `docs/menus.md`.

## 5. Decoders to add (all big-endian, read from the front)

```python
"SC_COMMON_ChangeStatusRet": lambda r: {"rings": [dict(position=r.u32(), type=r.u32(), on=r.i32() == 1)
                                                  for _ in range(r.i16())]},
"SC_NarutoHelper_Progress_Ret": lambda r: (lambda e: _error_or(e) if e else
                                           dict(answer_level=r.u32(), has_question=bool(r.u32())))(r.u32()),
"SC_Sign_Load": # [u32 error][u32 month 0-11][u32 mask: bit d-1 = day d signed][u32 redeem points]
                # [u32 reward id][u32 total days][u32 server start]; ring = not (mask >> (today-1)) & 1
"SC_Magic_InitEnergyRet": # [i16 n] x [u32 id][u32][u32], then [u32 silver_trainings_used]
"SC_Magic_InitStageRet": lambda r: {"stage": r.u32()},
"SC_TopTeam_Icon_Ret": lambda r: {"state": r.u32()},                  # 2 = open
"SC_GroupBattlt_LeagueInfoNtf_Ret": # [i16 pvp_times][i16 pve_times][u32 honor] + levels
"SC_Enter_TreasureMap": # [u32 error][u8 hunts_used][u8 refreshes_used][u32 quality][u8 hunting][u8 robberies] + heroes, reports
"SC_DailyWelfare_LoadInfo_Ret": # [u32 error][u32 world_level][u16 n] x [u32 tier 1-3][i32 status: 1 received, 0 claimable if VIP allows]
```

Mail is already decoded in `modules/mail.py` (`inbox`, `new_mail`); unread = `read` false.
`SC_DailyTask_*`, `SC_Organization_ActivityStatusRet`, `SC_CrossServerWar_EliteRecRet` (`toasts`),
`SC_Counter_CounterRet`, `SC_MilitaryRank_MilitaryRankInfoRet` and `SC_Organization_ShowRet` exist.

A `statehook.rings()` could replay the client: start all-off at the latest login, apply each
`SC_COMMON_ChangeStatusRet` entry and the rules of §2b in arrival order (last write wins per
(position, type)), then derive Functions as the OR of lit panel types this character can see (the 33
in `docs/menus.md`). Better still for the bot: compute "is there a free action" from the same data
directly, because the ring lags (Treasure Map above) or over-promises (Mount Myoboku).

## Unverified

- Whether the server sends `SC_COMMON_ChangeStatusRet` after login, and its rule for each type.
- That the login push lands after the shortcut UI is built (consistent with what Keshav saw today).
- Exact Functions-panel type ↔ name for types 43-59 (the game's name list stops at 42; names come from `docs/menus.md` order).
- Daily Benefit and Ramen rules run inside their windows' update code, so they may not refresh until those windows exist.
- Military threshold and Road to Hokage tiers other than the shown task.

Scratch analysis scripts (not committed): `rings/` (`hub.py`/`hubcalls.py`: the wiring and every call site; `typeuses.py`; `mailnow.py`; `tapdec.py`).
