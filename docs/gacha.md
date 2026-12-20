# Ninja Gacha (Functions → "Gacha"): draws, cards, the no-gold rule (research, 2026-10-25)

**Status: research only. Nothing was sent, clicked or run.** Sources:
- the offline disassembly of `TApplication.swf` (`abcfile.py ... classes / dis / xref`): `Processors.Game.Lobby.Recruit::*`,
  `Logics.Recruit::*`, `TUnstreamizerRecruit`, `TWindowActivity`, `TProcessorWindowPoint`;
- the game database (`TDrawNinja`, `TDrawNinjaArchive`, `TDrawNinjaConfig`, `TDrawNinjaMall`, `TConfigValue` 994000xx,
  `TSystemLanguage` 70170129/70170130, `TDailyAward`, `TArticle`, `TNewMall`, `data/error_codes.json`);
- read-only tap reads at ~18:35 (`statehook.bag()`, `wallet()`, `team()`, `latest()`, `messages()`).

Scratch scripts and dumps: session scratchpad `gacha/` (`dump.py`, `recruit_all.txt`, `tables.py`, `sums.py`, `tapread*.py`).

The client calls it **Recruit** in code; the in-game help calls it **"Ninja Gacha"** and the unlock config names it
"忍者抽卡" (ninja card draw, `TConfigValue` 60130072). `docs/menus.md` / `docs/feature-sweep.md` list it as "gold draws":
**that is wrong**, a draw costs a recruit scroll (section 2).

## 0. Short version

- **What a draw gives:** a ninja *card* (not a ninja) for the card album ("Archive"). 261 cards, graded A / S / SR / SSR.
- **"Clicking through the cards to get the bonus"** is the Archive step, not the draw popup:
  - the result popup only shows the drawn cards (no flip, no clicks: `TUIRecruitNinjaImage` has no listener);
  - in the Archive you click each glowing card and press **Activate** (first copy) or **Ascend/Upstar** (more copies).
    Each is its own request; both are free (no currency field, no dialog).
- **Activation = a flat stat for the whole army:** +500 to +2,000 of one stat (Speed, PhysATK, PhysDEF, StratATK,
  StratDEF or HP); five SSR cards give **+6,000 Speed**. All 261 activated = +83,500 Speed, +58,500 PhysDEF, +57,000
  StratDEF, +59,000 StratATK, +52,500 PhysATK, +57,500 HP *per ninja*. With the measured weights (`docs/enchant.md`:
  Speed 0.83 BP, PhysDEF 0.40, StratDEF 0.19) one A card with +500 Speed is ~415 BP on each fielded ninja.
- **Ascending = % for that one ninja only:** 1★ +2% Damage rate … 5★ +8% Damage rate and +8% Avoid-injury rate.
  Copies needed: 1 to activate, then 3 / 6 / 10 / 15 / 21 (56 per card for 5★).
- **Ninjutsu milestones ("Ninjutsu Rewards"):** card points unlock % buffs for Vanguards / Assaulters / Supports
  (+8% Avoid injury at 1,000 … +30% HP at 5,000 … +15% Damage rate at 20,000) plus item gifts: 20-200 more Common
  scrolls each, 100 Super Potency Pills at the first one.
- **There is no free draw, no timer, no daily counter in the client.** Every draw spends a scroll:
  - **Common recruit scroll 14111471** for the standard tab (1 per draw, 10 per x10: no x10 discount);
  - **Xmas Recruit Scroll 14111473** for the time-limited tab (the client's config; the Six path scroll 14111472 is
    the other limited-tab scroll, unverified which one the server takes).
- **F2P scroll sources:** Daily Task ladder **60-point chest** (1 scroll a day at Lv90+), the Gacha shop
  (**10 shop points = 1 scroll**, 1 point per scroll spent), and the Ninjutsu milestone gifts. The Mall sells one for
  150 gold (never).
