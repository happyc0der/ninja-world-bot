# S.Wpn (secret weapons): stats, equip, enhance, surplus (offline research, 2026-10-25)

Read-only research for an S.Wpn manager. Nothing here touched the game. The sources are:
- the cached client `%TEMP%\nwswf\TApplication.swf`, disassembled with `abcfile.py`;
- the game database `01000000.bin` (2026101414 build), all 255 tables parsed with each VO's `ReadDataByStream`;
- `data/items.json`, `data/equipped.json` (worn gear, 10-25 10:20);
- the 10-22 and 10-23 tap recordings (`.claude/worktrees/funny-curran-6ee9b5/logs/tap/`).

The client calls S.Wpns "Talisman" (window `Processors.Game.Lobby.Talisman`) and "Treasure" (bag category 4, DB tables `TTreasure*`).
"unverified" = the client can't prove it; check it on the first live use.

## 1. docs/power.md row 12: do the claims hold?

The claims came from the 10-22 side-session note `power-jades-treasures.md` Part 2 (Claude-Data side-session-notes folder) and the 10-20 `docs/menus.md` line.

| Claim | Verdict |
|---|---|
| "free swap" | **True.** Equip is `CS_Heros_Mount`, with no currency and no dialog. |
| Glazed Mirror +0 = Chakra 630 beats Dark Mirror +5 = 500 | **True** (630 + 0 vs 150 + 350), **but already done**: Pajeet has worn Glazed Mirror +0 since at least 10-22. The Dark Mirror +5 is on Neji, who can't wear a Glazed Mirror: it is quality 4 and he is quality 3 (section 3). |
| "Enhance Talisman x30 takes one S.Wpn to +4 (630 -> 1,680)" | **Value true, count off.** A tier-4 piece needs 1+3+6+15 = **25** materials to reach +4 (630 + 1,050 = 1,680). +5 needs 20 more. Also, for a quality-5 ninja a tier-5 piece is the better buy: Demon Blade / Yata Mirror +3 = 840 + 840 = 1,680 for **13** materials. |
| "Enhance spends 100 gold per missing duplicate/talisman" | **True, and worse than stated.** Every `TTreasureUpgrade` row has CostGold 100. The dialog says "Gold **or Coupons**" (`CONSUME_STRING_016`). The button stays clickable while gold + coupons cover the cost (353 + ~4,900 coupons covers ~52 missing pieces). |
| "Upgrade costs 800-5,000 gold" | **True** (`TTreasureLevelup.NeedGold`: 800 tier 3->4, 1,200 4->5, 1,500, 2,000, 2,500, 3,500, 5,000). It is gold only. |
| "Disassembly destroys with no confirm" | **True.** `TTalismanResolve.OnResolveTalisman` sends at once. It only lists bag pieces of tier 5-7 and unlocks at Lv.90 (config 60107016). |
| "Opening S.Wpn can freeze the client" | **Not confirmed.** It comes from the 10-20 "progression guide research" advice ("reload the game before opening the S.Weapon screen"). The bot never logged a freeze, and the open code has no loop or heavy work (section 7). |

## 2. Stats: where the number comes from

**Formula (client, `TUnstreamizerEquipment.UnstreamizationPerform_EquipmentByDatabase`):**

```
main stat = TBaseEquip[template].MainValue + TTreasureUpgrade[(template, level)].AddValue   (AddValue 0 at +0)
```

- The stat type is `TBaseEquip.MainType`:
  - 1 = Force (Blade, item minor 7);
  - 3 = Chakra (Mirror, minor 8);
  - 2 = Agility (Fan, minor 9);
  - 4 = **Power** (Gourd, minor 10).
- The tooltip shows "Force + base(+add)" (`TOverlayerTreasure.EvaluationPerform_AppendAttributes`).
- The Enhance tab shows "old = BasisProperty + AddValue(level)" and "new = ... AddValue(level+1)".
- `statehook.SLOTS` calls slot 4 "Life S.Wpn". Its stat is Power, the same name as jade type 4.
- An S.Wpn has no random or extra attributes (`MaxAdditionalCount` 0, `HoleCount` 0). "level" in `statehook.bag()` / `equipment()` is the +N.

