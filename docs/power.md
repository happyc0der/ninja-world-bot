# Power audit: free and silver ways to raise Battle Points (2026-10-22)

Pajeet: Lv95, Battle Points 585,042, about 3.17 billion silver, 353 gold (never spent), 4,625 coupons.
The goal is Elite (590k rivals), the Arena and Samsara Trial (490,680 / 726,120 at Lv100).

## Where this comes from

- Offline reads of the client (`TApplication.swf`) and the game database (`01000000.bin`, all 255 tables parsed).
- Live view-only probes on 10-22.
- The tap: worn gear and jades from `statehook.equipment()`, the bag from `SC_Backpack_LoadBagResult`.
- Full notes per system are in the side-session notes folder:
  - `power-smithy.md`
  - `power-jades-treasures.md`
  - `power-small-systems.md`
  - `power-spirit-beast.md`
  - `power-accessories.md`

Already automated, and not repeated here: fortify, chakra (free practices), sability, eightgates (Gentle Guide with silver), beastraise, myoboku (Senjutsu once unlocked), ninjatraining, transform, gatherspirits.

## Ranked: power per silver, then safety

| # | Source | Cost | What it gives now | Gold traps | Status |
|---|---|---|---|---|---|
| 1 | **Jade inlay**: 38 loose jades in the bag, 10 worn | free (no currency, no dialog) | Every Fire-Forged piece has 6 open sockets; Pajeet uses 6 of 36. Plan (jadeplan.py, Discord guide roles): Force/Chakra on the 2 carries (Madara, Naruto), Power on Pajeet, rate stats spread. Weighted value 46 → 257. | none in the Inlay / Synth tabs. King's Jade Evolve (1,000–2,000 gold) and Adv. Devour (its dialog has a don't-remind box) sit in other tabs, never opened. | **module `jades`: done live 10-22 23:23.** All 48 jades placed per the plan, 0 left in the bag. Battle Points 586,734 → 600,268; gold/coupons unchanged. |
| 2 | **Accessory Enhance**: Spar ×358 + the Demon/Flame gems in the bag | materials only, no silver in the client | Pajeet's 8 accessories are at Lv3–39; the cap is the main level (95). Each level adds Force/AGI/Chakra (+22 on Mist pieces), or Power ×5 on Gloves/Ring. The gems decide how far each goes: Demon Diamond ×30 takes the Mist Ring +30 levels. | The "Adv" button (VIP only) fills missing materials with gold; it always shows a dialog that says "Gold to refill the remaining materials". The normal Enhance (mode 2) has no dialog. | **module `accessories`: done live 10-22 23:44.** 46 presses: Pajeet Mist Ring 15 → 45, Madara's Mist Bracelets 1 → 6 and 1 → 9, Naruto's Mist Headwear 0 → 3. Spar 358 → 234; every affordable gem was used. Battle Points 600,268 → 601,755. Entry: Team → Accessories → the green arrow on a piece. |
| 3 | **Potency Use** | free (items) | Advanced Potency Pill ×7 = 1,400 EXP. Duplicate accessories give 5–90 EXP each (better than selling). Warm Hinata is at Potency 34, so it's cheap to raise. | Inherit options 2–4 cost 10/15/20 gold per 1,000 EXP; option 1 is silver. | candidate module (Use only; which items to burn needs a list Keshav agrees to) |
| 4 | **MakeEquip Thunder Spirit (Lv90 golden)** Coat and Armor | Thunder Jade ×100 + its material ×20 + 8,000 silver each | Coat main stat 1,602 → 2,400 after Inherit (3,100 at fortify 95). Armor 798 → 1,190 (1,550). It breaks the Spring 6-piece set bonus (+4% damage rate); Thunder 2-piece gives +1,500 Power. | The forge button and "fill missing materials with gold" send the same packet (`CS_Equip_Make`); the server charges gold for whatever is missing. Send only with every material in full. | **Keshav's call** (it changes his gear). Pajeet now wears Fire-Forged, not Spring, so re-check which ninja would get them. |
| 5 | **Ninjutsu Collection** Enchant | Talent Enchant Stone ×30 | about 3,000 of the 5,000 EXP for the next level: +53 Force/AGI/Chakra, +964 Power | none in the client | candidate module (small) |
| 6 | **Clan Badge** upgrade | clan badge stones | pure stat gain | none found | candidate module (small) |
| 7 | **Summon Adv Boost** with Channeling Scroll ×30 | free while scrolls last | 175 EXP each, with a chance of +1 whole beast level (L Crit) | Its dialog (`CONSUME_STRING_018`, "10 Gold or Coupons … spend Channeling Scrolls first") has a don't-remind box: once ticked, later boosts spend gold silently after the scrolls run out. | candidate module, with a scroll-count check before and after every click |
| 8 | **Summon silver Boost / Bulk** | 150,000 silver per boost | 1,460 EXP per boost at 7-Tails Lv2 (unverified: press once and read the toast). Lv2 → Lv10 ≈ 8,000 boosts ≈ 1.2B silver for +1,776 Force/Chakra/Speed and +4,132 HP across the team. | none (type byte 1, no dialog) | **Keshav's call** (silver budget) |
| 9 | **Spiritual Beast Practice Summoning** (Main beast Archangel) | silver = 100,000 × (Level/5 + Rarity) = 480,000 at Lv4 | Re-rolls the beast's 6 stats; Save or Cancel. Stats can go down, so the bot keeps only improvements. The Main beast counts 100% for every ninja. | **The 4 gold methods have no dialog at all**: tick box 2–5 and Practice spends 10/20/50/200 gold at once. Expand = 50 gold. | candidate module (silver box only, verified ticked); Keshav's call on silver |
| 10 | **Seek Truth** (Ninja window, Lv90) | 600,000 silver per feed (10 EXP), 100 a day | stat gain per level unverified | Index 2/3 of its buttons spend gold, no dialog | Keshav's call (silver) |
| 11 | **Chakra Practice** beyond the 3 free | 100,000 silver each | Chakra stars level toward the S.Ability cap (56 now; all stars at 40–53) | "Adv Practice x50" | Keshav's call: cheap at 100k each; main asked to list it |
| 12 | **S.Wpn** | free swap; talismans | Glazed Mirror +0 (Chakra 630) beats Dark Mirror +5 (500). Enhance Talisman ×30 takes one S.Wpn to +4 (630 → 1,680). | Enhance spends 100 gold per missing duplicate/talisman, and Upgrade costs 800–5,000 gold. Disassembly destroys with no confirm. | manual for now: opening S.Wpn can freeze the client |

