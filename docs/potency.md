# Potency Advance (potency pills)

From the client code (Processors.Game.Lobby.NinJaPractice) and the game database, 2026-10-22.
Nothing was run live. Data: `data/potency.json`. statehook: `potency()` and the
`SC_NinJaPractice_ExpRet_Ret` decoder.

## Pills

All are bag items, minor type 600, usable from Lv.32 (config 60320001):

| Item | Id | Potency EXP |
|---|---|---|
| Inferior Potency Pill | 14107017 | 5 |
| Small Potency Pill | 14107018 | 10 |
| Medium Potency Pill | 14107019 | 50 |
| Big Potency Pill | 14107020 | 100 |
| Advanced Potency Pill | 14107021 | 200 |
| Super Potency Pill ("red" on Discord) | 14107022 | 500 |

- Discord's "Lv.0-100 = 944,000 EXP / 1,888 red pills" checks out: the table's total to Lv.100 is
  943,800 = 1,888 × 500.
- Boxes and packs (Potency Gift Box/Pack, Super/Supreme Potency Box, VIP Daily Potency Pack,
  Potency Pack 2025…) contain pills; open them first.
- **Pajeet's bag on 10-22: 7 Advanced Potency Pills (1,400 EXP).**

## What potency is

- **Per ninja.** Every hero, the main one included, has its own potency level and EXP (`PotentialLv` /
  `PotentialExp`, sent in each hero record at login).
- **Each level adds** near attack, near defense, strategy attack, strategy defense, HP and speed
  (TNinJaPractice, 251 rows, levels 0-250).
  - Lv.1: +70 / 50 / 70 / 50 / 200 HP / 70.
  - Lv.94: +13,670 attack, +9,570 defense, +41,000 HP, +13,670 speed.
- **Cap = the ninja's own level** (a level's NeedLv is level + 1), and **100 without
  reincarnation** (config 60320003; 150 / 200 / 250 after 1 / 2 / 3 RI).
- **EXP above the cap is lost.** The client refuses to select a pill that would overflow
  ("EXP provided by this item has reached the EXP cap!").
- **Cost per level** goes from 200 (Lv.0→1) to 22,090 (92→93), while the stats per level only grow
  from +70 to about +200 attack. So **a pill is worth far more on a low-potency ninja**:

| From → to | EXP | +attack | attack per 1,000 EXP |
|---|---|---|---|
| 0 → 1 | 200 | 70 | 350 |
| 5 → 6 | 520 | 70 | 135 |
| 20 → 21 | 2,080 | 90 | 43 |
| 36 → 37 | 4,730 | 110 | 23 |
| 62 → 63 | 11,230 | 190 | 17 |
| 92 → 93 | 22,090 | 200 | 9 |

**Pajeet's team on 10-22** (login `hero_list`; position 0 = benched):

| Ninja | Lv | Position | Potency |
|---|---|---|---|
| Pajeet | 95 | 6 | 92 |
| Reanimated Madara | 94 | 11 | 62 |
| Warm Hinata | 87 | 1 | 36 |
| **Uzumaki Naruto** | 94 | 7 | **0** |
| **Hyuuga Neji** | 88 | 8 | **0** |
| Iruka, Kiba, Hinata | 55-80 | benched | 0 |

**Who gets the pills:** always the **fielded** ninja (position > 0) with the **lowest potency**
that's still below its cap.
- Today that's Naruto or Neji.
- The 7 Advanced pills (1,400 EXP) take one of them from 0 to about Lv.4: +280 attack and so on.
  On Pajeet they wouldn't finish a single level.
- Spreading evenly across the lowest ones is the same rule applied pill by pill.
- Benched ninjas don't fight, so skip them.

## The window and its messages

- **Opening:** bottom bar **"Potency Advance"** (UNLOCK_InheritPractice) → tab **Upgrade**
  (`MC_Tab_potency_Upgrade`). The other tabs are Reincarnation, Awake and Awake Skill. The
  Inheritance window is separate.
- **Layout:**
  - left: the hero list (`MC_HeroPosition`, paged with MC_PageLeft/Right);
  - right: the pill grid ("ExpItem", paged via MC_ExpPage);
  - up to **6 pill stacks** at a time ("Use up to 6 items at a time"), shown in the EXP bar preview;
  - the confirm button.
- **Send:** the confirm sends **`CS_NinJaPractice_AddExp_Rep`** = `[u32 hero][u16 n] × [u32 ×2
  pill stack uid][u32 count]`. No confirm dialog, no cost.
- **Reply:** **`SC_NinJaPractice_ExpRet_Ret`** = `[u32 error][u32 hero][u32 new potency][u32 EXP in
  level]`, decoded. The pills leave the bag via `SC_Backpack_InventoryNtf`.
- **State:** `statehook.potency()` gives every hero's level, position, potency, EXP, cap and
  `exp_to_cap`: from the login, with each `SC_NinJaPractice_ExpRet_Ret` since applied.

## Gold to avoid

