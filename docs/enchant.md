# Enchant (Smithy tab 4): packets, the no-gold rule, where the spar goes (research, 2026-10-25)

**Status: research only. Nothing was sent, clicked or run.** Sources:
- the offline disassembly of `TApplication.swf` (`abcfile.py ... dis / xref`);
- the game database (`TEnchantValue`, `TBaseEquip`, `TArticle`, `TConfigValue`, `TNewMall`, `TBuildValue`, `TEnchantBattle`);
- read-only tap reads at ~16:05 (`statehook.team()`, `equipment()`, `bag()`, `wallet()`, `messages()`);
- the recorded tap of 10-22/10-23 (`.claude/worktrees/funny-curran-6ee9b5/logs/tap/*.jsonl`).

Scratch scripts are in the session scratchpad `enchant/`.

## 0. Short version

- **Request:** `CS_SmithyEnchant` 25234950 = `[u32 uid0][u32 uid1]`, nothing else. It has no currency, no option, no material field.
  - The sender is `TProcessorSmithy.PerformPacket_CS_Enchant(hi:uint, lo:uint)`, which takes plain ints.
  - Wrap it as `nwEnchant(hi, lo)`, exactly like `nwFortify`: return 4 until the Smithy UI is built, 1 if the piece isn't on a fielded ninja.
- **Reply:** `SC_SmithyEnchant` 18353670 = `[u32 result]`.
  - 0 = success, 1 = failure (the level is kept).
  - Anything else is a `TErrorCode`, e.g. 310 "Max enchantment level reached" or 18 "Not enough materials".
- **Rules:**
  - Gear from Lv75 to Lv150 enchants to **E20 at most**: the table ends there. The client's `MAX_ENCHANT_LEVEL` 40 is reached only by reincarnation gear.
  - Each attempt eats `EnchantConsume` spar: Lv85-94 band Spar (Ice Release) or Colorful.
  - Success falls 95% → 50% at E10 → 30% from E14.
  - A failure keeps the level ("Enchantment failed, Enchant Level remains the same"). Whether the spar is still eaten is **unverified**; assume it is.
  - No silver, no fortify cap and no character-level cap, apart from the tab opening at main Lv75.
- **Gold:** the only gold/coupon paths in the tab are the **Guarding Stone "buy" lines** (688-7,500 gold-or-coupons, through `C_S_BuyGoods`) and the **Buy Stone button**, which opens the Mall.
  - The enchant packet itself can't carry gold.
  - **Rule:** send only through `nwEnchant`, only with (band spar + Colorful) in the main bag's Item tab ≥ the next level's consume, and stop on any gold or coupon change.
- **Where it goes:**
  - Measured from 300+ fortify presses: **1 point of Speed ≈ 0.83 BP, PhysDEF ≈ 0.40, Power (Life/HP) ≈ 0.33, StratDEF ≈ 0.19, PhysATK = 0**.
  - **Warm Hinata's Thunder Spirit Belt is by far the best target.** E10 = +14,458 Power at +94, about +4,800 BP, for about 56 spar.
  - Then her Thunder Armor (E4) and Coat (E2).
  - Weapons add no Battle Points, so skip them. Fire-Forged pieces lose their enchant at the Thunder swap: give them Lotus Spar only.
  - Keep about 575 spar for the Thunder Belts and Boots still to come. Their first 10 levels are worth 4-10x more per spar than Hinata's Belt past E12.

## 1. The packets and every caller

### Request `CS_SmithyEnchant` (25234950)

`TProcessorSmithy.PerformPacket_CS_Enchant(hi:uint, lo:uint)` (m19904):

```
FEquipIDHigh = hi; FEquipIDLow = lo           // used by the reply's CheckEquipOnFieldHero
p = SNetworkCore.PacketAcquire(PACKETID_CS_SmithyEnchant)
p.Data.writeUnsignedInt(hi); p.Data.writeUnsignedInt(lo)
SNetworkCore.Transceiver.PacketTransmit(p)
```

- `hi`/`lo` are `TEquipment.Identifier0/1`, which is `statehook.equipment()`'s `uid`.
- The server picks the spar, the success roll and the Guarding Stone itself (see section 2).

