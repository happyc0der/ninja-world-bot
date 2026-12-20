# Jinchuriki Awakening skills: synthesize, equip, decompose, redeem

Offline research, 2026-10-26. Sources:
- The client code (`%TEMP%\nwswf\TApplication.swf`, via `abcfile.py dis/xref`; method numbers `[mNNNN]`).
- The game database (`01000000.bin`, decompressed): TAwakenConfig, TAwakenSkillConfig, TAwakenSkillClassification, TAwakenExploration and the 906000xx config rows.
- Read-only reads of the state tap and of `data/state.db`.

Nothing was sent. Packet ids are in `data/packet_ids.json`, and payloads are big-endian. **Check every layout against the first live reply.**

Explores are already automated (`modules/awaken.py`; `docs/lv100-functions.md` section 2). This doc covers the rest of the window:
- **Synthesize**: pieces → skill, and 3 skills → the next level.
- **Awaken**: equip a skill on a ninja.
- **Decompose**: pieces or skills → Piece Dust.
- **Redeem**: Piece Dust → Exploration Card.

## Answers in brief

| Question | Answer (evidence in the sections below) |
|---|---|
| Synthesis values | `[u32 op][u32 target_id][u32 count][u32 use_general]`. op 0 = synthesize, op 1 = decompose one stack. `target_id` = the skill to **make** (Lv.1, 2 or 3 id). `count` = how many to make. `use_general` = the "general materials" tick box (0/1). |
| Lv.1 / upgrade | Lv.1 Basic Wrath ×1 = `0, 20002401, 1, 0`. Lv.1 ×3 → Lv.2 = `0, 20002402, 1, 0` (the recipe of 20002402 is 3 × 20002401). |
| Cost | **Silver only**: `SilverSynthesis × count` (100k … 80M). No gold field, no gold dialog, and no "buy missing pieces" path in the client. The only dialog asks to confirm use of general materials, and it has **no** "don't remind" box. |
| Reply | `S2C_Awaken_Synthesis_Skill_Info` = `[u32 err]`, then on 0 `[u32 general_count]`. Bag changes come as `S2C_Awaken_Change_Bag` pushes. **The handler throws unless the Synthesize panel was built in this game load.** |
| General materials | A bag item, **14111293 "Jinchuriki Awakening General Material"** (config 90600024). Each one replaces **one missing piece**, and only in a piece recipe (not in an upgrade). Sources: Mystic Shop row 10000006 (2 for 7,000 points), and event/ranking packs. Pajeet has **0** (Get_Bag_Info 10-26 04:44). |
| Equip values | `[u32 hero][u32 skill_id][u32 flag]`. **flag 0 = equip, 1 = take off.** There is no slot field: **type 4 skills (HP/Attack/Defense/Speed) go to the normal slot ("PuTong")**, and **type 3 skills (battle effects) go to the special slot ("TeShu")**. |
| Formation? Cost? | The client lists **every owned ninja** and checks neither formation nor level. Equipping is free. `FTF_PuTongAddGold` / `FTF_TeShuAddGold` only show "Can equip / Equipped normal (special) awakening skills." They are not costs. |
| Decompose | Single stack: op 1 above. "Auto" = `C2S_Awaken_Auto_Fenjie [u32 1/2/3]` = **all Green / Blue / Purple-or-below pieces**. It never charges gold, but its dialog has a **"don't remind" box**: once that box is ticked, one click wipes them silently. **The bot must never press Auto.** |
| Redeem | `C2S_Awaken_Exchange_Idolum_Info [u32 type]`: **50 / 100 / 500 dust** → one Seal / 10-tails / Shinju Exploration Card (14111278 / 9 / 80). No dialog. Free. |
| Best skills | Normal slot: Wrath on the damage dealers (Madara, Naruto, Neji) and Firm Will on Pajeet and Warm Hinata. Special slot: Warpath on the damage dealers and Hold Fast on Pajeet and Warm Hinata. **Fill all 10 slots with Lv.1 first** (spreading copies across ninjas beats upgrading one, see section 5). Silver is trivial. |
| Side finding | **Statues 2 and 3 have free explores the module never presses** (section 7). They are the best free pieces in the feature. |

Current state (tap, 10-26):
- Bag (Get_Bag_Info 04:44:39 + one Change_Bag at 04:44:45):
  - Basic Hold Fast Piece-3 ×2
  - Basic Firm Will Piece-1
  - Basic Wrath Piece-3
  - Basic Firm Defense Piece-3
  - Middle Firm Defense Piece-2
  - Advanced Firm Defense Piece-1
  - general materials 0
- No recipe is complete yet.
- `S2C_Awaken_Get_OnOff_Skill_Info` (login, 04:50:55): 8 heroes, every slot 0.

## 1. Synthesis (Synthesize button → "Combining" panel, tab 0)