- The Upgrade tab has none: pills only.
- **Potency Inheritance** (TProcessorNinJaInherit, `CS_NinJaPractice_Inherit_Rep`) moves potency
  from a high-level ninja to a low one. It costs silver or **gold/coupons** depending on the
  option. Not needed. Never its gold option.
- **Reincarnation / Awake** tabs use their own materials. Not part of this.

## Bot recipe

1. Read `statehook.potency()`.
   - Pick the fielded ninja (position > 0) with the lowest potency and `exp_to_cap > 0`.
   - Read the pills from the bag (`SC_Backpack_LoadBagResult` + InventoryNtf), and open pill boxes first.
2. Open Potency Advance → Upgrade, and select that ninja in the hero list (page if needed).
3. Click pill stacks in the grid, smallest first, up to 6. Never pick more EXP than `exp_to_cap`;
   the client warns when a pill would overflow.
4. Press the confirm button, then `wait_for("SC_NinJaPractice_ExpRet_Ret", t)`.
   - Error 0 with the new potency confirms it.
   - Repeat from step 1 (the target can change as levels rise) until no pills are left or every
     fielded ninja is capped.
5. **Never** open Inheritance with a gold option, and never press anything in a dialog that names
   Gold or Coupons.

## Live follow-up (10-22, 21:56 read-only open; Keshav: "use the server info")

The window's tabs read "Potency Boost" / "Reincarnation". The grid is "Choose Consumables",
the slots are "Items to be converted to EXP" (6), and the buttons are Clear, Use and Inherit.

1. **Levels and EXP of every ninja:**
   - Sent at login in each hero record (`SC_Account_CharInfoNtf` → `hero_list[].potential_level /
     potential_exp`, decoded).
   - Updated by `SC_NinJaPractice_ExpRet_Ret` after each Use.
   - Nothing extra arrives when the window opens.
   - `statehook.potency()` combines both.
2. **The grid is not just pills.** It lists every bag stack whose item converts to potency EXP
   (TPropSwitch, 494 items; `data/potency.json` "convertible"):
   - pills
   - accessories (5-90 EXP each)
   - equipment materials (1-8)
   - Forbidden Jutsu jades
   - spars, including Colorful Spar (10)
   - Samsara Stones (5), Jinchuriki pills, Feather Crystals (100)...
   - **Order:** normal items, then accessories, then materials, 10 stacks a page. Each list keeps
     the client's bag order (`TInventories.Sort` / `SortCopy`):
     - Normal items and materials: the item's sort index (Article `Sort`, often = the id)
       ascending, then the stack's level descending, then template descending.
     - Accessories: the stack's level descending, then the required level descending, then
       template descending. Worn accessories aren't in the grid.
     - Matched live 10-22 (page 1 = Fairy 44, Lotus Spar 35, Ice Release Spar 19, Colorful Spar
       543, **Advanced Potency Pill 7**, Samsara Stone 7, Feather Crystal 9, then materials).
     - Matched live 10-23 12:26 (gather-spirits' screenshot): page 2 = Mist Amulet, Gloves,
       Bracelet, **Jade Pendant** (slot 3), Headwear, then Blazing Stone 1, Steel 1, Cloth 3,
       Plume 2, Ore 4; 61 stacks = 7 pages.
     - The first version sorted accessories by template ascending and counted worn accessories as
       bag stacks, so a click aimed at a Mist Bracelet hit the Jade Pendant (Clear took it back).
   - **`statehook.potency_grid()`** returns that grid (page, slot, uid, template, name, quantity,
     exp, `pill`) from the login bag plus SendThings / InventoryNtf / ReduceThings
     (`statehook.bag()`). Copies of one item tie on every key and come in no fixed order: check
     the template, not the uid.
   - **Click only cells with `pill` True** (templates 14107017-22). Never the others: they are
     accessories and upgrade materials.
3. **Clicking and Use:**
   - A click sends nothing. It moves the **whole stack** into a slot if it fits under the cap;
     otherwise a quantity box opens (type the count, OK).
   - **Use** sends `CS_NinJaPractice_AddExp_Rep` [u32 hero][u16 n] × [u32 ×2 stack uid][u32 count]
     (`MVC_CLICK` → `GetReward`), **with no confirm dialog**.
   - The answer is `SC_NinJaPractice_ExpRet_Ret` [error][hero][potency][EXP in level], then
     `SC_Backpack_InventoryNtf` for the spent stacks.
4. **EXP:** 5 / 10 / 50 / 100 / 200 / 500 per pill. **Overflow past the cap is lost**
   ("EXP that exceeds a ninja's level will vanish"). The client checks the selection against the
   cap (`qq_`), so stop at `potency()[hero]["exp_to_cap"]`.
5. **Paid things here:**
   - **Inherit** opens Potency Inheritance: silver or **gold/coupons** by option. Forbid it.
   - **Reincarnation** spends reincarnation materials. It's a big one-way step: forbid it.
   - **Use** with non-pill items in the slots spends accessories and materials: never let a
     non-pill reach a slot. Clear empties the slots and is free.
