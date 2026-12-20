# Discord intel (F2P)

Read-only sweep of the "Ninja World online" Discord (guild 606786856411201566) on 2026-10-22, for
Pajeet (Lv95, server 527, VIP0, F2P, never gold). Nothing was posted, reacted to, joined or changed.
The event dates are in `data/events_calendar.json`. Dates below are the message dates (UTC).
"Chat" means #general-chat unless another channel is named.

## Codes

- **No new CDK code since 2026-10-20.** The last #cdk post is still `Talent20` (2026-09-28), so
  `data/cdk.json` is unchanged. Server-wide searches for "cdk" and "code" since 2026-10-07 found
  only questions, no codes. The mod confirmed on 2026-10-14 that only #cdk codes exist ("Gift codes
  its old function which was changed with cdk").
- The recent #cdk posts (Happy0501, KingStone30, Talent20) carry the code as text; their images
  are only the in-game "CDK Rewards Mail" screenshot.

## Ranked opportunities

Value: how much it moves Pajeet's power or income for an F2P account. "Gold-free?" means the action
itself needs no gold (warnings are in the How column).

| # | Opportunity | Value | Gold-free? | Automated? | How to automate | Source |
|---|---|---|---|---|---|---|
| 1 | **Hoard coupons, spend them only in big windows.** Experienced players agree: "as f2p your best bet is to save as much coupons as possible ... MAX save so that you can grab ninjas and gear". The two coupon sinks that matter are the Anniversary coupon shop (~09-13 Nov) and Ninja Treasure (Infernity gear in Nov, Infernity accessories in Dec, about 80 coupons per point). | very high | yes | partly: coupons are spent only on ramen and Arena +1 for the Double Reward task | Add a coupon ledger: read the balance from the state hook at login, log it daily, and refuse any coupon spend outside a whitelist (Double Reward ramen/arena today, plus calendar windows Keshav approves). Notify at the start of each window in `events_calendar.json`. | chat 2026-10-21 (49\|51), 2026-10-11 and 10-20 (stew5111, mod), event-predictions 2026-10-20 |
| 2 | **Anniversary VIP3 card**: the only F2P route to VIP. It gives permanent VIP3, which unlocks Ninja Treasure (ninjas and gear for coupons). It is **not free**: the mod said "you can buy vip 3 for 450+ gold in anniversary" (2025-11-09), and each purchase also uses one of the 5 free anniversary keys. Details in "Free VIP" below. | very high | **no** (~450+ gold, once) | no | Keshav's call, since it breaks "never gold". Track the gold balance toward ~500; when the Anniversary window opens, screenshot the Rare Items tab with the VIP cards and their prices and notify Keshav; buy only on his explicit OK. | #general-chat 2025-11-09, 2025-11-13, 2023-11-20 (mod); #anniversary 2025-11-16 |
| 3 | **Jades**: concentrate Force/Chakra jades on the 2 main ninjas of that type, Power on everyone, cap the 90% stats with pairs of Lv12 jades, Fury to 122, Hit toward ~470%; never Dodge/Block. Details in "Jades & accessories" below. | high | yes (combining and upgrades use King's Stone / Jade Crystal / Lost Jade, not gold) | no (`bag` skips every jade item) | New `jades` module (see below). | #jades-and-stats-guide 2026-10-12; chat 2026-10-18/19/22 |
| 4 | **Elite Match only pays on wins.** "No other ways to get top stone coins except winning on elite match"; a player who keeps losing gets "nothing". Pajeet lost 15 of 18 to Naruto Combo Lv103 on 10-21. Players also enter a weak team at season start to be seeded lower: "Just submit a cucked team next season to start lower". | high | yes | partly (`elite` challenges, but not selectively) | In `elite`: read each rival's power (View All list, or the state hook if it carries power) and challenge only rivals below Pajeet's power; skip the rest instead of burning losses. Sandbagging the next season's entry is Keshav's call. | chat 2026-10-20 (Kunirai), 2026-10-22 (Giree, Skrunchi3) |
| 5 | **Saint's Road (Budokan) + Mystic Shop**, an F2P route to the Warlord set ("Saints Road and GA its how im doing as a f2p"). The Mystic Shop sells, 3 of each, for its blue currency: LV4 Jade Box x10 = 3,000; S.Weapon Enhance Talisman x10 = 3,000; Perfect Fruit Pack x10 = 6,000; King's Stone x50 = 6,000; Lost Jade x10 = 6,000; Jinchuriki Awakening Gel x2 = 7,000; Super Potency Pill x10 = 3,000; Samsara Stone x50 = 3,000; Fairy x20 = 3,000 (page 1 of 4). "Activate X Budokan" items need that Budokan cleared. | high | yes (to verify in-game) | no | Map Saint's Road in-game (10 Budokan channels exist: aid rate, speed, HP, P.attack, Str.attack, P.def, Str.def, damage rate, avoid injury). Then a module clears Budokan stages daily and buys Mystic Shop items in priority order: King's Stone, Lost Jade, Jade Box, then pills. | chat 2026-10-14 (UnMiKzEu); #mystic-shop 2026-05-05 |
| 6 | **Global Arena tokens to the Warlord set.** Every GA fight pays an Arena Token, win or lose. | high | yes | partly (`globalarena` fights; tokens not spent) | Map the GA shop and add a "spend tokens" step: Warlord shards first (the same F2P route as #5). | chat 2026-10-14 (UnMiKzEu); memory notes on GA tokens |
| 7 | **Warehouse for a full bag.** "warehouse, free space in bag". Pajeet's bag is 104/105, which blocks loot. | medium | yes | no | In `bag`: when the bag is ≥ 100/105, move the jade/material stacks the bot never uses into the Warehouse (map it first). | chat 2026-10-19 (doc1101) |
| 8 | **Wheel of Fate title "Perfect Jinchuriki"**: team-wide Damage rate +30%, Punch Rate +20%, Avoid injury rate +30%, Dodge Rate +35%, valid to 11/25/2026. Titles come at 50 / 150 / 250 diamonds. The FAQ's spin rule: "if you get 3 or below, just claim it. if it's 4 or above, spin again". | high (one title) | yes (3 free spins a day) | yes (`wheeloffate`, `freebies`) | Add the FAQ claim-or-spin rule to the free spins, and check that the 50-diamond title is claimed and equipped before 10/24. **10-23 live: 20/50 diamonds with the event ending 10-24 23:58 — unreachable free; the bot keeps using the 3 free spins daily but the title won't land. The equipped title today (10817 "Eye of the Red Lotus", Ninja Clash) expires 10-23 22:48 and falls back to the permanent 10818.** | #upcoming-events 2026-10-19; #wheel-of-fate-faq 2023-06-26 |
| 9 | **Vitality decision**: "without gold - save vitality 8-10k to claim then monthly pet" (mod, answering "easiest way to obtain a good spiritual beast? f2p"). Also "140 [coupons] on vitality" a day (Melio9O). | high, but conflicts with EXP | yes | no | Needs research: find the monthly vitality-spend event and the daily vitality coupon reward (state hook, Daily Benefit). Saving 8-10k vitality would stop stage EXP, so Keshav decides. If the 140-coupon reward has a threshold, make `fights` always reach it each day. | chat 2026-09-24 (mod), 2026-10-02 (Melio9O) |
| 10 | **Plan coupon spending inside CS Consume** (10-day spending ranking, "20%" back in coupons, "spend at least 1000 each day"). | medium | yes | no | Calendar-driven: when CS Consume is live, run any already-planned coupon spending then. | #cs-consume 2026-10-19; chat 2026-10-14, 10-19 (mod) |
| 11 | **Gem Rush** (when it returns): "Completing daily tasks reward coupons and treasure maps, each treasure map is a free chance to uncover one panel." Search All = 1,000 gold; no coupons. | medium | yes (daily tasks + maps only) | no | `freebies` step: use treasure maps only, never Search All. | #gem-rush-faq 2023-06-20 |
| 12 | **Spend Snowflake Points before the end of January** (they replaced Sakura Points, which were wiped). | medium | yes | no | Find the Snowflake shop; spend the points in a January step. | #whats-new 2026-09-20 |
| 13 | **NWW ranks pay well**: Genin Top1 50 Legendary EXP Books + 50 Super Potency Pills; Jonin Top1 100 + 200 (table in `events_calendar.json`). | medium | yes | registration only (`worldwar`) | Check that rank rewards arrive in mail and are received (`daily` mail step). | #resources 2026-10-17 |
| 14 | **Ultimate Challenge needs DoT now**: the boss's defences went up; "DoT effects" and "S.Block ninjas" still deal damage. | medium | yes | no (UC not automated) | When UC is built, put the DoT ninja in. | #whats-new 2026-10-21 |
| 15 | **Persian Merchant / Black Market / Five Kages free refreshes** (PM every 6 h, BM every 12 h, Five Kages silver refresh). | low | refresh yes, purchases are gold only ("Coupons are not allowed") | no | Not worth automating for F2P. | FAQ channels 2023 |

Traps the community warns about (all gold): Persian Merchant price refresh ("The ultimate scam
event", chat 2026-10-05 "avoid persian-merchant unless you're feeling lucky or dumb"), Black Market
gear ("overpriced"), Five Kages "attack 10 times", Smash All, Wheel Auto Play, Growth Plan (needs a
30,000-50,000 gold balance).

## Jades & accessories

Keshav's team: Pajeet (main character), Madara, Naruto, Neji, Hinata, Warm Hinata, Kiba, Iruka.
The guides name roles and stats, not his exact ninjas, so the per-ninja plan below maps roles onto
his team. **Each ninja's Force or Chakra type has to be read in-game** (hero data or the Team
window). Discord doesn't say which versions he owns.

### What each stat does, and how much (Dadenge, #jades-and-stats-guide 2026-10-12)

| Stat (jade) | Converts into | Cap | Verdict (quoted) |
|---|---|---|---|
| Force | Physical Attack + Physical Defense | none | "A must have, especially for Force users. Chakra users benefit through a physical defense boost." |
| Chakra | Strategy Attack + Strategy Defense | none | "A must have, especially for Chakra users. Force users benefit through a strategy defense boost." |
| Power | HP | none | "A must have." |
| Agility | Speed | none | "A must have at minimum for the fastest ninja of a DPS formation. Tank formations can and generally should be able to do without it, but you should still have at least one good set" |
| Hit Rate | (jades and gear sets) | ~470% | "A must have. You don't (always) want to get dodged." |
| Dodge Rate | | none | "Currently not viable, not worth investing in." |
| Crit | via jades up to 90% | 90% from jades | "Useful and worth investing in. Crit applies also to healing and fury regeneration." |
| Counter Rate (anti-crit) | | 90% | "Worth investing in to reduce the probability of incoming critical hits." |
| S.Attack (anti-block) | via jades up to 90% | 90% from jades | "A must have. You don't want to get blocked." |
| Block Rate | via jades up to 90% | 90% from jades | "Generally not worth investing in, since opponents generally have 90% S.Attack", unless Bond State is reliably applied (Block "reduces the total incoming damage by 33%"). |
| Fury | | 122 | "A must have if you want to skill from round 1." |
| Punch Rate | (talents, bloodlines, Arcanum, gear) | | "For newer players it's too difficult ... you should probably ignore it for a while." |
| Aid Rate | (talents, bloodlines, gear) | | "Newer players should ignore this stat or even aim to reduce it" (detrimental Assists). |
| Damage Rate / Avoid Injury Rate | (gear, accessories, Arcanum, wings) | ~800% / ~700% | not jades |

### Jade rules from players

- **Concentrate, don't spread.** Q: "is it better to have 5 medium-level jade stacks on 5 ninjas, or
  ... 2 strong stacks on 2 ninjas who are force/chakra type?" Mod: "better 2 ninjas" (chat 2026-10-22).
- **Combining is 2 → 1.** "for 1 lvl 12 u need 2048 lvl 1 jades" (doc1101, chat 2026-10-19), i.e.
  two jades of level N make one of level N+1 (2^11 = 2,048).
- **Capped stats: two Lv12s.** For extra Counter/Dodge/Block/S.Attack jades: "Keep combining until you
  have lvl 12s so you only need 2 jades" (Not Fayy, chat 2026-10-18). Others melt the extras for
  EXP ("Melt it to get exp?", Kunirai 2026-10-18). "You can even get away with sacking two hit jades
  if you want to cap out secondary stat" (Insidious 2026-09-26).
- **Jades before bloodlines** until the jades are Lv11-12, because good bloodlines need gold
  (49|51, chat 2026-10-18: "pretty much, ofc until your jades are all 11-12"; "you can just keep them
  at lvl 10 for a while").
- **Synthesize first.** Q: "should i synthesize my jade then devour or ... leave it un synthesised?"
  Mod: "synthes and during next izakaya can just do with cps" (coupons in the Konoha Izakaya event)
  (chat 2026-10-19).
- **Star upgrade materials:** "lost jade and jade crystal are in star upgrade of the jades area"
  (chat 2026-09-28). Lost Jade is also used "to upgrade S weapons after they're fully upgraded by
  normal means" (chat 2026-10-05), so the two uses compete. Pajeet holds Lost Jade x729
  (docs/state-hook.md).
- **Sources:** "the cost of UC shards is enormous ... a terrible return of investment compared to lvl
  6 jade packs in particular" (Dadenge 2026-10-14); "i'd advice grabbing jade boxes" (49|51
  2026-10-19); Mystic Shop LV4 Jade Box x10 for 3,000; Rebels' Attack drops jade (docs/menus.md);
  the jade shop/mall (chat 2026-10-12). The UC change makes UC jades harder to get.
- **Pitfall:** battle power is not strength. "My dodge jade gives me 600k bp" (chat 2026-10-12), but
  Dodge is "not viable". The bot should rank jades by the stat table above, not by BP.

### Jade upgrade cost tables (#resources 2026-10-17, "Jade Crystal and King's Stone values are TOTAL COSTS")

Per level: EXP, Jade Crystal, King's Stone.

| Level | Force/Power EXP | Force Jade Crystal | Power Jade Crystal | Force/Power King's Stone | Chakra EXP | Chakra Jade Crystal | Chakra King's Stone | Agility EXP | Agility Jade Crystal | Agility King's Stone |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1,500 | 0 | 0 | 8 | 2,250 | 0 | 7 | 3,000 | 0 | 15 |
| 2 | 2,250 | 0 | 0 | 12 | 3,375 | 0 | 17 | 4,500 | 0 | 23 |
| 3 | 3,380 | 0 | 0 | 17 | 5,070 | 0 | 26 | 6,760 | 0 | 34 |
| 4 | 5,070 | 0 | 0 | 26 | 7,605 | 0 | 34 | 10,140 | 0 | 51 |
| 5 | 7,610 | 0 | 0 | 34 | 11,415 | 0 | 58 | 15,220 | 0 | 77 |
| 6 | 11,420 | 0 | 0 | 58 | 17,130 | 0 | 86 | 22,840 | 0 | 115 |
| 7 | 17,130 | 0 | 0 | 86 | 25,695 | 0 | 129 | 34,260 | 0 | 172 |
| 8 | 25,700 | 0 | 0 | 128 | 33,550 | 0 | 183 | 51,400 | 0 | 257 |
| 9 | 38,550 | 0 | 0 | 192 | 57,825 | 0 | 290 | 77,100 | 0 | 386 |
| 10 | 57,830 | 0 | 0 | 290 | 86,745 | 0 | 434 | 115,660 | 0 | 579 |
| 11 | 60,720 | 0 | 0 | 304 | 91,080 | 0 | 456 | 121,440 | 0 | 608 |
| 12 | 63,760 | 200 | 180 | 319 | 95,630 | 200 | 479 | 127,510 | 220 | 638 |
| 13 | 66,950 | 325 | 280 | 335 | 100,410 | 325 | 503 | 133,890 | 370 | 670 |
| 14 | 70,300 | 800 | 620 | 352 | 105,430 | 800 | 528 | 140,580 | 880 | 703 |
| 15 | 73,820 | 1,425 | 1,220 | 370 | 110,170 | 1,425 | 554 | 147,610 | 1,730 | 739 |
| Total | 505,990 | 2,750 | 2,300 | 2,531 | 753,380 | 2,750 | 3,784 | 1,011,910 | 3,200 | 5,067 |

Reading: Lv1-11 cost only EXP and King's Stone. **Jade Crystal starts at Lv12** and is the hard
bottleneck ("Mainly jade crystals", chat 2026-10-05). So take the cheap levels on every
must-have jade first, and spend Jade Crystal only on the 2 carry ninjas' Force/Chakra jades.
(Same image set: Potency Lv.0-100 = 944,000 EXP / 1,888 Red Potency Pills.)

### Accessories

Slots: Force, Chakra, Agility, Power. Sets have 2/4/6/8-piece bonuses (e.g. Crystalys and Defiance
list "2 effect" and "8 effect"; Vylon Iron Will "(0/2)").

**PvE tank formation** (Dadenge, #pve-guide 2026-10-12; "recommended equipment directions rather than
mandatory"):

| Role | Gear | Force | Chakra | Agility | Power |
|---|---|---|---|---|---|
| DoT dealer (Hanzo) | 2 Amenonuhoko + 2 Kirigakure + 2 Flamvell | Summoning | Mekansm | Izanami | Susano (alt: Sand Burial) |
| Main character | Mekansm | Flamvell | Sand Burial | Arcane | Yaksa |
| Assaulter 1 | Vylon | Arcane | Vylon | Branded/Izanami | Sand Burial |
| Assaulter 2 | Pain | Guren | Izanami | Branded | Yaksa |
| Supporter | Pain | Yin Yang | Sand Burial | Guard | Yaksa |

- **Main character (Pajeet):** Mekansm gear for "immunity to Weakened State" (−20% defences, no
  buffs). The main "cannot be assigned a chakra nature", so "concentrate on keeping him alive".
  Recommended tank main talents: Hanabi, Ay-Bee, Naori (#pvp-guide).
- **Duplicates:** "Pain gear, Yaksa Power accessories, and Branded Agility accessories justify
  duplication. Other gear sets and accessories such as Guren Force and Guard Agility generally do
  not."
- **Stats that do nothing in PvE:** Final Damage Increase/Reduction, Resistance to Ignore Defense,
  S.Block, S.Crit: "Do not waste equipment slots or resources investing in these stats for PvE."
- **Same-icon buffs overwrite** (the last one applied stays), so "avoid equipping gear or accessories
  with inferior icon buffs than those of your ninjas' skills".
- **Specialise mitigation:** nullify one damage factor (DEF against ATK, or AIR against Damage Rate)
  instead of a little of everything. "As of right now, defenses clearly give the highest value for
  money" (PvP); AIR suits the DoT carry.
- "hybrid accessories are trash" (H҉E҉L, chat 2026-10-12). "Focus on equipment and accessories
  first and then you can safely swipe your team" (mod, chat 2026-10-21).
- **F2P-obtainable sets coming:** Infernity gear (6 pieces) in November's Ninja Treasure, Infernity
  accessories in December's, Butterfly gear in January's (coupons; VIP3 reportedly required).
- **Pitfall for `sellstale`:** it sells duplicate accessories and keeps one. The guide says duplicate
  **Yaksa Power** and **Branded Agility** are worth equipping on several ninjas, so whitelist those
  two names (and any accessory Keshav marks) before selling duplicates.

**Accessory enhancement:** Discord has almost nothing on it. The only lines: gear enhancing costs
"so much silver and spars" (4 level-220 boots at "+40 enhance", chat 2026-10-17), and "regular Spar
is only used to upgrade or enhance crusade's accs" (a question, chat 2026-08-25). So enhancement
costs and order must come from the client data (the hook session can read the config). My
suggestion, *not from Discord*: enhance the 2 carry ninjas first, starting with each one's
specialised mitigation slot (Defense for most, AIR for the DoT carry), and stop at any dialog that
mentions gold.

### Proposed `jades` module (for the main session)

1. Open jade boxes/packs in the bag (today `bag.NEVER` skips "jade"), one at a time, quantity 1.
2. Read every ninja's jades and type (Force/Chakra) from the state hook or the Team window.
3. Combine 2 → 1 upward, but keep pairs of the capped types (Crit/Counter/S.Attack) aimed at two
   Lv12s per ninja. Never feed Force/Chakra/Power/Hit/Fury jades as EXP.
4. Equip: Force or Chakra jades by type, highest on the 2 carry ninjas (likely Neji, plus
   Madara or Naruto by type). "for f2p, only pain and immortal madara are better than neji"
   (Skitchura, chat 2026-10-22). Power on everyone; Fury to 122 on every skill user; Hit toward
   ~470%; S.Attack 90%; Crit 90%; Counter 90%; Agility only on the fastest ninja; no Dodge/Block.
5. Level with King's Stone up to Lv11 everywhere; spend Jade Crystal (Lv12+) only on the carries.
6. Stop on any dialog with "Gold" (same tripwire as ramen/arena).

## Strategy talk (last ~2 weeks)

- **Tank, not DPS, for PvE.** Water nature, Hanzo (or Kakuzu) DoT, the rest defences; "for pve go R
  Hanzo, Hashirama-Madara, Menma, S. Pain and Sarada ... go water chakra nature" (doc1101, gameplay-lab
  2026-09-30). Sarada "excels vs ignore def teams and pve doesn't have ignore def nins" (Mosta007).
- **Neji is a top F2P ninja**: "for f2p, only pain and immortal madara are better than neji"
  (chat 2026-10-22).
- **Ninja Treasure uses coupons first**: "in NT you use coupons first", "uses coupons first, gold if
  you don't have coupons" (stew5111, chat 2026-10-21). "wait for ninja-treasure and grab ninjas with
  coupons" (49|51, 2026-10-19). "Progenitor cheapest or from NT with coupons" (doc1101, 2026-10-13).
- **Coupon income is tight**: "300 for daily task 140 on vitality then good stuff in rng mall/svip"
  (Melio9O, chat 2026-10-02).
- **Trials pay coupons**: "I always get the s.ability packs after clearing trials ... plus 149
  coupons" (Skrunchi3, chat 2026-10-21). `trials` already runs daily.
- **Collection levels**: "up to 200 lvl you have high collection % boost, then after 200 it's going
  slowly" (mod, chat 2026-10-19).
- **Wheel of Fate is worth it free**: "Hope for rng, if lucky, get free or close to free title. If rng
  is ass, skip and thank the function for coupons" (Skrunchi3, chat 2026-10-20).
- **Halloween candies (ended)**: "as f2p with 7k gold only just farm candy from quests and exchange
  insta for rings" (mod, chat 2026-10-10).
- **Elite Match**: wins pay tokens, losses don't; enter a weak team at the season start
  (chat 2026-10-20, 10-22).
- **Buff maths**: "all rates and fdr/fdi addictive, rest ish multi"; icon buffs/debuffs add with each
  other, then multiply the base (mod and Melio9O, gameplay-lab 2026-10-19). Speed: "PvP Speed x (1 +
  total talent%)" (#resources 2026-10-17).
- **Gold isn't for F2P**: "never use gold until you reach 50k and save as much coupons as possible"
  (49|51, chat 2026-09-24).

## Giveaways

Checked: #giveaway, #ninja-lottery, #offline-event, #whats-new, plus server searches for "giveaway"
and "entries" since 2026-09-10.

| Channel | Prize | Deadline | Entry | Entered | Why |
|---|---|---|---|---|---|
| #giveaway | 3 x 8,888 Gold, 2 x 16,888 Coupons (GiveawayBot) | ended 2026-09-08 13:30 | GiveawayBot button **plus** your info posted in the thread "Put Your Info There" | no | ended; also needed a typed post |
| #ninja-lottery | 8,888 Gold / 16,888 coupons | ended 2026-10-21 (event 17.10-21.10.26) | post up to 3 numbers + server&plat + nickname in the thread "WRITE YOUR INFO HERE OR ATATA" | no | ended; typed post needed |
| #offline-event | recharge bonuses (10-20 and earlier) | rolling | top-up + DM the mod | no | needs a real-money top-up |
| #whats-new | monthly in-game reward for Discord server boosters | monthly | Nitro server boost | no | paid |
| In-game "Giveaways" (More Events) | gold-spend rewards | 10/24 | spend gold | no | gold |

**No giveaway was open on 2026-10-22, so nothing was entered.** What an open one looks like:
a "GiveawayBot" (APP) embed with the prize as title, "Ends: in N days (date)", "Hosted by",
"Entries: N", and a blue 🎉 button under it. When it has ended the button reads "Giveaway Summary".
This server pairs the button with a "post your info in the thread" step, so entries are
not button-only. Keshav should do these himself.

## Free VIP

Searched the whole server, all time (2019 to 2026-10-22), for: "vip card", "vip3", "vip 3 card",
"free vip", "vip exp", "vip level", "anniversary vip", "privilege", "vip free buy" (no hits), plus
"vip shard", "gold bag" and "keys anniversary". Read-only, as before.

**Bottom line:** no event gives VIP for free. VIP EXP comes only from top-ups. The one F2P route is
buying the **VIP3 card** with gold in the November Anniversary. It costs about 450+ gold once, and
then VIP3 is permanent. VIP3 is also the ceiling: "max vip u can get without topping up is vip3"
(Orenji, chat 2026-06-11); "I don't think you can buy VIP5, the only way to get that is by topping
up. You can buy VIP3 in the anniversary event in November but that's the best VIP you can get as f2p"
(stew5111, 2026-04-14).

### The Anniversary VIP card

| Question | Answer | Source |
|---|---|---|
| Where | Anniversary event shop, Rare Items tab. The 2025 screenshot (Duration 11/9/2025 00:00 ~ 11/13/2025 23:59) shows a "VIP3" card on Rare Items page 1/12. | #anniversary 2025-11-16 |
| Which cards | "Only vip cards ... vip 1, 2, 3" (mod, chat 2025-11-13). "There are 3 VIP cards here, which are all mistakenly signed as 'VIP 3', but in fact they are 1-2-3" (mod, 2024-03-24). The 48-priced "VIP3" card on the 2025 page 1 is probably the VIP1 card. | chat |
| Buy only the VIP3 card | "If you bought a VIP 3 card, you will immediately receive VIP 3. There is no need to buy other cards, they will not give you anything" (mod, 2023-11-20). "if you vip 1, you bought vip 3 card, that will increase your vip to vip 3" (2022-11-20). | chat |
| Price | Mod 2025-11-09: "you can buy vip 3 for 450+ gold in anniversary". Players: "Costs 400+ gold" (stew5111 2026-09-18), "400+ gold" (ThreeG 2026-09-29), "500 gold in november special event" (🔥Q40 2026-05-07), "like 300 gold? iirc" (49\|51 2026-10-19). Older years: 600 gold (2020-06-25), "like 1000g" (2023-08-11). Mod 2024-07-27: "There also vip cards for 4500 cps"; nobody else mentions a coupon price. Mod 2024-05-02: "Without top up, it's Anni vip 3 card for gold". | chat |
| Keys | Every anniversary purchase uses a key. A 0-recharge account had "Current keys: 5" in 2025; topping up gives more keys ("if we recharge we get more keys", 2023-11-20). F2P gets 5 purchases in total, and the VIP3 card is one of them. | #anniversary 2025-11-16; chat |
| Permanent or trial? | Permanent: it adds VIP EXP ("it gives u all the exp to it", 2020-02-19). "sendo vip0, quer dizer vip3 porque comprei no aniversário" ("being VIP0, I mean VIP3 because I bought it at the anniversary") was said six months after the 2025 anniversary (2026-05-19). No expiry was mentioned anywhere. | chat, portuguese-chat |
| "Free VIP3"? | Players call it "free vip 3", but they mean no top-up, not no gold: "there's free vip 3 in anniversary event but you need to buy them with gold" (2024-11-01); "you're just 2 weeks late for free vip 3 not actually free but 500 gold" (2024-11-19). The 10-19 "claim vip for free" line was followed by "you can buy vip3 for like 300 gold?". | chat |
| Side effect (old, unverified) | "getting that vip 3 card, got me first top up sasuke" (2020-01-04): back then the card counted as a first top-up. | chat |

**When it comes (dates to predict from):** anniversary windows were 25.11-29.11.21, 20.11-24.11.22,
20.11-24.11.23, **09.11-13.11.24**, **09.11-13.11.25** (#anniversary). Players mentioned keys in
October 2020. The mod said "buy in November vip 3 card in anniversary event" (2026-08-11).
**Prediction: about 09.11-13.11.26**, a 5-day window.

**What VIP3 and above unlock:**
- VIP3 unlocks Ninja Treasure ("you need vip3 to buy stuff there and it takes coupons first",
  Kylox 2026-09-24). VIP0 gets "vip level too low" (2026-09-24).
- VIP4 makes event skips free (the beast-event dialog says "VIP4 skips free"; see the memory notes).
- "VIP5 gives you full skip privileges ... VIP6 will get you discounts in the mall, notably for
  jades" (2026-01-29).

### Things that sound like free VIP but aren't

| Thing | What it really is | Source |
|---|---|---|
| VIP shards / VIP exchange proofs | Redeemed in the Mall for VIP4/VIP5 cards, but "vip shards only in recharge-and-refill" (top-up packs) and "never been in anniversary" (mod, 2025-11-13). "VIP shards one of the unnecessary things" (mod, 2025-07-04). When a reward pack offers them as a choice, pick something else ("Dont tell me you chose vip shard", 2026-10-05). | chat |
| Double VIP EXP / "VIP 50%" events | Top-up bonus events, often during Cute Ninja Fund ("Theres an event during CNF that gives 2x vip exp", 2026-01-14). Rebate gold doesn't count: "only top-up gives vip exp" (2024-04-24). | chat |
| VIP weapon privilege card | Not a VIP level. It changes a gear piece's class (e.g. scroll to kunai) by DMing the mod a screenshot. It comes from 8,000-gold single-recharge offline events. | #offline-event; chat 2024-06-28 |
| Regression servers | "your highest vip account on any plat will automatically be your vip level on regression server but no gold" (2025-02-04). Keshav's accounts are all VIP0, so this gives nothing. | chat |
| Anniversary gold bags | Gold plus a key for a random gold return; "I think you run the risk of losing gold" (2025-09-21). "never been free gold, have only bags with gold for keys" (mod, 2025-11-08). A gamble that also spends a key. | chat |

### What F2P players did

- Path quoted by AgentBoin (2024-10-19): save gold, buy the Stamp Spree pack, grow gold through Money
  Tree and Growth Plan, "at anni buy the vip 3 card, Now you can use cps to buy ninjas / gear/accs at
  NT".
- Melio9O (2024-09-09): "Anniversary>buy vip 3 card>save coupons>buy any ninja you want from ninja
  treasure".
- Dadenge (2026-07-31): "you can buy the VIP 3 card from anniversary and then be able to do
  ninja-treasure ... buy actually good ninjas with coupons (especially reanimated hanzo who is now
  very cheap)".
- The mod's F2P plan (2026-08-11): CDK codes, "Buy stamp spree every month, do daily etc. Then buy in
  November vip 3 card".
- F2P gold sources players listed (revolte1, 2025-09-21): a wheel event (~300), the Growth Plan's
  first island (100g), "stamp spree which you buy a chest for 1k gold, gives 2k by the end of the
  rebate", anniversary gold bags (risky), Christmas bags. CDK codes sometimes pay gold (the April
  2026 code paid gold, chat 2026-10-09). All of these except CDKs spend gold first.
- Some stay VIP0 on purpose ("I am keeping my alt as a vip 0, even through anniversary", 2026-10-22).

### What this means for Pajeet

1. **Decision for Keshav:** a one-time ~450+ gold buy of the VIP3 card around 09-13 Nov, the only
   F2P VIP route. It breaks the "never gold" rule, so it needs his explicit OK. Without it, Ninja
   Treasure stays locked, and so do the Infernity sets planned for coupons (Nov/Dec).
2. **Gold check:** Pajeet had about 353 gold on 10-21 (memory notes), below the ~450 expected.
   Gold income without spending: CDK codes, event rewards, Konoha Conquest rank. Watch the balance
   daily (state hook) and report the gap a week before the window.
3. **Bot actions:** never spend gold (unchanged). When the Anniversary window opens:
   - screenshot the Rare Items tab pages that show VIP cards, with their prices and the key count;
   - notify Keshav;
   - buy only the real VIP3 card, and only after his explicit OK;
   - no gold bags, no VIP1/VIP2 cards.
   The remaining keys go to coupon-tab items he picks.

## Ninjas to recruit / save for

Sources: #pve-guide / #pvp-guide (Dadenge 2026-10-12), #release-order (2025-10-16), the per-ninja
threads in #vanguards / #assaulters / #supporters (kits, mostly images), and chat searches (neji,
ninja club, reanimated madara, recruit proof, general awakening, warm hinata, iruka, uc shop, hanzo
f2p). Read-only.

### Where F2P ninjas come from

| Source | Cost (F2P) | Notes | Source |
|---|---|---|---|
| **S Ninja Club** ("Ninja Club", "S club") | recruit proofs, no gold | "Tavern/club are F2P stuff". General recruit proofs come from daily tasks, check-in points and Treasure Hunt ("Check in points and daily task give general recruit proofs", 2026-01-14; "30 days = 150 general recruit proof", mod 2024-06-25). They are universal ("can be used like epic, adv, med, primary just not RI proofs", 2023-05-17). RI recruit proofs come from the treasure map after reincarnating; general proofs can be swapped for RI proofs "in the map function" (Dadenge 2023-12-08). Recruiting needs a free team slot ("only Tavern and S-Club ninja requires bellow max cap to recruit", 2026-10-02). Upgrades use general awakening materials. | chat |
| Starter freebies | free | Reanimated Madara and Warm Hinata in the first days ("You get warm hinata on the 2nd day", 2026-06-10); "free Naruto" from the 7-day login (portuguese-chat 2026-08-15). Iruka, Kiba, Naruto, Sasuke are "very old ninjas" (mod, 2026-10-20). | chat |
| Bar (Janken) soul shop | silver (via janken souls) | Ninjas for 1,500 yellow souls (docs/menus.md). Red souls pay for S Club awakenings: Neji/Pain "talent lvl1 30k red souls, talent lvl2 40[k] red souls" (🔥Q40 2026-07-09); "Neji only needs 30B Silver ... 30k Red souls for the talent awakening" (Cloudy 2026-09-23); "Doing Neji awaken on full manual janken" (2026-09-15). | chat |
| **Ninja Treasure** | coupons (VIP3 needed) | Monthly ~5-day window. About 80 coupons per point: the Oct 2026 prediction image prices ninjas at 830 points = 66,700, 650 = 52,000, 350 = 28,000; "Save up 4,900 coupons ... buy the cheapest ninjas. They're better than anything from tavern/S Club (with the exception of reanimated Madara/Hashidara at 1ri/2ri S Club)" (2026-03-03); "sarada in ninja treasure next month for 52k coupons" (stew5111 2026-04-10). Falls back to gold when coupons run out. | chat, #event-predictions |
| UC shop (Ultimate Challenge points) | UC points | Dadenge: "the UC points are just too valuable to buy lvl 6 jade boxes with, and these prices for ninjas are extortionate" (2025-09-03), and "the cost of UC shards is enormous ..." (2026-10-14). Spend UC points on lvl 6 jade boxes, not ninjas. | chat |
| Black Market / Persian Merchant / Five Kages / Anniversary Ninja tab | gold | BM "exists to only buy ninjas for" but is gold-only; PM is "the ultimate scam event". Five Kages sells Awakened Mitsuki cheap (mod 2025-11-01), but Five Kages is gold/top-up. | FAQ channels, chat |

### What the guides and players recommend (F2P, PvE tank / water)

Dadenge's PvE formation: a DoT vanguard (**Reanimated Hanzo**, water) + **Hashirama-Madara**
(Vylon/Pain assaulter) + a healer supporter (**Uzumaki Menma** or **Awakened Mitsuki**) + defence
supporters (**Summer Pain**, **Hikari**, **Sarada**). "reanimated hanzo, hashirama madara, summer
pain, menma/sarada/mitsuki, everyone will reappear in Ninja Treasure for coupons, make sure you have
them when you need them" (Dadenge, gameplay-lab 2026-03-15). A player's plan: "R.Hanzo is coming in
June in NT ... Hashidara in July Menma in Sept S.Pain in Nov" (Ch4kr4, chat 2026-04-20), which
suggests **Summer Pain returns to NT in November 2026**.

For S Club (the gold-free route): "for supporters go with madara and nagato from ninja club, from
assaulters go with neji, all of the above upgradable with general awakening materials" (Dadenge
2025-06-16). "Nagato(pain) and Madara(need ri1) from ninja club ... Don't waste sources for other
ninja club, just the pain and Madara worth" (🔥Q40 2026-08-26). "look to getting pain from ninja club,
that will increase your strength" (stew5111 2026-07-07). "just awaken ninja club six path pain and
madara ... tho u need reincarnate pain to upgrade his base stats to ~30" (🔥Q40 2026-07-09). On
2026-10-21/22, to a one-month F2P player: "get neji", "save scrolls for awakening pain and neji", "and
maybe madara later ... madara from S club, not the one you have", then "for f2p, only pain and
immortal madara are better than neji" (Skitchura). "Immortal Madara" here is the S Club Madara (players
saved recruit proofs "for Immortal Madara", 2024-04-19); the Reanimated Madara everyone gets free is
called "gen1 stuff" (2026-03-12). Itachi from S Club "needs special cards" (gold, "25-30k", 2026-09-23).
Avoid the other S Club ninjas and the tavern.