**UI path.**
- The explore panel's `MC_BtnCombining` ("Synthesize") calls `OpenPanelByType(3)`, which opens `TProcessorWindowManCombiningPanel`.
- Tab 0 = `TProcessorLittleHeChengView` (synthesis). Tab 1 = `TProcessorLittleFenJieView` (decompose).
- The left list is TAwakenSkillClassification: 55 families, 10 per page, in DB order (Top first, Basic last).
- The Lv.1/2/3 tabs (`FUITabSkill`) pick `HeChengNeedGodsArr[tab]`, which is the skill id to make.

**The sender.** `TProcessorWindowManAwaken.PACKETID_C2S_Awaken_Synthesis_Skill_Info(int, uint, int, String, int, int = 0)` [m18404]:
- It stores arg 4 in `CurName_` and arg 5 in `GetGoodsCount`. These are only for the toast.
- It writes `arg1, arg2, arg3, arg6` as four `writeUnsignedInt`.
- Packet `C2S_Awaken_Synthesis_Skill_Info` = 25255687.
- Both views reach it through `TProcessorWindowManCombiningPanel.TwoPanelBack` → `FBtnClickBack`. `Initilization` sets that to this sender.

| Caller | Call | Bytes written |
|---|---|---|
| Synthesize (`TProcessorLittleHeChengView.WindowConfirmationOnOK` [m55300]) | `(0, FCurNeedHeChengDate.AwakenConfigDate.Identifier, FHeChengShowCount, Name, FHeChengShowCount, FIsSelected ? 1 : 0)` | `[0][skill id][count][0/1]` |
| Decompose one stack (`TProcessorLittleFenJieView.HandleClick`, `MC_FenJieBtn`) | `(1, item id, FFenJieShowCount, "Piece Dust", dust)`, 5 args, so the 6th defaults to 0 (m18404 opts = int pool[1] = 0) | `[1][piece or skill id][count][0]` |

**What the button does** (`HandleClick` [m55298], case `FMC_HeChengBtn`):
- If the box is ticked (`FIsSelected`) **and** `FAllNeed > 0`, it shows `STRING_COMMONCONFIRMATION` "Are you sure that you want to use %0 general materials?", with `SetCheckBox(false)` (no "don't remind").
- Otherwise it sends at once.
- The client checks neither silver nor piece counts. Count is at least 1 (`UpdateHeChengCount`). "+" has no upper limit, and "Max" = `FMax` = min over the recipe of `floor(have / need)`.

**Recipes and cost** (TAwakenSkillConfig: `[id][Name][Type][Quality][SkillID][Synthesis][SilverSynthesis][AddValue][Description][NextSkillID]`):
- Lv.1 = three different pieces of the family, n of each: Basic ×1, Middle ×2, Advanced ×5, Top ×12. That is 3 / 6 / 15 / 36 pieces.
- Lv.2 = 3 × Lv.1 of the same family. Lv.3 = 3 × Lv.2. NextSkillID chains them, and Lv.3 has NextSkillID 0.
- Cost shown (`FTF_Cost`) = `STRING_AWAKEN.Str4` "%0 Silver" with `SilverSynthesis × FHeChengShowCount`. No other currency appears anywhere in the view.

| Tier (quality) | Lv.1 | Lv.2 | Lv.3 | Silver for one Lv.3 from pieces |
|---|---|---|---|---|
| Basic (green, 2) | 100k | 200k | 400k | 9×100k + 3×200k + 400k = 1.9M |
| Middle (blue, 3) | 500k | 1M | 2M | 9.5M |
| Advanced (purple, 4) | 2.5M | 5M | 10M | 47.5M |
| Top (orange, 5) | 20M | 40M | 80M | 380M |

**Examples** (payload after the packet id; ids are big-endian u32):
- Lv.1 Basic Wrath ×1: `00000000 01313661 00000001 00000000`. It consumes 10004801 + 10004802 + 10004803 and 100,000 silver.
- Lv.2 Basic Wrath ×1 (the upgrade): `00000000 01313662 00000001 00000000`. It consumes 3 × 20002401 (bag copies) and 200,000 silver.
- Lv.1 Basic Warpath ×2: `00000000 01313215 00000002 00000000`. It consumes 2 of each of 10001001-03 and 200,000 silver.
- For an upgrade, send `use_general` = 0. The view hides the tick box when the recipe's items aren't pieces (`FCanUse = Type == 2`), but `FIsSelected` could still be 1 from an earlier pick.

**Reply** `S2C_Awaken_Synthesis_Skill_Info` 18374407 (`PACKETID_S2C_Awaken_Synthesis_Skill_Info` [m18405]):
- It reads `[u32 err]`. A non-zero err is shown with `EffectGenerateTextByErrorCode`.
- On 0, it shows `STRING_WeiTiShi` "Received %0 %1" (CurName_, GetGoodsCount), then reads `[u32 general_count]` into `FAwakenDatas.CommonCount`.
- It then calls `FProcessorWindowManCombiningPanel.UpdateFenJieView()` → `FProcessorLittleFenJieView.*` and `FProcessorLittleHeChengView.SetFCurNeedHeChengDate()`.