**Checks:**
- Glazed Mirror +0 = 630.
- Dark Mirror +5 = 150 + 350 = 500.
- Golden Fan +6 = 300 + 900 = 1,200 (this matched a screenshot in the side note).
- The side note's "Black Blade 630 vs Force 715" is unexplained. The Equip tab's 4 numbers are the **ninja's** totals (`THero.GetFirstAttributeByIndex`), not the piece's, which may be what was read.

Items 14840001-14840044 (`data/items.json`: major 4, minor 7-10, `level` = tier, `quality`, `sell`):

| Tier | Blade / Mirror / Fan / Gourd | Quality B/M/F/G | Base Force/Chakra/AGI | Base Power | Max |
|---|---|---|---|---|---|
| 1 | Katana / Dark Mirror / Cedar Fan / Wishful Gourd | 3/3/4/4 | 150 | 450 | +5 |
| 2 | Daisy Sword / Heart Mirror / Golden Fan / Jade Gourd | 4/4/4/4 | 300 | 960 | +6 |
| 3 | Muramasa Blade / Aromatic Mirror / Square Fan / Gem Gourd | 4/4/5/5 | 450 | 1,530 | +8 |
| 4 | Black Blade / Glazed Mirror / Specter Fan / Holy Gourd | 4/4/5/5 | 630 | 2,268 | +9 |
| 5 | Demon Blade / Yata Mirror / Banana Fan / Red Gourd | 5 | 840 | 3,192 | +10 |
| 6 | Soul Cutter / Engraved Mirror / Ivory Fan / Spirit Gourd | 5 | 1,080 | 4,320 | +10 |
| 7 | Kusanagi Sword / Devil Mirror / Madara's Fan / Chaotic Gourd | 5 | 1,350 | 5,670 | +10 |
| 8 | Rainbow Blade / Magic Mirror / Feather Fan / Rose Gourd | 5 | 1,650 | 7,260 | +10 |
| 9 | Glede Blade / Snow Dragon's Mirror / Ghost Fan / Nether Gourd | 5 | 3,750 | 17,250 | +10 |
| 10 | Soulbreaker / Blaze Mirrors / Exorcism Fan / Ice Gourd | 5 | 5,850 | 28,080 | +10 |
| 11 | Lost Tower artifacts (Triple-starred Blade 14840041, Shrine Cover 044, Ancient Heavenly Bow 043, Sakura Jade 042) | 5 | 40,120 | 192,600 | Lost Tower panel only |

Enhance rows (`TTreasureUpgrade`). They are identical for the 4 templates of a tier, except the Gourd's AddValue.

| Tier | Materials per step (+1, +2, ...) | Cumulative | AddValue Force/Chakra/AGI | AddValue Power |
|---|---|---|---|---|
| 1 | 1,1,1,1,2 | 1,2,3,4,6 | 50,100,150,250,350 | 150,300,450,750,1050 |
| 2 | 1,1,2,4,6,10 | 1,2,4,8,14,24 | 100,200,300,500,700,900 | 320,640,960,1600,2240,2880 |
| 3 | 1,2,4,10,15,20,25,30 | 1,3,7,17,32,52,77,107 | 150,300,450,750,1050,1350,1650,1950 | 510,1020,1530,2550,3570,4590,5610,6630 |
| 4 | 1,3,6,15,20,24,28,32,36 | 1,4,10,25,45,69,97,129,165 | 210,420,630,1050,1470,1890,2310,2730,3150 | 756,1512,2268,3780,5292,6804,8316,9828,11340 |
| 5 | 2,4,7,15,20,25,30,35,40,50 | 2,6,13,28,48,73,103,138,178,228 | 280,560,840,1400,1960,2520,3080,3640,4200,4760 | 1064,2128,3192,5320,7448,9576,11704,13832,15960,18088 |
| 6 | 2,5,8,18,24,28,32,36,40,50 | 2,7,15,33,57,85,117,153,193,243 | 360 ... 6120 | 1440 ... 24480 |
| 7 | 4,6,12,24,30,38,40,50,60,70 | 4,10,22,46,76,114,154,204,264,334 | 450 ... 7650 | 1890 ... 32130 |
| 8 | 4,8,14,26,34,40,48,56,65,75 | ... 370 | 570 ... 10090 | 2420 ... 41140 |
| 9 | 8,12,17,35,45,50,60,72,90,100 | ... 489 | 700 ... 15050 | 3219 ... 69650 |
| 10 | 16,16,20,45,55,65,70,75,110,130 | ... 602 | 1000 ... 20900 | 4800 ... 100320 |