## Not usable now

- **Fortify Update:** Lv106 epic gear only (Hermit Diamond ×450 + Hermit Jade ×150). The 110 Update Stones wait for Lv106.
- **Enchant:** Spring gear has enchant coefficient 0. Thunder needs Ice Release / Colorful Spar.
- **Socket drilling:** the first extra hole needs 2 Socket Jade (6 on Lv90 gear); there is 1.
- **S Forge:** Spring needs Moon Spring. Thunder needs 240 Thunder Jade + 48 of one material.
- **King's Jade line:** creating one costs 1,000–2,000 gold, so King's Stone ×114 and Jade Crystal stay unused.
- **Reincarnation / Awakening:** need ninja Lv120 + Potency 100, or post-reincarnation proofs.

## Strategic choices left to Keshav

- Ninja Club recruits: 285 Mid Proofs recruit one of Sasuke / Naruto / Gaara / Orochimaru.
- Ninjutsu Refresh (random talent swap).
- Chakra Nature points (undo = 400 gold).
- Collections vs Potency for duplicate accessories.
- How much silver to put into items 8–11.

## Jades: who gets what

Roles come from `data/jade_plan.json` (Keshav can edit it), following the Discord guide in `docs/discord-intel.md`:

- **Carries:** Reanimated Madara (Chakra) and Uzumaki Naruto (Force). They get their type's Force/Chakra jades, concentrated, plus Hit, S Attack, Crit and Fury.
- **Main character:** Pajeet takes survival, Power first, then Counter.
- **AGI:** goes to the fastest ninja (Madara).
- **Dodge and Block:** only fill sockets nobody else wants.
- **Spreading:** each further rate or Power jade on the same ninja counts 0.85×, so those spread out.

A ninja's type is the first attribute of the game's own recommendation (`TRecommendStone`, `data/jade_recommend.json`).

## Jades: why the module doesn't combine

Combining (2 × Lv.N → 1 × Lv.N+1) never adds value: two Lv.6 Force jades give 21%, one Lv.7 gives 13.5%. Sockets are not short either. Each fielded ninja has 6 pieces, each holding one jade of every attribute, while the bag holds at most 8 jades of any one type. So `jades` inlays everything and only logs jades that don't fit. If that ever happens, combining just those (Synth tab, per stack) is the next step to add.