**Window needed: yes.** Those two views are created in the Combining panel's `ResourcesPerform_UIDispatch` [m40977], which runs only after the window was opened once in this game load (`Mount` → `Load()` of all four panels). Before that, the reply throws a null reference after the server has acted. The same rule as `nwFortify` applies: wrap and return 4 until built.

**The bag after a synthesis.** The reply handler doesn't touch the bag. The bag can only change through `S2C_Awaken_Change_Bag` 18374409, and every change of an awaken item arrives as one push:
- `[u32 id][u32 count]` (`TUnstreamizerAwaken.AwakenKnapsackChange` → `AwakenLogicDate.AddBackPackageById`).
- **count is absolute**: it replaces the stored count, and 0 removes the item.
- Seen live: 10-26 04:44:45, `0098aad3 00000001` (Basic Firm Defense Piece-3 → 1). The tap held 4 more bytes, `69000000`, which the client does not read.

Silver changes come in `SC_Account_CharBaseInfoUpdate`.

**Errors.** The client has no awaken-specific list; the server's codes go through `EffectGenerateTextByErrorCode`. Likely candidates from `data/error_codes.json`:
- 13 / 265 / 747 "Not enough Silver"
- 1104 "Insufficient items"
- 301 "Warning, illegal operation!"

Read the real codes from the first refusals.

## 2. General materials ("CommonCount")

- **What it is.** `S2C_Awaken_Get_Bag_Info` ends with `[u32 CommonCount]` (`AwakenPacksackInformation` [m41027] → `SLogicsCore.AwakenDate.CommonCount`). The synthesis reply refreshes it.
  - Raw bytes 10-26 04:44:39: `0005 …5 pairs… 00000000 6f00`, so CommonCount = **0**. Every stored awaken payload ends in 2-4 extra bytes, which the client ignores.
  - **The `statehook` decoder for Get_Bag_Info drops this field.** It also calls the list "pieces", but the list holds every awaken item: dust (type 1), pieces (2) and skills (3, 4).
- **What counts.** Config 90600024 = 14111293, "Jinchuriki Awakening General Material" ("Replace other skill shards to synthesize Jinchuriki Awakening skills."). It is a main-bag item and is not usable (items.json `usable` false). The client never reads 90600024, so the server presumably counts that bag item as CommonCount. **This is inferred; confirm it the first time one is owned.**
- **How it substitutes** (`UpdateHeChengView` [m55291]). With the box ticked and an ingredient of TAwakenConfig.Type 2 (a piece):
  - `missing = max(0, need × count − have)` is filled from the general count, one material per missing piece.
  - Covered slots are shown green, uncovered ones red.
  - `FAllNeed` = total missing.
  - Upgrades (ingredients are skills, Type 3/4) can't use them, and the box is hidden for them.
