# Occult Techniques (Functions → "Occult Techniques", Lv.90): how it works, and how to automate the free part

Offline research, 2026-10-26, from the client code (`%TEMP%\nwswf\TApplication.swf`, via `abcfile.py classes / dis /
xref`) and the game database (`01000000.bin`, decompressed; tables `TOccultEffect` = VO `TNijiaMystic`,
`TOccultCollect` = VO `TMysticCollect`, `TConfigValue` 605001xx, `TSystemLanguage`), plus read-only tap reads
(`state.latest`, `statehook.messages`; nothing sent, nothing drained) at 04:26-04:56. Packet ids are in
`data/packet_ids.json`; payloads are big-endian. The login message `SC_NijiaMystic_InitRet` was checked byte for byte
against the layout below; **every other reply layout is from the client code only: check it on the first live capture.**

**Already automated (by clicks):** `modules/gatherspirits.py` (commit 6f2669f, 10-21) does the free daily part by OCR:
Harvest, free Reset while "Free Resets Today" reads ≥ 1 (≤ 3 a day), then Activate/Practice cards it can afford. Its
state file says 10-25: 4 harvests, 3 resets, done. So "no module covers it" is not right; what is new here is the
server side (packets, the ring rule, costs), which can replace the module's OCR guards with server confirmations (§9).