- **Bag now (10-25 ~18:35): 0 Common, 0 Six path, 0 Xmas scrolls.** Today's Daily Task stopped at 40 points (chests 15
  and 30 claimed, `is_award` 3), so today's scroll chest was not reached. Gold 303, coupons 5,499 (tripwire baselines).
- **No-gold rule** (section 2.4): draw only with the tab's scroll in the main bag (≥ the count), never type 2 unless the
  server says the tab is open, activate / ascend only what the server's counts cover, claim only the normal gift track,
  buy only Common scrolls with shop points; gold and coupons checked after every send.

## 1. What the Gacha is

### 1.1 How it opens

- Functions panel (`TWindowActivity.InitializationActivitys`): `TYPE_Activity_Recruit` sits between
  `TYPE_Activity_GlobalBoss` (Endless Trial) and `TYPE_Activity_CrossSlave` (Master&Slave GLOBAL), as seen on 10-25.
- Click → `TProcessorShortcuts.ProcessorActivityOnClick` → `FOnActivityRecruit` →
  `TProcessorLobby.ProcessorsShortcutsOnActivityRecruit` → `ProcessorWindowsSwitch(FProcessorRecruit)` →
  `TProcessorRecruit.Mount` (m15752):
  - first open of a game load (`FIsResourcesLoadCompleted` false): `Load()` on all five windows (main, Archive, Preview,
    Level Gifts, Shop) and return;
  - once loaded: show the main window, send **`CS_Recruit_Info_Req`** and **`CS_Recruit_WarOrder_Info_Req`** (both empty,
    read-only).
- All `SC_Recruit_*` replies reach `TProcessorRecruit` through `TProcessorLobby.PacketPerform_ProcessorRecruit`
  (ids `PACKETID_SC_Recruit_Base` … `_End`).

### 1.2 The five windows

| Window (class, scene) | Buttons (instance names) | What they do |
|---|---|---|
| Main `TProcessorWindowRecruit` (`MC_Recruit`) | `MC_Tab_0` / `MC_Tab_1`, `BTN_DrawOne`, `BTN_DrawTen`, `BTN_Archive`, `BTN_Perview`, `BTN_Mall`, `BTN_Close`, `BTN_Help` | Tab 0 = standard pool (type 1), tab 1 = time-limited pool (type 2, hidden unless `SC_Recruit_Open_Ret` says open; its date text comes from `TConfigValue` 99400008, still "2025-12-19 … 2025-12-23"). Draw one / Draw ten send at once (no confirm). |
| Draw result popup `TUIWindowRecruitAlert` (`MC_alert`) | `BTN_OK`, `BTN_Recruit` | Shows the drawn cards, 5 per row; SSR cards play an effect. `BTN_OK` only hides it. **`BTN_Recruit` = draw again** with the same type and count (`OnClickBTNRecruit` m48500 → `CS_Recruit_Draw_Req`). |
| Archive `TProcessorWindowRecruitArchive` (`MC_RecruitArchive`) | grade tabs (A/S/SR/SSR, by the tab name's 3rd `_` part), 16 cards a page (4 columns), `BTN_Prev/Next`, `BTN_Activate` / `BTN_Upstar` (one of the two shows for the selected card), `BTN_LevelGift`, `TF_score`, `TF_point`, `TF_Attribute_0..5` (the army total) | The card step (section 3). |
| Ninjutsu Rewards `TProcessorWindowRecruitLevelGifts` (`MC_RecruitLevelGifts`) | per row `BTN_Award` (normal track), `BTN_SpecAward` (top-up track) | Milestone gifts (section 3.3). |
| Shop `TProcessorWindowRecruitMall` (`MC_RecruitMall`) + quantity dialog `TUIWindowRecruitBuyGoods` | slot click → dialog `BTN_Reduce/Add`, OK | Buys with shop points only (`TDrawNinjaMall.Integration`). |
| Preview `TProcessorWindowRecruitPerview` | card list | Client-only list of the pool (`TDrawNinja` rows of the current type). |

The visible button captions are art in the SWF and weren't read (unverified wording: "Draw once", "Draw 10 times",
"Activate", "Ascend").