**Callers (xref):**
- There is exactly one: `TProcessorSmithy.ResourcesPerform_UILocations` wires `FProcessorWindowSmithy.EnchantNewwork = PerformPacket_CS_Enchant`. That reaches `SmithyWindowEnchant.FEnchantNetwork`, which only `SmithyWindowEnchant.OnBtnEnchantClick` (the `SingleEnchant` button) calls.
- `OnBtnAnyTimeEnchantClick` has an empty body, and no listener is ever added for it (`Perform_UILocation` registers only Enchant, Left, Right and Buy). It is dead code.

**The client's refusals before a send** (`OnBtnEnchantClick`, `ReciveEquipment`, `UpdateEquipmentSlot`):

| Check | Fly text |
|---|---|
| the button isn't in button mode / no piece chosen | none |
| `EnchantLevel >= 40` | "Already enchant to the max level" |
| `EnchantCoefficient <= 0` (on choosing the piece) | "Cannot enchant this equipment" |
| no `TEnchantValue` row for (CategorySecond, RequirementLevel band, EnchantLevel+1): level < 75, or already E20 | "Cannot enchant this equipment" (`STRING_EnchantEquipLimit`) |
| `Colorful count + band spar count < EnchantConsume` (counts from `Character.Appliances`, the Item tab; the temporary bag doesn't count) | "Not enough %0" |
| main level < `Smithy_Enchant_OpenLevel` (TConfigValue 60112006 = **75**) | the tab stays locked |

### Reply `SC_SmithyEnchant` (18353670)

`TProcessorSmithy.PerformPacket_SC_Enchant` (m19896) reads **`[u32 result]`**:
1. It sets `FProcessorWindowSmithy.ResultCode = result`.
2. If `result > 1`, it shows `EffectGenerateTextByErrorCode(result)` and returns.
3. Otherwise (0 or 1) it calls `FProcessorWindowSmithy.Update()`, then, if `CheckEquipOnFieldHero()`, `FOnUserTotalFightingPowerReq` (the BP refresh).

In `SmithyWindowEnchant.Update`, only when `FCurrentState == STATE_ENCHANT` (a button press):
- 0 → "Enchantment successful", `EnchantLevel += 1`, and the value is recomputed;
- else → "Enchantment failed, Enchant Level remains the same".

**Does it need the UI?** Yes, like Fortify and Make Equip:
- The `ResultCode` setter writes `StrengthenResult` into the window of the **last visible tab** (`FCurrentVisibleWindowIndex`).
- `TProcessorWindowSmithy.Update` uses `FTabs`, which is created only in `ResourcesPerform_UIDispatch` (the first time the Smithy opens). The tab windows themselves are constructed in `<init>`.
- Before that, the handler throws after the server has already acted.
- After one open this load (`FIsResourcesLoadCompleted`), a direct send leaves `FCurrentState` at `STATE_READY`. So there is no fly text and `FEquipment` isn't touched. The visible tab's `Update` and `FWindowEquip.Update` / `FWindowStrengthen.OpenUpdate` run as they do after `nwMakeEquip`, which is live-verified.
- If the last tab was Strengthen, its `StrengthenResult` gets 0/1. It is only read in `STATE_STRENGTHEN` after the next real fortify reply has overwritten it, so this is harmless.

**What else should arrive (unverified, check on the first press):**
- `SC_Backpack_InventoryNtf` with the piece. Its `enchant` i32 is the **EnchantLevel**: `UnstreamizationPerform_EquipmentProperties` sets `EnchantLevel` from it, and `statehook` already decodes it, so `equipment()` follows it.
- An InventoryNtf or ReduceThings for the spar stack(s).
- `SC_Account_UserFightVauleRet` (BP).
- No `CharBaseInfoUpdate` is expected, since there is no silver.

### The wrapper to add (statehook, next to `_add_nw_fortify`)

```
function nwEnchant(hi:uint, lo:uint):int {
    if (!FIsResourcesLoadCompleted) return 4;   // Smithy UI never built this load: the reply handler would throw
    FEquipIDHigh = hi; FEquipIDLow = lo;
    if (!CheckEquipOnFieldHero()) return 1;     // formation gear only (equipment / S.Wpn of a Mounted hero)
    PerformPacket_CS_Enchant(hi, lo);           // [u32][u32]: no currency, no option field exists
    return 0;
}
```

- **The bytecode** is `_add_nw_fortify`'s code without the `Vector` construct, ending with `callpropvoid traits["PerformPacket_CS_Enchant"], 2`.
  - Use `like="PerformPacket_CS_StrengthenColdTime"` and max_stack 5.
  - Reuse the `FIsResourcesLoadCompleted` multiname from `TProcessorBigDipper.PerformPacket_SC_BigDipperStartsInfoRet`, as the other wrappers do.
- **Registration:**
  - add `("__nwEnchant", "nwEnchant")` to `SENDERS["TProcessorSmithy"]`;
  - add `_add_nw_enchant` to `NEW_METHODS`;
  - add `"__nwEnchant": (_u32, _u32)` to `direct.ALLOWED`;
  - add the decoder `"SC_SmithyEnchant": lambda r: {"result": r.u32()}` (0 done, 1 failed with level kept, else TErrorCode).
- **Why not register `PerformPacket_CS_Enchant` itself?** It takes plain ints, so `ExternalInterface` could call it. But it would skip the UI-built and fielded checks.
- **Never expose:**
  - `SmithyWindowEnchant.C_S_BuyGoods` / `CS_NewMall_BuyGoods`;
  - `TextFieldLineBackFunction`;
  - `OnBtnBuyClick`.

## 2. The rules, per level and band (`TEnchantValue`, 1,680 rows)

- **A row** is keyed by `Type` = the piece's `CategorySecond` (1 Weapon, 2 Headband, 3 Armor, 4 Coat, 5 Boots, 6 Belt), `EquipLevel` = `[min,max]` of the piece's **required level** (`TArticle.Level`) and `Level` = the enchant level being reached.
- **The client's lookup** (`SmithyWindowEnchant.GetEnchantValue`) takes the row with `Level == EnchantLevel + 1`.
- **Bands:**
  - 75-84, 85-94, 95-104, 105-114, 115-124, 125-134, 135-144 and 145-150: 20 levels each;
  - reincarnation 1001-1050, 2001-2050 and 3001-3050: 40 levels.

| Band | Spar accepted (`EnchantStone`) | Guarding Stone (`ProtectStone`) |
|---|---|---|
| Lv75-84 (Fire-Forged Lv80) | Lotus Spar 14107004, Colorful 14107010 | Lotus Stone 14107011 |
| Lv85-94 (Thunder / Wind Spirit Lv90) | **Ice Release Spar 14107005, Colorful** | Ice Release Stone 14107012 |
| Lv95-104 (Lv100 gear) | Fiend Spar 14107006, Colorful | Fiend Stone 14107013 |
| ... up to 125-134 | Sand Binding / Nirvana / Sacred Spar, Colorful ("Lv.75-134 enchantment item") | the matching Stone |
| 135-144 / 145-150 | Hermit Spar 14112001 / Oracle Spar 14112002, plus Colorful (Universe Spar 14107075's item text says "Lv.135-150", but no row lists it) | Universe Guarding Stone 14107076 |

**Per attempt, Lv75-84 and Lv85-94** (the two bands are identical). The columns are spar per attempt by slot; Headband = Armor and Boots = Belt.

| E | rate | LevelCoef | Weapon | Headband/Armor | Coat | Boots/Belt |
|---|---|---|---|---|---|---|
| 1 | 95% | 1.0 | 2 | 1 | 1 | 2 |
| 2 | 90% | 1.5 | 2 | 1 | 1 | 2 |
| 3 | 85% | 2.5 | 2 | 2 | 3 | 2 |
| 4 | 80% | 3.5 | 3 | 2 | 3 | 3 |
| 5 | 75% | 4.0 | 3 | 2 | 3 | 3 |
| 6 | 70% | 5.0 | 5 | 3 | 4 | 4 |
| 7 | 65% | 6.0 | 5 | 3 | 4 | 4 |
| 8 | 60% | 7.0 | 6 | 3 | 4 | 5 |
| 9 | 55% | 7.5 | 6 | 3 | 4 | 5 |
| 10 | 50% | 8.5 | 8 | 4 | 6 | 6 |
| 11 | 45% | 9.5 | 9 | 5 | 7 | 8 |
| 12 | 40% | 10.5 | 12 | 6 | 9 | 10 |
| 13 | 35% | 11.5 | 14 | 7 | 10 | 12 |
| 14 | 30% | 12.5 | 17 | 8 | 12 | 14 |
| 15 | 30% | 13.5 | 21 | 10 | 15 | 17 |
| 16 | 30% | 14.6 | 24 | 12 | 18 | 19 |
| 17 | 30% | 16.0 | 30 | 14 | 21 | 24 |
| 18 | 30% | 17.5 | 38 | 18 | 27 | 31 |
| 19 | 30% | 18.5 | 45 | 21 | 31 | 36 |
| 20 | 30% | 20.0 | 53 | 25 | 37 | 42 |

| Totals | Weapon | Headband/Armor | Coat | Boots/Belt |
|---|---|---|---|---|
| E0 → E10, all successes | 42 | 24 | 33 | 36 |
| E0 → E10, expected if a failure eats the spar | 66 | 37 | 51 | 56 |
| E0 → E20, all successes | 305 | 150 | 220 | 249 |
| E0 → E20, expected | 916 | 443 | 655 | 743 |

The Lv95-104 band costs more from E3 on (Belt E20 = 83 per attempt).

**Other rules:**
- **Rate shown** = `EnchantSuccessrate / 10`. It shows "100%" when the bag holds the band's Guarding Stone (`HasKeepStone`).
  - There is no flag in the packet, so **the server applies a Guarding Stone on its own**.
  - The Universe, Hermit and Oracle stones say they are "nonexpendable, buy once". The Lotus and Ice Release Stone texts don't say (same `BuyLimit [2,1]`; unverified).
  - The bag holds **none**.
- **Mixing:** the client allows a press when band spar + Colorful ≥ consume. Which stack the server takes first is **unverified**; spar-first is likely. Check the stack deltas on the first press.
- **Failure:** the level is kept. Spar consumption on a failure is **unverified**: watch the first 5% failure.
- **Silver:** none. `TEnchantValue` has no silver field and the client shows no price (unverified server-side; watch `CharBaseInfoUpdate`).
- **Caps:**
  - E20 for Lv75-150 gear;
  - nothing tied to fortify or to the hero's or character's level, apart from the tab opening at main Lv75;
  - `EnchantCoefficient 0` pieces (Snow, Mist, Blazing, Spring, Rock, Sky) can't be enchanted.
- **What keeps and what loses it:**
  - S Forge **keeps** the enchant ("After S Forge, an equipment's enchantment level will be retained", TSystemLanguage 70170007). Thunder → S Forge Thunder (`TEquipUpgrade`, e.g. 14200158 → 14200168) stays Lv90, so it stays in the same band, and EC goes 2.4 → 3.0: +25% on every enchant.
  - **Inherit does not carry it.** The make → Inherit → mount pipeline therefore throws away the enchant of the piece it replaces.

### The value (client: `TUnstreamizerEquipment.UnstreamizationPerform_EquipmentByDatabase`, `SmithyWindowEnchant.Update`)

```
EnchantValue = int( LevelCoef(E) x TBaseEquip.EnchantCoefficient x TypeCoef(slot) x (fortify + 0.5) )   // added to the main stat
```

- `0.5` is `Smithy_Enchant_Coefficient` (TConfigValue 60112008).
- **`TypeCoef`:** Weapon 3.0, Headband 1.0, Armor 1.0, Coat 2.0, Boots 2.4, Belt 7.5. This is exactly each slot's main-stat scale.
- **`EnchantCoefficient`:** Fire-Forged 1.5, Wind Spirit 1.9, Thunder Spirit 2.4, S Forge Thunder 3.0, S Forge Hunting Soul (Lv100) 3.63.
- **The value is not cumulative.** E(n) replaces E(n-1).
- **It grows with fortify:** a later +1 fortify also raises the enchant. `SmithyWindowStrengthen.UpdateEquipment` recomputes it.
- **The main stats:** Belt = Power, which is the HP stat (`BASEATTRIBUTENAME_Life`, shown as "Power"); Boots = Speed; Coat = StratDEF; Headband/Armor = PhysDEF; Kunai/Shuriken = PhysATK; Scroll = StratATK.

## 3. Every gold/coupon path in the Enchant tab

| Path | Trigger | Cost | Guard |
|---|---|---|---|
| **Buy a Guarding Stone** | the 6 `TF_BuyText_0..5` text lines under the `KeepStone0..5` slots (paged with `Btn_Left/Right`): `TextFieldLineBackFunction` → `TPressorWindowPopBuyFream` (the TNewMall row `GetNewMallDateByPaream(stone, 1)`), whose **Sure** button = `C_S_BuyGoods` → `CS_NewMall_BuyGoods [u32 mall id][u32 count]` | `Currencytype 3` = **gold or coupons** (the popup's max count uses `CreditGold + CreditGiftCertificate`): Lotus Stone 688, Ice Release Stone 858, Fiend 1,588 ... Universe 4,418, Hermit 5,000, Oracle 7,500 (VIP prices 500-6,020) | never click a buy line or the popup's Sure; never expose these methods |
| **Buy Stone button** | `Btn_BuyStone` → `OnBtnBuyClick` → `FOnShortcutHyperlinks(POSITION_Activity, TYPE_Activity_Mall, 6)` opens the Mall | nothing by itself; the Mall sells e.g. "Colorful Spar*10" for 400 gold-or-coupons (TNewMall 11101075) | never click it |
| "Any-time" enchant | `OnBtnAnyTimeEnchantClick` | dead: empty body, no listener | none needed |
| **The enchant send itself** | `CS_SmithyEnchant` | no currency field. The client never sends short of spar. Whether the server would fill a shortfall with gold (as `CS_Equip_Make` does) is unknown; the likely answer is error 18 "Not enough materials" | the rule below |
| Guarding Stone use | automatic when one is in the bag | an owned item, not gold (none owned) | none needed |

**The no-gold rule for a bot:**
1. Enchant only through `nwEnchant(uid0, uid1)`. No click flow: the buy lines and the Buy Stone button sit in the same panel.
2. Before every send, from server data:
   - The piece is on a fielded ninja and `TBaseEquip.EnchantCoefficient > 0`.
   - A `TEnchantValue` row exists for (slot, band of `TArticle.Level`, current enchant + 1).
   - **The non-temporary bag stacks of that row's band spar + Colorful Spar ≥ its `EnchantConsume`.** These are the Item-tab stacks the client counts; temporary-bag stacks don't count.
3. Snapshot gold and coupons (`wallet()`) before the send. After the reply, check that gold and coupons are **unchanged**, and that the spar total dropped by exactly `EnchantConsume`, or by 0 on a failure if failures turn out to be free.
   - Any gold or coupon change, or a larger drop, writes a stop file (as `makeequip_stopped`) and a toast.
4. On a reply above 1: stop that piece (310 = max) or the run (18 = materials, 16 = gold/coupons: that one means the server wanted money, so stop for good).

## 4. Eligible pieces in the formation now (tap, ~16:05)

**Live state:**
- Main level 99, BP 653,174, gold 303, coupons 5,479.
- **Colorful Spar 655, Ice Release Spar 53, Lotus Spar 35.** There are no Guarding Stones and no enchant on any piece.
- Eligible means EC > 0 and Lv ≥ 75. Everything else worn has EC 0: Madara's Mist/Snow/Blazing, Hinata's Snow Headband/Boots, all of Naruto's Spring, all of Neji's Rock.

Value at the piece's **current** fortify. At +99 it is +0.5-6% more.

| Ninja | Piece (uid) | Stat | +F | EC | E1 | E2 | E3 | E4 | E5 | E10 | E15 | E20 | Future |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Warm Hinata | **Thunder Spirit Belt** (884933135, 1792945663) | Power | 94 | 2.4 | 1,701 | 2,551 | 4,252 | 5,953 | 6,804 | **14,458** | 22,963 | 34,020 | **long-term** |
| Warm Hinata | **Thunder Spirit Coat** (885064207, 1792945670) | StratDEF | 93 | 2.4 | 448 | 673 | 1,122 | 1,570 | 1,795 | 3,814 | 6,058 | 8,976 | **long-term** |
| Warm Hinata | **Thunder Spirit Armor** (884998671, 1792945666) | PhysDEF | 98 | 2.4 | 236 | 354 | 591 | 827 | 945 | 2,009 | 3,191 | 4,728 | **long-term** |
| Warm Hinata | Fire-Forged Shuriken | PhysATK | 98 | 1.5 | 443 | 664 | 1,108 | 1,551 | 1,773 | 3,767 | 5,983 | 8,865 | replaced by Thunder Shuriken (her next set pieces) |
| Reanimated Madara | Fire-Forged Scroll | StratATK | 98 | 1.5 | 443 | 664 | 1,108 | 1,551 | 1,773 | 3,767 | 5,983 | 8,865 | replaced (2nd set) |
| Pajeet | Fire-Forged Belt | Power | 98 | 1.5 | 1,108 | 1,662 | 2,770 | 3,878 | 4,432 | 9,419 | 14,959 | 22,162 | replaced (4th set) |
| Pajeet | Fire-Forged Boots | Speed | 98 | 1.5 | 354 | 531 | 886 | 1,241 | 1,418 | 3,014 | 4,787 | 7,092 | replaced |
| Pajeet | Fire-Forged Coat | StratDEF | 99 | 1.5 | 298 | 447 | 746 | 1,044 | 1,194 | 2,537 | 4,029 | 5,970 | replaced |
| Pajeet | Fire-Forged Kunai | PhysATK | 99 | 1.5 | 447 | 671 | 1,119 | 1,567 | 1,791 | 3,805 | 6,044 | 8,955 | replaced |
| Pajeet | Fire-Forged Headband / Armor | PhysDEF | 99 | 1.5 | 149 | 223 | 373 | 522 | 597 | 1,268 | 2,014 | 2,985 | replaced |

- **"Replaced":** `data/makeequip_plan.json` (10-25, "only make the gear when it can replace the full set") gives every fielded ninja a full Thunder Spirit set in the order Hinata, Madara, Naruto, Pajeet, Neji, headband included. So every Fire-Forged piece above loses its enchant when it is swapped (Inherit doesn't carry it).
- **The long-term pieces** are the Thunder pieces: Hinata's Belt, Coat and Armor now, and every Thunder piece the pipeline mounts later. A later S Forge keeps their enchant and raises it 25%.

### What a stat point is worth in Battle Points (measured, not from the client)

Each fortify press moves a piece's main stat by a known `TBuildValue` step, and the server sends `SC_Account_UserFightVauleRet` in the same batch. All five ninjas were fielded in every recording (login hero positions):

| Stat (slot) | Presses | BP per point |
|---|---|---|
| Speed (Snow Boots 61, Spring Boots 10) | 71 | **0.82-0.84** |
| PhysDEF (Spring Headband 89, Rock Armor 4, others 3) | 96 | **0.40** |
| Power (Snow Belt 49, Thunder Belt 4 today) | 53 | **0.32-0.34** |
| StratDEF (Spring Coat) | 1 | ~0.19 (weak) |
| PhysATK (Spring Kunai 77, Rock Shuriken 2, Fire-Forged Shuriken 1) | 80 | **0.00**: BP never moved |
| StratATK | 0 | no data |

- Enchant goes into the same main stat, so these weights should apply. **Unverified:** the first press shows it. Hinata's Belt E1 should give about +570 BP.
- Weapon attack may still matter in real fights, but it doesn't move Battle Points.

**Per expected spar, Battle Points** (failures assumed to eat spar), next step from E0:

| Piece | E1 | E2 | E3 | E4 | E5 | E6 | E7 | E8 | E9 | E10 | E11 | E12 | E13 | E14 | E15-20 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Thunder Belt (Power) | 285 | 135 | 255 | 160 | 75 | 105 | 98 | 72 | 33 | 50 | 34 | 24 | 17 | 13 | 5-11 |
| Thunder Boots (Speed; not made yet) | 226 | 107 | 202 | 127 | 60 | 83 | 77 | 57 | 26 | 40 | 27 | 19 | 14 | 10 | 4-8 |
| Thunder Armor / Headband (PhysDEF) | 90 | 43 | 41 | 38 | 18 | 22 | 21 | 19 | 9 | 12 | 9 | 6 | 5 | 4 | 1-3 |
| Thunder Coat (StratDEF) | 86 | 41 | 26 | 24 | 11 | 16 | 15 | 14 | 6 | 8 | 6 | 4 | ... | | |
| Fire-Forged Belt / Boots (temporary) | 178 / 141 | 84 / 67 | 159 / 126 | 100 / 79 | 47 / 37 | 66 | ... | | | | | | | | |
| any weapon | 0 | | | | | | | | | | | | | | |

## 5. Recommended policy

**Order of presses:** greedy by BP per expected spar, each piece one level at a time.

**Phase 1, now (Lv85-94 spar): Warm Hinata's Thunder pieces.**
- Order:
  1. Belt E1→E4;
  2. Armor E1, Coat E1;
  3. Belt E5→E8;
  4. Armor E2→E4, Coat E2;
  5. Belt E9→E10.
- **About 21 presses, 65 expected spar (at least 44).**
- Result at today's fortify: Belt +14,458 Power, Armor +827 PhysDEF, Coat +673 StratDEF. That is **≈ +5,300 BP** (Belt ≈ +4,800).
- Stop the Belt at E10 for now: E11 costs 18 spar for +599 BP, E12 costs 25, E14 costs 47 and E20 costs 140.

**Phase 1b: Lotus Spar on Pajeet's Fire-Forged pieces.**
- Lotus works only on Lv75-84 gear, which none of the planned gear is, so it has no other use.
- Order: Belt E1→E4 with Boots E1→E4, then Headband/Armor/Coat E1, then Belt E5→E6. That is ≈ 34 of 35 expected, **≈ +3,000 BP** until Pajeet's Thunder set replaces them.
- **Press only when Lotus alone covers the consume.** After the first press, check that Colorful didn't move. If the server took Colorful first, stop: Colorful must not go into gear that will be replaced.

**Phase 2, keep a reserve: every Thunder piece the Make Equip pipeline mounts.**
- Targets: **Belt E10, Boots E10, Armor E4, Headband E4, Coat E2**. That is ≈ 128 expected spar and ≈ +9,900 BP per full set at +99. No weapons.
- What is still to come:
  - Hinata's Boots + Headband (≈ 63);
  - Madara, Naruto, Pajeet and Neji sets (≈ 128 each).
- **Reserve ≈ 575** of the 708 Lv85-94-usable spar (655 Colorful + 53 Ice Release).
- 708 − 65 (phase 1) − 575 = **≈ 68 surplus.** It goes to the best next step, which is Hinata's Belt E11 (18) and E12 (25).
- Income is about +6 Ice Release a day (47 at 11:37 → 53 now, Ice Mirage) plus event packs. Recompute the reserve each run from the plan and the bag.

**The alternative, all-in now** (Keshav's call): put everything into Hinata's three pieces:
- greedy to Belt E18, Coat E11, Armor E12;
- ≈ 580 expected spar;
- median **≈ +12,400 BP**; at the 10th percentile it uses 703 spar for ≈ +11,000.

It gains about +7,000 BP more today. It leaves nothing for the future Belts and Boots, whose E1-E10 return 40-285 BP per spar against 5-24 for Belt E12-E18.

**Never:**
- weapons (0 BP);
- Colorful or Ice Release on Fire-Forged pieces;
- a Thunder piece that a pipeline step is about to replace;
- an enchanted Thunder piece as the "old" side of an Inherit, which would lose its enchant. A future Lv100 swap should be weighed against S Forge, which keeps it.

**Spar sources:**
- Lost Tower towers drop their band's spar (`TEnchantBattle`): Lotus Land → Lotus, **Ice Mirage → Ice Release** (98 over its 30 stages), Ghostdom → Fiend (Lv95-104 only).
- `losttower` moves to the hardest tower once BP allows (Ghostdom from tomorrow). For Lv90 Thunder gear, Ice Mirage's drops are the ones that fit. Fiend Spar waits for Lv100 gear. **Keshav's call.**
- Naruto Road side tasks pay Colorful Spar: "Own one enchantment+10 equipment" gives 3 (VIP 6), and there is a +20 task.

### A module `enchant` (sketch)

- **ready():** the tap is live, `direct.available("__nwEnchant")`, some planned piece is below its target, and the bag covers the next step.
- **run():**
  1. For pieces in greedy order:
     - check the section 3 rule;
     - `t = now; rc = direct.call("__nwEnchant", uid0, uid1)`:
       - rc 4 → open the Smithy once by clicks (fortify's navigation) or wait for the next lap;
       - rc 1 → the formation changed, so re-read `team()`;
     - `r = statehook.wait_for("SC_SmithyEnchant", t, 3)`;
     - verify the InventoryNtf `enchant` = old + 1 on 0 (old on 1), the spar deltas, gold/coupons unchanged and the BP delta;
     - pace ≥ 1 s.
  2. Log every press (piece, E, result, spar used from which stack, BP).
- **The plan** lives in a data file Keshav can edit: targets per slot, the reserve on/off, and Lotus-only for Fire-Forged.

### Verify live first (needs Keshav's OK)

1. **The patch:** `statehook.py check` and a byte diff, so that only `nwEnchant` and the registration bodies are new.
2. **One `__nwEnchant`** on Hinata's Thunder Belt (E0 → E1, 95%). Expect:
   - result 0;
   - InventoryNtf `enchant` 1;
   - spar −2: note **which** stack (Ice Release or Colorful);
   - gold, coupons and silver unchanged;
   - BP about +570;
   - no stray UI.
3. **The first failure:** does it eat the spar?
4. **The first Lotus press:** does Colorful stay put?
