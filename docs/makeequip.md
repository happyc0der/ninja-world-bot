# Make Equip (gear crafting): recipes, the free path, who gets what (offline research, 2026-10-25)

Read-only research for a `makeequip` module. Nothing here touched the game. The sources are:
- the cached client `%TEMP%\nwswf\TApplication.swf`, disassembled with `abcfile.py`;
- the game database `01000000.bin` (all 255 tables parsed with each VO's `ReadDataByStream`; scratch pickle `db.pkl`);
- the live tap, read only (`statehook.team()`, `equipment()`, `bag()`, `wallet()`, `_inventory()`), 10-25 11:37;
- the 10-22 and 10-23 tap recordings (`.claude/worktrees/funny-curran-6ee9b5/logs/tap/`), for drop sources;
- the 10-22 side-session note `power-smithy.md` (Claude-Data side-session-notes folder), re-checked here.

"unverified" = the client can't prove it; check it on the first live use.

## 0. Short version

- **Sender:** `CS_Equip_Make` 25234688 is `u32 template`: the template id of the piece to make, which is also its `TEquipGenerate` row id. The plain-int sender is `TProcessorMakeEquip.PerformPacket_CS_EquipMakeRequest(template)`. The reply is `SC_Equip_Make` 18353408, `u32 result` (0 = made).
- **Gold:** the packet has no gold flag. The "fill missing materials with gold" button (Smithy tab only, and only shown at VIP6+) sends **the same packet**, so the server decides from the bag. **Rule: send only when every material of the recipe is in the main bag in full, and silver > the recipe's Cost.** Then nothing can be missing to charge for.
- **Makeable now (bag at 11:37):** Thunder Spirit **Headband, Armor, Coat and Belt**, one each. Each costs 100 Thunder Jade + 20 of its material + 8,000 silver. The Thunder Jade (858) covers 8 crafts. Boots are 2 Leather short; Kunai, Shuriken and Scroll are 8, 6 and 13 short. No other family can be made: their main jades (Spirit Water, Moon Spring, Holy Stone, Blue Jade, Spirit Jade) aren't in the bag.
- **Policy:**
  - Make Thunder **Belt + Armor + Coat** for **Warm Hinata**. Her gear is Lv30-50 junk.
  - Inherit her old fortify onto the Belt and Armor.
  - Give her Spring Coat to **Uzumaki Naruto**, whose Coat slot is empty. That completes his Spring 6-piece.
  - **Never make Thunder Headbands.** The client's fortify table gives purple and blue headbands about 9x a golden one's curve.
  - Leave Pajeet (Fire-Forged 6-pc) and Neji (Rock 6-pc) for later, measured by Battle Points.

## 1. The windows, the packet and the reply

### Three ways in (all the same packet)

| Window | Class | How it opens | Gold button |
|---|---|---|---|
| **Smithy, tab 5 "Make Equip"** | `Processors.Game.Lobby.Smithy::SmithyWindowMakeEquip` inside `TProcessorWindowSmithy` (tabs from its `<cinit>`: 0 Fortify, 1 Refine, 2 Inherit, 3 Socket, 4 Enchant, **5 Make Equip**, 6 Update) | **(a)** Bottom bar "Fortify" (`ui.open_icon(bot, "fortify", "title_fortify")`, as `modules/fortify.py` does), then the Make Equip tab (`TabClick` → `SwitchTab(5)`). **(b)** The town NPC **God of Craftsman** (title "Forge", TNPC 22200012, city 23200001 = the current town, x 1491). Its UserType 2 = `NPC_FUNCTION_MADE`; `TProcessorLobby.ProcessorShortcutsOnNpcUserType` writes `u32 5` and opens the Smithy straight on tab 5. | `Btn_AdvMake`, visible only when `VipData.BuyEquipMaterial` (VIP6+; section 3) |
| **Standalone Make Equip** | `Processors.Game.Lobby.MakeEquip::TProcessorMakeEquip` / `TProcessorWindowMakeEquip` (built in `TProcessorLobby.ConstructProcessorsWindows`) | **(a)** The shortcut bar's "Additional" group (`TYPE_Additional_MakeEquip`; unlock `TUnstreamizerUnlock.UnstreamizationPerform_UnlockMakeEquip` = quest 16100035). **(b)** The bag's **Use** on any Material-category item (`TProcessorWindowUserAssets.ProcessorPopupMenuUseInventoriesCopy`, case `CATEGORY_Material`). Its icon position on screen is unverified. | none |
| S Forge (not Make Equip) | `MakeEquipAdvanced::TProcessorEquipAdvanced` | From an equipment piece's shortcut menu (`ProcessorShortcutsMakeEquipAdvancedOnClick` + `SetContext(piece)`) | `Btn_AdvEquipAdvanced`, VIP6+ only |

`TransmigrationTrial::TProcessorWindowTransmigrationMakeEquip` is the Lv1001+ epic crafting (the 3-material `IsEpic 1` rows). It is out of reach.

### What the list shows (`SmithyWindowMakeEquip.MakeEquipList`; the standalone is the same)

- It shows every `TEquipGenerate` row with `IsEpic == 0` whose `Identifier % 10` equals the slot tab: 1 Kunai, 2 Shuriken, 3 Scroll, 4 Headband, 5 Armor, 6 Coat, 7 Boots, 8 Belt.
- It also requires `GetMainHeroLogicLevel(level) >= OpenLevel`. At Lv98 the Lv100 recipes (OpenLevel 99) are still hidden.
- **Owned counts come from `Character.Materials`:** the sum of `Quantity` over every stack with that template. That is the main bag's Material tab; the temporary bag isn't counted, as far as the client shows.
- The "hide lacking" filter and the count badge use `floor(own / need)` over the satisfied rows, but only when **more than one** row is satisfied.
- The window has 2 material slots (`CONST_EQUIPMAKE.CAPACITY_MC_MaterialSlot = 2`). Every row it lists has exactly 2 materials, so ">1 satisfied" means **all**.

### The buttons (`SingleEquipOnClick`, `BtnMakeHandler`, `LogicsPerform`)

| Button | Enabled when | On click |
|---|---|---|
| **Make** (`Btn_Make`) | both material rows have own ≥ need, **and** `CreditSilverCoin > Cost` (strictly) | The Smithy version re-checks `buttonMode`, then silver, then plays the forge animation `FMC_Effect`. On its last frame, `LogicsPerform` calls `FMakeEquipNetwork(this, FMC_EquipBoxSlot.Context)`. **No dialog.** The standalone does the same through `FEquipMake` → `TProcessorMakeEquip.EquipMake`; there the button is also `mouseEnabled=false` unless both rows are full. |
| **AdvMake** (`Btn_AdvMake`, Smithy only, hidden below VIP6) | **one or fewer** rows satisfied, and silver > Cost | `FShowMakeConfirmation(GetNeedCost())` opens a `TUIWindowConfirmation` (no don't-remind box). Its OK calls `TProcessorWindowSmithy.OnAdvMake` → `SmithyWindowMakeEquip.AdvMakeEquip`, which checks only silver and plays **the same animation → the same send**. |

### The request: `CS_Equip_Make` 25234688 = `u32 template`

- **Senders:**
  - `TProcessorMakeEquip.PerformPacket_CS_EquipMakeRequest(template:uint)`: plain uint. `TProcessorMakeEquip.EquipMake(sender, inv)` calls it with `(inv as TInventory).IDTemplate`.
  - `TProcessorSmithy.PerformPacket_CS_EquipMakeRequest(sender:Object, inv:Object)`: reads `(inv as TInventory).IDTemplate` and writes the same u32. It is wired as `TProcessorWindowSmithy.MakeEquipNewwork` → `SmithyWindowMakeEquip.FMakeEquipNetwork` (`TProcessorSmithy.ResourcesPerform_UILocations`).
- The `TInventory` is the list slot's: `UnstreamizeGenerateInventoriesByIdentifiers` builds it from the recipe id. So **template = output piece = recipe id** (e.g. 14200158 = Thunder Spirit Belt).
- There is no quantity, no hero and no gold field. It makes one piece per packet.

### The reply: `SC_Equip_Make` 18353408 = `u32 result`

- **Routing:** `TProcessorLobby.PacketRegisterRoutines` → `PacketPerform_ProcessorEquipMake` → `FProcessorSmithy.PacketProcess` → `TProcessorSmithy.PerformPacket_SC_Equip_Make`. `TProcessorMakeEquip` registers the id in its own routine table too, but nothing ever passes it a packet.
- **The Smithy handler:**
  - It sets `FProcessorWindowSmithy.ResultCode = r`.
  - If `r > 1`, it shows `TErrorCode[r]` and returns.
  - Otherwise it calls `FProcessorWindowSmithy.Update()`.
  - Note that `r == 1` ("Failure") shows nothing, so a module must accept only 0.
- **Error codes that fit** (TErrorCode): 6 "Bag is full", 13 "Not enough silver", 14 "Player level too low", **16 "Not enough gold or coupons"**, **18 "Not enough materials"**. Which ones the server sends for Make is unverified.
- **The reply needs the Smithy UI.** `TProcessorWindowSmithy.Update` calls `FTabs.GetTabByIndex(...)` straight away. `FTabs` is null until the Smithy UI is built (`FIsResourcesLoadCompleted`). So a success reply **throws** unless the Fortify/Smithy window was opened once in this game load.
  - This is the same reason `nwFortify` returns 4.
  - It applies to the standalone window too.
- **No success chance:** `TEquipGenerate` has no rate field, and no failure text exists. Assume 100% (unverified).
- **Where the piece lands (unverified, no make in any recording):**
  - the new piece arrives as a new stack (`SC_Backpack_SendThings`, fortify 0, enchant 0);
  - the two material stacks shrink (`SC_Backpack_InventoryNtf`, or `ReduceThings` when a stack empties);
  - silver drops (`SC_Account_CharBaseInfoUpdate`).
  - `statehook.bag()` already applies all three.
  - Whether a full bag sends it to the temporary bag or fails with error 6 is unverified: keep 1 free slot.
  - Whether a made piece comes with refine lines is unverified: read its `attributes` in `bag()`.

### A direct-call wrapper

There are two options. Either way it needs Keshav's OK, like the other `statehook.SENDERS` entries.

1. **Recommended: a new AS3 method `TProcessorSmithy.nwMakeEquip(template:uint)`, built like `nwFortify`.** It returns, in this order:
   - **4** if `!FIsResourcesLoadCompleted` (the reply would throw; open Fortify once, then retry);
   - **2** if `GetDatebase(RESOURCEID_EquipGenerate, template)` is null or `IsEpic > 0`;
   - **3** if `GetMainHeroLogicLevel(GetMainLevel()) < OpenLevel`;
   - **5** if **any** material row has `Σ Character.Materials[IDTemplate == m].Quantity < q` (every row, not the window's ">1 rows");
   - **6** if `CreditSilverCoin <= Cost`.
   - Otherwise it builds the slot inventory the way the list does (`UnstreamizeGenerateInventoriesByIdentifiers(null, invs, [template])`), calls its own `PerformPacket_CS_EquipMakeRequest(null, inv)` and returns 0.
   - This puts the free-path rule in the client itself, so a Python bug can't send a short request.
2. **Simpler: a `SENDERS` entry `"TProcessorMakeEquip": [("__nwEquipMake", "PerformPacket_CS_EquipMakeRequest")]`.**
   - The method is the client's own and takes one plain uint, the id the UI passes.
   - Every check must then be in Python (section 3).
   - The Smithy UI must already be built this load.
   - It binds at the top of `TProcessorMakeEquip.PacketRegisterRoutines`, like the others.

`statehook` needs a decoder: `"SC_Equip_Make": lambda r: {"result": r.u32()}`.

## 2. The recipe table (`TEquipGenerate`, 200 rows)

Each row has an id (= the output piece's template), `OpenLevel`, `Cost` (silver), `Datum` (`"mat_qty|mat_qty"`) and `IsEpic`.

- **Per-slot materials:** the second material's last word follows the slot:
  - Stone → Kunai;
  - Steel → Shuriken;
  - Cloth → Scroll;
  - Plume → Headband;
  - Ore → Armor;
  - Silk → Coat;
  - Leather → Boots;
  - Wire → Belt.
- **Output stats come from `TBaseEquip`:**
  - MainType: 16 PhysATK (Kunai/Shuriken), 20 StratATK (Scroll), 17 PhysDEF (Headband/Armor), 21 StratDEF (Coat), 11 Speed (Boots), 4 Power (Belt);
  - MainValue;
  - MaxAdditionalCount = refine lines;
  - HoleCount = jade sockets;
  - DigHoleNum = holes that can be drilled;
  - EnchantCoefficient;
  - SuitId.
- **Set bonuses (`TSuit.SEffect`):** 2-pc Power, 4-pc Force + Chakra, 6-pc "28" = damage rate.

| Family (set) | Item Lv, quality | OpenLevel | Silver | Main jade | + slot material | Base main (Kunai / HB / Armor / Coat / Boots / Belt) | Lines, holes, drill, enchant | Set 2 / 4 / 6 pc |
|---|---|---|---|---|---|---|---|---|
| Snow | 30, q3 blue | 30 | 1,000 | Spirit Water 14300001 x3 | Snow x 1 | 480 / 160 / 160 / 320 / 480 / 1,200 | 2, 4, 0, 0 | P+200 / F,C+100 / +3% |
| **Blazing** | 30, q4 purple | 30 | 2,000 | Spirit Water x6 | Blazing x 2 (14300011-18) | 600 / 200 / 200 / 400 / 600 / 1,500 | 2, 6, 0, 0 | P+300 / +150 / +3% |
| Mist | 50, q3 | 49 | 1,500 | Moon Spring 14300021 x10 | Mist x 3 | 600 / 200 / 200 / 400 / 600 / 1,500 | 2, 4, 0, 0 | P+300 / +150 / +4% |
| **Spring** | 50, q4 | 49 | 3,000 | Moon Spring x20 | Spring x 5 (14300031-38) | 800 / 270 / 270 / 530 / 800 / 2,000 | 2, 6, 2, 0 | P+500 / +250 / +4% |
| Blood-Forged | 70, q4 | 69 | 2,500 | Holy Stone 14300041 x20 | Blood-Forged x 5 | 1,000 / 330 / 330 / 670 / 1,000 / 2,500 | 2, 6, 0, 0 | P+500 / +250 / +5% |
| **Rock** | 70, q5 gold | 69 | 4,000 | Holy Stone x40 | Rock x 10 (14300051-58) | 1,250 / 420 / 420 / 830 / 1,250 / 3,130 | 3, 6, 2, 0 | P+700 / +350 / +5% |
| Fire-Forged | 80, q4 | 79 | 3,500 | Blue Jade 14300061 x30 | Fire-Forged x 8 | 1,200 / 400 / 400 / 800 / 1,200 / 3,000 | 2, 6, 0, 1.5 | P+700 / +350 / +5% |
| **Water Spirit** | 80, q5 | 79 | 5,000 | Blue Jade x60 | Water Spirit x 15 (14300071-78) | 1,500 / 500 / 500 / 1,000 / 1,500 / 3,750 | 3, 6, 2, 1.9 | P+1,000 / +500 / +5% |
| **Wind Spirit** | 90, q4 | 89 | 8,000 | **Thunder Jade 14300079 x100** | Wind x **12** (14300080-87) | 1,500 / 500 / 500 / 1,000 / 1,500 / 3,750 | 2, 6, 0, 1.9 | P+1,000 / +500 / +5% |
| **Thunder Spirit** | 90, q5 | 89 | 8,000 | **Thunder Jade x100** | Thunder x **20** (14300088-95) | 1,800 / 600 / 600 / 1,200 / 1,800 / 4,500 | 3, 6, 2, 2.4 | **P+1,500 / F,C+750 / +5%** |
| Hunting Spirit | 100, q4 | 99 | 10,000 | Spirit Jade 14300096 x125 | Spirithunt x 15 | 1,800 / 600 / 600 / 1,200 / 1,800 / 4,500 | 2, 6, 0, 2.4 | P+1,300 / +650 / +5% |
| **Hunting Soul** | 100, q5 | 99 | 10,000 | Spirit Jade x125 | **Soulhunt** x 25 (14300105-112) | 2,100 / 700 / 700 / 1,400 / 2,100 / 5,250 | 3, 6, 2, 3.0 | P+1,850 / +900 / +6% |
| Water Fog / Purple Flame | 110, q4 / q5 | 109 | 12,000 | Yin-Yang Jade x150 | x20 / x30 | ... | | |
| Violet / Demonic | 120 | 119 | 15,000 | Purple Fiend Jade x175 | x24 / x35 | | | |
| Demon / Insanity | 130 | 129 | 18,000 | Demon Jade x200 | x28 / x40 | | | |
| Red Devil / Crescent Moon | 140 | 139 | 21,000 | Sharin Jade x250 | x36 / x50 | | | |
| Glitter / Sky | 150 | 149 | 30,000 | Lv.150 Common Jade x300 | x45 / x60 | | | |
| Epic (IsEpic 1, 14230001-48) | Lv1001-3001 | 1001+ | 0.5-2M | 3 materials | | Transmigration window only | | |

- **Ids.** The recipe id is the piece's template. Thunder Spirit is 14200151 Kunai, 152 Shuriken, 153 Scroll, 154 Headband, 155 Armor, 156 Coat, 157 Boots, 158 Belt. Wind Spirit is 14200141-148.
- **Weapons by class** (`DressProfession`): Kunai and Shuriken are "2_4_1" (Pajeet, Naruto, Hinata, Neji); Scroll is "3_5" (Madara). Other slots are "0.0" (anyone).
- **Wearing** needs the ninja's level ≥ the item level (`TProcessorWindowHeros.FilterEquipmentRequirementLevel`). Lv90 pieces fit every fielded ninja (Neji is exactly Lv90). Lv100 pieces would fit only Pajeet, once he reaches 100.
- **Gold price per missing unit** (`TArticle.GoldNumberA`, used only by AdvMake):
  - 10 for Spirit Water / Moon Spring / Holy Stone, 20 for their slot materials;
  - 15 for Blue Jade / Thunder Jade, 25 for their materials;
  - 20 for Spirit Jade, 30 for its materials.
  - For example, a Thunder piece with 0 materials would be 100 x 15 + 20 x 25 = 2,000 gold.
- **Wind Spirit (q4) vs Thunder Spirit (q5)** use the same jade and the same silver. Thunder has higher bases, 3 lines, 2 drillable holes and enchant 2.4. **Except the headband (section 5).**

## 3. Every gold/coupon path, and the free-path rule

| Path | What the client does | Gold? |
|---|---|---|
| Make (Smithy or standalone) | Needs both rows full + silver > Cost; no dialog; sends `CS_Equip_Make(template)` | No: nothing is missing. |
| **AdvMake** (Smithy tab only) | `VipLevelUpCheckBtnStatus` / `Perform_UIDispatch` show it only if `VipData.BuyEquipMaterial` (`TVipConfig.BuyEquipMaterial` = 1 from **VIP6**; Pajeet is VIP0, `docs/vip.md`). Enabled when ≤ 1 row is full. Shortfall: `FNeedCost = Σ (need − own) × GoldNumberA` over the 2 shown rows. `GetNeedCost` applies the Kaguya discount (`KaguyaData.GetValueByType(3)` %, when non-zero). Dialog texts: "Do you want to spend %0 … to get the remaining material and craft %1?"; or "Current Kaguya Power Level: %0 Can enjoy (100-%1)% Discount. It costs %2 to refill the remaining materials this time … to forge %5?"; or "Current Kaguya Power has expired. Activate now to save up to %0 … to forge %2?". **The client never checks gold or coupons**; OK sends **the same `CS_Equip_Make`**. | **Yes**, decided by the server. Error 16 "Not enough gold or coupons" suggests coupons count too (unverified). |
| A short `CS_Equip_Make` sent any other way | The packet is identical to AdvMake's | Unverified: at VIP0 the server may reject (18) or fill with gold/coupons. **Never test it.** |
| S Forge (`CS_Equip_Advanced` 25234689, `u32 uid0, u32 uid1`) | Same pattern: `Btn_AdvEquipAdvanced` only at VIP6+, its dialog "…spend %0 Gold to get the remaining material and S Forge %1?", the same packet | Yes, same as AdvMake. |
| Inherit (`CS_SmithyInheritRequest`) | No currency field or check | No (section 5). |
| Other Smithy tabs | Fortify 2x/Discount/Clear-CD, Advanced/Skill/Bulk Refine, Enchant "Buy" | Yes, but none of them is in the Make Equip tab (`power-smithy.md`). |

**The rule a bot must enforce** (in Python, and in `nwMakeEquip` if built):

1. **Recipe:** `template` is a `TEquipGenerate` row with `IsEpic == 0`. Main level ≥ `OpenLevel` (the server's level from `wallet()["level"]`).
2. **Materials:** for **every** `(m, q)` in `Datum`, the sum of `quantity` over `statehook.bag()` stacks with `template == m` and **not** `temporary` must be ≥ q. All rows, not "more than one". Count only the main bag, as the client does.
3. **Silver** > `Cost` (strictly, as the client checks). **At least 1 free main-bag slot**: `bag_held() < bag_capacity`.
4. **One packet per craft.** Record gold and coupons before it.
5. **Accept only** `SC_Equip_Make` result 0, with every material down by exactly q, silver down by Cost, gold and coupons unchanged, and one new stack of `template`. **Any difference stops the module for good** (a toast, like `bot.py`'s gold watcher).
6. **When clicking:** never press `Btn_AdvMake`. Any `TUIWindowConfirmation` after Make = press Cancel (`safety.cost_dialog` already cancels "gold" dialogs). A plain Make shows no dialog at all.

## 4. Where the materials drop

**Trials** (`TSingle.Award`, the trial's drop list). There is one free run a day per trial, shared by both modes (`modules/trials.py`).

| Trial (TSingle id) | Level, RecommendForce | Drops |
|---|---|---|
| Genin Normal / Hard (15200001 / 002) | 30; 15,300 / 28,700 | Snow + Blazing / Blazing + **Spring** |
| Akatsuki Normal / Hard (003 / 004) | 50; 60,000 / 93,720 | Mist + Spring / Spring + **Rock** |
| Kage Normal / Hard (005 / 006) | 70; 151,200 / 176,400 | Blood-Forged + Rock / Rock + **Water Spirit** |
| Warlord Normal / **Hard** (007 / **008**) | 80; 221,520 / 262,800 | Fire-Forged + Water Spirit / **Water Spirit + Thunder Spirit (14300088-95)** |
| God Normal / **Hard** (009 / **010**) | 90; 356,880 / 557,280 | **Wind Spirit + Thunder Spirit** / **Thunder Spirit + Soulhunt (14300105-112)** |
| Samsara Normal / Hard (011 / 012) | 100; 490,680 / 726,120 | Spirithunt + Soulhunt / Soulhunt + Purple Flame |

- **The bot runs Warlord Hard and God Hard** (`data/progression_state.json`: `trials/15200008` and `trials/15200010` won). Both drop Thunder Spirit materials.
- **Wind Spirit materials come only from God Normal**, which the bot doesn't run (the run is shared with Hard).
- The 10-22/10-23 recordings show Genin Hard → Blazing and Akatsuki Hard → Spring drops in `SC_SingleBattleResult`.

**Thunder Jade isn't in any drop table** (`Obtain` 0; it appears only in recipes, `TEquipUpgrade` and the "Smelt" event's `TItem2item`). In the recordings, every Thunder Jade drop came from **story stages in "Top of the World"** (city 15100010; Konoha Battlefield (6)/(7)/(9) = 15110007/08/10, Lv94-95): 102 drop lines in 346 replays, from `modules/fights` replays.

**Rates (bag deltas, no crafts in between):**
- Thunder Jade: 363 (10-22 evening) → 858 (10-25 11:37), about **+180 a day**.
- The 8 Thunder Spirit materials together: 100 → 158, about **+21 a day**, so roughly **one craft's worth (20) a day, spread over 8 types**.
- **The binding constraint is the per-slot material, not the jade.**

**Not dropping for this account:** Spirit Water, Moon Spring, Holy Stone, Blue Jade and Spirit Jade, the main jades of every other family. Their sources aren't in the client (probably older/newer story chapters, unverified). So the Blazing / Spring / Rock / Water Spirit materials in the bag (29 stacks) are **dead stock**, and every one of those families is worse than Thunder anyway (section 5). Potency EXP 1-2 each, sell 1,000-2,500 silver each.

## 5. The formation's gear vs Thunder Spirit

### How a piece's main stat is computed (`TUnstreamizerEquipment.UnstreamizationPerform_EquipmentByDatabase`)

```
main = TBaseEquip.MainValue + TBuildValue[minor*10000 + quality*1000 + fortify].Value + EnchantValue
EnchantValue = int(TEnchantValue.LevelCoefficient x TBaseEquip.EnchantCoefficient x TypeCoefficient x (fortify + 0.5))
```

- **Fortify** is capped at the character's level (98).
- **The headband anomaly (client data):**
  - `TBuildValue` for minor 2 (Headband) at quality 1-4 grows about quadratically: q4 +98 = 8,767, q3 +98 = 6,494.
  - At q5 it is 10 per level: +98 = 980.
  - So a fortified **purple or blue headband out-stats any golden one by about 5,000-7,600 PhysDEF**.
  - This is what the tooltip shows. Whether the server's Battle Points use the same table is **unverified**: hover one headband before acting on it.
- **The weapon/armor/coat/boots/belt tables** are about 1.25x higher at q5 than at q4 (e.g. Belt +98: q4 5,880, q5 7,350).

### Inherit (Smithy tab 2, `SmithyWindowInherit`)

- **Cost: none.**
  - The packet `CS_SmithyInheritRequest` 25234946 is `u32 old0, u32 old1, u32 new0, u32 new1, u8 transferJade` (`TProcessorSmithy.PerformPacket_CS_Inherited`, plain ints).
  - There is no currency field and no currency check.
  - The confirm is "The equipment is Lv.%level% now and can level up to Lv.%UpgradeLevel%!", with no checkbox.
  - The reply `SC_SmithyInheritResponse` 18353666 is `u32`. It goes through the same Smithy window path, so the UI must be built.
- **Fortify moved** (`EquipmentInherit`):
  - The budget is 0.8 x the silver invested in the old piece: `SellingValue = 0.8 x Σ TBuildConsume[q_old, 0..L-1]`.
  - It is spent level by level on the new piece's quality ladder (`TBuildConsume[q_new, L]`), from its current level, capped at the main level.
  - It refuses ("Inheriting equipment cannot upgrade!") when the new piece wouldn't gain a level.
  - Results:
    - q4 +98 → q5 **+90**;
    - q3 +98 → q5 **+86**;
    - q5 +98 → q5 +94;
    - q5 +90 → q5 +86.
- **Jades:**
  - The "Transfer inlaid item" box (`FExchangeGift` → byte 1) moves them.
  - Both pieces must have the same `HoleCount + ExpandHoleCount`, and no King's Stone, or it shows "…equipment slots don't match" (`VerificationInherit`).
  - Fire-Forged / Blazing / Spring / Rock / Thunder all have 6 sockets, so they match.
  - Snow and Mist have 4. Move their jades by hand first (`CS_JadeEquipUnMount` is free; the `jades` module re-inlays loose jades on fielded gear).
- **Not moved:**
  - Enchant ("After inheritance, an equipment's enchantment level cannot be inherited", Smithy help 70170007);
  - refine lines (not in the packet; unverified).
- **The old piece stays** (both are refreshed). Its fortify presumably drops to 0 (unverified).
- **Silver isn't the cost here** (2.96 B in the wallet): fortifying q5 0 → 98 is 14.6 M. **The real cost is fortify cooldown time**, about 30 presses an hour (`docs/speed-fortify.md`). Inherit saves that, which is its only point.

### Per ninja (live 11:37; "+N" = fortify; enchant is 0 on every piece; refine lines are lost on a swap)

Thunder values are for **after Inherit**, then at +98. Δ is against the current piece.

**Pajeet** (Lv98; Fire-Forged 6-pc: P+700, F/C+350, +5% damage)

| Slot | Now | Main | Jades | Thunder after Inherit (Δ) | at +98 (Δ) |
|---|---|---|---|---|---|
| Kunai | Fire-Forged Kunai q4 L80 +98 | 3,552 PhysATK | 2 | +90: 4,500 (+948) | 4,740 (+1,188) |
| Headband | Fire-Forged HB q4 +98 | **9,167** PhysDEF | 2 | +90: 1,500 (**−7,667**) | 1,580 |
| Armor | Fire-Forged q4 +98 | 1,184 | 1 | 1,500 (+316) | 1,580 (+396) |
| Coat | Fire-Forged q4 +98 | 2,368 StratDEF | 1 | 3,000 (+632) | 3,160 (+792) |
| Boots | Fire-Forged q4 +98 | 3,081 Speed | 1 | 3,960 (+879) | 4,152 (+1,071) |
| Belt | Fire-Forged q4 +98 | 8,880 Power | 1 | 11,250 (+2,370) | 11,850 (+2,970) |

- Moving the 5 non-headband pieces to Thunder gives +5,145 main stats (+6,417 at +98).
- Sets go from Fire-Forged 6-pc to Thunder 4-pc + 1 Fire-Forged: net **+800 Power, +400 Force, +400 Chakra, −5% damage rate**. The future enchant coefficient goes 1.5 → 2.4.
- **Keshav's call / measure:** compare Battle Points (`SC_Account_UserFightVauleRet`, which the client asks for after every mount) once a full 5-piece Thunder set exists.

**Reanimated Madara** (Lv95; Blazing 3 pieces = 2-pc P+300; the rest are single pieces)

| Slot | Now | Main | Jades | Thunder after Inherit (Δ) | at +98 (Δ) |
|---|---|---|---|---|---|
| Scroll | Fire-Forged Scroll q4 +98 | 3,552 StratATK | 5 | +90: 4,500 (+948) | 4,740 (+1,188) |
| Headband | Mist HB q3 L50 +98 | 6,694 | 3 (4 holes) | +86: 1,460 (−5,234) | 1,580 |
| Armor | Snow Armor q3 L30 +98 | 748 | 3 (4 holes) | +86: 1,460 (+712) | 1,580 (+832) |
| Coat | Blazing Coat q4 L30 +98 | 1,968 | 4 | +90: 3,000 (+1,032) | 3,160 (+1,192) |
| Boots | Blazing Boots q4 +98 | 2,481 | 4 | +90: 3,960 (+1,479) | 4,152 (+1,671) |
| Belt | Blazing Belt q4 +98 | 7,380 | 4 | +90: 11,250 (+3,870) | 11,850 (+4,470) |

**Warm Hinata** (Lv92; Snow 3 pieces = 2-pc P+200; Blazing, Spring and Fire-Forged 1 each)

| Slot | Now | Main | Jades | Thunder after Inherit (Δ) | at +98 (Δ) |
|---|---|---|---|---|---|
| Shuriken | Fire-Forged Shuriken q4 +98 | 3,552 | 1 | +90: 4,500 (+948) | 4,740 (+1,188) |
| Headband | Snow HB q3 L30 +98 | 6,654 | 0 (4 holes) | +86: 1,460 (−5,194) | 1,580 |
| Armor | Blazing Armor q4 L30 +98 | 984 | 1 | +90: 1,500 (+516) | 1,580 (+596) |
| Coat | Spring Coat q4 L50 +98 | 2,098 | 0 | +90: 3,000 (+902) | 3,160 (+1,062) |
| Boots | Snow Boots q3 +98 | 1,891 | 0 | +86: 3,864 (+1,973) | 4,152 (+2,261) |
| Belt | Snow Belt q3 +98 | 5,610 | 0 | +86: 10,950 (**+5,340**) | 11,850 (+6,240) |

**Uzumaki Naruto** (Lv95; Spring 5 pieces = 4-pc P+500, F/C+250; **Coat slot empty**)

| Slot | Now | Main | Thunder (Δ) |
|---|---|---|---|
| Kunai | Spring Kunai q4 L50 +98 | 3,152 | +90: 4,500 (+1,348) |
| Headband | Spring HB q4 +98 | 9,037 | 1,500 (−7,537) |
| Armor | Spring Armor q4 +98 | 1,054 | 1,500 (+446) |
| **Coat** | **empty** | 0 | Thunder Coat +0 = 1,200, +98 = 3,160; or **Hinata's Spring Coat +98 = 2,098 plus his Spring 6-pc (+4% damage rate)** |
| Boots | Spring Boots q4 +98 | 2,681 | 3,960 (+1,279) |
| Belt | Spring Belt q4 +98 | 7,880 | 11,250 (+3,370) |

**Hyuuga Neji** (Lv90; Rock 6-pc: P+700, F/C+350, +5%)

- His Rock pieces are already golden (q5 Lv70, +90-+98). Thunder gains only +140 (Headband/Armor) to +1,070 (Belt) per piece, and breaks the 6-pc.
- **Leave him for last.**

**Wind Spirit Headband (q4 Lv90) is the only makeable headband upgrade**, if the anomaly is real:
- At +98 it is 500 + 8,767 = 9,267 PhysDEF, against Mist/Snow 6,694/6,654 (+2,573 for Madara, +2,613 for Hinata). Inherit from q3 +98 gives +89 = 7,745.
- Its enchant coefficient is 1.9, while Snow/Mist can't be enchanted.
- It needs 12 Wind Plume; the bag has 4, and they drop only from God Normal.
- Running God Normal instead of Hard would trade Soulhunt drops (for Lv100 gear) for Wind drops: **Keshav's call.**

## 6. Makeable now, and the recommended policy

**Bag at 11:37:** Thunder Jade 858; Thunder materials: Plume 22, Ore 31, Silk 27, Wire 27, Leather 18, Steel 14, Lightning 12, Cloth 7. Silver 2,964,062,136; gold 303; coupons 5,469; main bag 193/211 (+49 temporary).

| Can make now | Count | Short of the next |
|---|---|---|
| Thunder Spirit Headband 14200154 | 1 | **don't make** (worse than every worn headband) |
| Thunder Spirit Armor 14200155 | 1 | 9 Ore for a 2nd |
| Thunder Spirit Coat 14200156 | 1 | 13 Silk |
| Thunder Spirit Belt 14200158 | 1 | 13 Wire |
| Boots / Shuriken / Kunai / Scroll | 0 | 2 Leather / 6 Steel / 8 Lightning / 13 Cloth |
| Wind Spirit anything | 0 | Ore 10/12 is the closest |
| Every other family | 0 | no main jade |

### Now: 3 crafts, all for Warm Hinata (300 Thunder Jade, 60 materials, 24,000 silver, 0 gold)

1. **Make** Thunder Spirit Belt, Armor and Coat (one `CS_Equip_Make` each, with the section 3 checks).
2. **Inherit:**
   - Snow Belt +98 → Thunder Belt: +86, jade box off (no jades).
   - Blazing Armor +98 → Thunder Armor: +90, jade box **on** (6 = 6 sockets; it carries her Lv1 Block Jade).
3. **Mount** both on Hinata (`CS_Heros_Mount`; the old pieces return to the bag).
4. **Mount** Thunder Coat (+0) on Hinata. Her Spring Coat (+98) comes back to the bag; **mount it on Naruto's empty Coat**.
   - This gives Naruto **Spring 6-pc (+4% damage rate)** and +2,098 StratDEF, with no fortify lost.
   - Hinata's coat drops to 1,200 until fortify brings it to 3,160.
   - Inheriting the Spring Coat first would end the same, but leave Naruto's piece at +0.
5. **Hinata ends with Thunder 3 pieces (2-pc +1,500 Power) and keeps Snow 2-pc** (Headband + Boots). Belt +5,340 Power now (+6,240 at +98), Armor +516.
6. `modules/fortify` takes the three Thunder pieces to +98: 12 + 8 + 98 presses, about 27 M silver, a few hours of cooldown.
7. The Snow Belt and Blazing Armor (Lv30, about +0 after Inherit) are below the Lv90 tier, so **`sellstale` sells them** (enabled). Fine: nobody should wear them.

### Next, as materials arrive (about one craft a day)

- **Hinata first:**
  - Boots (Leather 20) → Thunder 4-pc (+750 Force, +750 Chakra). Snow drops to 1 (−200 Power).
  - Then Shuriken or Kunai (either is "2_4_1").
- **Then Madara:** Belt, Boots, Coat, Armor, Scroll (Cloth). Snow Armor's 3 jades must be unmounted first (4 ≠ 6 sockets).
- **Then decide Naruto (Spring 6-pc) and Pajeet (Fire-Forged 6-pc) by Battle Points.** Equip is free and reversible; Inherit is lossy (0.8) but costs only cooldown time.
- **Neji last.**
- **Headbands: never Thunder.** Thunder Spirit Plume just piles up (1 slot; 999 per stack). Keep it for a possible S Forge later.

### Rules for a `makeequip` module

- **Formation only:** recipients come from `statehook.team()`. Never touch the bench.
- **Make only what is mounted in the same run:**
  - A spare Lv90 piece left in the bag is sold by `sellstale` from Lv100 (the tier rises to 100).
  - Never make a piece without a planned recipient and slot.
- **Planned recipient** = the fielded ninja and slot with the largest main-stat gain after Inherit, preferring to finish one ninja's Thunder 4-pc before starting the next.
  - Never a headband.
  - Never a change that breaks a 4- or 6-piece set (Pajeet, Neji, Naruto) without Keshav's OK.
- **Per piece:** make → verify → Inherit (jade flag only when the socket totals match; otherwise unmount the jades first) → verify → mount → verify.
  - Read Battle Points before and after each mount and log them, like `swpn`.
  - **Then enchant** (section 7). Never enchant a piece that will be replaced: enchant isn't inherited.
- **Needs:** the Smithy UI built once per load (open Fortify, as `fortify` does), the `SC_Equip_Make` decoder, and the new sender(s) (section 1). Inherit and mount can use `TProcessorSmithy.PerformPacket_CS_Inherited` (plain ints) and the existing `__nwMount`.
- **Run** after the daily Trials (Warlord/God Hard), when any non-headband Thunder material reaches 20 and Thunder Jade ≥ 100.

### Verify live (unverified now)

- How the made piece arrives: SendThings, its refine lines, a full bag.
- That the server takes exactly the recipe and nothing else.
- What a result of 1 means.
- That Inherit resets the old piece's fortify and keeps the refine lines on the old piece.
- That Inherit accepts a worn old piece and a bag new piece.
- The headband table, by hovering one fortified purple headband.
- Where the standalone Make Equip icon sits.

## 7. Related findings

- **Enchant is the bigger free lever, and it's sitting in the bag.**
  - The bag holds **Colorful Spar 654**, Ice Release Spar 47 and Lotus Spar 35. `docs/power.md` said "Not usable now: Enchant", but that predates these.
  - The Lv75-84 table takes Lotus or Colorful Spar (this covers Fire-Forged Lv80). The Lv85-94 table takes Ice Release or Colorful Spar (Thunder/Wind Lv90). Both: E1-E10 = 24-42 spar per piece, success 95% → 50%; a failure keeps the level.
  - The value multiplies the piece's EnchantCoefficient. At +98:
    - **Thunder Belt E10 = +15,070 Power**, Thunder Kunai E10 = +6,028;
    - Fire-Forged Belt E10 = +9,419;
    - Snow/Blazing/Spring/Mist **can't be enchanted** (coefficient 0, below Lv75).
  - That is one more reason to get Madara and Hinata onto Thunder first, and to enchant only after the gear is settled.
  - Whether a failure eats the spar is unverified. Details: `power-smithy.md` section 4.
- **`statehook.equipment()` double-counts sockets.**
  - The item's u8 after `suit` is the piece's **total** sockets: the client sets `ExpandHoleCount = max(0, byte − HoleCount)` (`UnstreamizationPerform_EquipmentByDatabase`).
  - `_worn` adds it to the base again, so 6-socket pieces show `holes 12, extra_holes 6`. The real values are 6 and 0 drilled. `data/equip_holes.json`'s note has the same mistake.
  - It matters for the Inherit jade check.
- **Dead materials take 29 bag slots** (Blazing / Spring / Rock / Water Spirit stacks): their recipes need jades that never drop here, and those tiers are obsolete. Sell or store them when space is needed (Keshav's OK, like `sell_policy.json`).
- **S Forge** (Thunder → S Forge Thunder, q6, base Belt 5,250, enchant 3.0, keeps enchant, fortify converted at 0.8) costs **240 Thunder Jade + 48 of the slot material per piece**. It has the same gold trap and packet pattern (`CS_Equip_Advanced`). It is out of reach until materials pile up.