### 1.3 The pools and the cards (game data)

- `TDrawNinja` (429 rows) = pool entries: `Type` 1 = standard pool (261 rows, every card: 93 A, 70 S, 45 SR, 53 SSR),
  `Type` 2 = time-limited pool (168 rows: the S, SR and SSR cards only). `Ninjaid` = the card = the ninja's hero id.
- `TDrawNinjaArchive` (261 rows, keyed by hero id) = the card's **activation stat** (`AddAttribute`, flat):

| Grade | Cards | Activation stat (cards) |
|---|---|---|
| A | 93 | +500 (58), +1,000 (35) |
| S | 70 | +1,000 (23), +1,500 (47) |
| SR | 45 | +1,500 (11), +2,000 (34) |
| SSR | 53 | +2,000 (48), **+6,000 Speed** (5: Ultra Instinct Goku 11110150, Boa Hancock 11110165, Daiguren Tōshirō 11110181, Hades 11110192, Kamado Nezuko 11110204) |

  The stat is one of 11 Speed, 16 PhysATK, 17 PhysDEF, 20 StratATK, 21 StratDEF, 101 HP (names from
  `CONST_COMMON.BASEATTRIBUTENAMES` / `STRING_COMMON.STRINGS_BASEATTRIBUTENAMES`).
- `TDrawNinja.Star1..Star5` (identical for every card) = the **ascension stat for that ninja only**; each row is the
  total at that star (the Archive shows only `StarVec<star>`):

| Star | Damage rate (28) | Avoid injury rate (29) | Copies for this star (`TConfigValue` 99400002 `[3,6,10,15,21]`) |
|---|---|---|---|
| 1 | +2% | - | 3 |
| 2 | +2% | +2% | 6 |
| 3 | +3% | +3% | 10 |
| 4 | +5% | +5% | 15 |
| 5 | +8% | +8% | 21 |

- In-game help (`TSystemLanguage` 70170129 "Ninja Gacha"), condensed: scrolls draw cards; common scrolls come from
  daily tasks; each scroll spent gives 1 shop point; **activation stats go to the entire army, ascension stats only to
  the original ninja**; activating and ascending give "Ninjutsu" points that unlock the milestone attributes and gifts;
  A/S/SR/SSR start at 1/2/4/8 Ninjutsu and 1-5★ multiply it by 2/3/4/5/8.
  - That scale can't reach the milestones (all 261 cards at 5★ would be 6,696 < 23,000), so the server's numbers
    differ (`TConfigValue` 99400005 `[1,2,3,5,8]` may be the real multipliers). **Unverified:** read the server's
    `score` instead of computing it.
- **Pajeet's formation all have cards** (tap `team()` 10-25): Reanimated Madara 11110047 (A, +1,000 StratATK), Warm
  Hinata 11210311 (S, +1,000 PhysDEF), Uzumaki Naruto 11200004 (A, +500 PhysDEF), Hyuuga Neji 11200001 (A, +500 Speed).
  Pajeet himself (11100001) has none. Bench: Hinata 11110008, Kiba 11100102, Iruka 11100101.
- Drop rates are not in the client. `TConfigValue` 99400001 = 40, 99400006 = 5000, 99400010 = 8000 and 99400007 =
  14111471 are read by no client code (server-side: odds or a pity count, **unverified**).

### 1.4 How strong

- **Activation is the big one** (whole army, flat). "Entire army" = every fielded ninja (unverified whether the main
  character counts). Per ninja, with the measured BP weights:
  - A +500 Speed ≈ 415 BP, A +1,000 PhysDEF ≈ 400 BP, SR +2,000 Speed ≈ 1,660 BP, SSR +6,000 Speed ≈ **5,000 BP**;
    times 4-5 fielded ninjas. For scale: Hinata's Thunder Belt E10 is ≈ 4,800 BP (`docs/enchant.md`).
  - PhysATK has measured 0 BP (but still does damage); StratATK and HP weights aren't measured.