### Ranked shortlist for Pajeet

| # | Ninja | Role | Why | How, without gold | When |
|---|---|---|---|---|---|
| 1 | **Pain / Nagato (S Ninja Club)** | supporter | Best F2P-obtainable upgrade; awaken and reincarnate (base ~30) | General recruit proofs (daily tasks, check-in points, Treasure Hunt); awakening with red souls (janken) / general awakening materials | Now: check the S Club cost in-game |
| 2 | **Neji (S Ninja Club)**: keep and upgrade | assaulter | "only pain and immortal madara are better than neji" for F2P; "neji will help you complete one of the nicer early game bonds" (2026-06-10; the bond partner isn't named) | Awakening: talent 1 = 30k red souls, talent 2 = 40[k] (janken), general awakening materials | Long silver grind (~"30B silver") |
| 3 | **Reanimated Hanzo** | vanguard | PvE DoT carry; the guides' first pick; "the best vanguard to go for after warm hinata": "Hanzo" (49\|51 2026-06-12); "very cheap" now (Dadenge 2026-07-31) | Ninja Treasure (VIP3 + coupons) | Next NT that lists him (last seen June 2026) |
| 4 | **Hashirama & Madara** | assaulter | "a staple ninja for many years now", Superarmor carrier | Ninja Treasure (VIP3 + coupons) | NT (last July 2026) |
| 5 | **Summer Pain** | supporter | top utility and immunities; PvE + PvP | Ninja Treasure | **predicted Nov 2026 NT** |
| 6 | **Uzumaki Menma / Awakened Mitsuki / Uchiha Sarada** | supporter (healer) | Hanzo's Attack buff + healing ("If you don't want to overthink it, I would likely recommend Mitsuki") | Ninja Treasure (Sarada ~52k coupons; Menma last Sept 2026); Mitsuki also in Five Kages (gold) | NT rotations |
| 7 | **Madara (S Ninja Club, "Immortal Madara")** | supporter | strong F2P supporter once awakened | RI recruit proofs, so it needs 1 RI first; "skill awakening need 2000 advanced recruit proof and 2000 R1 recruit proof" (2024-08-27) | After Pajeet reincarnates |

Not worth it: UC-shop ninjas (spend UC points on lvl 6 jade boxes), other S Club / tavern ninjas,
S Club Itachi (special cards cost gold), anything only in Black Market / Persian Merchant / Five Kages
(gold).

### Keshav's team: keep or swap

| Ninja | Verdict | Why (source) |
|---|---|---|
| Pajeet (main) | keep (can't swap) | Build for survival: Mekansm gear (see "Jades & accessories") |
| Hyuuga Neji | **keeper**: invest | Top F2P ninja per players (2026-10-22). **Check in-game which Neji this is**: S Club Neji (assaulter, awakenable with general materials / red souls) vs the March 2023 event "Hyūga Neji" (#release-order; has a supporter thread) |
| Hinata | keep for now | A player noticed Warm Hinata has "so much lower hp and battle points than base hinata" (2026-02-22). Check in-game whether she is Neji's bond partner (a "Neji & Hinata" pair ninja exists, #supporters) |
| Reanimated Madara | swap when a better supporter arrives | Free starter, "gen1"; "even the cheapest crap in NT, from 5 years ago, is gonna be better than your Reanimated Madara/8GG" (2025-12-08). Replace with S Club Pain first, later an NT supporter |
| Warm Hinata | swap (vanguard slot) | Free day-2 vanguard, "so much lower hp and battle points than base hinata" (2026-02-22). Replace with Reanimated Hanzo once NT is open |
| Uzumaki Naruto | swap | The free 7-day login Naruto; a team of "Warm Hinata, free Naruto, Reanimated Madara and something from tavern" is a joke bait team (2025-12-20). Replace with Hashirama-Madara (NT) or S Club Pain |
| Kiba, Iruka | bench / first out | "very old ninjas" (mod 2026-10-20); Iruka is a tavern vanguard ("even iruka could tank" is a joke about whales, 2026-10-12) |

**Swap order (gold-free):**
1. Recruit S Club Pain with general recruit proofs; he replaces Uzumaki Naruto or Reanimated
   Madara.
2. Keep feeding Neji's awakening (janken red souls, general awakening materials).
3. After VIP3 (Anniversary, Keshav's call): spend coupons in Ninja Treasure on Reanimated Hanzo
   (replaces Warm Hinata), then Hashirama-Madara, then a healer supporter (Menma/Mitsuki/Sarada)
   or Summer Pain (Nov NT) to replace Reanimated Madara.
4. After 1 RI: S Club Madara.
Move the team to Water nature as the NT ninjas arrive (Guren Force Bond State), per the PvE guide.

**Bot hooks:** `janken` already farms souls (check whether red souls come from GoldSoul janken or
only from Raging Janken, which is locked). `dailytask` and `treasurehunt` already earn recruit proofs.
Next: map the S Ninja Club window (cost to recruit Pain, current proof counts) and read the
recruit-proof and soul counts from the state hook; never press anything priced in gold.

## Client slowdown ("lag the longer it's open") — 2026-10-29

Searched the whole server for "lag" (898 hits), "lag fix", "memory", "new client". Nobody has a
client-side fix; the only answer, staff included, is to restart the client:
- 2/21/26 #general-chat: "after i leave the game open for a while, it starts going very slow and
  lagging. any fix?" Staff (瑪格麗塔, ɴѡᴏヰ tag): "refresh". Ctrl+R doesn't work in the app.
- 4/19/24: "how do u refresh on this new client i gotta close it every time it gets slow".
- 3/22/21: "lag spikes in game client app I have to refresh every couple of mins".
- 6/18/26 (UnMiKzEu, ɴѡᴏヰ): "Use alt+f4 and the lag will be gone".
- 10/25/26 #personal-problem: "lag roughly every 15 minutes while playing" (no answer yet).
- Players' jokes ("lag fix update in 2055", "this lag won't be fixed until the game is down") say
  the publisher never fixed it. Keshav has had it since he was a kid.
What the client code shows instead (docs: statehook.py nwRes/nwDisp, experiments/flash_mem_log.py):
every lobby window opened stays built, only hidden; the SWF caches never release; the client forces
a full GC (LocalConnection trick) every 120 s.

## Keeping new codes flowing (no self-bot)

A user-token script ("self-bot") breaks Discord's ToS and can get the Discord account banned. Options, safest first:

1. **Phone notification + one line in a file.** #cdk posts always ping @everyone. Keshav sets #cdk
   to "All Messages" on his phone. When a code arrives, he adds it to `data/cdk.json` (or tells
   Claude). `codes` already tries every new entry within 6 h on each server. Optional: a tiny
   `add-code <CODE>` shim in `C:\AI\bin` that appends to `data/cdk.json`, so it also works from
   `ssh msi` on the Mac.
2. **A Claude-driven read when asked.** The method below takes ~1 minute for #cdk. Run it only when
   Keshav asks, not on a timer: it reads through his real logged-in session, and automated scraping of a
   user account is a grey area of the same ToS.
3. **Not possible:** "Follow" into his own server (needs an Announcement channel; #cdk is a plain text
   channel), and RSS/webhooks (need server admin).

Don't brute-force or guess codes. Codes are posted about once a month, and guessing would look like abuse.

## How the sweep was done (repeatable)

Tools: Claude in Chrome (his logged-in browser), one new tab, closed at the end. Read-only: the only
input typed was the server search box.

- **Channel URLs:** `https://discord.com/channels/606786856411201566/<channel_id>`. IDs: #cdk
  1078011498330345593, #announcement 606792953771589633, #game-news 616127290413285376, #whats-new
  824688909928759296, #upcoming-events 844242950887964692, #when-gp 1549098513361801267,
  #event-predictions 1387870661552242960, #general-chat 606786856411201568, #gameplay-lab
  719458674333974579, #pve-guide 1558179757852721364, #pvp-guide 1559235452077084692,
  #jades-and-stats-guide 1559249768574877767, #resources 1033302730200059935, #read-this
  1379381599359205437, #gear-and-accessories 1351920147572719707, #mystic-shop
  1501313307477282987, #offline-event 687921696694730783, #ninja-lottery 1415633887182196880,
  #giveaway 1503350931398590524, #anniversary 1082743403613274173, #ninja-treasure
  1082684702831411260, #cs-consume 1082696866782773379, #thanksgiving-feedbacks
  1083029965529952256, FAQs: gem-rush 1112402338573992078, cute-ninja-fund 1112654979732357182,
  crazy-egg-smash 1112671855543853097, wheel-of-fate 1113418672040575016, blackmarket
  1117741739529216051, persian-merchant 1119218411872989184, five-kages 1125312142770446356.
  The full list of 155 channels came from `/channels/606786856411201566/channel-browser` (React
  fiber `memoizedProps.channel` on each row), because collapsed sidebar categories hide channels.
- **Navigation:** `history.pushState({}, '', '/channels/<guild>/<channel>[/<message>]')` +
  `dispatchEvent(new PopStateEvent('popstate'))`, so injected helpers survive (a full navigate
  reloads the page).
- **Scrolling:** walk up from `[data-list-id="chat-messages"]` to the first ancestor with
  `overflow-y: auto|scroll` and scrollHeight > clientHeight (a `closest('[class*=scroller]')`
  finds the inner list, not the scroller). Set `scrollTop = 0`, wait 1.3 s, collect, repeat until
  the oldest message is older than the cutoff or 3 rounds bring nothing new. Discord keeps only
  ~126 messages in the DOM, so collect into a Map on every round.
- **Per message:** `li[id^="chat-messages-"]`; id = last part; `#message-timestamp-<id>` (`time`
  datetime, UTC); `#message-username-<id>` (missing on grouped messages: carry the last author);
  `#message-content-<id>` (use the id: the first `message-content` in a reply is the quoted
  message); `#message-accessories-<id>` (embeds, buttons, attachments).
- **Output:** append a hidden `<article><pre>` to `document.body` and read it with
  `get_page_text` (prefers `<article>`, up to 50k chars). javascript_tool output truncates and
  blocks URLs with query strings. A javascript_tool call times out at 45 s, so start long
  scrapes as a background promise and poll.
- **Images:** jump to `/channels/<guild>/<channel>/<message>`, `scrollIntoView`, screenshot + zoom.
  For small tables, click the image to open Discord's viewer (Escape closes it).
- **Search:** click the "Search Ninja World online" box, Ctrl+A, type `<term> after:YYYY-MM-DD`,
  Enter; results are `[id^="search-result-"]` (25 per page, "Next" button), and each result's
  channel id is in its React fiber `memoizedProps.message.channel_id`. Terms used: f2p, coupon,
  vitality, code, cdk, free, giveaway, entries, vip, anniversary, jade, enhance, accessories, elite.
- **Giveaway check:** look for GiveawayBot embeds with a 🎉 button (open) or "Giveaway Summary"
  (ended) in #giveaway, and lottery posts in #ninja-lottery. Also read the post's thread or image
  for extra entry steps.