| | |
|---|---|
| Opens from | Functions panel, label **"Occult Techniques"** (config 60130041 `[2,27,2,90,"Occult Techniques"]`: group 2, type 27, Lv.90) |
| What it is | 8 **Occult Techniques** (Fire, Wind, Water, Metal, Shadow, Earth, Thunder, Wood), each levelled with its own **Elemental Spirit**; one is equipped and fires **after the main ninja attacks** (a 2-round buff on him or a debuff on enemies) |
| Free | the daily deal of 8 spirit orbs; **Harvest** (any time orbs are on the ring); **3 Resets a day**; Activate / Practice (spend spirits only); equip / unequip |
| Silver | **Training** = 100,000 silver a press, **no dialog** (optional, Keshav's call; §8) |
| Gold / coupons (never) | Reset after the 3rd (20, 20, 40 … 1,000), **Fine Training** 100, **Epic Training** 500. Each has a dialog with a "don't remind" box; once ticked, it is sent with **no dialog**. The paid-Reset dialog doesn't even say "Gold" |
| Ring (Functions → type 27) | free Resets left today: `FlushTimes < 3` (§4) |
| Worth it | the free part yes (a few clicks, already running); the effect is small (§7) |

## 1. Opening

- Config `UNLOCK_NijiaMystic` = **60130041** `[2,27,2,90,"Occult Techniques"]`; `CONST_SHORTCUTS.TYPE_Activity_NijiaMystic`
  = 27 (position 2, the Functions panel). `TConfigValue 60500107` = 90 is probably the same unlock level.
- A click runs `TProcessorLobby.ProcessorsShortcutsOnActivityNijiaMystic` (m2606) →
  `ProcessorWindowsSwitch(FProcessorWindowNijiaMystic)`. The Tactical Deployment window has a shortcut too
  (`TProcessorTacticalDeployment.OnMysticBtnClick` → the same type 27).
- Package `Processors.Game.Lobby.NijiaMystic`:
  - `TProcessorNijiaMystic` (m16739–m16760): the window processor and every reply handler;
  - `TProcessorWindowNijiaMystic` (m34766–m34782): the **practice view** (title "Occult Techniques");
  - `TProcessorWindowNijiaMysticCollect` (m34789–m34817): the **Gather Spirits view**;
  - `Components::TProcessorMysticItem` (m49022–m49043): one technique card;
  - data: `Logics.NijiaMystic::TNijiaMysticData` (global `SLogicsCore.NijiaMysticData`), strings
    `STRING_NIJIAMYSTIC`, constants `CONST_NIJIAMYSTIC`.
- **Opening sends nothing.** `Mount` only redraws from data the client already holds. The data comes from
  `CS_NijiaMystic_InitReq`, sent at **every login** by `TProcessorAccount.NijiaMysticInitReq` (m13658, in
  `ConstructRequestRoutines`), so `SC_NijiaMystic_InitRet` is in the tap after each reload.
- The first open of a game load builds both views (`ResourcesPerform_UIDispatch` → `SetScene`), showing the
  practice view. "Acquire Material" / "Go to Practice" switch views client-side (no packet); the module notes the
  window reopens in the view it was closed in.

## 2. What it is, and what it gives

Help texts (`TSystemLanguage` 70170072 "MISHU1", 70170073 "MISHU2"), in summary:
- A technique "is triggered after the character attacks". **One** can be equipped. "The effects … cannot be stacked
  with those of the same type of skills."
- "Each kind of occult technique can be practiced to Lv.20" (the table has rows to Lv.30; see §10). Unlocking or
  upgrading spends that technique's Elemental Spirit. **Universe Spirits** can stand in for any element.
- Spirits come only from **Gather Spirits**: 8 elements on a ring, each Lv.1–10. Harvesting gives **5 points per level**
  (Lv.1 = 5, Lv.10 = 50). Training changes the levels; "the higher the level, the better chance it will have of being
  blasted"; a blasted element drops back to Lv.1. "3 free attempts to reset Gather Spirits every day." Fine Training
  = all 8 to Lv.10; Epic Training = all 8 become Universe Lv.10.

**`TOccultEffect`** (offset 17412538, 248 rows = 8 techniques × Lv.0–30): `[u32 id][S Name][u32 Lv][u32 Key]
[u32 ConsumeOccultPoint][S ConsumeExtra json][S Propsname][S Desc]`. id = (Key+1)×1,000,000 + Lv. A row's
`ConsumeOccultPoint` is the cost of the **next** step from that level (Lv.0 row = the activation cost).
`ConsumeExtra` is `[]` in every row (no item cost).

| Key | Technique | Spirit used | Effect per level (Lv.1 → Lv.20) |
|---|---|---|---|
| 0 | OT Fire | Fire | self attack +2% (→ +40%), 2 rounds |
| 1 | OT Wind | Wind | self speed +2% (→ +40%), 2 rounds |
| 2 | OT Water | Water | enemies' defense −1% (→ −20%), 2 rounds |
| 3 | OT Mental (art: "Metal") | Metal ("Mental Spirit" in the client strings) | enemies' avoid injury −1% (→ −20%), 2 rounds |
| 4 | OT Shadow | Shadow | enemies' Fury −2 (→ −40) |
| 5 | OT Earth | Earth | self avoid injury +0.5% (→ +10%), 2 rounds |
| 6 | OT Thunder | Thunder | self **damage rate +3%** (→ +60%), 2 rounds |
| 7 | OT Wood | Wood | self defense +2% (→ +40%), 2 rounds |

"Self" is the main ninja: every row says "after the main ninja attacks". These are battle-time triggers, not
permanent attributes; whether they count in Battle Points is unknown.

Cost per step (same for all 8): activate 100; Lv.1→2 1,000; 2→3 1,000; 3→4 2,000; 4→5 4,000; then +2,000 a step to
19→20 = 34,000; 20→30 = 36,000 each. **Cumulative: Lv.2 = 1,100, Lv.5 = 8,100, Lv.10 = 58,100, Lv.20 = 308,100,
Lv.30 = 668,100 points** of that technique's spirit.

**`TOccultCollect`** (offset 17446379, 90 rows): `[u32 id][S Name][u32 CollectLv][u32 CollectKey]`, the orbs.
id = prefix×1,000,000 + level, prefix 1–8 = Fire … Wood, **9 = Universe**; `CollectKey` = the spirit index it fills
(1 Fire … 8 Wood, **0 Universe**), e.g. 8000005 = "Wood Spirit Collection Level 5".

**Spirit index order** (the 9-value lists in every reply, and the window's list):
0 Universe, 1 Fire, 2 Wind, 3 Water, 4 Metal, 5 Shadow, 6 Earth, 7 Thunder, 8 Wood. Technique key k uses index k+1.

**Config** (`TConfigValue`):
- **60500101** `MYSTIC_ResetCost` = `[0,0,0,20,20,40,40,60,60,80,80,100,100,200,200,200,200,400,400,400,400,800,800,800,1000]`:
  the price of the Nth Reset today (the last value repeats). **3 zeros = 3 free resets.**
- **60500102** `MYSTIC_MakeCost` = 100000 (silver, Training).
- **60500103** `MYSTIC_AdvMakeCost` = 100 (gold, Fine Training). **60500104** `MYSTIC_MaxMakeCost` = 500 (gold, Epic).
- 60500105 = `{"fire":1500,"wind":1100,"water":1500,"gold":1100,"shadow":900,"earth":1300,"thunder":900,"wood":1300,"general":400}`
  (sums to 10,000): not read by the client; probably the odds of each element per orb ("gold" = metal, "general" =
  Universe, 4%). 60500106 = −1 (unknown; maybe "no Training cap").

**Pajeet now** (`SC_NijiaMystic_InitRet`, login 10-26 04:26:11, decoded below): all 8 techniques **Lv.1**
(next Practice 1,000 each); equipped: **OT Wind Lv.1** (2000001); spirits Universe 115, Fire 445, Wind 345, Water 540,
Metal 375, Shadow 285, Earth 495, Thunder 180, Wood 470; today's deal Wood 2, Metal 2, Metal 4, Wood 5, Water 2,
Wind 2, Water 2, Wood 3 (worth 110 points); 0 resets and 0 "collects" used. On 10-20 (screenshot
`shots/map/fn_occult/0-main.png`, Lv.93) everything was Lv.0 with 0 spirits.

## 3. Every button, and what it costs

**Practice view** (`TProcessorWindowNijiaMystic`, the first view):

| Element | What it does | Sends | Cost / dialog |
|---|---|---|---|
| left list "Current Elemental Spirits" (`BTN_Material0..8`) | the 9 spirit counts | — | — |
| 8 cards (`MC_Mystic0..7`): icon click | **equip** that technique (`OnEquipMystic`) | `CS_NijiaMystic_InstallReq [id]` | free, no dialog |
| the big icon at the top (`MC_SelectMystic`) | **unequip** (`OnUnEquipMystic`; only when one is equipped) | `InstallReq [0]` | free |
| card button **"Activate"** (Lv.0) / **"Practice"** (Lv.≥1) / **"Level Limit"** (no next row) | `OnUpgradeMystic(index)` | `CS_NijiaMystic_UpgradeReq [current id]` | spirits only (the number on the card). **No dialog, no client check of the spirit count**; "Level Limit" still sends (server refuses). Hover tip: "Activation Cost:\nFire Spirit*100" / "Practice Cost:\n…*1000" |
| "Acquire Material" (`BTN_GotoCollect`) | to the Gather Spirits view | — | — |
| `?` (hover), `X` | help tip; close | — | — |

**Gather Spirits view** (`TProcessorWindowNijiaMysticCollect`): a ring of 8 orbs (`BTN_Mystic0..7`, "Lv.N" under
each; empty slots are hidden), the 9 counts, and "Free Resets Today N" (`TF_ResetCount` = max(3 − FlushTimes, 0)).

| Button | Shown when | Sends | Cost / dialog |
|---|---|---|---|
| **"Harvest"** (`BTN_Collect`, `OnCollectClick`) | any orb is on the ring | `CS_NijiaMystic_CollectReq` (empty) | **free**, no dialog. Toast "Rewards: … Spirit*N" |
| **"Reset"** (`BTN_Reset`, `OnResetClick`) | no orb on the ring | `CS_NijiaMystic_CollectResetReq` (empty) | price = 60500101[min(FlushTimes, 24)]. **0 → sent at once.** Else the client checks gold + coupons ≥ price, then the dialog **"Spend %0 to reset Gather Spirit"** (70270058, CONSUME_STRING_058: the number only, **no "Gold"**) with a "don't remind" box; **ticked → sent with no dialog** |
| **"Training"** (`BTN_Make`, `OnMakeMateriaClick`) | always | `CS_NijiaMystic_MakeReq [1]` | **100,000 silver, no dialog** (hover "Spend 100000 Silver"). Client refuses: an empty slot ("Training unavailable"), all 8 at Lv.10 ("Trained to the level limit"), silver < 100k |
| **"Fine Training"** (`BTN_AdvMake`) | always | `MakeReq [2]` | **100 gold or coupons**: the client checks gold + coupons; dialog "Spend %0 Gold to have a Fine Training" (70270056) with "don't remind"; **ticked → no dialog** |
| **"Epic Training"** (`BTN_MaxMake`) | always | `MakeReq [3]` | **500 gold or coupons**: "Spend %0 Gold to have an Epic Training" (70270057), same box |
| "Go to Practice" (`BTN_GotoUpgrade`) | always | — | — |

- The three "don't remind" boxes are `TUIWindowConfirmation`s made with `SetCheckBox(true)` in `InitResource`, i.e.
  once per game load; whether a tick survives a reload is unverified (the client keeps it on the instance).
- Coupons: every gold path compares against **gold + coupons** (`CreditGold + CreditGiftCertificate`), and the server
  has 796 "Not enough Gold or Coupons", so it would take coupons. Keshav's coupons are only for the Daily Task Double
  Reward: never press any of them.
- **The Reset request carries no price.** The server charges by its own count of today's resets, so a Reset sent
  while the client believes a free one is left (stale data, §4) gets no dialog at all and is charged if the server's
  count is already 3. Only server-confirmed counts may gate a Reset.

## 4. Daily limits, resets, and the attention ring

- **Daily deal:** at the server day start (00:00 US Eastern) the ring is refilled with 8 new orbs, free. Seen:
  10-25 ended harvested (module: 4 harvests, 3 resets), yet the 10-26 04:26 login showed 8 orbs (Lv.2–5), 0 resets
  used. `SC_NijiaMystic_FlushNotify` arrived at 00:00:07.
- **Resets:** 3 free a day, then the 60500101 prices. Counter = `FlushTimes` (zeroed at the day start).
  A Reset needs an empty ring (server 794 "Please reset it after you collect the Spirit Bead").
- **So the free maximum is 4 harvests a day** (the daily deal + 3 resets). Harvest has no client limit; `CollectTimes`
  (also sent, never read by the client; 0 at 04:26 today) may be today's harvest count.
- Training and Practice: no daily counter in the client (only silver / spirits).

**Ring (`TNijiaMysticData.CheckStatus`, m7453):** count the zeros in `TConfigValue 60500101` (3) and return
`FlushTimes < 3`, i.e. **"a free Reset is left today"**. The client re-evaluates it (`ProcessorOnCheckIconStatus(2, 27, …)`)
only on `SC_NijiaMystic_CollectRecordRet` and `SC_NijiaMystic_CollectResetRet`, **not** on `InitRet`. At login the
ring comes from the server's `SC_COMMON_ChangeStatusRet` (10-26 04:26:10: `2,27,1`, with 35 and 36).

What that means for a bot:
- The ring goes **off at the 3rd free Reset's reply although that deal's Harvest is still pending and free**.
- It ignores affordable Activate/Practice.
- After midnight it is only refreshed if the window was built in this game load (below).
- **"Something free to do" from server data instead:** (a) any orb slot ≠ 0 → Harvest; (b) no orb and
  `resets_today < 3` → free Reset; (c) any technique k whose next row exists and `spirits[k+1] ≥ cost` → Practice.

**Stale data after midnight.** On `FlushNotify` the client sends `CS_NijiaMystic_CollectRecordReq` only if the window
has been built in this game load (`FIsResourcesLoadCompleted`); opening the window later sends nothing. So without a
reload, a window first opened after midnight shows yesterday's orbs and reset count. Trust only an `InitRet` /
`CollectRecordRet` received since today's 00:00 ET (`state.latest(name, today=True)`).

## 5. Packets

Requests (each only the fields shown):

| Request | Payload | Sent by |
|---|---|---|
| CS_NijiaMystic_InitReq 25252864 | (empty) | login (`TProcessorAccount.NijiaMysticInitReq`) |
| CS_NijiaMystic_EffectRecordReq 25252865 | ? | **never sent by the client** |
| CS_NijiaMystic_UpgradeReq 25252866 | `[u32 technique id]`: the **current** id, e.g. 1000000 = activate Fire, 1000001 = Fire Lv.1→2 | card button |
| CS_NijiaMystic_InstallReq 25252867 | `[u32 technique id]`, 0 = unequip | card icon / top icon |
| CS_NijiaMystic_CollectRecordReq 25252881 | (empty), read-only | only `PerformPacket_SC_FlushNotify` |
| CS_NijiaMystic_MakeReq 25252882 | `[u32 type]` 1 Training (silver) / 2 Fine (gold) / 3 Epic (gold) | the three Training buttons |
| CS_NijiaMystic_CollectResetReq 25252883 | (empty) | Reset (`SureResetOk`) |
| CS_NijiaMystic_CollectReq 25252884 | (empty) | Harvest |

Replies (`TProcessorNijiaMystic.PerformPacket_*`; `[i16 n] n×` = a count then n values; ✔ = needs the window built,
§6):

| Reply | Layout | |
|---|---|---|
| SC_NijiaMystic_InitRet 18371584 | **no error field.** `[i16 n=9] n×[u32 spirits]` `[i16 n=8] n×[u32 technique id]` `[u32 equipped id]` `[i16 n=8] n×[u32 orb id, 0 = empty]` `[u32 FlushTimes]` `[u32 CollectTimes]`. **Verified 10-26 04:26:** 118 B of fields + 2 B padding | safe |
| SC_NijiaMystic_EffectRecordRet 18371585 | no error: `[i16]×[u32 spirits]` `[i16]×[u32 technique id]` `[u32 equipped id]`. A server push (no client request); trigger unknown | safe |
| SC_NijiaMystic_UpgradeRet 18371586 | `[u32 err]` then `[u32 new technique id][i16 n=9] n×[u32 spirits]`. The client stores the id under its key and, if that key is the equipped one, moves the equipped id along | ✔ |
| SC_NijiaMystic_InstallRet 18371587 | `[u32 err][u32 equipped id]` | ✔ |
| SC_NijiaMystic_CollectRecordRet 18371601 | no error: `[i16 n=8] n×[u32 orb id]` `[u32 FlushTimes]` `[u32 CollectTimes]`; then the ring rule | safe |
| SC_NijiaMystic_MakeRet 18371602 | `[u32 err][u32 ? (unread)][i16 n=8] n×[u32 orb id][i16 m] m×[u32 blasted slot 0-7]`. Blasts animate toward slots i±1 | ✔ |
| SC_NijiaMystic_CollectResetRet 18371603 | `[u32 err][i16 n=8] n×[u32 orb id]`. The client adds 1 to FlushTimes itself, then the ring rule | ✔ |
| SC_NijiaMystic_CollectRet 18371604 (handler `PerformPacket_SC_CollectTask`) | `[u32 err][i16 n=9] n×[u32 spirits]` (new totals); the client empties all 8 slots | ✔ |
| SC_NijiaMystic_FlushNotify 18371605 | (empty; 4 B padding seen 10-26 00:00:07). The day reset | safe |

**Server error codes** (`data/error_codes.json`). 791–805 sit right after the Samsara/Six-Path block (786–790), and
their texts fit this feature; the mapping is probable, not confirmed:

| Code | Text | Probably |
|---|---|---|
| 791 | "Illegal Operation! Incorrect training type" | MakeReq type not 1-3 |
| 792 | "Inactive state" | feature/technique not open (e.g. equipping a Lv.0 one) |
| 793 | "Some or all of the grids are empty" | Training with an empty slot |
| 794 | "Illegal Operation! Please reset it after you collect the Spirit Bead" | Reset with orbs on the ring |
| 795 | "Illegal Operation! No Spirit Beads can be collected" | Harvest with an empty ring |
| 796 | "Not enough Gold or Coupons" | a paid Reset / Fine / Epic. **Seeing it means a paid path was sent** |
| 797, 798 | "Not enough Silver" | Training |
| 799, 803 | "Incorrect Occult Effect (Key) configuration" | bad technique id |
| 800 | "Level is too low" | unlock level or a level-gated technique step |
| 801 | "Incorrect Effect ID" | Upgrade/Install of an id that isn't ours |
| 802 | "Level cap reached" | Practice at the top level |
| 804 | "Not enough points" | Activate/Practice without the spirits |
| 805 | "Attempt limit reached" | some daily cap (Training or Harvest?) |

## 6. Senders a bot could call, and the window guard

**Every action reply needs the window built.** `UpgradeRet`, `InstallRet`, `MakeRet`, `CollectResetRet` and
`CollectRet` call `UpdataUI` unconditionally, which reads `FScene[...]` / `FTF_ResetCount` of the two views; those are
null until the first open of the game load (`ResourcesPerform_UIDispatch` → `SetScene`). The data is stored first,
then the handler throws. `InitRet`, `EffectRecordRet` and `CollectRecordRet` are guarded by `FIsResourcesLoadCompleted`
and are safe at any time. So: open Functions → Occult Techniques once per game load before any direct send (the same
guard as `nwFortify`).

Client methods with plain arguments (none is on the processor itself):

| Method | Plain args? | Safe to expose? |
|---|---|---|
| `TProcessorAccount.NijiaMysticInitReq()` | yes | read-only (InitReq); reply safe |
| `TProcessorWindowNijiaMystic.OnUpgradeMystic(null, index 0-7)` | yes | sends `[MysticIdVect[index]]` with **no checks**; spirits only. On a window object, not a processor |
| `TProcessorWindowNijiaMystic.OnEquipMystic(null, index)` / `OnUnEquipMystic(null)` | yes | free |
| `TProcessorWindowNijiaMysticCollect.OnCollectClick(null)` | yes | free; works before the build but its reply throws |
| `….OnMakeMateriaClick(null)` | yes | Training, silver; throws before the build (`FNijiaMysticCollectBins` is set in `InitResource`) |
| `….SureResetOk(null)` | yes | **never**: sends a Reset with no price check |
| `….OnResetClick(null)` | yes | **never**: pays when "don't remind" is ticked; throws before the build (`FResetCostVect`) |
| `….SureAdvMakeMateriaOk` / `SureMaxMakeMateriaOk` / `OnAdv…` / `OnMax…` | yes | **never** (gold) |
| `TProcessorNijiaMystic.PerformPacket_SC_FlushNotify(null)` | yes (packet unread) | read-only CollectRecordReq, but only once the window is built |

`statehook.SENDERS` registers callbacks on processor classes, so the clean route is new wrapper methods on
`TProcessorNijiaMystic` (its own `PacketRegisterRoutines`, m16743), in the style of `nwFortify` (return 4 = not built,
using the same `FIsResourcesLoadCompleted` multiname). **Not implemented; a proposal:**

| Callback | New method | Body | `direct.py` arg check | Python checks before |
|---|---|---|---|---|
| `__nwOccultRecord` | `nwOccultRecord()` | CollectRecordReq (no build check needed; the reply is safe) | none | — |
| `__nwOccultHarvest` | `nwOccultHarvest()` | 4 if not built; 1 if all 8 `RefreshMaterialVect` are 0; else `FProcessorWindowNijiaMysticCollect.OnCollectClick(null)` | none | server orbs ≠ 0 |
| `__nwOccultReset` | `nwOccultReset()` | 4; 1 if any orb; **3 if `60500101[min(FlushTimes, n−1)] ≠ 0`**; else send CollectResetReq directly (never via `OnResetClick`) | none | **server `resets_today < 3`**; gold/coupons unchanged after |
| `__nwOccultTrain` | `nwOccultTrain()` | 4; else `OnMakeMateriaClick(null)` (**type 1 only**; its own empty-slot/Lv.10/silver checks) | none | Keshav's silver policy (§8) |
| `__nwOccultUpgrade` | `nwOccultUpgrade(key:uint)` | 4; 1 if key > 7; else `FProcessorWindowNijiaMystic.OnUpgradeMystic(null, key)` (the id comes from the client's data, not Python) | `0 ≤ key ≤ 7` | next row exists; `spirits[key+1] ≥ cost` |
| `__nwOccultInstall` | `nwOccultInstall(key:uint)` | 4; 1 if that id's level is 0; else `OnEquipMystic(null, key)` | `0 ≤ key ≤ 7` | Keshav's choice of technique |

Clicks work just as well (the module already clicks); the gain is mostly in confirming by reply (§9).

## 7. Materials, and worth it?

- **Materials:** the 9 Elemental Spirits are server-side counts, **not bag items** (`InitRet`). The only source is
  Gather Spirits. The bag item **Universe Spirit 14107118** ("It can replace any material for the Occult Techniques
  upgrade", usable, can't be sold) exists, but no table lists a source and Pajeet has none; how it is used is
  unknown (`EffectRecordRet` may be its reply). Training costs silver: 2.87 billion now.
- **Income, measured roughly:** from 0 on 10-20 to 3,250 held + 800 spent on the 8 activations by 10-26 = about
  4,050 points in 5 days of the module, **≈ 800 points a day across all nine**, ≈ 70–120 a day per element (if
  60500105 is the deal odds: Fire/Water 15%, Earth/Wood 13%, Wind/Metal 11%, Shadow/Thunder 9%, Universe 4%).
- **Progress at that rate:** each technique's Lv.1→2 (1,000) takes ~1–2 weeks from now (Fire 445, Water 540…);
  Lv.5 (8,100 total) ~2–3 months; Lv.10 (58,100) years. The help's Lv.20 (308,100) is out of reach F2P.
- **Value:** small. One technique, main ninja only, 2 rounds after he attacks. The best per level for damage is
  Thunder (+3% damage rate a level); Wind (+2% speed) is what is equipped now. Which to equip is Keshav's call.
- **Verdict:** keep the free part (cheap; already running). Silver Training is the only lever that could multiply
  the income (§8); gold paths never.

## 8. Optional silver Training (Keshav's call)

- 100,000 silver a press, no dialog. 1,000 presses = 100M silver, 3.5% of today's 2.87B.
- What one press does is server-side and unknown offline: the help says levels change, higher levels blast more
  often, a blast resets to Lv.1, and the animation sends each blast's energy toward slots i±1 (perhaps feeding the
  neighbours). Harvest value is 5 × Σ levels, so a deal at Lv.10 everywhere is worth 400 vs ~110 today.
- **Measure first:** for a few deals, press Training up to N times (e.g. 10 = 1M silver) before the Harvest, and log
  each `MakeRet` (slot levels before → after, blasted indices) and silver from the wallet. Then pick a stop rule
  (e.g. harvest when Σ levels stops rising on average, or when an orb reaches Lv.10 and blasting it would lose more
  than the expected gain).
- Never Fine (100 gold) or Epic (500 gold).

## 9. Bot recipe (free part, confirmed by server replies)

`modules/gatherspirits.py` already does steps 2–4 by OCR. The changes below make each step depend on the server's
data and confirm it by the reply (either inside that module or in a packet-level rewrite).

**Server state (no window needed).** Rebuild it from the tap, in arrival order:
- `base` = the newest `SC_NijiaMystic_InitRet` / `SC_NijiaMystic_CollectRecordRet` **since today's 00:00 ET**.
- `resets_today` = base's `FlushTimes` + the `CollectResetRet` with err 0 after it (`statehook.messages(base_t, …)`).
- `orbs` = the newest of `InitRet` / `CollectRecordRet` / `CollectResetRet` / `MakeRet` (8 ids), or all 0 if a
  `CollectRet` with err 0 is newer.
- `spirits` = the newest of `InitRet` / `EffectRecordRet` / `UpgradeRet` / `CollectRet` (9 totals).
- `ids` = `InitRet` / `EffectRecordRet` + later `UpgradeRet` ids (put under key = id // 1,000,000 − 1).
- No fresh `base` (it's after midnight and the game hasn't reloaded): reload the game, or `__nwOccultRecord`, before
  doing anything. Never take "Free Resets Today" from a window opened on stale data.

**`ready()`** (cheap, every lap): any orb ≠ 0, or (no orbs and `resets_today < 3`), or any key k with a next row and
`spirits[k+1] ≥ cost(ids[k])`. Gold and coupon baselines from `statehook.wallet()`.

**Run:**
1. Functions → **Occult Techniques** (`ui.open_function`); this also builds the window for the replies.
   "Acquire Material" → Gather Spirits view.
2. **Harvest** if any orb (click "Harvest", or `__nwOccultHarvest`). Confirm: `SC_NijiaMystic_CollectRet` err 0
   within ~5 s; the totals rise by 5 × that orb's level per element (check the formula on the first run). 795 → the
   ring was already empty: re-read the state.
3. **Reset** only if no orb **and** `resets_today < 3` (server count) **and** the window's "Free Resets Today" ≥ 1.
   Confirm: `SC_NijiaMystic_CollectResetRet` err 0 with 8 non-zero orb ids; `resets_today += 1`. Then gold and
   coupons must be unchanged (`SC_Account_CharBaseInfoUpdate`). If they changed, or the reply is 796: stop the
   module for good and tell Keshav. 794 → harvest first.
4. Repeat 2–3. The day is done after the Harvest that follows the 3rd Reset (4 harvests).
5. "Go to Practice". For each key k (cheapest first, or Keshav's priority): if `ids[k]` has a next row and
   `spirits[k+1] ≥ cost`, press its card button (or `__nwOccultUpgrade(k)`). Confirm: `SC_NijiaMystic_UpgradeRet`
   err 0, new id = old id + 1, and `spirits[k+1]` dropped by exactly the cost (the reply carries all 9). 804 → not
   enough (stop that key), 802 → cap reached (stop that key), anything else → stop and log.
   Once: test whether Universe tops up (press when `spirits[k+1] < cost ≤ spirits[k+1] + spirits[0]`): 804 = no;
   err 0 = yes, and the reply shows which totals were used.
6. Equip only if Keshav picks a technique (`InstallRet` err 0 with that id).
7. Optional silver Training before step 2 (§8). Confirm `MakeRet` err 0 and silver −100,000 per press; stop on 797/798.
8. **Never:** Reset with `resets_today ≥ 3` or on a stale count; Fine Training; Epic Training; ticking any "don't
   remind" box; `SureResetOk` / `OnResetClick` as direct sends.

## 10. Not determined offline

- Server rules for Training: how levels change per press, blast odds by level, whether blasts feed the neighbours,
  any daily cap (805?), and the meaning of `MakeRet`'s second u32 and of 60500106 = −1.
- The deal's element odds (60500105 is the likely table) and level range of fresh orbs (10-26: Lv.2–5).
- Whether the server spends Universe Spirit automatically when a technique's own spirit is short.
- The real level cap: the help says Lv.20, the table goes to Lv.30; 800/802 may gate it by character level or RI.
- What `CollectTimes` counts, and whether Harvest has a cap.
- What triggers `SC_NijiaMystic_EffectRecordRet` (no client request); the use and source of the Universe Spirit item.
- The error-code mapping (791–805) and whether the server pushes `SC_COMMON_ChangeStatusRet` for type 27 mid-session.
- Whether the "don't remind" ticks persist across reloads.
- Whether the techniques count in Battle Points, and exactly which unit "self" is (the texts say the main ninja).
- Every reply layout except `InitRet` (checked live); check each on its first capture.

## 11. Statehook decoders worth adding (big-endian, read from the front)

```python
_OCC = lambda r: [r.u32() for _ in range(r.i16())]
"SC_NijiaMystic_InitRet": lambda r: dict(spirits=_OCC(r), ids=_OCC(r), equipped=r.u32(), orbs=_OCC(r),
                                         resets_today=r.u32(), collects=r.u32()),
"SC_NijiaMystic_EffectRecordRet": lambda r: dict(spirits=_OCC(r), ids=_OCC(r), equipped=r.u32()),
"SC_NijiaMystic_CollectRecordRet": lambda r: dict(orbs=_OCC(r), resets_today=r.u32(), collects=r.u32()),
"SC_NijiaMystic_UpgradeRet": lambda r: (lambda e: _error_or(e) if e else dict(id=r.u32(), spirits=_OCC(r)))(r.u32()),
"SC_NijiaMystic_InstallRet": lambda r: (lambda e: _error_or(e) if e else dict(equipped=r.u32()))(r.u32()),
"SC_NijiaMystic_MakeRet": lambda r: (lambda e: _error_or(e) if e else dict(unknown=r.u32(), orbs=_OCC(r),
                                                                           blasted=_OCC(r)))(r.u32()),
"SC_NijiaMystic_CollectResetRet": lambda r: (lambda e: _error_or(e) if e else dict(orbs=_OCC(r)))(r.u32()),
"SC_NijiaMystic_CollectRet": lambda r: (lambda e: _error_or(e) if e else dict(spirits=_OCC(r)))(r.u32()),
# orb id -> (spirit index, level): (0 if id // 1_000_000 == 9 else id // 1_000_000, id % 1_000_000)
# technique id -> (key, level): (id // 1_000_000 - 1, id % 1_000_000); cost = TOccultEffect[id].ConsumeOccultPoint
```

Also worth fixing elsewhere: `docs/attention-rings.md` row 27 (the rule is `FlushTimes < 3`, §4) and
`docs/menus.md` (Occult is AUTO for the free part; Training is the only silver path).

Scratch analysis scripts (disassembly, table dumps, tap reader; not committed): `occult/`.