- **Ascension** only matters for fielded ninjas' cards (+8%/+8% at 5★ on that ninja), but every ascension also adds
  Ninjutsu toward the milestones, so all copies are worth spending.
- **Milestones** (`TDrawNinjaConfig` 20000001-10; positions from help 70170130):

| Ninjutsu | Attribute | Position | Normal gift (`Gifts`) |
|---|---|---|---|
| 1,000 | Avoid injury +8% | Vanguard | 20 Common scrolls, 100 Super Potency Pills |
| 3,000 | Damage rate +10% | Assaulter | 5 Six path scrolls, 200 S Weapon Enhance Talismans |
| 5,000 | HP (209) +30% | Support | 30 Common scrolls, 20 Equipment Update Stones |
| 7,000 | PhysATK +15% | Vanguard | 10 Six path scrolls, 40 Accessories Update Stones |
| 9,000 | PhysDEF +15% | Vanguard | 40 Common scrolls, 500 Clan badge stones |
| 11,000 | StratATK +8% | Assaulter | 15 Six path scrolls, 70 Chakra Nature Packs |
| 14,000 | StratDEF +8% | Assaulter | 50 Common scrolls, 100 King's Stones |
| 17,000 | Avoid injury +15% | Support | 80 Common scrolls, 150 Jade Crystals |
| 20,000 | Damage rate +15% | Support | 120 Common scrolls, 70 Badge Shards |
| 23,000 | Speed +8% | All | 200 Common scrolls, 200 Perfect Fruit Packs |

  `Topupgifts` (the second track) holds the same items; see 3.3.

## 2. Every way to draw, and what it costs

### 2.1 The draw request

| | |
|---|---|
| Request | `CS_Recruit_Draw_Req` **25263236** = `[i32 type][i32 count]`, big-endian, nothing else |
| Sender | `TProcessorRecruit.PerformPacket_CS_Draw_Req(int, int)` (m15740): **plain ints**, no checks |
| Callers | `TProcessorWindowRecruit.OnClickDraw` (m33752) = `(tab+1, 1)`, `OnClickDrawTen` (m33753) = `(tab+1, 10)`, popup `OnClickBTNRecruit` (m48500) = the last `(type, count)` again |
| Reply | `SC_Recruit_Draw_Ret` **18381956** = `[i32 err][i32 type][i32 count][u16 n]` then n × `[u32 hero][u32 activate][u32 star][u32 copies]` (`TUnstreamizerRecruit.UnstreamizationPerform` m33785): the drawn cards with their new totals; a duplicate in a x10 is likely listed twice (unverified) |
| Errors | non-zero `err` → `EffectGenerateTextByErrorCode`. Likely: 1447 "Time-limited recruitment closed!"; for a missing scroll probably 18/1439 "Not enough materials" (**unverified**) |

No client code shows a cost, a confirmation, a "don't remind" box or a gold dialog anywhere in the Recruit classes
(`grep` of every Recruit method: no `Gold`, `Recharge`, `FUIGoldConfirmation`). So whatever the server does with a
short bag happens silently.

### 2.2 Costs per path (`TConfigValue` 99400003 / 99400004: `[draws, item, items taken, shop points]`)