- **Sources** (DB strings):
  - Mystic Shop (Saint's Road) row 10000006: ×2 for 7,000 points, limit `[0,3]` (`docs/shops.md`).
  - "Ranking Pack 1-6": 30/25/20/15/10/5 with Leap Rune Stones.
  - A 3-Tails Isobu gift pack: ×10.
  - None of these is a daily free source.
- **Best use.** Close the last gap in a wanted **Advanced or Middle Lv.1** recipe. One Advanced Lv.1 is worth more than any Basic Lv.3. Never use them on Basic recipes, which complete on their own in days.

## 3. Equip ("Awaken" button → `TProcessorWindowManSkillPanel`)

**UI.**
- `MC_BtnAwaken` calls `OpenPanelByType(4)`.
- Hero tabs list **all owned heroes**: `FCharacter.Heros`, `Sort()`, 10 per page (`UpdateTabs` [m41008]). There is no formation or level filter.
- Skill tab 0 lists the bag's **Type 4** skills (`ChangVec` [m41000]: `GetVectorByType(4)`). Tab 1 lists **Type 3**. 25 per page.
- The two slots of the selected ninja:
  - `MC_PuTongSlot`: normal, shows `THero.AwakenCommonSkillId`.
  - `MC_TeShuSlot`: special, shows `THero.AwakenSpecialSkillId`.

**The calls.**
- A click on a list cell runs `BaseCell.HandleMoveClick` → `FBackClickB(cell)` [m41013]: `CurType = 3`, then `FBackClick(cell, FCurrentRole.Identifier, 0)`.
- A click on a filled slot runs `FBackClickC(cell)` [m41014]: `CurType = 4`, flag **1**.
- `FBackClick` = `TProcessorWindowManAwaken.PACKETID_C2S_Awaken_OnOff_Skill_Info(AwakenDateCELL, int hero, int flag)` [m18407]. It writes `[hero][cell.AwakenConfigDate.Identifier][flag]`. Packet 25255686.
- Neither path shows a dialog or touches gold.

| | flag | What `SetIdForHero` [m41012] does on success |
|---|---|---|
| Equip (click the skill in the list) | 0 | Type 3 skill → `AwakenSpecialSkillId = id`, otherwise → `AwakenCommonSkillId = id` |
| Take off (click the filled slot) | 1 | the same field = 0 |

- **Slot by type.** Type 3 = the 11 battle-effect families (Beheading, Hold Fast, Warpath, HP/Fury Absorption, Fury Reduction, Challenge, Tenacity, Avoid Stun, Defensing Bone, Piercing Bone): **special slot**. Type 4 = Firm Will (HP), Wrath (Attack), Firm Defense (Defense), Resolution (Speed): **normal slot**. The packet has no slot field; the server places by type. Help `Awaken_STRING_04`: "Each ninja can be equipped with 1 special awakening skill and 1 normal awakening skill."
- **The tab text is not a cost.** `FTF_PuTongAddGold` / `FTF_TeShuAddGold` get `Str777` "Can equip normal awakening skills." / `Str778` "Equipped normal awakening skills." (and `Str887` / `Str888` for special) in `UpdateTwoBaseCell` [m41010]. Nothing else writes them.
- **Hero id** = the hero template id, the same as in `S2C_Awaken_Get_OnOff_Skill_Info`:
  - Pajeet 11100001 = `00a95f61`
  - Madara 11110047 = `00a9869f`
  - Warm Hinata 11210311 = `00ab0e47`
  - Naruto 11200004 = `00aae604`
  - Neji 11200001 = `00aae601`
- **Example.** Equip Lv.1 Basic Wrath on Madara: `00a9869f 01313661 00000000`. Take it off: `00a9869f 01313661 00000001`.
- **Correction.** `docs/lv100-functions.md` gives this packet as `[u32][u32 hero][u32]`. The hero comes **first**, then the skill id, then the flag.

**Reply** `S2C_Awaken_OnOff_Skill_Info` 18374406 [m18408]:
- `[u32 err]` only.
- On 0, the handler runs `FProcessorWindowManSkillPanel.SetIdForHero()`, `UpdateTwoBaseCell()`, `ChangVec()` and `UpdateSlot()`.
- `SetIdForHero` reads `CurType`, `CurAwakenDateCELL` and `FCurrentRole`. **These are set only by the two click paths.** A bare send of the packet therefore makes the reply throw (null `CurAwakenDateCELL`), and the client's `THero` field stays stale.
- The slot views (`FMC_PuTongSlot.SetDate` → its MovieClip) also need the panel built.

**Full slot table.**
- `S2C_Awaken_Get_OnOff_Skill_Info` 18374403 = `[i16 n] n × [u32 hero][u32 special][u32 normal]` (`AwakenSkillInformation` [m41026]; the special id comes first).
- The client asks for it at login (`TProcessorAccount.PACKETID_C2S_Awaken_Get_OnOff_Skill_Info` [m13675], no fields, packet 25255683).
- Its handler only writes `THero` fields, so it is safe at any time. That makes it the confirmation read after an equip.

**Not settled offline (first live equip):**
- Does equip take the copy out of the awaken bag (a `Change_Bag` with count − 1)? Does take-off put it back?
- Does equipping into a filled slot swap the old skill back to the bag, or refuse? Take off first until this is known.
- Does the server accept benched ninjas or the main character? The client allows both. Use formation ninjas only.
- Error 1116 "Please remove the Jinchuriki Awakening skill." (next to 1106 "Please take off … Jinchuriki … to reincarnation or change gen") suggests a **Name Hall advance or a reincarnation is refused while a skill is equipped**. Take the skills off Naruto and Neji before their planned advances; the hero id also changes (11200004 → 11210004).
- Whether Battle Points move. The client computes nothing from these fields: `AwakenCommonSkillId` / `AwakenSpecialSkillId` are read only by the skill panel. Watch `SC_UserFightVauleRet`.

## 4. Decompose and Redeem

**Decompose** (Combining panel, tab 1 = `TProcessorLittleFenJieView`):
- Sub-tab 0 lists pieces (`GetVectorByType(2)`). Sub-tab 1 lists **skills**: `GetVectorByType(3, false)` = vc3 + vc4.
- One stack: op 1 of the synthesis packet (section 1). Dust = `TAwakenConfig.Decomposition × count`.
  - Pieces: green 1, blue 2, purple 4, orange 8.
  - Skills: exactly the dust of their pieces (Basic Lv.1/2/3 = 3/9/27; Middle 12/36/108; Advanced 36/108/324; Top 96/288/864).
  - The silver is lost.
  - The reply is the synthesis reply ("Received Piece Dust ×N").
- **Auto.** `BTN_Auto` → `HandleClick` case 4 [m55257]:
  - The dialog `FUIGoldConfirmation` shows `STRING_FenJieStr[FCurIndex]`. Despite the field name, it is a plain `TUIWindowConfirmation`.
  - The three texts are "Are you sure you want to disassemble all Green / Blue / Purple or below pieces?".
  - `SetCheckBox(true)` shows a "don't remind" box. If it was ever ticked (`IsSelected`), the click calls `GoldConfirmationOnOK` straight away.
  - `GoldConfirmationOnOK` [m55258] sends `C2S_Awaken_Auto_Fenjie` 25255690 `[u32 FCurIndex + 1]`. The filter `MC_SaiXuanJiNeng` sets FCurIndex 0/1/2, and the default is 0 = green.
  - No gold, coupon or cost field is anywhere in this path. **It is still the dangerous button: it destroys every wanted green piece too.**
  - Whether Auto also takes skills is server-side; the text says "pieces".
- **Auto reply** `S2C_Awaken_Auto_Fenjie` 18374410 [m18406]: `[u32 err]`, then `[u32 dust]`. It shows "Received Piece Dust %1" and calls `UpdateFenJieView` (window needed).

**Redeem** ("Redeem" button next to the wallet → `TProcessorWindowManChangePanel`):
- Each of the three rows has `MC_ChangeBtn`. It is clickable only when dust ≥ `ChangeCountVec[i]` (`UpdateView` [m40967]).
- The click calls `FBackFun(i+1)` = `PACKETID_C2S_Awaken_Exchange_Idolum_Info(int)` [m18409]: `[u32 type]`, packet 25255685. No dialog.

| type | Dust (config) | Gives (config 90600021-23) | One explore of |
|---|---|---|---|
| 1 | 50 (90600013) | Seal · Gedo Statue Exploration Card 14111278 | Seal statue: green 80%, blue 15%, purple 5% |
| 2 | 100 (90600014) | 10-tails Exploration Card 14111279 | 10-tails (see section 5) |
| 3 | 500 (90600015) | Shinju Exploration Card 14111280 | Divine Tree |

- The dust item is 11000001, "Piece Dust" (config 90600012 = `SuiPianId`). It sits in the awaken bag.
- The cards are main-bag items. `modules/awaken.py` already spends them ("Explore Card(n)").
- **Redeem reply** `S2C_Awaken_Exchange_Idolum_Info` 18374405 [m18410]: `[u32 err]`. On 0 it shows "Redeemed", adds 1 to `DangRiYiDuiHuanCount[type−1]` (the "redeemed today" count of Get_Idolum_Info), and calls `ChangePanel.UpdateView` and `AwakenPanel.UpdateView` (window needed).
- The client has no daily redeem cap. Error 166 "Max redeem amount reached" may be the server's.
- **Value.** 50 dust = 50 green pieces → one random piece. That is a **2 % return**. A type-3 card at 500 dust buys one Divine Tree explore against ten Seal explores. **Only type 1 makes sense**, and only from true junk.

## 5. Which skills, and a policy

### The skills (TAwakenSkillConfig; Lv.1/2/3 values per tier)

| Family | Slot | Basic | Middle | Advanced | Top | Basic Lv.1 id (pieces) |
|---|---|---|---|---|---|---|
| **Wrath** (Attack; AddValue 16 PhysATK **and** 20 StratATK) | normal | 3k/6k/9k | 12k/15k/18k | 21k/24k/27k | 30k/33k/36k | 20002401 (10004801-03) |
| **Firm Will** (HP, attr 101) | normal | 15k/30k/45k | 60k/80k/100k | 140k/180k/220k | 300k/380k/500k | 20002301 (10004401-03) |
| Firm Defense (17 PhysDEF **and** 21 StratDEF) | normal | 2k/4k/6k | 8k/10k/12k | 14k/16k/18k | 20k/22k/24k | 20002501 (10005201-03) |
| Resolution (Speed, attr 11) | normal | 3k/6k/9k | 12k/15k/18k | 21k/24k/27k | 30k/33k/36k | 20002601 (10005601-03) |
| **Warpath** (+% Attack in battle) | special | 3/4/5 % | 6/8/10 % | 12/15/18 % | 21/25/30 % | 20001301 (10001001-03) |
| Piercing Bone (ignore % enemy DEF) | special | 3/4/5 % | 6/8/10 % | 12/15/18 % | 21/25/30 % | 20002201 (10004001-03) |
| Challenge (+% Damage Rate) | special | 2/4/6 % | 8/10/12 % | 14/16/18 % | 20/22/24 % | 20001801 (10002601-03) |
| **Hold Fast** (+% Defense) | special | 1/2/3 % | 4/6/8 % | 10/13/16 % | 19/23/27 % | 20001101 (10000401-03) |
| Tenacity (+% Avoid Injury Rate) | special | 1/2/3 % | 4/5/6 % | 7/8/9 % | 10/11/12 % | 20001901 (10003001-03) |
| Beheading (+% damage while enemy HP < 10–20 %) | special | 3/4/5 % | 6/8/10 % | 12/15/18 % | 21/25/30 % | 20001001 (10000001-03) |
| HP Absorption, Fury Absorption, Fury Reduction, Avoid Stun, Defensing Bone | special | — | Middle+ only | | | 20001501, 20001601, 20001701, 20002001, 20002101 |

Id scheme:
- Skill ids run 20001001-20002612.
- Each family's pieces are `piece-1..3` at a base + 1..3. The bases step by 100 per tier; Wrath, for example, is 10004801 / 10004901 / 10005001 / 10005101.
- Lv.2 / Lv.3 = Lv.1 id + 1 / + 2.

**Damage types don't split here.** Wrath adds both physical and strategy attack, and Firm Defense adds both defences. So the same skill fits Force users (Pajeet, Naruto, Neji: Taijutsu) and Chakra users (Madara: Genjutsu; Warm Hinata: Great Jutsu).

### Scale

- One Basic Lv.1 Wrath (+3,000 Attack) or Firm Will (+15,000 HP) is in line with the other Lv.100 systems. For comparison:
  - one Forbidden Jutsu level = +5,280 HP;
  - 1-Tail Lv.1 = +2,000 Force / Chakra / Agility.
- Each tier's Lv.1 beats the tier below's Lv.3 (Wrath: Basic Lv.3 9k < Middle Lv.1 12k).
- Within a tier, levels are poor value:
  - A flat stat goes 1× / 2× / 3× for 1 / 3 / 9 copies.
  - A percentage goes 3 / 4 / 5 % for Warpath.

So **spreading copies across ninjas wins**: three Lv.1 Wrath on three ninjas = +9k total, against +6k from one Lv.2.

### Piece intake

Each explore gives 1 piece. The TAwakenExploration GeneralAward lists are cumulative rates.

| Statue (explore id) | Green | Blue | Purple | Orange | Free timer (config 90600002 `[8,16,24]`) |
|---|---|---|---|---|---|
| Seal (11100001+ silver, 11300000 free, 11400000 card) | 80.2 % | 14.9 % | 5.0 % | 0 | 8 h (seen live) |
| 10-tails (12300000 free) | 40.2 % | 40.1 % | 14.9 % | 4.9 %* | 16 h |
| Divine Tree (13300000 free) | 0 | 40.2 % | 50.0 % | 9.9 %* | 24 h |

\*The 10-tails and Divine Tree lists run to 10,990 / 14,005, while the Seal's ends at 10,000. The figures above assume the server rolls out of 10,000, so the entries past it never drop. If it rolls out of the list's own total instead, orange is 13.5 % / 35.7 %. Read real drops to tell.

- Inside a quality, every family is equally likely. The Seal's green covers only the 10 Basic families. Seal rounds 11+ (gold) and every bulk explore are never used.
- With today's schedule (3 free + `SILVER_ROUNDS` = 5 Seal explores ≈ 8 a day), a Monte Carlo of the Seal table gives:
  - **all 10 slots fillable with some Basic Lv.1 after ~14 days** (83 %);
  - about 17 normal and 26 special Lv.1 copies after 30 days;
  - the first Lv.1 of one chosen family (e.g. Wrath) after a median 8 days (p90 17);
  - 9 of each Wrath piece (one Lv.3 by itself) after ~52 days.
- Middle Lv.1 from the Seal alone is slow, ~0.08 pieces per family a day. The free statue-2/3 explores (section 7) roughly double blue intake.
- **Silver.** Rounds 6-10 cost 700k … 1.1M (4.5M a day for +5 pieces). That is 0.16 % of 2.87B a day and would double intake. Raising `SILVER_ROUNDS` to 10 is **Keshav's call**.

### Policy

1. **Synthesize every complete Lv.1 recipe** of any family, count = min(have / need) (`FMax`). It costs 100k (Basic) / 500k (Middle) / 2.5M (Advanced) silver each. A Lv.1 of the "worst" family still beats an empty slot.
2. **Equip** the 5 formation ninjas, best available skill first (the higher tier first, then the family order below):
   - Normal slot:
     - Madara, Naruto, Neji (damage dealers): Wrath > Resolution > Firm Will > Firm Defense.
     - Pajeet (jade plan: survival) and Warm Hinata (vanguard): Firm Will > Firm Defense > Wrath > Resolution.
   - Special slot:
     - Damage dealers: Warpath > Piercing Bone > Challenge > Beheading > Hold Fast > Tenacity.
     - Pajeet, Warm Hinata: Hold Fast > Tenacity > Warpath > Piercing Bone > Challenge > Beheading.
   - Middle-only families (HP Absorption etc.) rank by tier like any other. Within Middle+, put HP Absorption on a damage dealer just after Warpath.
   - Replace a slot only with a strictly better skill (higher tier, or the same tier with a higher level or a better family). Take the old one off first.
3. **Upgrade only from spares.** Merge 3 copies into Lv.2 (and 3 Lv.2 into Lv.3) only when no empty slot could use one of them, and only in a family that is equipped somewhere, so the result replaces a lower copy. A replaced copy goes back to the bag (if the server returns it; section 3) and counts toward the next merge.
4. **General materials**: hold them. Spend only when they complete a wanted Middle or Advanced Lv.1 (`use_general` = 1 with missing ≤ CommonCount). Never spend them on Basic.
5. **Decompose: not now.** Dust returns 2 %, and nothing is junk until every slot holds a Middle-or-better skill. Later: single-stack decompose (op 1) of copies that no slot or planned merge can use, then redeem type 1 cards at 50 dust. **Never Auto.**
6. **Silver guard**: as in `lv100.guard`. Stop if gold or coupons move, if silver drops by more than `SilverSynthesis × count`, or if silver would fall below a floor (e.g. 500M). Skip Top-tier synthesis (20M-80M each) unless Keshav says yes.

## 6. Bot recipe

**Built 10-29:** `statehook` nwAwakenEquip / `__nwAwakenSkills`, `modules/awaken.py` `_equip()` (after
the syntheses, the policy of section 5, one change at a time, each confirmed by the slot table) and
`strip()` (used by `modules/namehall.py` before an advance). The open points below get answered by its
first live run (`Change_Bag` after a take-off shows whether the copy comes back).

**Read-only first** (direct sends, safe replies, no window needed):

| Callback (suggested) | Client method | Packet | Why it's safe |
|---|---|---|---|
| `__nwAwakenBag()` | `TProcessorWindowManAwaken.PACKETID_C2S_Awaken_Get_Bag_Info` [m18419], no args | 25255682 | the reply only goes to `AwakenPacksackInformation` (data) |
| `__nwAwakenSkills()` | `TProcessorAccount.PACKETID_C2S_Awaken_Get_OnOff_Skill_Info` [m13675], no args | 25255683 | the reply only writes `THero` fields; the login sends the same |

Both classes have `PacketRegisterRoutines`, so they fit `statehook.SENDERS`. `TProcessorWindowManAwaken` is built with the lobby (`TProcessorLobby.ConstructProcessorsPlate`), so it exists from login.

**Decoders to add** (`statehook.DECODERS`):
- `S2C_Awaken_Get_Bag_Info`: `items = [(id, count)] × i16`, then `general = u32`.
- `S2C_Awaken_Get_OnOff_Skill_Info`: `{hero: (special, normal)} × i16`.
- `S2C_Awaken_Change_Bag`: `id, count`. The count is absolute.
- `S2C_Awaken_Synthesis_Skill_Info`: `error`, then `general` on 0.
- `S2C_Awaken_OnOff_Skill_Info`: `error`.
- `S2C_Awaken_Exchange_Idolum_Info`: `error`.
- `S2C_Awaken_Auto_Fenjie`: `error`, then `dust`.
- `S2C_Awaken_Get_Log_Info`: `[(id, count)] × i16` (the "Reward Record").

**Wrappers** (new methods in the style of `nwFortify`; each returns 4 if its panel isn't built in this game load):
- **`nwAwakenSynth(op:int, id:uint, count:int, general:int)`** on `TProcessorWindowManAwaken`:
  - Returns 4 if `FProcessorWindowManCombiningPanel.FProcessorLittleFenJieView` or `.FProcessorLittleHeChengView` is null. Take the private multinames from `TProcessorWindowManCombiningPanel`'s own code, as `docs/gacha.md` does.
  - Otherwise it calls `PACKETID_C2S_Awaken_Synthesis_Skill_Info(op, id, count, "", count, general)`.
  - Python check (`direct.ALLOWED`):
    - op ∈ {0, 1}.
    - op 0: id ∈ 20001001-20002612. op 1: id ∈ the junk list.
    - 1 ≤ count ≤ 99. general ∈ {0, 1}.
- **`nwAwakenRedeem(type:int)`** on the same class:
  - Returns 4 if `FProcessorWindowManChangePanel`'s `FTF_Num` is null.
  - Otherwise it calls `PACKETID_C2S_Awaken_Exchange_Idolum_Info(type)`.
  - Python check: type == 1.
- **`nwAwakenEquip(hero:uint, skill:uint, flag:int)`** on `TProcessorWindowManAwaken`. `TProcessorWindowManSkillPanel` has no `PacketRegisterRoutines` to hook, so it can't host the callback.
  1. `p = FProcessorWindowManSkillPanel`. Return 4 if `p.FThisPanel` is null.
  2. `h = SLogicsCore.Character.Heros.GetHeroByIdentifier(hero)`. Return 2 if null.
  3. `c = new AwakenDateCELL(); c.SetValueById(skill)`. Return 3 if `c.AwakenSkillDate` is null.
  4. `p.FCurrentRole = h`.
  5. `flag == 0 ? p.FBackClickB(c) : p.FBackClickC(c)`. These are the panel's own click paths: they set `CurAwakenDateCELL` / `CurType` so the reply's `SetIdForHero` works, then send `[hero][skill][flag]`.
  6. Return 0.

  Python check: hero ∈ `statehook.roster()` `in_team`; skill ∈ 20001001-20002612; flag ∈ {0, 1}. Only one equip in flight at a time, because the reply reads the panel's shared state.

**Run** (inside `modules/awaken.py`, after the explores, while the window is open: that open builds all four panels in this game load):
1. `__nwAwakenBag()` → wait for `S2C_Awaken_Get_Bag_Info` (the bag + general count). `__nwAwakenSkills()` → wait for `S2C_Awaken_Get_OnOff_Skill_Info`. Read silver, gold and coupons (`lv100.money()`).
2. For each Lv.1 recipe with `n = min(have / need) ≥ 1`:
   - Check that silver ≥ `SilverSynthesis × n` + the floor.
   - Send `nwAwakenSynth(0, lv1_id, n, 0)`.
   - Wait for `S2C_Awaken_Synthesis_Skill_Info`: error 0, the `Change_Bag` pushes (pieces down, skill up), silver down by exactly `SilverSynthesis × n`, gold unchanged.
   - Stop the module on anything else.
3. Plan the 10 slots (section 5). For each change:
   - If the slot holds a worse skill: `nwAwakenEquip(hero, old, 1)` → error 0.
   - Then `nwAwakenEquip(hero, new, 0)` → error 0.
   - Then `__nwAwakenSkills()`: the hero's special/normal must now be the new id. Note what `Change_Bag` shows (answers the open points in section 3).
4. Merges from spares (policy 3): `nwAwakenSynth(0, next_id, k, 0)` where 3k spare copies exist. Confirm as in step 2.
5. (Later) junk decompose `nwAwakenSynth(1, id, count, 0)` → dust up by `Decomposition × count`. Redeem `nwAwakenRedeem(1)` while dust ≥ 50 → error 0, dust −50, card +1 in the main bag.
6. Log what was made and equipped. Write `data/awaken_state.json` (`skills_day`) so this runs at most once a day, or whenever the bag gained a complete recipe.

Without the SWF wrappers, the same can be done by clicks:
- Synthesize: family list, Lv tab, Synthesize button.
- Awaken: hero tab, skill tab, click the skill cell.

Neither needs a dialog except the general-materials one, which only appears with the box ticked. The button positions still need a live mapping. The direct route is quicker and checks the server's replies.

**Can't be settled offline:**
1. Equip/take-off effects on the awaken bag, and equip into a filled slot (swap or error).
2. Server rules for benched ninjas, the main character and ninja level.
3. The real error codes of each awaken request.
4. Whether `general = 1` uses materials only for missing pieces.
5. Whether Auto decompose also takes skills.
6. Whether redeeming has a daily cap.
7. CommonCount = the bag count of 14111293 (inferred).
8. The explore roll base for the 10-tails and Divine Tree tables (10,000 or the list's own total).
9. Whether awakening skills change Battle Points.
10. Whether error 1116 blocks Name Hall advances while skills are equipped.

## 7. Side finding: the 10-tails and Divine Tree free explores are never pressed

- Get_Idolum_Info 10-26 04:44:45 (and every stored one since 10-25) has statues 2 and 3 at `next_free 0, singles 0`.
- The client's own rule makes both free:
  - `ThreeCell.UpdateImage` [m55224] sets `FIsDaoJishiMian = 1` when `NextTimes[t] − GetServerTick() ≤ 0`.
  - `GetIdByType` [m55225] then sends sub 3 "Free Exploration": 12300000 / 13300000, CostType 0.
- Both screenshots (`shots/lv100-jinchuriki.png` 10-25, and `logs/clicks/1026-044454.85-1241x34.jpg`) show **"Free Explore" with cooldown 00:00:00** under the 10-Tailed Gedo Statue and the Divine Tree.
- Yet `logs/clicks/clicks.log` has **no click at (570,582) or (912,582)** ever, and `bot.log` lists only Seal explores. `awaken.run` reaches those statues but must be failing the label test (`label.startswith("freeexplore")` on OCR of `_box(t)`).
- These two explores (16 h / 24 h timers) give the best free pieces in the feature: ~40-50 % blue/purple.
- Worth a look (out of scope here: no code edits). Options:
  - check the OCR of those two buttons;
  - or send them directly with the client's own explore sender `PACKETID_C2S_Awaken_Search_Idolum_Info(uint)` [m18411]. It sends at once for CostType ≠ 2 and only raises the gold dialog for CostType 2.