Power numbers are about 3.8x the others at the same tier. It is a different stat, so compare pieces **within one slot only**. Battle Point weights per stat are not in the client: Battle Points come from the server (`SC_Account_UserFightVauleRet`). Measure them (section 9).

## 3. Equipping

**UI:**
1. Bottom bar "S.Wpn" (`ui.open_icon(bot, "swpn")`; `tpl/lbl_swpn.png` exists) opens `TProcessorTalisman`.
2. The window has 5 tabs, in this order: **0 Equip** (TTalismanEquip), **1 Enhance** (TTalismanUpgrade, +N), **2 Convert** (TTalismanTransition), **3 Upgrade** (TTalismanLevelUp, next tier, gold), **4 Disassembly** (TTalismanResolve). Hero tabs run across the top in `Character.Heros` order (unverified: the same order as the other hero lists). Tabs 1-4 add a "Bag" tab after the heroes (`SetupHeroListPage(Heros.Count + 1)`). Disassembly lists bag pieces only.
3. The Equip tab shows the hero's 4 slots and a bag grid of 16 per page. Two combo filters: "S.Wpn Quality 1..5", which is actually the **tier** (`RequirementLevel`), and type Force/Chakra/Agility/Power.
4. **A single click on a bag piece equips it. A single click on a worn piece unequips it.** Neither has a confirm (help text `Treasure_Tips_01`). A misclick on a worn slot strips it.

The Team window lists no bag S.Wpns. Its "unload all" button (`BtnAllUnloadOnClick`) strips everything, S.Wpns included: never click it.

**Rules (client):**
- One piece per type. Equipping a second Blade replaces the worn one.
- `TTalismanEquip.EquipOnOnClick` refuses when **item quality > ninja quality**: `TALISMAN_STRING_07` "Character quality need to be upgraded...". The help text adds "golden S Weapon cannot be equipped on purple ninja". There is no level requirement.
- Ninja qualities (`data/heroes.json`):
  - Reanimated Madara: 6.
  - Warm Hinata: 5.
  - Uzumaki Naruto: **4**.
  - Hyuuga Neji: **3**.
  - Pajeet: main character, raised by S.Ability. He already wears quality-5 pieces, so 5+.
- **Neji's empty Agility/Life slots can't be filled.** No quality-3 Fan or Gourd exists (Cedar Fan and Wishful Gourd are quality 4). His Katana +5 and Dark Mirror +5 are the best he can wear, and both are at max. This changes only if he advances to Gossip Neji (quality 5).
- **Naruto (quality 4) tops out at:**
  - Black Blade / Glazed Mirror (tier 4, up to +9 = 3,780).
  - Golden Fan +6 = 1,200 and Jade Gourd +6 = 3,840 (tier 2 at max; every better Fan/Gourd is quality 5).

