# Raising Battle Points faster (research, 2026-11-04)

Read-only: nothing was clicked or sent, and no code was changed. Sources: live tap (`statehook`), the ledger in `data/state.db` (10-26 to 11-04), `logs/bot.log`, the recorded taps of 10-22/23, `TApplication.swf`, and `01000000.bin`.

**State today:** Pajeet Lv106. BP is PvE 833,760 (town avatar, recommended powers) and PvP 1,057,150 (Elite's "ours"). The 582k/585k figure of 10-22 was PvE, so compare 585k with 834k. The two numbers moved together in every recorded upgrade.

**BP gains below are estimates.** They use the measured weights in section 1, which are flat across ninjas apart from Power, and which come from few samples for AGI, Force and Chakra. Each change should log BP on its first press.

## The short version

1. **Enchant is what moves BP, not the gear tier.** At +106, a new set's main stats barely beat old gear (Pajeet's whole Hunting Soul set is about -700 BP before enchant). Belt and Boots enchant gives about +13,000 of its value.
2. **The full-set rule delays that gain.** Belt + Boots cost 250 Spirit Jade and hold nearly all the BP. A headband costs a net 3,500 BP on three of the four ninjas.
3. **Bug:** `data/makeequip_plan.json` still says "Uzumaki Naruto". He has been "Nine-Tail Naruto" since 10-29, so makeequip skips him and targets Neji, who has the least to gain per jade.
4. **Big stacks are idle only because of small rules:** `swpnplan` ignores talismans, `enchant` only touches pieces named "Thunder Spirit", and nobody has bought the Crimson accessory that Lv106 just unlocked.

## Ranked levers