| Path | Cost | F2P? |
|---|---|---|
| Type 1, x1 | 1 Common recruit scroll 14111471, +1 shop point | **yes, the only routine draw** |
| Type 1, x10 | 10 Common recruit scrolls, +10 points (no discount: same as 10 x1) | yes, when ≥ 10 scrolls (fewer round trips) |
| Type 2 (time-limited tab), x1 / x10 | 1 / 10 Xmas Recruit Scrolls 14111473 per the client config (`FunctionDesc` of Six path scroll 14111472 says it is for the random limited "Six path recruit"; the server's current config may name 14111472). Only while `SC_Recruit_Open_Ret` says open, else error 1447 | only with that scroll in the bag |
| Popup "draw again" (`BTN_Recruit`) | the same as the draw it repeats | treat as a new draw (same checks) |
| Any draw with too few scrolls | **unknown server behavior**: refusal is likely (no gold price exists for a draw), but the server has filled shortfalls with gold elsewhere (Make Equip, S.Wpn Enhance) | **never** |

There is **no refresh**, no free daily draw and no timer: `TRecruitData` holds only the card list, `Score` and `Point`.

### 2.3 Where scrolls come from

| Source | Amount | Notes |
|---|---|---|
| Daily Task points ladder, **60-point chest** (`TDailyAward` 34/44/54, brackets Lv90 / 110 / 1050) | 1 Common scroll a day | The bracket is the last `Level1` ≤ main level (`TProcessorWindowPoint.ListTextUpdate`); Pajeet Lv100 → row 34. `dailytask` already claims ladder chests, but **10-25 ended at 40 points** (10/10 tasks, chests 15 and 30): reaching 60 needs ~20 more points (Target-Task bonus or a doubled day, unverified). |
| Gacha shop (`TDrawNinjaMall` 11101001) | 1 Common scroll per **10 shop points** | 1 point per scroll spent, so a 10% rebate. Six path scroll (11101002) costs 50 points. |
| Ninjutsu milestone gifts | 20-200 Common, 5-15 Six path (table 1.4) | one-time each |
| `TItemAward` 14901224/25/29 packs, SVIP packs (`TConsumeVip` 19/20), top-up reward (`TConfigValue` 60380129, needs a 400 top-up) | 2 / 200-500 | event packs unverified; SVIP and top-up are paid |
| Mall `TNewMall` 11101173 "Common Recruit Scroll*1" | 1 a day | **150 gold (currency 3): never** |

Bag read 10-25 ~18:35 (`statehook.bag()`, 127 stacks): no 14111471, 14111472 or 14111473 stack. (Only Recruit
*Proofs* 14107058-62, which are the Name Hall's, not the Gacha's.)

### 2.4 The no-gold rule a bot must enforce

1. **Draw only type 1** (type 2 only while the newest `SC_Recruit_Open_Ret` this load has `open` ≠ 0 *and* its scroll
   is in the bag), **count 1 or 10**, and only when the **main bag** (not the temporary bag) holds **≥ count** of the
   tab's scroll, counted from `statehook.bag()` right before the send.
2. One draw at a time: wait for `SC_Recruit_Draw_Ret` (err 0) and the scroll stack's decrease before the next one.
3. **Never press the popup's `BTN_Recruit`** by click unless rule 1 holds again; close the popup with `BTN_OK`.
4. Activate only cards with `activate == 0 and copies ≥ 1`; ascend only `activate == 1 and star < 5 and copies ≥
   [3,6,10,15,21][star]`, from the newest server list (the client's own glow rule, `TUIRecruitItem.Update` m48454).
5. Claim only the **normal** gift track (type 1) of rows the server lists with `reward == 0` (type 2: see 3.3).
6. Buy only the Common scroll in the Gacha shop, only with `point ≥ 10 × qty` (error 1448 "No enough points!").
   Never the Mall's 150-gold scroll.
7. Never send `CS_Recruit_Recovery_Req` (25263239): the client has no sender and no reply handler for it.
8. **Tripwire:** read `wallet()` gold and coupons before and after every send; any decrease → stop the module for good
   (a `data/gacha_stopped` file, like `data/swpn_enhance_stopped`) and notify.

## 3. The card step after a draw

### 3.1 The popup is display only

`SC_Recruit_Draw_Ret` → `TProcessorRecruit.PerformPacket_SC_Draw_Ret` (m15739) updates the card list, refreshes the
Archive, and opens the popup with all drawn cards at once (`TUIWindowRecruitAlert.UpdateUI` m48496). Nothing is sent
until a button is pressed; `BTN_OK` (`OnClickButtonOk` m48501) is client-only. **No packet, no cost, nothing to
"reveal".**

### 3.2 Activate and Ascend (the bonus)

In the Archive, clicking a card (`TUIRecruitItem.OnClickSelf` → `UpdateCurrentRecruitInfo` m33673) selects it; the
window shows `BTN_Activate` when `activate != 1`, else `BTN_Upstar`. `TF_Count` shows `copies/1` before activation and
`copies/need` after.

| Action | Request | Sender | Reply |
|---|---|---|---|
| Activate | `CS_Recruit_Activate_Req` **25263237** = `[i32 hero]` | `TProcessorRecruit.PerformPacket_CS_Activate_Req(int)` (m15738), from `ProcessorOnActivate` (m33678) | `SC_Recruit_Activate_Ret` **18381957** = `[i32 err][u16 n]` n × `[u32 hero][u32 activate][u32 star][u32 copies]` |
| Ascend | `CS_Recruit_UpStar_Req` **25263238** = `[i32 hero]` | `PerformPacket_CS_UpStar_Req(int)` (m15736), from `ProcessorOnUpStar` (m33677) | `SC_Recruit_UpStar_Ret` **18381958**, same layout |

- Both are free: no currency or option field, no dialog. Errors seen in the table next to the Gacha's: 1445 "Already
  reached max!" (5★), 1446 "Lack of ninja cards!" (too few copies). Whether ascension consumes the copies is
  server-side (likely; unverified).
- The client's "ready" glow (`TUIRecruitItem.Update`): **activate** when `activate == 0 and copies > 0`; **ascend**
  when `activate == 1 and star < 5 and copies ≥ [3,6,10,15,21][star]`. Never-drawn cards are greyed (`isDrawed` false)
  and must not be sent (the client shows Activate on them too).
- **Done** when no card in the newest server list meets either rule.

### 3.3 Ninjutsu Rewards (milestone gifts)

| | |
|---|---|
| Info | `CS_Recruit_WarOrder_Info_Req` **25263240** (empty), `TProcessorRecruit.PerformPacket_CS_WarOrder_Info_Req()` (m15742) |
| Info reply | `SC_Recruit_WarOrder_Info_Ret` **18381960** = `[u16 n]` n × `[u32 id][i32 reward][i32 top_reward]`, then `[i32 score]`; **no error field** (`UnstreamizationRecruitWarOrder` m33788) |
| Claim | `CS_Recruit_WarOrder_Reward_Req` **25263241** = `[i32 id][i32 type]`, type 1 = `GIFTS_NORMAL` (`BTN_Award`), 2 = `GIFTS_TOPUP` (`BTN_SpecAward`); `TProcessorWindowRecruitLevelGifts.PerformPacket_CS_WarOrder_Reward(int, int)` (m33770) |
| Claim reply | `SC_Recruit_WarOrder_Reward_Ret` **18381961** = `[i32 err][i32 id][i32 type]` |

- Row state (`TUIRecruitLevelGifts.SetDate` m48512): `reward == 1` claimed ("Got"), `reward == 0` claimable (glow),
  other = not reached (the exact value is unverified). `top_reward == 0` enables `BTN_SpecAward`, `1` = claimed.
- The top-up track presumably opens only after a top-up (`GIFTS_TOPUP`, unverified). The claim packet has no currency
  field, so a type-2 claim can't buy anything by itself, but what `top_reward` Pajeet gets is unknown. Note the
  Archive's gift-button glow (`UpRewardState` m33768) also lights for `top_reward == 0`. The bot sends type 2 only if
  a supervised Info read shows `top_reward == 0` on a reached row **and** Keshav OKs it; until then, never.
- The milestone *attributes* appear to apply by score alone (help: "according to the number of Ninjutsu, you can
  activate the map attribute"); only the item gifts need a claim (unverified).

### 3.4 Score and shop points

- `SC_Recruit_Info_Ret` **18381955** = `[i32 err][u16 n]` n × `[u32 hero][u32 activate][u32 star][u32 copies]` (every
  card held), then **`[i32 score]`** (Ninjutsu) **`[i32 point]`** (shop points). Only cards in the list are "drawn".
- Draw / Activate / UpStar replies don't carry score or points: re-send Info for fresh numbers.
- Shop: `CS_Recruit_Buy_Req` **25263242** = `[u32 template][u32 qty]` from `TProcessorRecruit.ProcessorOnMallBuy(Object,
  uint qty, uint template)` (m15745; the dialog's `WindowOnOk` m33698 passes `(qty, template)`); reply
  `SC_Recruit_Buy_Ret` **18381962** = `[i32 err]` (1448 = not enough points). Points only.
- `SC_Recruit_Open_Ret` **18381963** = `[u32 open][u32 ?]` (server push, no request): `open == 0` hides the limited tab.
  None arrived in the 18:28 load (118 messages), so the limited tab is presumably closed (unverified).

None of these has a decoder in `statehook.DECODERS` yet, and none was in the tap on 10-25 (the window wasn't opened
since the 18:28 reload; the recorded taps of 10-22/23 have none either).

## 4. Does a reply need the window built? Wrappers

**Yes, every reply except Buy.** The handlers write straight into window objects that exist only after each window's
`ResourcesPerform_UIDispatch`, which runs after the first Gacha open of a game load (`Mount` → `Load()`):

| Reply | Writes into | Throws before the first open because |
|---|---|---|
| Info | Archive `UpdateUI` (`FMCScene.TF_score`, `FRecruitItemList`, `FUIPage`) + Shop `UpdateNinjaPointUI` (`FTF_NinjaPoint`) | null scene / label |
| Draw | Archive `UpdateUI` + main `UpdateUI` → `FUIWindowRecruitAlert` | the popup object is made in the main window's UIDispatch |
| Activate / UpStar | Archive `UpdateUI` | null scene |
| WarOrder Info / Reward | Level Gifts `UpdateUI` (`FResPanel.MC_List`, scroll bar) / `ProcessorUpReward` | null panel |
| Buy | `EffectGenerateText` only | safe |
| Open (push) | main `SetTabShowOrHide` (`FUITab`) | server-timed, not ours |

So the module opens **Functions → Gacha once per game load** (one click; it builds all five windows and sends the two
read-only queries itself), closes it, and only then sends directly. Suggested additions in `statehook.py`, all in the
style of `nwFortify` / `nwWorldMatchBuy` (4 = not built: check the four scene fields `TProcessorWindowRecruit.FMCScene`,
`TProcessorWindowRecruitArchive.FMCScene`, `TProcessorWindowRecruitMall.FTF_NinjaPoint`,
`TProcessorWindowRecruitLevelGifts.FResPanel` are non-null, multinames taken from those classes' own code), registered
on `TProcessorRecruit` (it has its own `PacketRegisterRoutines`, m15730):

| Callback | New method on `TProcessorRecruit` | Body | `direct.py` arg check | Python checks before the call |
|---|---|---|---|---|
| `__nwRecruitInfo` | `nwRecruitInfo()` | `PerformPacket_CS_Info_Req()` + `PerformPacket_CS_WarOrder_Info_Req()` (read-only) | none | - |
| `__nwRecruitDraw` | `nwRecruitDraw(count:int)` | `PerformPacket_CS_Draw_Req(1, count)`: **type fixed at 1** inside the method | `count in (1, 10)` | bag 14111471 ≥ count; gold/coupons after |
| `__nwRecruitActivate` | `nwRecruitActivate(hero:int)` | `PerformPacket_CS_Activate_Req(hero)` | hero is a `TDrawNinjaArchive` id | server list: `activate == 0`, copies ≥ 1 |
| `__nwRecruitUpStar` | `nwRecruitUpStar(hero:int)` | `PerformPacket_CS_UpStar_Req(hero)` | same | `activate == 1`, star < 5, copies ≥ need |
| `__nwRecruitGift` | `nwRecruitGift(id:int)` | `FProcessorWindowRecruitLevelGifts.PerformPacket_CS_WarOrder_Reward(id, 1)`: **type fixed at 1** | `20000001 ≤ id ≤ 20000010` | WarOrder row `reward == 0` |
| `__nwRecruitBuy` | `nwRecruitBuy(qty:uint)` | `ProcessorOnMallBuy(null, qty, 14111471)`: **template fixed** | `1 ≤ qty ≤ 99` | `point ≥ 10 × qty`; bag not full |

A time-limited-tab draw is left out on purpose (add a separate, type-2-only method if Keshav wants it during an
event). Plus decoders for the eight `SC_Recruit_*` layouts above and a reader that merges Info + later Draw/Activate/
UpStar lists into "the server's card table".

## 5. Daily recipe for Pajeet (F2P)

**Every lap, cheap check (no window):** `ready()` = bag has ≥ 1 Common scroll, or the last Info said `point ≥ 10`, or
a card/gift is ready in the merged server table. Today that is false (0 scrolls), so the module costs nothing until a
scroll arrives.

**When ready:**
1. If the wrappers return 4: Functions → Gacha (one click), wait for `SC_Recruit_Info_Ret`, close. Else
   `__nwRecruitInfo` and wait for both Info replies.
2. Shop: `__nwRecruitBuy(point // 10)` (Common scrolls only), wait for `SC_Recruit_Buy_Ret` err 0 and the bag stack.
3. Draw: while the main bag holds Common scrolls: x10 while ≥ 10, else x1; one at a time, each reply checked, gold and
   coupons checked.
4. Activate every card with `activate == 0, copies ≥ 1` (highest activation stat first; any order works, all are
   free).
5. Ascend: the formation's cards first (Hinata 11210311, Madara 11110047, Naruto 11200004, Neji 11200001: their
   +%/+% goes to them), then every other ready card (for Ninjutsu). Repeat until nothing is ready.
6. `__nwRecruitInfo` again; claim every WarOrder row with `reward == 0` (type 1). Its gifts may hold more scrolls:
   back to step 3.
7. Log scrolls spent, cards drawn (grade), activations, stars, score, points.

**Feed it:** have `dailytask` reach the **60-point ladder chest** (it is the only steady scroll: 1 a day). Today's
10/10 tasks gave 40 points; the Target-Task bonus or Double Reward doubling is what lifts it to 60 (unverified).

**Never press / send:** a draw without the scrolls in the main bag; the popup's draw-again (`BTN_Recruit`) unless the
bag covers it again; the time-limited tab unless it is open and its scroll is held; `BTN_SpecAward` / gift type 2;
Mall or NewMall scroll purchases (150 gold); Recovery; Activate on a greyed (never-drawn) card.

**First live run:** supervised, one x1 draw with ≥ 1 scroll in the bag, watching `SC_Recruit_Draw_Ret`, the scroll
count and gold/coupons; then one Activate. Until scrolls exist, nothing can be tested.

## 6. Unverified, to confirm on the first run

- What the server does with a draw and too few scrolls (error code, or gold).
- Which scroll the limited tab takes now (14111472 Six path vs 14111473 Xmas) and when it opens (`SC_Recruit_Open_Ret`).
- The real Ninjutsu per activation / star (the help text's scale can't reach the milestones).
- Whether a x10's duplicates appear as separate entries in the Draw reply; whether ascension consumes copies.
- The "not reached" value of `reward`; whether milestone attributes need the claim; what opens the top-up track.
- Whether "entire army" includes the main character; BP weights of StratATK and HP.
- How often the Daily Task reaches 60 points.
- Drop rates (99400001 = 40, 99400006 = 5000, 99400010 = 8000 are server-side).