**Packets.** Click -> `TProcessorTalisman.EquipOnOff` -> `OnMountTalisman` (wired in `TProcessorLobby.ConstructProcessorsWindows`) -> `TProcessorHeros.Perform_CS_MountEquipment`. This is the same hero mount that gear and accessories use.
- **`CS_Heros_Mount`** 25235458: `u32 hero, u32 uid0, u32 uid1`. There is no slot argument: the server places the piece by its minor type.
- **`SC_Heros_Mount`** 18354178: `u16 error, u32 hero, u32 uid0, u32 uid1`. Checked against the one recorded on 10-23 13:07: `0000 00aae604 62c1020f 6adaf8cd` = error 0, hero 11200004.
  - A non-zero error goes through the shared error table (`EffectGenerateTextByErrorCode`). Likely codes: 6 "Bag is full", 7 "You can't equip this item", 12 "Equipment grade too low" (unverified which ones S.Wpns use).
  - After it, the client asks `CS_Account_CharBaseAttributeReq` + `CS_Heros_Pvp` for that hero, then the total Battle Points.
- **A swap returns the old piece to the bag.** `PerformPacket_SC_Heros_Mount` puts the new piece in slot `INDEXTREASUREMOUNTED.indexOf(minor)`, deletes it from `Character.Treasures` and adds the previous occupant back. A swap is therefore bag-neutral and should not need a free slot (the server's check is unverified, so keep 1 free). Equipping into an empty slot frees one.
- Unequip is `CS_Heros_Dismount` 25235457: `u32 hero, u8 0, u16 1, u8 minor`. It needs a free bag slot.
- `CS_TalismanEquipRequest` 25236224 (`PerformPacket_CS_TalismanEquipRequest`: u32, u32, u8, u32) is **dead code**: nothing calls it. Never use it.
- **Direct call:** `TProcessorHeros.Perform_CS_MountEquipment(sender, hero, uid0, uid1)` takes plain ints, and `sender` is unused.
  - `SC_Heros_Mount`'s handler is safe with no window open: `TProcessorWindowHeros.FBtnList` is an empty Vector from the constructor, and the treasure branch only calls `TProcessorTalisman.UpdateEquip`, which checks `FIsResourcesLoadCompleted`.
  - A `statehook.SENDERS` entry with an AS3 wrapper like `nwFortify` would check that the piece is in `Character.Treasures`, the hero is fielded and item quality <= `THero.Quality`, then send.
  - That is a code change for Keshav to approve. Until then, click.
- `statehook.equipment()` does not apply mounts (it waits for the next login). A module must decode `SC_Heros_Mount` itself, or track its own swaps.

## 4. Enhance (+N)

**Rules (`TTalismanUpgrade.SingleEquipOnClick`, `UpdateText`):**
- The target can be **worn** (hero tab) or in the bag. Only tier Upgrade refuses worn pieces (`TALISMAN_STRING_08`).
- **Materials** = `own` + `talismans`:
  - `own` = bag S.Wpns (`Character.Treasures`, main bag only) with the **same template at +0**, the target excluded;
  - `talismans` = **S Weapon Enhance Talisman** 14100019 (minor 73). "Can be used as the required S Weapon or Gold equivalent".
- Each step needs `CostItemCount` of the next level. The Enhance tooltip says "Use S. Weapon in bag first to process upgrade.": duplicates go first, then talismans (server order unverified).
- No silver. The client has no fail chance or fail path.
- Max = the last row (tier 1 +5, 2 +6, 3 +8, 4 +9, 5-10 +10); beyond that, `TALISMAN_STRING_13` "Highest level reached". Lost Tower tier-11 pieces are masked here.

**Packet:**
- `CS_TalismanUpgradeRequest` 25236225: `u32 uid0, u32 uid1, u32 type`. **type 0 = Enhance, 1 = Gold Enhance.**
- `SC_TalismanUpgradeResponse` 18354945: `u8` (0 = "Upgraded! You are more powerful now!", else error text).
- The new level and the consumed duplicates arrive as bag updates (`InventoryNtf` / `ReduceThings`). `statehook.bag()` / `equipment()` already apply them.
- Direct call: `TProcessorTalisman.PerformPacket_CS_TalismanUpgradeRequest(uid0, uid1, type)` (plain uints).

**When gold is spent (client):**
- `FMixedCostGold = 100 x max(0, CostItemCount - (own + talismans))`.
- **Enhance button, type 0:**
  - If `FMixedCostGold` = 0, it **sends at once, with no dialog**.
  - Otherwise it opens a cost window ("Currently owns: <name>:<own>", "*<gold>"), and OK spends **Gold or Coupons**.
  - The button is disabled only when gold + coupons < `FMixedCostGold`.
- **Gold Enhance button, type 1:** "Use Gold or S Weapon Enhance Talisman... will not consume S. Weapon".
  - Cost = 100 x max(0, cost - talismans). It always shows the cost window, even at *0 gold.
  - If gold + coupons are short, it opens the **Recharge** window. **Never press it.**

**Guaranteeing a free enhance:**
- Before every press or send, compute from the tap: `own(template, +0, main bag, minus the target and minus any piece you plan to wear) + talismans >= CostItemCount(level + 1)`. Then send type 0 only.
- If any window with a gold amount appears, press Cancel and stop.
- A direct send skips the client's dialog. The server would then most likely charge for any shortfall, as `CS_Equip_Make` does. So the Python check is the guarantee.
- A direct-send wrapper should repeat the client's own `FMixedCostGold == 0` test in AS3 before sending.

**Free value of materials:** one duplicate = one talisman = 100 gold of value. Enhancing with duplicates also **frees one bag slot per duplicate**.

## 5. Convert, tier Upgrade, Disassembly

**Convert (tab 2):**
- Turns a **bag +0** piece into any other template of the **same tier** (TArticle major 4, `Level` = tier).
- Costs 1 **S Weapon Covert Talisman** 14100020. There is no gold path, and the button is enabled only with one in the bag.
- Worn pieces and +N pieces are refused (`TALISMAN_STRING_11` / `_12`).
- `CS_TalismanTransitionRequest` 25236226: `u32 uid0, u32 uid1, u32 targetTemplate`. Reply: u8.
- Use: turn a dead-weight +0 piece (e.g. Specter Fan / Holy Gourd) into a duplicate of a piece being enhanced (Black Blade / Glazed Mirror for Naruto). Slot count stays the same.

**Upgrade to the next tier (tab 3): NEVER.**
- Gold only (800-5,000), bag only, tier 3+.
- The +N mostly carries over (`UpLevel`: tier 3/4 +N -> +N-1; tier 5+ only from +10, to +8).
- It confirms with `CONSUME_STRING_017` "Do you want to spend %0 Gold to upgrade the S. Weapon?".
- `CS_TalismanLevelUpRequest` 25236227.

**Disassembly (tab 4):**
- Lv.90+. Lists only **bag** pieces of **tier 5-7**, with select-all.
- **No confirm.** `CS_TalismanResolveRequest` 25236228: `u16 n + n x (u32 uid0, u32 uid1)`. Reply: `u32 error, u32 x`.
- Yields **S Weapon Enhance Fragment** 14107138 = `TTreasureUpgrade.Decomposition` at the piece's +N:
  - tier 5: +0 = 4, +1 12, +2 28, +3 56, +4 116, ..., +10 916;
  - tier 6: +0 = 6 ... 1,464;
  - tier 7: +0 = 8 ... 2,680.
- Combine: **20 fragments -> 1 Enhance Talisman** (config 60107017). `CS_TalismanCombinRequest` 25236229: `u32 count`. No gold.
- A tier-5 +0 is worth 0.2 talisman disassembled, against **1 material** fed to its own template. Disassemble only tier-5-7 pieces you will neither wear nor feed.

**Talisman sources:**
- S Weapon Pack 14125524 gives 100 Enhance Talismans.
- Konoha S Weapon Pack gives 20 Enhance Talismans + 1 Covert Talisman.
- The pick-one S Weapon Pack 14120768 offers 10 Enhance Talismans (Keshav's pick).
- The Mystic Shop sells them, 10 for 3,000 of its currency (`docs/discord-intel.md`).
- S Weapon Box IV-X give 1 random S.Wpn of that tier. Keep them closed: a stack of 99 boxes uses 1 slot, 99 S.Wpns use 99. `modules/bag.py` WANT includes "box", so it would open them. None was opened so far, and the S.Wpns come from drops (realms: "Realms will drop S.Weapons!").
- "Treasure Talisman" 14100018 is an unrelated loot item.

## 6. Getting rid of surplus

**Sell (bag item menu "Sell"):**
- Silver = `sell + sell x level x quality x 0.1` (`EvaluationPerform_SalePrice`; the `SellingValue` of category treasure). +0 = 6,000 (tier 1) / 10,000 / 15,000 / 20,000 / 25,000 (tier 5). Katana +5 = 15,000, Golden Fan +6 = 34,000.
- Next to 3.17B silver this is nothing. Selling only frees slots.
- `CS_Backpack_SellItem`: `u16 n + n x (u32 uid0, u32 uid1, u16 qty)`.
- Irreversible: **Keshav's OK first.** `sellstale` never sells S.Wpns today.

**Disassemble:** tier 5-7 only (section 5). Irreversible: **Keshav's OK.**

**Warehouse: exists, free, reversible:**
- NPC function 13 = **Jiraiya** in both towns (TNPC 22100011 at x 1385 in city 23100001, 22200011 at x 950 in city 23200001). Clicking him opens `TProcessorWarehouse` (`ProcessorShortcutsOnNpcUserType`).
- `docs/menus.md` names a "Main Level (Jiraiya)" entry. The NPC may show both: map it live.
- Opening sends `CS_Warehouse_List_Req` 25263168 (empty, read-only). Reply `SC_Warehouse_List_Ret` 18381888 is an inventory list like the bag's (`TUnstreamizerInventories`; decoder not written).
- The warehouse has 8 tabs, S.Wpn included, and 36 slots per page.
- **Click a bag item -> store it** (`CS_Warehouse_Save_Req` 25263169: `u32 uid0, u32 uid1`, no dialog). **Click a warehouse item -> take it back** (`CS_Warehouse_Take_Req` 25263170; refused client-side when the bag is full).
- Replies (`SC_Warehouse_Save_Ret` / `_Take_Ret`): `i32 error, u32 uid0, u32 uid1`.
- **Capacity is not in the client.** The capacity text shows the bag's numbers, and the server enforces the warehouse limit. Learn it from the List reply and the first Save error.
- **Traps in that window:**
  - its Sell / All Sale buttons;
  - locked bag slots (`MC_Lock`), which open "expand bag": item 14100016 or **gold** (`FIsGoldEnough`) and the Recharge window.

**Temporary bag:** S.Wpns that overflowed sit there, `temporary=True` in `statehook.bag()`. They expire, and the S.Wpn window can't see them (it reads the main bag only). Free slots first, then move them (`CS_Backpack_DepotToBag`; the bag's "Temp Vault" tab).

## 7. The freeze claim

**What opening does** (`TProcessorTalisman.Mount`):
1. First open: loads the S.Wpn SWF (resource 637534208, `TexturesSwfLobby.LoadPrimary`) and builds all 5 tab UIs once (`TProcessorWindowTalisman.Load`).
2. Every open:
   - `ProcessorHerosBaseAttributeReq` sends `CS_Account_CharBaseAttributeReq` + `CS_Heros_Pvp` for **every** hero (8 heroes = 16 requests);
   - `NiMeiA`;
   - `Update(0,0)`, which refreshes **only the Equip tab**: a 16-slot page of a filtered, sorted copy of `Character.Treasures`, plus the hero model (`TRoleModel` animation via `LoadSecondary`).

**Findings:**
- **No loop or heavy work:** every list loop is bounded and paging steps back at most once (this agrees with the 10-22 note).
- The only work that grows with the bag is in tabs 1-4: their **Bag** list builds one pooled `TSingleEquip` row (with an icon load) per bag S.Wpn every time it is shown. That is 99 rows today.
- A first-load stall of the S.Wpn SWF would leave the window unshown, which looks like a hang.

**How to avoid it:**
- Read everything from the tap and send directly where allowed, so the window isn't needed.
- When clicking, stay on hero tabs: the Enhance tab's hero tab lists only that hero's 4 pieces. Never open the Bag sub-tab with a big bag.
- Keep the S.Wpn count down.
- Health-check after opening (frame change / `perf`), and reload on a hang.

## 8. The state now (worn 10-25 10:20, bag from the 10-23 13:02 recording: stale)

The bag had 66 S.Wpns on 10-23 and has 99 now, so **re-run from the live tap**. Other 10-23 counts:
- 42 Enhance Talismans, 5 Covert Talismans, 4 Fragments;
- bag capacity 209 (12 expansions);
- gold 353, coupons 4,936.

Worn, with values:

| Ninja (q) | Force | Chakra | Agility | Power |
|---|---|---|---|---|
| Pajeet (5+) | Black Blade +1 = 840 | Glazed Mirror +0 = 630 | Specter Fan +0 = 630 | Gem Gourd +0 = 1,530 |
| R. Madara (6) | Daisy Sword +6 = 1,200 (max) | Heart Mirror +6 = 1,200 (max) | Square Fan +8 = 2,400 (max) | Gem Gourd +8 = 8,160 (max) |
| W. Hinata (5) | Demon Blade +1 = 1,120 | Yata Mirror +2 = 1,400 | Square Fan +7 = 2,100 | Gem Gourd +8 = 8,160 (max) |
| Naruto (4) | Muramasa Blade +0 = 450 | Aromatic Mirror +6 = 1,800 | Cedar Fan +0 = 150 | Jade Gourd +0 = 960 |
| Neji (3) | Katana +5 = 500 (max) | Dark Mirror +5 = 500 (max) | none fits | none fits |

**Free swaps found in the 10-23 bag** (best feasible piece per slot, fewest moves). Each is bag-neutral. Total +6,612 points:
- Naruto: Muramasa +0 -> **Black Blade +2** (1,050), +600 Force.
- Naruto: Cedar Fan +0 -> **Golden Fan +6** (1,200), +1,050 AGI.
- Naruto: Jade Gourd +0 -> **Jade Gourd +6** (3,840), +2,880 Power.
- Pajeet: Gem Gourd +0 -> **Red Gourd +0** (3,192), +1,662 Power.
- Pajeet: Glazed Mirror +0 -> **Yata Mirror +0** (840), +210 Chakra.
- Pajeet: Specter Fan +0 -> **Banana Fan +0** (840), +210 AGI.

**+0 copies in that bag:**
- Katana 3, Dark Mirror 5, Cedar Fan 1, Wishful Gourd 1;
- Daisy Sword 5, Heart Mirror 2, Golden Fan 4, Jade Gourd 3;
- Muramasa 2, Aromatic 2, Square Fan 6, Gem Gourd 1;
- Black Blade 2, Glazed Mirror 1, Specter Fan 4, Holy Gourd 3;
- Demon Blade 4, Yata Mirror 1, Banana Fan 3, Red Gourd 6.

There were also +5/+6 tier-1/2 spares: Katana, Dark Mirror, Cedar Fan, Wishful Gourd, Golden Fan, Jade Gourd.

**Free enhances after those swaps (duplicates only, which also free slots):**
- Pajeet's Red Gourd +0 -> +1 (2 copies), +1,064 Power. Then +2 (3 copies + 1 talisman), +1,064.
- Hinata's Demon Blade +1 -> +2 (4 copies), +280 Force.
- Pajeet's Banana Fan +0 -> +1 (2 copies), +280 AGI.

**Then talismans by gain per talisman:**
- Red Gourd +2 -> +3 (7): 152 Power per talisman.
- Yata Mirror +0 -> +1 (2): 140 Chakra per talisman.
- Demon Blade +2 -> +3 (7): 40 Force per talisman.
- Black Blade +2 -> +3 (2 copies + 4 talismans).

Cross-stat order needs Battle Point weights (section 9).

## 9. Plan for a `swpn` manager (formation ninjas only, no gold, no destruction without OK)

**Inputs (all from the tap, no window):**
- `statehook.team()` (formation, position > 0);
- `statehook.equipment()` or `equipped.load()` (worn: kind "treasure", slot = minor - 7);
- `statehook.bag()` (main-bag treasures, talismans 14100019, Covert 14100020, fragments 14107138; skip `temporary`);
- quality from `data/heroes.json`, and for Pajeet the max quality he already wears (>= 5).
- Values come from the tables in section 2. Put them in a data file generated like `data/items.json`.

**1. Pick the best piece per slot type.** Use a feasibility-checked greedy, which is optimal here:
- The pool is the bag pieces + the pieces worn by fielded ninjas.
- Sort by value. Each piece goes to a ninja that still lacks that slot and whose quality allows it.
- Maximise the slot's sum first, then the fewest moves, then role routing (`data/jade_plan.json`: Force -> Naruto, Chakra / AGI -> Madara, Power -> Pajeet).
- Never move a piece to or from a benched ninja.
- Moving a piece between two fielded ninjas is two mounts. The second needs the piece back in the bag first: the first swap returns it.

**2. Order with a full bag:**
1. **Equip swaps.** Each is bag-neutral; an empty slot filled frees one.
2. **Duplicate-only enhances.** Each frees CostItemCount slots.
3. **Talisman enhances**, until the talismans run out.
4. **Convert** dead-weight +0 tier-4 pieces into needed duplicates, only when a Covert Talisman is on hand and the step it completes is planned.
5. **Combine** fragments in batches of 20.
6. **Store dead weight in the warehouse** (reversible). Or, with Keshav's OK, sell (tiers 1-4) or disassemble (tiers 5-7).
7. **Move temporary-bag pieces** in once slots are free.

Run the manager after each realm/daily cycle: 33 S.Wpns arrived between 10-23 and 10-25.

**3. Keep / store / sell rules:**
- **Keep as material:** +0 copies of a template a fielded ninja wears and that is below max, up to the materials its next planned steps need.
- **Keep:** the piece chosen for each slot.
- **Dead weight:**
  - +0 copies of templates whose every wearer is at max (now Katana, Dark Mirror, Daisy Sword, Heart Mirror, Golden Fan, Jade Gourd, Gem Gourd, Cedar Fan, Wishful Gourd);
  - templates nobody fielded can or will wear (Muramasa once Naruto wears Black Blade; Specter Fan / Holy Gourd / Glazed Mirror once tier-5 pieces replace them; these are Convert candidates first);
  - +N spares of tiers 1-3.
- **Dead weight goes:** warehouse first, then sell (tier 1-4), or disassemble (tier 5-7, 0.2 talisman each). The last two need Keshav's list and OK, like `sell_policy.json`.

**4. Measure Battle Point weights.** Record `SC_Account_UserFightVauleRet` before and after each swap (the client asks for it after every mount and enhance). Points-per-stat for Force/Chakra/AGI/Power then rank the cross-stat talisman steps.

**5. Every gold trap:**
- Enhance with a shortfall: the cost window, Gold **or Coupons**. Pre-check the materials; on any gold window, Cancel.
- The Gold Enhance button, and the Recharge window it can open.
- The tier Upgrade tab and its confirm.
- The warehouse window's locked slots / bag expansion, and its Sell / All Sale buttons.
- "Obtain S Weapon" (`MC_Goto_EquipShenQi` -> Lost Tower artifact panel): leave it.
- **Not gold, but irreversible:**
  - Disassembly (no confirm);
  - a single click on a worn piece (unequips at once);
  - the Team window's unload-all.

**6. Verify live (unverified now):**
- Server consumption order (duplicates before talismans) and the 100% success rate.
- Whether a swap needs a free slot.
- The warehouse capacity, and Jiraiya's dialog.
- The hero-tab order.
- That a direct `CS_Heros_Mount` / `CS_TalismanUpgradeRequest` behaves like the clicks. Adding these senders needs Keshav's OK.