| # | What to do | Est. BP | When | Cost | Gold traps | Evidence | Work needed |
|---|---|---|---|---|---|---|---|
| 1 | **Crimson Accessories Pack** (18 of the 20 Accessories Shards), pick Gloves, wear on Pajeet in place of Violet Gloves +27 | **+17,000** | today | 18 shards | The shop sits behind the gold Mall window (Recharge, Refresh). Purchase has no dialog. | ItemMall row 14500041. TBaseEquip 14850214 = Power 70,000, Lv106, quality 7. Weight 0.264 = 110 Power gave +29 BP on Pajeet's Ring, 10-22. | **Keshav by hand**, or a new sender. The pack is pick-one, which the bag leaves to Keshav. `data/accessory_*.json` lack Crimson, so `accplan` won't wear or enhance it until regenerated. **Unverified:** quality 7 on the main character. **Decision: which piece** (see below) |
| 2 | **Hunting Soul Belt + Boots for Madara and Pajeet now, then enchant E10** | **+30,000** (Madara +15,600, Pajeet +14,600) | 1-2 days | 500 of 551 Spirit Jade, 50 Wire, 50 Leather, 20k silver, about 132 spar per ninja (Lv95-104 band) | `CS_Equip_Make` has no gold flag and the server fills shortfalls with gold. The existing all-materials check covers this. | `TEquipGenerate`, `TEnchantValue`, `TBuildValue`, `UnstreamizationPerform_EquipmentByDatabase`. Pajeet's belt/boots value at +106: 9,360 to 33,568 Power, 3,235 to 11,161 Speed. | **Decision: breaks "full set only".** Small changes: partial set in makeequip, and `enchant.py` accepting "Hunting Soul". Pajeet loses the Fire-Forged 6-pc and gains the Hunting 2-pc. The Lv100 wear check allows only these two today. |
| 3 | **S.Wpn enhance with talismans**: Banana Fan and Red Gourd on Pajeet and Naruto (Naruto is quality 5 now) | **+9,800** (AGI part unverified on these two) | today | 232 talismans | Any shortfall is charged 100 gold-or-coupons per piece, with no dialog on a direct send. Keep the check `copies + talismans >= step`, and type 0 only. | `swpnplan.enhance_plan` says "copies only (talismans are left for later)"; `TTreasureUpgrade`. Greedy result: 64-30 BP per talisman. | Small change. Gold/coupon guard already exists. |
| 4 | **Fix the Naruto name** in both lists of `makeequip_plan.json` | unlocks 5, 7 | today | none | none | `team()` gives "Nine-Tail Naruto"; `state.needs` shows Neji as the Thunder target | One-line data fix |
| 5 | **Belt + Boots for Naruto, then Neji** once they reach Lv100 (both Lv99, a few Epic scrolls away) | **+15,200 and +13,500** | about 4 and 8 days after #2 | 250 jade each, about 60 jade a day | as #2 | same as #2 | same as #2 |
| 6 | **Spare spar on Hinata** past E10: Belt to E14, Boots to E13 | **+4,100** | today | about 200 spar | Never Guarding Stone lines or Buy Stone. | E11 Belt 36 BP per spar, falling to 14 at E14. 1,120 spar held; 745 reserved for 5 Hunting sets at milestones. | Edit `MILESTONES` |
| 7 | **Prefer 3-army stages over `ONE_ARMY` replays** while Spirit Jade is short | Keeps #2/#5 on schedule | today | about 30 s more per entry; same Vitality | none | Ledger against `bot.log`: 3-army about 1 jade per entry, 1-army 15110019 only 0.28 | Small change in `fights`. **Decision:** reverses the 10-22 time-first rule, but Vitality is the limit, not time |
| 8 | **Six Paths Promote** at 1-Tail Lv10 (about 11-13). 30 pills cover the 15 needed, 80% success. 2-Tail levels are cheap: 1,000 / 2,070 / 3,210 EXP. | about +1,000 per level, every 1-3 days after | about 9 days | Promotion Pills | Never Forced Promotion. | `TSpiritEnergy`, config 60400013/14; pet 1000006 now | Small add to `sixpaths`. Pajeet passes the Lv105 gate now. |
| 9 | **Lab jade research**: 260 Jade of Blood + 62 Jade of Sage | +1,500 to 5,000, **unverified** (EXP per jade and who benefits aren't in the client) | 1 day | jades only | Below the jade count the same button charges gold or coupons (error 748). Its "don't remind" box skips the dialog. | `TBloodSoul_Attr`: Lv8 7,410 HP, Lv20 16,830 HP; config 60370010 | Small change. Read the dialog once first; count 1, jades ≥ 1. |
| 10 | **More chakra practices**: 20 to 120 a day | about +370 a day, rough | ongoing | about 10M silver a day | "Adv Practice x50" | `TServenStarExp` values, about 7.6 EXP per practice since 10-22 | **Decision (silver).** About 37 BP per million silver, far better than Eight Gates. |
| 11 | **Open Treasure Talismans** (111) | small, unknown (jade boxes, EXP, silver) | today | none | none seen | `bag.NEVER` contains "talisman", which blocks them. TArticle 14100018 has usable=1. | One-line whitelist |
| 12 | **Use bag Vigor** (460), then open Gate node 2-1 | about +135 (+300 Force) | today | none | Never Nightmare/Hellish, Double, Purchases | Bag Vigor 460 is separate from the Gates counter (243). Next node 440 (`TEightInnerGates_Attr`). | Test one Use first (**unverified** that it converts) |
| 13 | **Sept Collections**: 70 buys 10 Super Pills | about +300 | today | 70 of 132 | Mall window as in #1 | row 14300434; about 30 BP per Super Pill at potency 45 | By hand with #1 |

**Compounding:** walls at 854,382 (Myoboku, Sand Binding tower) and about 861,800 (Crusade, Ninja Training) are 21-28k away, per `state.needs`. Lever #1 alone covers most of that, and each wall opens more drops.

### Decisions for Keshav

- **Which Crimson piece.**
  - Gloves: +17,000, measured on Pajeet.
  - Ring: +16,000, but it throws away Mist Ring +77.
  - Bangle (15,000 AGI): 7,000 to 23,000. AGI was only measured on Madara.
- **Belt + Boots before full sets (#2, #5).** Recommended. Skipping the headband also avoids the loss below.
- **Headbands.** The Hunting Headband costs about -3,500 BP on Pajeet and Naruto and -2,400 on Madara, against the 6-pc bonus (+1% damage rate over the Fire-Forged 6-pc, not priced in BP). Evidence: Hinata's Thunder Headband, Shuriken and Boots together added only +844 BP on 10-28.
- **3-army stages** (#7) and **silver budget** (#10, and whether Eight Gates keeps its 24.9M a day).

## 1. How BP is computed

The client has no formula. The server sends `SC_Account_UserFightVauleRet` `[u64 pve][u64 pvp][u32]`, and `TProcessorAccount.PacketPerform_SC_UserFightVauleRet` only stores it. Hero attributes also come from the server. So the weights below are measured:

| Stat | BP per point | Samples |
|---|---|---|
| Speed (Boots) | 0.83 | 71 fortify presses (`docs/enchant.md`) |
| PhysDEF | 0.40 | 96 |
| Power, Belt | 0.33 | 53 (mostly Hinata) |
| Power, accessory on Pajeet | 0.264 | 40+ Ring presses, 10-22 |
| StratDEF | 0.19 | 1, weak |
| PhysATK | 0.00 | 80 |
| AGI, accessory on Madara | 1.6 | about 30 presses |
| Force, accessory on Naruto | 0.45 | about 5 presses |
| Chakra, S.Wpn on Pajeet | about 1.1, used 0.45 | 1 swap, may be mixed with other changes |
| Potency level | about 1.28x the sum above | Naruto 0 to 13, 3 steps |

- **Fortify +1 on all 30 pieces is about +548 BP**, and Lv107 needs about 125M EXP. Levels now pay little.
- Growth rates may scale first-level stats per ninja (Madara's AGI grow is 3.4, Pajeet's 1.0). This is why #3's AGI part is flagged.

## 2. Gear

**Spirit Jade (551 of 750):** only stage drops plus a little from Daily Task. 344 in the ledger over 9 days, 59 a day over the last 4.

- 3-army stages give about 1 per entry, the 1-army replay 0.28. The chest "Hunting Soul" gives only slot materials, and those are covered (Soulhunt 28-107 of each).
- **First full set: about 11-08** at 59 a day. Second: about 11-21. If stages fall back to 1-army (about 14 a day), the first slips by over a week.

**Thunder Jade (348): no income since 10-27.** No gain in the ledger, because the bot left the Lv94-95 stages. `TArticle` shows no drop table. Neji's target of 600 jade plus 20 Thunder Steel (0 held, about 0.7 a day) won't finish. Once everyone is Lv100 the Thunder tier stops mattering, so leave this stock alone.

| Ninja | Full set, main only | Full set + enchant | Belt + Boots + enchant |
|---|---|---|---|
| Madara | +1,675 | +14,900 | **+15,600** |
| Naruto | +100 | +13,300 | **+15,200** |
| Pajeet | -717 | +12,500 | **+14,600** |
| Neji | +1,738 | +14,900 | +13,500 |
| Hinata (has Thunder E10) | -9,953 | +3,300 | keep Thunder |

Set bonuses add a further few hundred to about +800 BP. Enchant milestones are Belt/Boots E10, Armor/Headband E4, Coat E2, about 149 expected spar per set.

**Order: Madara, Naruto, Pajeet, Neji; never Hinata.** The plan's current order puts Pajeet first and Hinata fourth; remove Hinata from `sets_hunting`.

## 3. Every idle stack

"Free today" means usable with no gold and no reincarnation (RI).

| Stack | Consumer | Value | Trap | Free today? |
|---|---|---|---|---|
| Artifacts Core 565 | Lost Artifacts Lv11-20 (`TLostsacredUpgrade`) | big, later | Mall row | **No**: RI 1 + a rank-10 S.Wpn |
| Lost Jade 739 | same | same | | **No** |
| Ninja Books 500 | none found (config 60380106 only) | unknown | | **No use found, unverified** |
| Soul Refining Pill 288 | free Gold Soul refine, summoned beast | unverified | The same refine costs gold without a pill. Mystery Shop 13:1 is a waste. | **No**: help says Soul Array opens at 1 RI Lv20 |
| Soul Stone 64 | Soul Array, 50 EXP each | | | **No**, same lock |
| Badge Enchant 260 / Refine 265 | `TProcessorMedal`, `TRuneEnchantValue` (+120 to +260 main per 100-450) | | | **No**: no badge owned, medal slots empty |
| S Weapon Enhance Talisman 232 | Enhance tab; `swpn` skips it by design, so it piles up at about 12 a day | 30-64 BP each | see #3 | **Yes** |
| Jade of Blood 260 | Lab research (`jutsulab` only does silver research) | see #9 | see #9 | **Yes**, with care |
| Sept Collections 132 | Warlord shop tab 3 | Pills, or Legendary EXP Book at 30 | Mall window | **Yes**, #13 |
| June Collections 89 | no row in the shop | none now | | **No** |
| King's Stone 114 | King's Jade stars | | Creating one costs 1,000-2,000 gold | **No** |
| Treasure Talisman 111 | Use: jade chests, EXP, silver | small | | **Yes**, #11 |
| Equipment Update Stone 110 | `TEquipUpgrade` IsEpic 2: 20 stones + Hermit Diamond x450 + Hermit Jade x150 | | Mall row | **No**: no Hermit materials |
| Colorful Soul 80 | Ninja Stars ("can replace any soul"); `ninjastars` spends Kazekage's Soul only | about 15 BP per soul, rough | "Obtain" buys souls | **Unverified** whether Kazekage stars accept it |
| Jinchuriki Promotion Pill 30 | Six Paths Promote | see #8 | Forced Promotion | **Yes at tail Lv10** |
| Universal Awakening Card 20 | Potency Advance, awaken | | | **No**: item Lv120 / Six Paths Pain |
| Accessories Shards 20 | Warlord tab 5 | see #1 | Mall window | **Yes** |
| Equipment Shards 20 | Warlord tab 5, cheapest pack 25 | | | **No**: 5 short, no income |
| Talent Refine Stone 17 | Ninjutsu Collection refine | replaces a talent | | **No**: needs collection Lv2 + Gate of Healing 1-1 |
| Chakra Skill Point 12 | Chakra Nature; `SC_Elements_Info_Ret` shows none active | `TWuxingConfig` has +11%-type rows; BP effect unverified | Undo is 400 gold (`docs/power.md`) | **Needs mapping and Keshav's call** |
| Colorful Spar 1,120 | Enchant, plus Fiend Spar 55 for Lv100 | 36-285 BP per spar | Guarding Stones, Buy Stone | **Yes**, #2, #6 |
| Vigor 460 | Eight Gates | see #12 | Double, Purchases | **Probably, test one** |

## 4. Waste and caps

- **Vitality:** not capped, not wasted. It sits near 0 and about 70-98 a day goes out. The issue is yield: see #7.
- **Fortify:** every piece is at the Lv106 cap, so its cooldown idles until Lv107. No loss, and it will be useful for re-fortifying new pieces.
- **Eight Gates:** 24.9M silver a day for about 150 Vigor. 440 Vigor buys +300 Force, about 1.8 BP per million silver. It is the worst silver sink measured.
- **Summon Boost:** about 6 BP per million silver, **unverified** (live stats look like 25% of the table's).
- **Silver:** +44M a day, about -75M a day (9-day ledger), so roughly 85 days at this rate.
- **S.Ability soul:** about 9,800 a day, spent automatically. Kou 8 needs 35,000 (27,289 held).
- **Chakra:** 755k silver on the last run, 20 of 20 by choice. Stars are 44-54 against a cap of 64, so nothing is capped.
- **Six Paths:** stops after 2 losses on stage 6, leaving 3 attempts. Retrying the same wall gains nothing until BP rises.
- **Samsara:** Normal stops at stage 4, so no wheel spin. It is a solo fight, so Pajeet's own upgrades (#1, #2) are what fix it.
- **Piling up with nothing to spend on:** Artifacts Core 15 a day, Soul Refining 18 a day, Vigor 20 a day (see #12).

## Limits of this research

- `01000000.bin` was the 2026101414 build; the final tables after `TRuneAdditional` didn't parse in client order, so `TItemMall` was located by row id instead.
- Enchant weights assume enchant counts like fortify. Hinata's enchant runs of 10-25 and 10-28 weren't logged cleanly enough to confirm it, so check the first press against about +570 BP at E1 on a Belt.
