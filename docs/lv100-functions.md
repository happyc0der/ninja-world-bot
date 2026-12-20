# The four Lv.100 functions: how to automate them

**Built 2026-10-25 (Lv.100), each mapped live first:** modules/samsara.py, sixpaths.py, jutsulab.py and
awaken.py (shared helpers in lv100.py: money guard, exact-label buttons, the fight loop). What the live
screens and replies showed, where this offline research was wrong or vague:
- All four open from the **Functions panel** ("Samsara Land", "Six Paths Arcanum", "Forbidden Jutsu Lab",
  "Jinchuriki"), not activity-bar icons.
- Samsara Land opens on three areas: **"Eternal Path" is the Lv.100 realm** (Normal / Scary / Nightmare;
  recommended 331,866 / 994,236 / 2,076,006), the other two are the reincarnation realms (37M-445M).
  "Today's Challenge Chances: 0/1" is shared. "Wheel of Fate" and "Rinne Six Paths" are buttons on the
  realm page; Rinne's first star (Preta Path) needs 100 Samsara Stones.
  SC_RebirthRealm_AttributeInitili_Ret arrives at login under the base id's name, `SC_RebirthRealm`.
- Six Paths Arcanum: 5 challenge attempts; the practice panel is "Jinchuriki Practice" ("Practise",
  "Practise in Bulk" x100, "Promote", "Forced Promotion"); 1-Tail Lv.1 = +2,000 Force/Chakra/Agility.
- Forbidden Jutsu Lab: the island's buttons are "Forbidden Jutsu" (research bars), "Get all materials"
  and "Redeem"; a line's stage view has "Fight". The four research bars are Assaulter (Blood), Vanguard
  (Soul), Support (Spirit) and All; hovering one shows Basic Research (silver) / Adv. Research / Batch
  Research. SC_BloodSoulPurgatory_Initili_Ret is `[i16 n] x [soul][exp][gold_times]` then **one**
  `[u32 silver_times]`, not a count per jutsu.
- Jinchuriki Awakening: a free explore sets that statue's timer to now + 8 h.

Offline research, 2026-10-22, from the client code (`TApplication.swf`) and the game database
(`01000000.bin`). Nothing was run live: Pajeet is Lv.95, so the server doesn't send these features'
messages yet (except the Awakening skill list at login). **Check every layout against the first
live capture after Lv.100.** Packet ids are in `data/packet_ids.json`; payloads are big-endian.

| Function (unlock) | Opens from | Free every day | Costs to avoid | Worth it |
|---|---|---|---|---|
| Forbidden Jutsu Lab = "Blood Soul Purgatory" (UNLOCK_Laboratory) | Activity-bar icon (glows while today's claim is unclaimed) | "Get stuff" jade claim (once a day); stage challenges until a loss or the daily cap | Gold/Advanced practice without enough jades charges gold or coupons (error 748), with no dialog if "don't remind" was ticked | yes: straight HP for the team |
| Jinchuriki Awakening (UNLOCK_Awaken) | Activity-bar icon (glows when a free exploration timer is up) | one "Free Explore" per statue when its timer is up; Exploration Cards (from Piece Dust) | every other explore is gold except Seal rounds 1-10 (silver 200k + 100k per round); the gold dialog doesn't say "Gold" | medium |
| Six Paths Arcanum (UNLOCK_SixFairy, 六道秘境) | Activity-bar icon type 25 (glows while rewards are unclaimed) | Claim All (cleared stages' pills, every day); stage fights (a loss costs 1 of 3-5 attempts); practice with Practice Pills | practice with 0 pills = 10 gold; batch with < 100 pills; forced promotion | yes: team-wide attributes |
| Samsara Land (UNLOCK_RebirthRealm, 轮回之境) | Activity-bar icon type 26 (glows until a difficulty is chosen) | one difficulty a day, 10 stages; 1 Wheel of Fate spin after a full clear; Six-Path Rebirth upgrades with Samsara Stones | the auto buttons need Kaguya Power (gold); accelerate (Leap Rune Stones) | yes: permanent attributes |

Silver: Pajeet holds about 3.17 billion silver (10-22), so the silver options here (Lab silver
practice 5 x 100k a day, Awakening Seal rounds 200k-1.1M) are cheap for him. Whether to use them is
Keshav's call.

Messages the bot can read at login, once Lv.100 is reached (from `TProcessorAccount`):
`SC_BloodSoulPurgatory_Customs_Ret` (Lab: reward_taken), `SC_SixFairyMan_CustomsInitili_Ret` and
`SC_RebirthRealm_AttributeInitili_Ret`. The Awakening state (`S2C_Awaken_Get_Idolum_Info`) arrives
when its window opens.

## 1. Forbidden Jutsu Lab = "Blood Soul Purgatory" (`Processors.Game.Lobby.BloodSoulPurgatory`)

**Opening.** It is an Activity-bar icon (`CONST_SHORTCUTS.TYPE_Activity_Laboratory`, POSITION_Activity).
- `TProcessorLobby.ProcessorsShortcutsOnActivityLaboratory` opens the window with `FProcessorWindowBloodSoulPurgatoryMain.ProcessorWindowsSwitch`.
- The Tactical Deployment window has a shortcut button too (`TProcessorTacticalDeployment.OnAboratoryBtnClick`).
- Window classes:
  - `TProcessorWindowBloodSoulPurgatoryMain`: packets.
  - `TProcessorWindowBloodSoulPurgatory`: the view.
  - `TProcessorBloodSoul`: the jutsu bars and the practice popup.
  - `TProcessorBloodPurgatory`: the stage map.
  - `AlonePopFrame`: the practice buttons.
  - `TWindowBloodSoulChange`: switching jutsu.
- **The icon glows** (`FOnEffectSign(POSITION_Activity, TYPE_Activity_Laboratory, true)`) while today's stage reward is unclaimed (`SC_BloodSoulPurgatory_Customs_Ret.reward_taken == 0`).

**What it is.** Up to five "Forbidden Jutsu", each a separate levelled bar. Each level adds **Life (HP)**:
5,280 at Lv.1, 136,350 at Lv.100, 279,350 at Lv.150. Data: TBloodSoul_Attr, DB offset 16342237, 4,000 rows.

| Jutsu | Type | Opens | Its stage line (TBloodSoul_battle) | Stage needed to level it (NeedBlock) |
|---|---|---|---|---|
| Blood | 1 | Lv.100 | 100001–100015 (Jirobo, Tayuya, Sakon, Kidomaru, Kimimaro, Karin… Cursed Seal x5) | 100001 |
| Soul | 2 | Lv.100 | 100016–100030 | 100016 |
| Spirit | 3 | Lv.100 | 100031–100045 | 100031 |
| Pneuma | 5 | 1 RI / 2 RI | 100046–100075 | 100046 |
| Fairy | — | 3 RI | 100076–100105 | — |

- Jutsu level gates (TBloodSoul_Attr.NeedLevel): levels 1–99 need character level 1, Lv.100+ needs 1 RI, Lv.150+ needs 2 RI.
- EXP per level (NeedExp): 100 at Lv.1, +20 a level, 3,280 at Lv.100.
- TBloodSoul_battle layout (DB offset 16324447, 105 rows):
  `[id][Name][BossName][NeedLevel][Location][SStage][SStageID][Type][Armyid][Image][Award json][Showaward json][StageClear]`.
  Blood stage 1, Jirobo: NeedLevel 100, Award `[]`, Showaward 15× Jade of Blood.
  Stages 2–5: Award 5×, Showaward 15×. Floor 2: 10× / 30×. Floor 3: 15× / 45×.

**Practice: levelling a jutsu** (`AlonePopFrame` buttons → `TProcessorBloodSoul.FAlonePopFrameF` → `TProcessorWindowBloodSoulPurgatoryMain.AlonePopFrameFunF`):

| Button | type sent | Cost | Limit | Dialog |
|---|---|---|---|---|
| Silver practice (`Mc_SilverCoinPractice`) | 1 | **100,000 silver** each (BLOODSOUL_SILVER_PRICE 60370011); +10 jutsu EXP (TBloodSoul_Attr.SilverExp) | **5 a day** (BLOODSOUL_SILVER_NUM 60370001). The window shows "silverTimes/5", and the button greys out at 5. | **none**: sent at once |
| Gold practice (`Mc_GoldPractice`) | 2, count 1 | 1 jade (the jutsu's own jade, or the universal Jade of Sage 14107119) **or gold** 10→28 by today's gold count (BLOODSOUL_GOLD_PRICE 60370005) | — | "Cost %0 Gold or %2 %3 to practice %4 times / Current %5 Amount:%6" (STRING_TONGLING.TONGLING_30), unless its "don't remind" box was ticked |
| Advanced practice (`Mc_AdvancedPractice`) | 3, count 20 | 20 jades **or** the summed gold prices for 20 | — | same dialog |

- Jades per type (BLOODSOUL_ITEM_ID 60370010): Blood 14107073, Soul 14107072, Spirit 14107074, Pneuma 14112005.
- Conversion (BLOODSOUL_Conversion 60370013): 5 Blood → 1 Soul (needs stage 100001), 5 Soul → 1 Spirit (needs stage 100016), 5 Spirit → 1 Pneuma.
- The client lets a gold or advanced press through without a dialog only when (jutsu jades + Jade of Sage) ≥ the count and "don't remind" is ticked.
- The server's error 748 is "Not enough Gold or Coupons", so with too few jades it **charges gold, or coupons**. Treat every gold or advanced press as gold-risky.

**Stages** (`TProcessorBloodPurgatory`):
- "Challenge" (`ChallengeBtnFunF`) sends `CS_BloodSoulPurgatory_Combat_Req` with no fields. It always fights the current stage (`FCurCustomId`). It is free.
- Server errors: 752 "Challenge is cooling down", 753 "Today's challenge attempts used up", 749 "Please complete the relevant Blood Purgatory Stage first", 755 "Passed", 751 "Level is too low".
- The client config has no attempt count. Read it from the errors.
- A win gives the stage's first-clear Award (jades).
- **Daily claim:** "Get stuff" (`ShortcutGetStuffBtnFunF`) sends `CS_BloodSoulPurgatory_GetReward_Req` with no fields. It pays the cleared stage's Showaward jades **once a day**: 759 "Can be claimed only once a day", and 763 "You have not passed any stage, cannot claim rewards".

**Packets** (ids in data/packet_ids.json):

| Message | Layout |
|---|---|
| CS_BloodSoulPurgatory_Initili_Req 25252097 | (empty). Sent when the window opens. |
| SC_BloodSoulPurgatory_Initili_Ret 18370817 | `[u32 err][i16 n] n×[u32 soul_id (TBloodSoul_Attr id = type*1000000 + level)][u32 cur_exp][u32 gold_times][u32 silver_times]`. `silver_times` = silver practices today (of 5). |
| CS_BloodSoulPurgatory_Practice_Req 25252098 | `[u32 slot][u32 type 1/2/3][u32 count]`. count = 1, or 20 for type 3. |
| SC_BloodSoulPurgatory_Practice_Ret 18370818 | `[u32 err][u32 type][u32 small_crits][u32 big_crits][u32 slot][u32 soul_id][u32 exp_gained][u32 cur_exp][u32 times]` (TProcessorBloodSoul.BloodSoulPurgatory_Practice_Ret). Shows "Tested %0 times, S Critical*%1, L Critical*%2, obtained %3 EXP" (TONGLING_25–28). |
| CS_BloodSoulPurgatory_Customs_Req 25252113 | (empty). Also sent at login by TProcessorAccount.BloodSoulPurgatoryCustomsInitiReq once unlocked. |
| SC_BloodSoulPurgatory_Customs_Ret 18370833 | `[u32 err][u32 cur_custom_id][u32 reward_taken]`. reward_taken = 0 means today's claim is ready. |
| CS_BloodSoulPurgatory_Combat_Req 25252114 | (empty) |
| SC_BloodSoulPurgatory_Combat_Ret 18370834 | `[u32 err][u32 custom_id][u32 win]`. Then the battle (BattleType_BloodSoul). |
| CS_BloodSoulPurgatory_GetReward_Req 25252100 | (empty) |
| SC_BloodSoulPurgatory_GetReward_Ret 18370820 | `[u32 err][i16 n] n×[i16 award_type][u32 item_id][u32 count]`. Shows "Obtained %0 *%1". |
| SC_BloodSoulPurgatory_zero_Ret 18370819 | (empty). The daily reset, which zeroes the counters. |

**Worth it?** Yes, as a small daily job. It gives straight HP to the team.
- Free part: the daily jade claim, stage challenges until a loss or the cap, and practising with the jades they give.
- Silver part: 5 × 100k silver = 500k silver a day for 50 jutsu EXP. That is slow (Lv.1 needs 100 EXP), but harmless.

### Lab recipe (once a day, after the server day starts)
1. Open via the Activity icon. Wait for `SC_BloodSoulPurgatory_Initili_Ret` and `..._Customs_Ret`.
2. If `reward_taken == 0` and a stage has been passed: press **Get stuff**, then wait for `GetReward_Ret` (err 0, or 759 = already done).
3. **Challenge** the current stage. Repeat while `Combat_Ret` says win and no error. Stop on a loss or errors 752/753/749/751.
4. For each unlocked jutsu (`soul_id` ≠ 0), up to `5 - silver_times` times: press **Silver practice**. Each press sends no dialog. Check `Practice_Ret err == 0`. Stop on 747 "Not enough Silver" or 746 "Run out of Training attempts".
5. Optional jade use: press Gold practice (count 1) only while that jutsu's jade + Jade of Sage count ≥ 1.
   - **Any dialog that appears means it would cost gold → Cancel.**
   - Check that gold (CharBaseInfoUpdate "gold") did not change. Stop the module for the day if it did.
   - Never press Advanced unless ≥ 20 jades. Never tick "don't remind".
6. Never press: Gold practice without jades, Advanced, "Change"/exchange confirmations that mention gold, speed-ups.

## 2. Jinchuriki Awakening (`Processors.Game.Lobby.awaken`)

**Opening.** It is an Activity-bar icon (`TYPE_Activity_Awaken`).
- `TProcessorLobby.ProcessorsShortcutsOnActivityAwaken` → `FProcessorWindowManAwaken.ProcessorPlateSwitch` (a full-screen plate; panel MC_TransmigrationTrial).
- `Mount` sends C2S_Awaken_Get_Idolum_Info, Get_Log_Info and Get_Bag_Info, then opens the exploration panel.
- **Icon glow:** `AwakenLogicDate.CheckStatus` is true when any free-exploration timer has run out (`NextTimes ≤ server time`).

**What it is.** Explore three "statues" for skill pieces:
- type 1 "Seal · Gedo Statue", type 2 "10-tails · Gedo Statue", type 3 "Shinju".
- Synthesise pieces into **Awakening skills**. Each ninja can equip one normal and one special skill.
- Skill effects run from "Add 3% damage when the enemy HP is less than 10%" (Lv.1 Basic Beheading) up to Advanced Lv.3.
- Data: TAwakenConfig (pieces, DB 18952702, 331 rows), TAwakenSkillConfig (skills, DB 20449763, 165 rows), TAwakenExploration (DB 18988591, 126 rows).
- Synthesis (`C2S_Awaken_Synthesis_Skill_Info [u32 ×4]`):
  - Lv.1 skill = its 3 pieces + **silver** (TAwakenSkillConfig.SilverSynthesis: 100k, 200k, 400k, 500k, 1M, … 80M).
  - Lv.2/3 = 3 of the lower skill + silver.
- Decompose ("Disassemble all Green/Blue/Purple or below pieces?") with `C2S_Awaken_Auto_Fenjie [u32 1]`. It gives **Piece Dust** (11000001, "Used to redeem for exploration attempts").
  - TAwakenConfig.Decomposition: 1 dust per piece; skills give 3, 9, 27…
  - Its confirm dialog class is TUIGoldConfirmation, but the text names no cost.
- Redeem dust → Exploration Card with `C2S_Awaken_Exchange_Idolum_Info [u32 type]`. Cost: 50 / 100 / 500 dust for types 1 / 2 / 3 (AWAKEN_ChangeCount1–3 = 90600013–15). Free.

**Exploration ids** (`ThreeCell.GetIdByType`): id = 10,000,000 + 1,000,000×type + 100,000×sub + round.

| sub | Meaning | When the cell uses it | Cost (TAwakenExploration CostType/Cost) |
|---|---|---|---|
| 3 "Free Exploration" (1{t}300000) | the timer's free explore; label **"Free Explore"** (Str777_1) | `NextTimes[t] ≤ GetServerTick()` | free |
| 4 "Redeem Free Explorations" (1{t}400000) | uses an Exploration Card; label **"Explore Card(n)"** (Str777_2) | holding the type's card (90600021–23: Seal 14111278, 10-tails 14111279, Shinju card) | free (uses 1 card) |
| 1 "Normal Exploration", round = today's single count + 1 | label **"Explore"** (Str777_3) | otherwise | **type 1: rounds 1–10 silver** 200k, 300k … 1.1M; rounds 11–20 gold (10, 20). **Type 2: gold** 15–60. **Type 3: gold** 30–120. |
| 2 "Normal Bulk Exploration" | the "In Bulk" button (FMC_BigCampaign) | — | **always gold**: 100–500 / 200–1000 / 350–1750 |

- Daily caps: single 20 per type (90600006–08); bulk 3 per type (90600009–11); 90600001 = 10 (the silver rounds).
- Free-timer periods are probably 90600002 `[8,16,24]` hours (unverified).
- **Gold danger:**
  - Only CostType 2 (gold) shows a dialog, and the dialog does **not** name the cost.
  - The string is `TanKuangTipHtml` "to explore %1 ?" ("to explore One Time ?"), and its %0 (the cost) is dropped, so an OCR check for "Gold" won't see it.
  - If the dialog's "don't remind" box was ever ticked (`SixBooVec`), gold explorations are sent **with no dialog at all**.
  - So decide only from the server's counts and never press Explore on a type whose next round costs gold.

**Packets**:

| Message | Layout |
|---|---|
| S2C_Awaken_Get_Idolum_Info 18374401 (on open, and after each explore) | `[i16 n] n×[u32 type][u32 next_free_time (Unix s)][u32 redeemed_today][u32 redeem_used_today][u32 singles_today][u32 bulks_today]` (TUnstreamizerAwaken.UnstreamizationPerform → AwakenLogicDate NextTimesVec / DangRiYiDuiHuanCount / DangRiYiShiYongDuiHuanCount / DanCiCountVec / PiLiangCountVec). |
| C2S_Awaken_Search_Idolum_Info 25255684 (explore) | `[u32 exploration_id]` |
| S2C_Awaken_Search_Idolum_Info 18374404 | `[u32 err]`, then `[i16 n] n×[i16 type][u32 piece_id][u32 count]` (AwakenTanSuoBack). Shows "Successfully explored". Errors: 302 "Not enough explorations", 374 "Not enough exploration points". |
| C2S_Awaken_Exchange_Idolum_Info 25255685 (redeem dust) | `[u32 type 1-3]`. The reply is `[u32 err]` and bumps redeemed_today. |
| C2S_Awaken_Auto_Fenjie 25255690 | `[u32 1]`. Reply 18374410 `[u32 err][u32 dust]`. |
| S2C_Awaken_Get_Bag_Info 18374402 | `[i16 n] n×[u32 id][u32 count]`, then `[u32 CommonCount]` (general materials) |
| S2C_Awaken_Get_OnOff_Skill_Info 18374403 | **already sent at login, even at Lv.95:** `[i16 n] n×[u32 hero][u32 special_skill][u32 common_skill]`. Seen 10-22: 8 heroes, all 0. |
| C2S_Awaken_OnOff_Skill_Info 25255686 (equip) | `[u32][u32 hero][u32]` |

**Worth it?** Medium.
- Free daily part: the timer explorations (up to one per type when the timers run out) and any Exploration Cards.
- Silver part: type-1 rounds 1–10 cost 6.5M silver a day in total (200k + … + 1.1M). The silver goes up 100k per round, so the first 3–5 rounds are the cheap ones.
- Pieces turn into small damage skills that cost silver to synthesise.
- Dust from decomposing turns back into free explorations.

### Awakening recipe (every few hours: the timers refresh)
1. Open via the Activity icon (only when the icon glows, or once a day for the silver rounds). Wait for `S2C_Awaken_Get_Idolum_Info`.
2. For each type t (1, 2, 3), check the button label (OCR) **and** the server data before pressing the single "Explore" button:
   - `next_free_time ≤ now` → label "Free Explore" → press. It is free.
   - Else, holding the type's Exploration Card → label "Explore Card(n)" → press. It is free.
   - Else, type 1 only, and `singles_today < N_SILVER` (≤ 10; suggest 3–5 to keep silver) → press "Explore". It costs 200k + 100k×singles_today silver.
   - Otherwise skip. Never press it on type 2 or 3 without free or card, never type 1 past round 10, never "In Bulk".
   - After each press, wait for `S2C_Awaken_Search_Idolum_Info` (err 0) and the refreshed `Get_Idolum_Info`. If **any** dialog appears, Cancel and stop: it is a gold dialog.
3. Weekly or occasionally: decompose green-or-lower pieces (Auto_Fenjie), redeem dust for type-1 cards (50 each), synthesise Lv.1 skills when 3 pieces are on hand (silver), and equip them. Low priority; needs its own UI mapping.

### Not covered (Lab and Awakening)
- The real per-day stage-attempt count and cooldown of the Lab (server-side; only the errors 752/753 exist in the client).
- The jade-practice EXP: read `exp_gained` from Practice_Ret on the first live run.
- The Awakening free-timer periods.
- None of the windows' pixel positions; it all needs a live mapping pass at Lv.100.

## 3. Six Paths Arcanum and Samsara Land: common points

- Both open from **top activity-bar icons**:
  - Six Paths Arcanum: `TYPE_Activity_SixFairy` = 25, resource `Shortcuts_Activity_Btn_SixFairy`.
  - Samsara Land: `TYPE_Activity_RebirthRealm` = 26, resource `Shortcuts_Activity_Btn_RebirthRealm`.
  - Clicks go to `TProcessorLobby.ProcessorsShortcutsOnActivitySixFairy` / `...RebirthRealm` -> `ProcessorWindowsSwitch`.
  - Unlock config: `UNLOCK_SixFairy` 60130039 and `UNLOCK_RebirthRealm` 60130040, both Lv.100.
  - The icons need screen templates captured at Lv.100.
- **Both states arrive at every login.** `TProcessorAccount.ConstructRequestRoutines` sends `SixFairyCustomsInitReq` (CS_SixFairyMan_CustomsInitili_Req) and `RebirthRealmInitializeReq` (CS_RebirthRealm_AttributeInitili_Req). So after each reload the tap holds:
  - `SC_SixFairyMan_CustomsInitili_Ret`
  - `SC_RebirthRealm_AttributeInitili_Ret`
- **Icon glow** (`FOnEffectSign`):
  - Six Paths glows while today's rewards are unclaimed (GetRewardBtnState == 0).
  - Samsara glows while no difficulty has been chosen today (TodayChallengeTimes == 0).
- **Character EXP and vitality: unknown offline.**
  - Neither stage table has an EXP field. TSpiritStage has `Award` only, and TRebirth_battle has `Award` + `RecommendPower`.
  - Neither request path checks military orders on the client.
  - The help texts mention only daily attempts. Forbidden Jutsu Lab's help says "won't cost any Power"; these two don't say.
  - Measure after Lv.100 with experiments/exp_by_module.py (EXP), and with the `military_orders` value in SC_Account_CharBaseInfoUpdate around the fights.

## 4. Six Paths Arcanum (六道秘境, "Six-path Land" + "Jinchuriki Practice")

Help text (DB, LIUDAOMIJING_01/02):
- 3 challenges a day. A win costs no attempt; a loss costs 1.
- Each stage clear gives Jinchuriki Practice Pills, and every 5 stages a Promotion Pill.
- "Claim All to claim all available rewards every day".
- Jinchuriki Practice: each tail stage has 10 levels.
  - Promotion to the next tail has a success rate; "spend Gold to boost to 100%" (= never).
  - The attribute bonus goes to **all ninjas in the battle formation**.

**Client classes.**
- `Processors.Game.Lobby.SixFairy::TProcessorWindowSixFairyMain` handles packets and confirm dialogs.
- `TProcessorWindowSixFairy` has two panels:
  - `TProcessorWindowSixFairyManPanel` (stages): `MC_Btn_GetAward` = Claim All, `MC_Btn_GotoPractice`, `Btn_LevelupSixFair` = change statue (RI sets), stage tiles `CustomsUint.Btn_enter`, `FT_Count` = attempts left.
  - `TProcessorWindowSixFairyPanel` (practice): `Mc_GoldPractice` = single practice, `Mc_AdvancedPractice` = batch x100, `MC_BreakThrough`/`MC_BreakThroughEX` = normal promotion, `MC_StrongBreakThrough` = forced promotion (GOLD), `MC_GotoSixFairyPanel`.
- Data model: `SixFaryAllDataBase`.
- Opening the window (`Mount`) sends CustomsInitili_Req + AttributeInitili_Req.

**Tables.**
- TSpiritStage (0x16705690... dump offset 16705690, 120 rows): `[id][Name][BossName][NeedLevel][Armyid][Image][MonsterPoints=layer][Monsterposition][Award]`.
  - The Lv.100 set (NeedLevel 1) is ids 20700400–20700429: 30 stages in layers of 6/6/9/9. RI sets use NeedLevel 1001/2001/3001.
  - Awards across the 30 stages total **387 Practice Pills (14107080) + 45 Promotion Pills (14107081)**: 10–15 practice pills per stage, plus 5–8 promotion pills on boss tiles (Gaara, Naruto, Killer B...).
- TSpiritEnergy (offset 16615241, 300 rows): `[id][Name][EnergyLv 1-10][EnergyLy tail][UserLv][MaxExp][ExpAll][GoldCost=10][ItemId=14107080][ItemCost=1][BreakthroughgoldCost][GradePromoteItemId=14107081][Attribute][NeedTransLv]`.
  - 1-Tail needs UserLv 100, 2-Tail 105, 3-Tail 110, 4-Tail 115, 5-Tail 120...
  - 1-Tail Lv1 = +2000 Force/Chakra/Agi to every formation ninja. EXP for 1-Tail Lv1→10 totals 23,730.
- Config 6040xxxx:
  - 60400005 = 100: batch practice count.
  - 60400009 = 10: gold per practice without a pill.
  - **60400007 = 5: daily challenge allowance in the client (FAllCount); the help says 3.**
  - 60400010: forced-promotion gold [500, 1000, ...].
  - 60400013: promotion pills per tail [15, 60, 150, 300, 525, 840, ...].
  - 60400014: probably the success rate per tail in 1/10000 [8000, 8000, 7500, ...].
  - 60400003 = 10 and 60400004 = 100 are unnamed; possibly practice EXP and crit factors.

**Requests** (big-endian, after the packet id):

| Request | Payload | Sent by |
|---|---|---|
| CS_SixFairyMan_AttributeInitili_Req | (none) | window mount |
| CS_SixFairyMan_CustomsInitili_Req | (none) | login + mount |
| CS_SixFairyMan_Combat_Req | (none) | the next stage's Btn_enter; fights the stage after CurCustomsId |
| CS_SixFairyMan_GetReward_Req | (none) | Claim All |
| CS_SixFairyMan_Practice_Req | [u32 type][u32 count] | single = [1][1], batch = [2][100] |
| CS_SixFairyMan_Breakthrough_Req | [u32 0 normal / 1 forced] | buttons 7 / 8 |
| CS_SixFairyMan_ChangeStatue_Req | [u32] | Btn_LevelupSixFair (RI only) |

**Replies** (each starts with u32 error; 0 = OK):

| Reply | Layout after the error |
|---|---|
| SC_SixFairyMan_CustomsInitili_Ret (login + mount) | [u32 CurCustomsId = last cleared TSpiritStage id][u32 GetRewardBtnState 0 claimable / 1 claimed][u32 losses today][i16 n]×[i16 awardType][u32 item][u32 count] (the Claim All list)[u32 StageStatue] |
| SC_SixFairyMan_AttributeInitili_Ret | [u32 CurPetId = TSpiritEnergy id][u32 currExp][u32 goldTimes] |
| SC_SixFairyMan_Combat_Ret | [u32 CurCustomsId][u32 win] + battle report. win 0 adds 1 loss. Remaining = 5 − losses (`FT_Count`). |
| SC_SixFairyMan_Practice_Ret | [u32 ?][u32 small crits][u32 big crits][u32 CurPetId][u32 EXP added][u32 EXP now][u32 times]. Tip: "Practise %0 times, small Crit *%1, big Crit *%2, obtain %3 EXP". |
| SC_SixFairyMan_Breakthrough_Ret | [u32 ?][u32 success]. 1 = pet id +1; 0 = "Failed to break through." |
| SC_SixFairyMan_GetReward_Ret | [i16 n]×[i16 type][u32 item][u32 count]. Sets GetRewardBtnState=1 ("Rewards claimed, please come tomorrow."). |
| SC_SixFairyMan_ChangeStatue_Ret | [u32 StageStatue] |
| SC_SixFairyMan_ZeroReset_Ret | (none). The daily reset; the client closes the window. |

**Costs (`GoldPracticehFunF`, `BreakThroughFunF`, `WindowConfirmationSellOnOK`).**
- **Single practice** uses 1 Practice Pill when the bag has one. With 0 pills it opens "Spend 10 Gold to practice once?" (CONSUME_STRING_051, id 70270051).
  - **If that dialog's "don't remind me" box (`FUIWindowConfirmation.IsSelected`) was ever ticked, the 10-gold practice is sent with NO dialog.**
- **Batch practice (x100)** is free only when pills ≥ 100. Otherwise it is "Spend %0 Gold and %1 %2 to have batch practice %3 times?" (CONSUME_STRING_053), (100 − pills) × 10 gold. It skips the dialog if its box was ticked.
- **Normal promotion** (MC_BreakThrough/EX, type 7) has no dialog. It spends Promotion Pills (60400013 by tail) and can fail ("Failed to break through.").
  - It needs Lv.10 of the current tail ("Cannot break through, please upgrade first.", TONGLING_40).
  - It also needs the next tail's UserLv.
- **Forced promotion** (MC_StrongBreakThrough, type 8) asks "Spend %0 Gold and %1 %2 to have a Forced Promotion?" (CONSUME_STRING_052/055). It is sent without a dialog if ticked. **Never.**
- **Practice EXP is Jinchuriki EXP** (TSpiritEnergy), not character EXP.

**Worth it?** Yes. It is free with pills only and gives team-wide attributes. The daily Claim All for cleared stages is the steady pill income.

**Recipe** (once a day, after 0:00):
1. Read `SC_SixFairyMan_CustomsInitili_Ret` from the tap.
2. If GetRewardBtnState == 0: open the icon, then Claim All (`MC_Btn_GetAward`). Confirm with SC_SixFairyMan_GetReward_Ret.
3. Fight the next stage (its tile's enter button). Repeat while losses < 3: use the help's 3 until a live count shows the server allows 5, and stop at stage 20700429.
   - Read win/loss from SC_SixFairyMan_Combat_Ret.
   - Stop for the day on the attempts limit.
4. Practice panel:
   - Before every press, read Practice Pills (14107080) from the bag/tap. Press `Mc_GoldPractice` only while pills ≥ 1 and the tail level < 10.
   - Confirm each press with SC_SixFairyMan_Practice_Ret.
   - Any dialog mentioning Gold means cancel and stop.
   - Never `Mc_AdvancedPractice` unless pills ≥ 100.
5. At tail Lv.10: press `MC_BreakThrough` only if Promotion Pills ≥ the tail's cost (15 for 1→2) and character level ≥ the next tail's UserLv (105, 110...).
   - A failure is fine (retry while pills last).
   - **Never `MC_StrongBreakThrough`.**

## 5. Samsara Land (轮回之境)

Help text (DB, LUNHUIZHIJING_01-03 and the "Samsara Land" help):
- Opens at Lv.100.
- **One difficulty a day.** "Once entering the battle, players will not be able to change difficulty level."
- Completing a difficulty allows **one Wheel of Fate spin**: a permanent protagonist attribute. The bonus offered changes daily at 0:00.
- Higher difficulty gives more Samsara Stones.
- Samsara Stones upgrade **Rinne Six Paths / Six-Path Rebirth**: permanent protagonist attributes, 10 stars per path.
- The Reanimation Realm (pages 2–3, Reanimation Stones) needs RI-2.

**Client classes.**
- `Processors.Game.Lobby.RebirthRealm::TProcessorWindowRebirthRealmAllManager` handles packets.
- `TProcessorWindowRebirthRealmMainManager` holds the panels:
  - `TProcessorWindowRebirthRealmPanel`: 3 difficulty tiles per page, "Today's Challenge Chances: %0/1", recommended power, 3 auto buttons.
  - `TProcessorWindowCustomPanel`: the 10 stages, with `BTN_Recruit` = challenge on the next stage.
  - `TProcessorWindowDestinyCoronaPanel`: Wheel of Fate.
  - `TProcessorWindowSixRebirthPanel`: Six-Path Rebirth upgrade.
- Data model: `TRebirthRealmBaseData`.
- Opening the window (`Mount`) sends CS_RebirthMirror_HistoryInfo_Req.

**Tables.**
- TRebirth_battle (offset 17402645, 120 rows): `[id][BossName][Location][SStage][Image][Award json][RecommendPower]`.
  - Location 1/2/3 = Normal/Hard/Nightmare, 10 stages each. Each stage pays Samsara Stones (14107082).
  - Locations 4–9 are the RI realms (Reanimation Stones 14111299).

| Difficulty | Ids | Recommended power | Stones (stage 1 → 10) | Full clear |
|---|---|---|---|---|
| Normal | 10101–10110 | 102,150 → 331,866 | 10 → 19 | **145** |
| Hard | 10201–10210 | 378,660 → 991,236 | 20 → 29 | 245 |
| Nightmare | 10301–10310 | 1,080,570 → 2,076,006 | 30 → 39 | 345 |

- TRebirth (offset 17386517, 180 rows): `[id][Name][Nextid][Num = stones for this star][Property][Level]`.
  - Preta Path 1★ costs 100 stones, rising by 100 to 10★ (1,000), so Preta costs 5,500 in all.
  - Animal Path 1★ costs 1,100, …
  - Attributes rise from [[1,100],[3,100],[4,400],[2,320]].
- Config 60410001 = 14107082 (Samsara Stone).

**Requests:**

| Request | Payload | Sent by |
|---|---|---|
| CS_RebirthRealm_AttributeInitili_Req | (none) | login |
| CS_RebirthRealm_Combat_Req | [u32 difficulty 1 Normal / 2 Hard / 3 Nightmare (4–9 = RI pages)] | `BTN_Recruit` on the next stage (`Chanllge_BtnF`) |
| CS_RebirthRealm_turntable_Req | (none) | Wheel "Begin" (`BeginFunF`). Needs IsPassCustom (the difficulty's last stage cleared) and spins > 0, else TONGLING_52/51. |
| CS_RebirthRealm_Upgrade_Req | (none) | Six-Path Rebirth upgrade. The client checks stones ≥ need, else "Not enough Samsara Stones". |
| CS_RebirthMirror_AutoFightReq | [u32 index] | an auto button. **Needs "Clear all %0 stages and reach Lv.%1 Kaguya Power"** (TONGLING_100). |
| CS_RebirthMirror_HistoryInfo_Req | (none) | window mount |

Kaguya Power is a gold-bought subscription: "spend %0 Gold to unlock the Kaguya Power for %1 day(s)", CONSUME_STRING_068. **Auto challenge is not available F2P; never press it.**

**Replies** (u32 error first):

| Reply | Layout after the error |
|---|---|
| SC_RebirthRealm_AttributeInitili_Ret (login) | [u32 TodayChallengeTimes 0/1][u32 todayChallengeType 0 = none chosen, else difficulty][u32 CurCustomId = last cleared TRebirth_battle id][u32 TurntableTurnTimes = wheel spins left][u32 SixSamsaraId = current TRebirth id][i16 n]×[u32 attr type][f32 value][i16 n]×[u32 attr type][f32 value] (the wheel / rebirth attribute lists) |
| SC_RebirthRealm_Combat_Ret | [u32 CurCustomId][u32 ?][u32 TurntableTurnTimes] + battle report. The next stage = CurCustomId+1; IsPassCustom when that id doesn't exist (after x10). |
| SC_RebirthRealm_turntable_Ret | [u32 attr type][f32 value][u32 spins left] |
| SC_RebirthRealm_Upgrade_Ret | [u32 new SixSamsaraId] |
| SC_RebirthMirror_AutoFightRet | [u32 spins][u32 stones received][u32 CurCustomId] |
| SC_RebirthMirror_HistoryInfo_Ret | 9 × u32: the best cleared stage id per difficulty slot. > 0 makes that auto button clickable, if Kaguya allows. |

**Costs:**
- Challenges and the wheel: no gold or silver on the client side.
- The Six-Path upgrade costs Samsara Stones only.
- Only the auto button (Kaguya) and the countdown "Auto acceleration costs %0 Leap Rune Stones" (TONGLING_59) involve paid things. Never touch them.

**Worth it?** Yes, as a short daily.
- It is up to 10 fights on Normal, 145 stones, 1 wheel spin.
- It gives permanent protagonist attributes.
- Pajeet (~583k) clears Normal (≤332k) and maybe Hard stages 1–4 (≤545k).

**Recipe** (once a day after 0:00, decided from the login message):
1. Read `SC_RebirthRealm_AttributeInitili_Ret`.
   - If TodayChallengeTimes == 0, choose the **highest difficulty whose stage-10 recommended power ≤ our power**: Normal ≤ 331,866, Hard ≤ 991,236, Nightmare ≤ 2,076,006. At 583k that is Normal.
   - A partly cleared harder difficulty gives fewer stones (Hard 1–4 = 86) and no wheel spin.
2. Open the icon, click that difficulty's tile, then `BTN_Recruit` on the next stage, repeatedly.
   - Track CurCustomId from SC_RebirthRealm_Combat_Ret until x10 is cleared.
   - Whether a loss costs anything is unknown, so stop after 2 consecutive losses or a refused challenge.
   - "Cannot enter" means another difficulty was already chosen today. "The stages have been cleared" means done.
3. If TurntableTurnTimes > 0 after the full clear: Wheel of Fate → Begin, once. Check SC_RebirthRealm_turntable_Ret.
4. Six-Path Rebirth panel: Upgrade while Samsara Stones (bag item 14107082) ≥ the next star's Num. Check SC_RebirthRealm_Upgrade_Ret.
5. Never press the auto buttons or any accelerate/countdown control.

## Statehook decoders worth adding (layouts above)

- SC_SixFairyMan_CustomsInitili_Ret
- SC_SixFairyMan_Combat_Ret
- SC_SixFairyMan_Practice_Ret
- SC_SixFairyMan_GetReward_Ret
- SC_RebirthRealm_AttributeInitili_Ret
- SC_RebirthRealm_Combat_Ret
- SC_RebirthRealm_turntable_Ret
- SC_RebirthRealm_Upgrade_Ret

Check each against the first live capture after Lv.100.
