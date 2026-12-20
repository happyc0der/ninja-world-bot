# Shops plan: every non-gold shop, what to buy, what to automate (2026-10-25)

Keshav: "start to think about all the shops where you can spend non gold and coupons for buying powerful stuff
that will make us very strong in the long run". Coupons stay reserved for now (Daily Task "Double Reward"
only); coupon shops are listed separately in section 4.

**Read-only research.** Sources:
- the game database (`01000000.bin`, decompressed copy of 10-21, all 256 tables): `GlobalArenaMall`,
  `SummonBattleMall`, `Mall`, `DrawNinjaMall`, `ItemMall`, `ChallengeMall`, `PvpMall`, `KingBattleMall`,
  `GSPVP_CreditExchange` / `GSPVP_GemExchange` / `GSPVP_DailyAward`, `MasterRoadMall`, `DafubenMall`,
  `GlobalBattleMall`, `BB_Mall`, `NewMall`, `Military`, `SevenHeroLittleStar`, `BaseEquip`, `Article`,
  `ConfigValue`, `SystemLanguage` (help texts), `Dafuben`;
- the client (`TApplication.swf`, `abcfile.py classes / dis / xref`): every `*Mall*` / `*Shop*` / `*Exchange*`
  window, its currency field and its buy sender;
- the state tap (`statehook.wallet()`, `bag()`, `potency()`, `latest()`), login of 10-25 18:28 plus updates to
  ~19:45, and the recorded taps of 10-22/23 (`.claude/worktrees/funny-curran-6ee9b5/logs/tap/`);
- `logs/bot.log`, `data/*_state.json`, and the earlier docs (`shops.md`, `gacha.md`, `jinchuriki-battle.md`,
  `ninjas.md`, `power.md`, `enchant.md`, `discord-intel.md`, `vip.md`).

Nothing was sent, clicked or changed in the game. Scratch dumps are in the session scratchpad
(`shops.py`, `itemmall.txt`, `newmall3.txt`, `dis/`). **Unverified** marks what the data doesn't settle.

BP weights used below (measured, `docs/enchant.md`): Speed 0.83, PhysDEF 0.40, Power/HP 0.33, StratDEF 0.19,
PhysATK 0.

---

## 0. Short version

### Top 10 buys (ranked: long-term power per currency, then how soon we can do it)

| # | Buy | Currency (balance 10-25) | Why | Status |
|---|---|---|---|---|
| 1 | **Super Potency Pill** (1 token each), every token | Arena Token (0; 20 a fight day) | 500 potency EXP per token; 2.85M EXP of room (~5,700 pills) | **automated** (`arenashop`, 81 bought 10-25 16:25) |
| 2 | **Epic Recruit Proof** (1 point each) until Pain is covered | Login Points (0; 5 a day) | Pain's 300 Epic is the F2P ninja bottleneck (`docs/ninjas.md`) | **automated** (`loginpoints`) |
| 3 | **Colorful Spar** (100 points each) | Jinchuriki Battle Points (unknown; ~8,600-28,800 a day while a beast is held) | Feeds Enchant: Hinata's Thunder Belt E10 ≈ +4,800 BP for ~56 spar (~85 BP per spar on early levels) | **earned, not spent**: `jbattle` holds beasts but never opens the Mall |
| 4 | **Ninja Stars** (Top Kages): Kazekage Star 1 on Madara, Naruto, Neji (30 souls each) | Kazekage's Soul (110; +10 a day from the free practice) | Each Star 1: +300 PhysATK/StratATK, +150 PhysDEF/StratDEF/Speed, +1,800 HP on that ninja, all battles | not a shop, but free stats: **needs a module** (`CS_NijiaStar_LevelUpReq`, unmapped) |
| 5 | **Super Potency Pill ×10** for 70 Sept Collections | Sept Collections (81) | June Collections (89) already has **no row** in the shop: monthly collections fall out of it, so spend now | one buy; Warlord shop (behind the Mall window); manual or a direct call |
| 6 | **Evil Shard buys**: Super Potency Pill ×10 (10), LV 6 Jade Box (10), Colorful Spar ×10 (12) | Evil Shard (0; ~80 a week once UC runs) | Best rates in the game (1 shard per pill); UC pays shards for fights done, not damage | **blocked**: UC refuses Pajeet's formation (Keshav's call to test) |
| 7 | **Crimson Ring or Gloves** (Crimson Accessories Pack, 18 shards) | Accessories Shards (20; no steady income) | Lv106 accessory, Power 70,000 main stat (Mist Ring: 1,020) | **hold until Lv106** (Pajeet is Lv100) |
| 8 | **Jade of Sage** (200 points) once Colorful Spar is stocked | Jinchuriki Battle Points | Forbidden Jutsu Lab research = HP for the team (EXP per jade unverified) | same Mall step as #3 |
| 9 | **Colorful Spar / Super Potency Pill** (2 points each) | Ninja World War Point (0 now) | Cheapest Colorful Spar in the game | `worldwar` never opens Shop; add a buy step when points arrive |
| 10 | **Read the Tournament Badge balance**, then Jinchuriki Practice Pills (120) or Barrier·Crash Lv100 gear (7,000-30,000) | Ninja Badges (unknown) | Barrier·Crash main stats are ~2.2× Thunder Spirit's (Boots 4,000 Speed vs 1,800) | not read yet; gear swaps are Keshav's call |

Outside the shops, two levers matter as much: **silver → Golden souls via GoldSoul Janken** (section 3; Six
Paths Pain needs ~1,790 more, ~135M silver) and **hoarding coupons for the November Anniversary / Ninja
Treasure** (section 4).

### Automate first

1. **`jbattle` Mall step** (simple; no mapping): after each release, `ProcessorOnMallBuy(null, count, 14107010)`
   through a direct sender, `count = points // 100`, capped by a stock target (section 6). Points come from
   `SC_SummonBattle_Field_Ret.points` (decoder exists).
2. **Ninja Stars module** (needs one look-only mapping pass of the Top Kages / "Shinobi star" window and the
   `CS_NijiaStar_LevelUpReq` layout).
3. **One-off Warlord-shop buy** (Sept Collections → pills): by hand (3 clicks) or a direct call; never through
   a bot click on the Mall window (Recharge button beside it).
4. **`worldwar` Shop step** for NWW points (`CS_KingWar_Buy_Req [u32 template][u32 qty]`, layout from the
   sender; check live).
5. **Ultimate Challenge** only after Keshav decides the formation test (`docs/ninjas.md` section 4).

---

## 1. Currencies and balances (tap, 10-25 ~19:45)

| Currency | Balance | Earned by (bot) | Spent in |
|---|---|---|---|
| Silver | 2,871,070,118 | quiz, mail, fights, claims, events | no shop; upgrades and Janken (section 3) |
| Gold | 303 | – | never |
| Coupons | 5,499 | daily task, events | reserved (section 4) |
| Arena Token 14111405 (bag) | 0 (81 spent 16:25) | `globalarena` 20 fights a day (1 each, win or lose); `globalarenareward` rank chest (10 at rank 201+) | Global Arena shop |
| Login Points (`integral`) | 0 (5 spent 10:09) | sign-in, 5 a day (cap 300) | Check In → Redeem |
| Gacha shop points | 10 (`data/gacha_state.json`) | 1 per scroll drawn | Gacha shop (Common scroll = 10) |
| Jinchuriki Battle Points | **unknown** (no `SC_SummonBattle_Field_Ret` in this load) | `jbattle` holds an empty beast; 100→10 points per 5-minute drop by beast level | Jinchuriki Battle Mall |
| Kazekage's Soul (Top Kages) | 110 (`topkages` log 10:20, "100 -> 110") | `topkages` free practice, +10 a day | Ninja Stars |
| Colorful Soul 14101021 (bag) | 30 | Elite Match daily rank mail, Top Kages tasks | Ninja Stars (see 2.11) |
| Sept / June Collections 14121009 / 14121006 | 81 / 89 | "Level replicas have a chance to produce" | Warlord shop tab 3 (June: no row) |
| Equipment / Accessories Shards 14111419 / 14111420 | 20 / 20 | only Endless Trial first clears (26M-950M BP) and event boxes | Warlord shop tab 5 |
| Evil Shard 14111294 | 0 | UC daily reward (1-5 per fight tier) + weekly rank; **UC blocked** | UC Redemption Shop |
| Ninja Badges (Tournament "Ninja Point") | **unknown** | `tournament`: "each challenge nets you points and Ninja Badges", more on win streaks | Tournament Badge Shop |
| Ninja World War Point 14111337 (bag) | 0 | NWW participation (twice a month; `worldwar` registers) | NWW shop |
| Elite Challenge Orders (tokens) / Top Stones | 0 / 0 (`SC_CrossServerWar_EliteRecRet`) | clearing a whole Elite group; season-end mail | Elite Token / Top Stone exchange |
| Mystic Water (Saint's Road `MyScore`) | – (closed until 1 RI Lv.50) | – | Mystic Shop |
| Souls: generic / Blue / Purple / Golden / Red | 9,167 / 28 / 228 / 372 / 0 | Janken, rewards | Name Hall, Ninja Bond, Tavern |
| Recruit proofs General / Primary / Mid / Adv / Epic | 71 / 87 / 337 / 40 / 30 | Treasure Hunt, Login Points, daily tasks | Name Hall |
| Prestige | 249 (just promoted to Jonin·Secret) | Arena, events | rank promotions (no shop) |

Materials already in stock that the shops also sell: Colorful Spar 660, Spar 273, Fairy 52, Lost Jade 729,
Artifacts Core 385, Badge Refine / Enchant Talisman 262 / 260, Soul Refining Pill 69, S Weapon Enhance Talisman 59,
Vigor 220, King's Stone 114, Socket Jade 3, Samsara Stone 28, Universal Awakening Card 20, Feather Crystal 9.
**Don't buy these unless a module is burning them**; several (Artifacts Core, Lost Jade, Badge talismans)
have no use before reincarnation.

---

## 2. Every non-gold shop

### 2.1 Global Arena shop (Arena Tokens) — automated

Details in `docs/shops.md` section 1. Rows (`TGlobalArenaMall`): Super Potency Pill 1, Kaguya wings shards 12,
Warlord myth 40, Kaguya's Guard 1,200, Global Arena Halo Proof 6,000.
- **Buy:** pills only (`arenashop`).
- **Resolved here:** the Halo's attribute 29 is **Avoid injury rate** (same id as the Gacha star bonus and the
  `Military` rank bonus `[[28,0.02],[29,0.02]]`): the Halo is a permanent +2% Avoid injury rate for 6,000
  tokens (300 days). Still Keshav's call, only after potency is capped.
- **Endless Trial mall** (`TProcessorGlobalbossMall`, table `DafubenMall`, Functions → 大副本 "Endless Trial"):
  Vanguard / Assaulter / Support Badge Box (High Rank) 1,200 each, Ultra Instinct Goku 10,000, Boa Hancock
  12,000. Its window reads the Arena Token as currency (config `WorldMatchMall`; possibly a copy-paste,
  unverified). Not worth tokens next to pills.

### 2.2 Jinchuriki Battle Mall (Points) — earned, not spent

Details in `docs/jinchuriki-battle.md`. 8 rows, 1 item per unit, no limit in the client:

| Item | Points | Use for Pajeet | Verdict |
|---|---|---|---|
| **Colorful Spar** 14107010 | 100 | Enchant (`modules/enchant.py`; any Lv75-134 gear, so it carries over to Lv100/106 gear) | **#1** |
| **Jade of Sage** 14107119 | 200 | Forbidden Jutsu Lab research (jade practice instead of gold) = HP for the team | #2 (EXP per jade unverified) |
| Fairy 14107003 | 600 | Senjutsu training (`myoboku`); 52 held, and Login Points sell one for 1 point | only if `myoboku` runs dry |
| Talent Enchant Stone 14111424 | 2,000 | Ninjutsu Collection (main character): ~50 stones per level for +53 Force/AGI/Chakra, +964 Power (`docs/power.md`) | weak per point (~0.004 BP/point vs ~0.85 for Colorful Spar) |
| Chakra Nature Pack 14111390 | 2,000 | random Dust / Thunder Fang / Earth Spirit / Water Fairy / Fireball (Chakra Nature activation) | unverified need; later |
| Artifacts Core 14111311 | 1,000 | Lost Artifacts Lv11-20 (1 RI) | skip (385 held) |
| Badge Refine Talisman 14111341 | 2,000 | badge refine | skip (262 held) |
| Soul Refining Pill 14100021 | 200 | one free Gold Soul refine of the summoned beast | skip (69 held) |

- **Income:** a held beast drops every 5 minutes: page 1 slot 1 = 1,200 points/h (28,800 a day); page 21-50
  slot 1 = 600/h (14,400). At 14,400 a day that is **144 Colorful Spar a day**.
- **Buy:** `CS_SummonBattle_Buy_Req 25263208 [u32 item template][u32 count]` via
  `TProcessorSummonBattle.ProcessorOnMallBuy(null, count, item)`; reply `SC_SummonBattle_Buy_Ret [i32 err]`.
  The dialog's count is capped at `floor(points/price)` but never below 1: check points first.

### 2.3 Check In → Redeem (Login Points) — automated

`Mall` table, model 1, type [7] (shop of `CS_Mall_Buy`). Rows now that Pajeet is Lv100:

| Points | Item | Lv |
|---|---|---|
| 1 | General / Primary / Mid / Advanced / **Epic** Recruit Proof, Colorful Spar, Fairy | 30-35 |
| 1 | Vigor ×5, Deity, Jade of Soul ×2, Jade of Blood ×2, Jade of Spirit ×2 | **100 (open now)** |
| 5 | Feather Crystal, Super Potency Pill | 5-10 |
| 8 / 10 | Gold / Red Evolution Scroll | 10 |

- **Buy:** keep `loginpoints`' plan (Epic until Pain, then Primary for Gossip Neji, then Epic/Advanced). One
  point = one proof is the best rate for the ninja plan; don't switch to the new Lv100 cells.
- Never Feather Crystals here (5 points; RI1 needs 50 per ninja and they come cheaper later).

### 2.4 Ninja Gacha shop (shop points) — automated

`TDrawNinjaMall`: Common recruit scroll = 10 points, Six path scroll = 50. `gacha` buys Common scrolls
(`docs/gacha.md`). Nothing to change.

### 2.5 "Warlord shop" (exchange shop, `ItemMall`, `TProcessorWindowShop`) — not automated

- **How it opens:** the gold Mall window (`TPressorWindowNewMall`) has a **"Shop" button** (`FBTN_Shop` →
  `FGoToOpenShop` → `TProcessorLobby.ProcessorGotoOpenShop`). The same window has **`FBTN_Recharge`
  (`NavigateToRecharge`, the payment page)** and `FBTN_Refresh` (`C_S_Refrese`, cost unknown). The Christmas
  event opens the same shop.
- **Buy:** `onClickPurchase` → `CS_NewShop_BuyReq 25263184 [u32 ItemMall id][u32 1]`: **quantity fixed at 1,
  no dialog, no currency field**; reply `SC_NewShop_BuyRet [i32 err]`. Info: `SC_NewShop_InfoRet` = `[i16 n] ×
  [u32 id][u32 CanBuyCount][u32 TodayCanBuyCount]`. The row list itself is the client's `ItemMall` table (all
  rows, grouped by tab = `Tpye`).
- **Tabs (373 rows):**

| Tab | Currency → goods | For Pajeet |
|---|---|---|
| 1 | Halloween Card → Halo Proof (60), Perfect Fruit / Update Stones / Jade Crystal ×2 (1). **Warlord shards ×20 → one Lv106 Warlord gear or accessory piece** (16 pieces); 1 shard → Warlord myth ×15 | 0 cards, 0 Warlord shards (only Endless Trial first clears, SVIP and level-gift packs give them) |
| 2 | ninja badges → Badge Shards (3 or 25); Badge Shards 50-55 → Badge Box (High Rank) | 0 |
| 3 | **Collections**: July / Sept Collections → Rare EXP Book 12, Legendary EXP Book 30, Artifacts Core ×10 = 10, **Super Potency Pill ×10 = 70**, Jade Crystal ×10 = 100, King's Stone ×10 = 150, a ninja = 830 (Hyuga Hizashi); 2 older → 1 newer (May → July → Sept) | **Sept 81, June 89**. June has no row at all |
| 4 | Warlord shards → Update Stones ×16, King's Stone ×16, Lost Jade ×25 …; VIP Shards → VIP4/5/6 packs; **Sakura Points** → 61 ninjas (700-21,000), materials (Artifacts Core 6, Talent Enchant Stone 70, King's Stone 70 …), summons | 0 Sakura (Discord: Snowflake Points replaced them this season; no Snowflake Point item in this client DB, unverified) |
| 5 | Alien fragments → Super Potency Pill ×100 (4,000) …; **Equipment Shards / Accessories Shards → "choose one piece" packs** of Lv106 sets: Darkmantle 25 … Crimson 32, Pain 54, Yaksa 58, Vylon 59, Infernity 59 (equipment); Crimson 18, Deathbone 23 … Pain 51, Yaksa 55, Vylon 57, Infernity 57 (accessories) | **Equipment 20, Accessories 20** |

- **What the Lv106 sets are worth** (`BaseEquip` main value; all have 6 holes):

| Piece | Thunder Spirit (Lv90, now) | Barrier·Crash (Lv98) | Crimson (Lv106) | Pain / Yaksa / Vylon (Lv106) |
|---|---|---|---|---|
| Boots (Speed) | 1,800 | 4,000 | 14,000 | 64,000-68,500 |
| Belt (Power) | 4,500 | 8,800 | 150,000 | 640,000-685,000 |
| Ring / Gloves (Power) | Mist 1,020 | – | **70,000** | 565,000-595,000 |

- **Buys:**
  1. **Now:** 70 Sept Collections → **Super Potency Pill ×10** (row 14300434). The other Sept rows are worse:
     Jade Crystal and King's Stone only feed King's Jade (1,000-2,000 gold to create, `docs/power.md`).
     The 11 left buy nothing worth it (Artifacts Core ×10 = 10 is RI-only; 385 held).
  2. **At Lv106:** 18 Accessories Shards → **Crimson Accessories Pack** (row 14500041), pick the Ring or the
     Gloves (Power 70,000) for the main tank. Equipment Shards (20) buy nothing until 25: hold.
  3. Pain / Yaksa / Vylon / Infernity packs (51-59 shards) are the sets Discord recommends, but there is **no
     shard income** at Pajeet's power (Endless Trial 1-10 needs 38M BP; Pajeet ~670k): not a plan.
- **Unverified:** whether the wearer's level (ninjas are Lv92-95) or the main level gates Lv98/Lv106 gear;
  whether June Collections have a server-side use.

### 2.6 Ultimate Challenge Redemption Shop (Evil Shards) — blocked

`TChallengeMall` (`TUIChallengeMall`), 96 rows. Page 1 has no buy limit (`Times` 0):

| Shards | Goods | Rate |
|---|---|---|
| 10 | **Super Potency Pill ×10** | 1 shard per pill (= Arena Token rate) |
| 10 | **LV 6 Jade Box** | one random Lv6 jade (= 32 Lv1 jades) |
| 12 | Colorful Spar ×10 | 1.2 shards per spar |
| 10 | Colorful Soul ×25 | Ninja Stars |
| 12 | Socket Jade ×5 | extra sockets (not short today, `docs/power.md`) |
| 12 / 10 / 10 / 10 / 12 | Fairy ×20 / Jinchuriki Promotion Pill ×25 / Leap Rune Stone ×50 / Vigor ×100 / Bloodline: Magnetism ×2 | |

Page 2: Lv106 gear and accessories (Crimson 450-550, Frostfire / Darkmantle 650, Oblivion 1,600, Bloodfang 1,900,
Ashura / Heroism 2,000, once each for the last two). Page 3: 21 new-class ninjas, once each, 1,500-3,300
(`docs/ninjas.md` section 4).
- **Income** (`ChallengeDailyReward`, `ChallengeWeekReward`): 3 free fights → 1-5 shards each (~9 a day) +
  weekly damage rank 20 (rank 1,001-2,000) to 200. About 80 a week.
- **Blocked:** the server refuses a formation without "Recommended Ninjas" (`docs/feature-sweep.md`). The daily
  reward counts fights, not damage, so a passing formation is enough. Keshav's call.
- **Plan once open:** pills and LV6 Jade Boxes (the jades module inlays them; `bag` skips "jade" items today,
  so jade boxes need an open step), then Colorful Spar. A 1,500-shard ninja is ~4 months of shards.

### 2.7 Tournament Badge Shop (Ninja Badges; `PvpMall`, `TProcessorWindowNinjaPointMall`) — not read

- **Correction:** `docs/shops.md` calls `TPvpMall` the "Top Kages Ninja Point Mall". It belongs to
  **Tournament** (`TProcessorTopTeam`; unlock config 60130042 "Tournament"): "Each challenge nets you points and
  Ninja Badges … The higher the win streak, the more Ninja Badges" (help 70280001). The window calls them
  `TopTeamData.NinjaPoint`.
- **Rows:** EXP scrolls 1-48; Socket Jade 3,000; **Jinchuriki Practice Pill 120** (Six Paths Arcanum practice,
  team-wide stats; `sixpaths` practises with pills only); Green / Blue / Purple / Gold Evolution Scroll
  180 / 360 / 960 / 1,800; S Weapon Enhance Talisman 1,000; Super Potency Pill 1,000; **Moon·Crash (Lv78),
  Barrier·Crash (Lv98), Wraith·Crash (Lv118) "Classic" sets**: Barrier·Crash weapons 26,000, Headband / Armor /
  Coat 7,000, Belt 16,000, Boots 30,000 (145,000 for the set); Sai 24,000; White Coat Cursed Sasuke 60,000.
- **Balance unknown:** `SC_TopTeam_LoadPointShopInfo_Ret` = `[u32 NinjaPoint]` arrives only when the shop opens
  (`CS_TopTeam_LoadPointShopInfo_Req`, empty, read-only). The 20 `SC_TopTeam_BattleReward_Ret` of 10-22 were
  byte-identical (`… 0x0f, 0x03, 0x0f, 0x5f83 …`), so the per-match badge count can't be read from them.
- **Buy:** `ProcessorOnMallBuy` → `CS_TopTeam_Charge_Req 25242896 [u32 template][u32 qty]` (same write order as
  the Global Arena sender; check live); reply `SC_TopTeam_Charge_Ret [u32 err]` and a new NinjaPoint.
- **Trap:** the window has a **Recharge button** (`RechargeOnClick` → `NavigateToRecharge`).
- **Plan:** read the balance once. Jinchuriki Practice Pills are the obvious steady buy. Barrier·Crash pieces
  are 2.2× Thunder Spirit (and enchant coefficient 4.72 vs 2.4), but swapping gear drops the fortify and enchant
  already put into Thunder pieces and changes the set bonus: **Keshav's call**, like `makeequip`.

### 2.8 Ninja World War shop (NWW Points; `KingBattleMall`, `TProcessorKingwarMall`)

- Currency: bag item **Ninja World War Point 14111337** (config 91800009). Pajeet holds 0; NWW runs twice a
  month and pays participants by mail (how many points per war is unverified).
- Rows: Super Potency Pill **2**, Colorful Spar **2**, S Weapon Enhance Talisman 2, Recruit Proof (RI) 2,
  Badge Box (Low Rank) 60, Jehad 1-RI gear 120 per piece.
- **Buy:** `TProcessorKingWar.ProcessorOnMallBuy` → `CS_KingWar_Buy_Req 25263123 [u32 template][u32 qty]`;
  reply `SC_KingWar_Buy_Ret`. `worldwar` lists "Shop" as never pressed.
- **Plan:** whenever the bag shows NWW points: Colorful Spar first (the cheapest in the game), then pills. RI
  proofs only after reincarnation.

### 2.9 Elite Match exchanges (Challenge Orders, Top Stones)

- **Token Exchange** (`TProcessorWindowTokenExchange`, table `GSPVP_CreditExchange`, priced in Challenge
  Orders = `EliteRecRet.tokens`): Epic EXP Scroll 8, Lv.10 Silver Card 8, Lv.1 Purple Ninja Soul Chest 15,
  **Lv.1 Golden Ninja Soul Chest 35**, Top Stone Chest 50 (= 10 Top Stones).
- **Top Stone Exchange** (`TProcessorWindowSoulExchange`, `GSPVP_GemExchange`, priced in Top Stones =
  `EliteRecRet.orange_souls`): 2nd Mizukage 3,000 / 3rd Raikage 5,000 / 2nd Tsuchikage 5,000 (old-class, skip
  per `docs/ninjas.md`), **tier-8 S.Wpn** (Rainbow Blade / Magic Mirror / Feather Fan / Rose Gourd, base 1,650,
  `docs/swpn.md`) **800**, Super Potency Box 40, Supreme Potency Box 200 (box contents server-side).
- **Income:** Challenge Orders come from **clearing a whole group** and season-end mail by rank; Pajeet has 0 and
  loses most fights (group rank 20, 272 points). The daily toast `elite` buys is the silver Plum Wine
  (`GSPVP_DailyAward` quality 1: 10,000 silver → reward type 5 ×500 + 1 Large EXP Scroll); the help's "30 Top
  Stones" toast doesn't match the table (unverified). The 100/500-gold toasts: never.
- **Plan:** Golden Ninja Soul Chests (Six Paths Pain) or Top Stone Chests while orders trickle in; the tier-8
  S.Wpn (800) is the long-term target (Pajeet's best are tier 4-5). Buy request: `CS_CrossServerWar_
  EliteExchangeReq` (layout unmapped).

### 2.10 Saint's Road Mystic Shop (Mystic Water) — after reincarnation

`docs/shops.md` section 2 has the full list and packets. One correction to its buy order:
- **Colorful Soul is not a Name Hall soul.** Name Hall advances price souls as reward type 7 counters (Blue 3,
  Purple 4, Golden 5: `TChangeHero.AskNeed`), while Colorful Soul 14101021 belongs to Top Kages: config
  60260020 converts 10 Kage's Soul items into 1 Colorful Soul ("soul type 8"), and `SevenHeroLittleStar`
  prices the last three Kages' stars in "Colorful Soul … can replace any soul". Whether the Name Hall also
  accepts it is unverified; until a live check, rank it as a Ninja Star currency (below the pills and Socket
  Jade).

### 2.11 Top Kages Ninja Stars (Kage's Soul) — free stats, not automated

Not a shop, but the cheapest permanent stats on the account.
- Help 70170036: "spend Kage's Soul points to activate Ninja Star and get attribute bonus … effective to all
  battles"; each ninja has its own stars; refunded when a ninja is dismissed or advanced (so Name Hall
  advances lose nothing).
- **State** (`SC_NijiaStar_NijiaStarUpdate`, login): 8 heroes × 10 Kage slots. **Pajeet has Kazekage Star 2**
  (82300002); Madara, Naruto, Neji, Warm Hinata and the bench have Kazekage at 0; every other Kage slot is −1
  (presumably locked until that Kage is beaten: `topkages` is stuck on the Mizukage, the second Kage).
- **Kazekage stars** (`SevenHeroLittleStar`), cost in Kazekage's Soul → bonus on that ninja:

| Star | Souls | PhysATK / StratATK | PhysDEF / StratDEF | HP | Speed |
|---|---|---|---|---|---|
| 1 | 30 | 300 | 150 | 1,800 | 150 |
| 2 | 60 | 450 | 225 | 2,700 | 225 |
| 3 | 120 | 600 | 300 | 3,600 | 300 |
| 4 | 240 | 800 | 400 | 4,800 | 400 |
| 5 | 450 | 1,000 | 500 | 6,000 | 500 |

  Whether a star's row is its own increment or the running total is unverified (star 6 repeats star 5).
- **Plan:** with 110 souls: Star 1 on Madara, Naruto and Neji (90). At the measured weights one Star 1 is
  ~125 (Speed) + 60 (PhysDEF) + 30 (StratDEF) ≈ 215 BP plus the +1,800 HP and +300 StratATK (weights not
  measured). Then Star 1 on Warm Hinata, then Star 2s, at +10 souls a day. Colorful Soul (30 held) presumably
  fills any Kage's soul (unverified).
- **Request:** `CS_NijiaStar_LevelUpReq 25245954` (layout unmapped); the star window also has "Star Exchange"
  (free swap, `CS_SevenKing_ExchangeReq`). `topkages` lists NinjaStars as never pressed: a mapping pass first,
  and a check that no cost dialog appears.

### 2.12 Tavern and Name Hall (souls, proofs)

Covered in `docs/ninjas.md`: proofs and souls go to Gossip Neji, Nine-Tail Naruto, Pain → Six Paths Pain,
Itachi. The Tavern's own ninjas are old-class (skip). Soul exchange is one way (5:1 upward). The silver side is
section 3.

### 2.13 Small or closed shops (checked, nothing to do now)

| Shop | Currency | Why not |
|---|---|---|
| Spiritual Beast "Mystery Shop" (`TProcessorWindowMysteryShop`, config 60109017) | 13 Soul Refining Pills → 1 Soul Stone | **Never**: a Soul Refining Pill is a free Gold Soul refine; a Soul Stone is 50 beast EXP |
| Summon (TongLing) mall (`BB_Mall`) | Tier 1 / Tier 2 Ability Fragments → Lv4/Lv5 beast abilities (12-24 fragments) | 0 fragments held |
| Summon evolution shop (`BB_EvoShop`, `CS_TongLingDianBuy_Rep`) | evolution points | unmapped; low |
| Collections Fragments exchange (`TUIIllustratedChapterExchange`, `CS_Illustrated_ExchangeReq`) | duplicate sets / accessories → Collections Fragments (team-wide collection levels, up to 500%) | the alternative to `sellstale` selling duplicates: Keshav's call (`docs/power.md` "Collections vs Potency") |
| Jinchuriki Awakening dust (`C2S_Awaken_Exchange_Idolum_Info`) | Piece Dust 50/100/500 → Exploration Card | free; worth adding to `awaken` (one card = one free explore) |
| Bloodline exchange (`FollowBloodBoundExchange`), Lost Artifacts | – | 1 RI |
| GC League mall (`GlobalBattleMall`, Ninja Soul 14111369) | – | needs 3 RI ("4000") |
| Halloween / Wheel of Fate (diamonds) / Egg Smash (candies) / Snowflake shops | event currencies | event-only; check each event window when it runs |
| 1v1 Arena, Guild (Clan), Crusade, Lost Tower, Yggdrasil, Ninja Training, Master&Slave | – | no shop in the client (Guild feats only feed Guild Camp attributes, locked until camp Lv10) |

---

## 3. Silver: what 2.87 billion can buy

**No shop sells for silver.** `NewMall` has no silver row (204 gold-or-coupon, 148 gold-only), `Mall` model 2 is
gold, and "Daily Silver redemption" is gold → silver (`BuyMoney`). Silver's value is in what it feeds:

| Sink | Price | What it buys long-term | Status |
|---|---|---|---|
| **GoldSoul Janken** (Tavern page 5) | ~75k silver per Golden soul (38 recorded games) | Golden souls: Six Paths Pain 2,160 (have 372 → ~1,790 short ≈ 135M), Illusion God Itachi 1,440 (≈ 108M) | `janken` plays 10 a day by choice: **raising the daily count is the cheapest big lever** (Keshav's call) |
| Chakra Practice | 100k each | S.Ability stars | ~20 a day (Keshav 10-25) |
| Forbidden Jutsu Lab Basic Research | 100k × 5 a day | team HP | `jutsulab` |
| Awakening Seal rounds 1-10 | 200k → 1.1M | awakening pieces | `awaken` (5 rounds) |
| Summon Boost | 150k each | Force / Chakra / Speed / HP for the team | Keshav's call (`docs/power.md` #8) |
| Spiritual Beast Practice | 480k at Lv4 | re-rolls beast stats | Keshav's call (#9) |
| Seek Truth | 600k per feed, 100 a day | unverified stats | Keshav's call (#10) |
| Elite toast (Plum Wine), Treasure Hunt refresh, guild donation | 10k each / allowance | small | automated |

Purple and Blue Janken need VIP1, so Naruto's 72 Purple and Neji's 72 Blue have no silver route at VIP0
(`docs/ninjas.md`).

---

## 4. Coupon shops (reserved; what would be worth it)

Coupons: 5,499. Rule today: only the Daily Task "Double Reward". Discord's F2P advice is to hoard for the
**Anniversary** (~09-13 Nov, coupon tab 540-27,000 per item, "Purchase times 5") and **Ninja Treasure** (VIP3
required; ~80 coupons per point; Infernity gear in November, Infernity accessories in December).

**The trap in every coupon shop:** `NewMall` currency 3 means **gold or coupons**; the buy popup counts
`CreditGold + CreditGiftCertificate`, and Ninja Treasure "uses coupons first, gold if you don't have coupons".
A coupon buy can silently spend gold. Any coupon module must cap the quantity at the coupons alone and check
gold before and after.

If Keshav opens a coupon budget, the rows worth it (`NewMall`, prices in coupons; tab 6 is a sale tab whose rows
come and go, limits `[1,1]`):

| Row | Price | Why |
|---|---|---|
| Colorful Soul*10 ×5 | 400 | 50 Colorful Souls for Ninja Stars |
| Top Stone*10 ×5 / ×10 | 400 / 750 | Elite Top Stones toward the tier-8 S.Wpn (800 stones ≈ 6,000 coupons) |
| LV 6 Jade Box | 280-320 | one Lv6 jade (UC sells it for 10 shards) |
| Universal Awakening Card | 100 | Six Paths Pain's awakening needs 30 (20 held) |
| General Recruit Proof ×20 | 1,400 (70 each) | Pain / Six Paths Pain |
| Feather Crystal ×20 | 400 | reincarnation (50 per ninja; later) |
| Socket Jade ×5 | 650 | sockets, when they become short |

Poor value: Super Potency Pills (75-80 coupons each vs 1 Arena Token), Vitality ×100 (500), EXP books, prestige
and S.Ability chests, Mall jades. Tabs 4 and 5 (Kaguya Power / VIP daily packs) are locked at VIP0.

---

## 5. Buy plan by currency

| Currency | Priority order | Save for | Never |
|---|---|---|---|
| Arena Token | Super Potency Pill, all | – (Halo only after potency cap, Keshav's call) | Warlord myth, Kaguya wings/Guard, Endless Trial badge boxes |
| Login Points | Epic proofs → Primary → Epic → Advanced (`loginpoints`) | – | Feather Crystals, Lv100 cells while proofs are short |
| Gacha points | Common scroll | – | Six path scroll unless its tab is open |
| JB Points | Colorful Spar (to a stock target) → Jade of Sage → Fairy (if short) → Talent Enchant Stone | – | Artifacts Core, Badge Refine Talisman, Soul Refining Pill (stocked) |
| Sept Collections | Super Potency Pill ×10 (70) now | – | Jade Crystal, King's Stone (King's Jade is gold-gated) |
| Accessories / Equipment Shards | Crimson Ring or Gloves at Lv106 (18) | Equipment Shards until 25+ | – |
| Kazekage's Soul / Colorful Soul | Kazekage Star 1 on each fielded ninja, then Star 2 | – | – |
| Evil Shard (when UC opens) | Pills ×10, LV6 Jade Box, Colorful Spar ×10 | a UC ninja only on Keshav's say | – |
| Ninja Badges | Jinchuriki Practice Pill | Barrier·Crash pieces (Keshav's gear call) | EXP scrolls, Sai / White Coat Sasuke (old-class) |
| NWW Points | Colorful Spar → Super Potency Pill | RI proofs after RI | Jehad RI gear before RI |
| Challenge Orders / Top Stones | Golden Ninja Soul Chest / Top Stone Chest | tier-8 S.Wpn (800 Top Stones) | Top Stone Kages (old-class) |
| Mystic Water (after RI) | `docs/shops.md` order, with Colorful Soul moved down | Warlord / Saint's Lv106 pieces | Saint's Water (45M EXP), King's Stone |
| Silver | more GoldSoul Janken (Golden souls) | – | gold Janken buttons |
| Coupons | Daily Task Double Reward only | Anniversary, Ninja Treasure (VIP3) | any gold-or-coupon row without a coupon-only cap |

**Colorful Spar stock target** (for the JB / NWW buys): `enchant.md` says keep ~575 for the Thunder Belts and
Boots to come; with 660 held, buy to keep ~1,000 and send the rest of the points to Jade of Sage. Revisit when
gear changes (Colorful Spar works on every Lv75-134 piece, so it carries over to Lv98/106 gear).

---

## 6. Automation status, mapping needs, traps

| Shop | Automated? | What a module needs | Traps |
|---|---|---|---|
| Global Arena | **yes** (`arenashop`) | – | typed quantity isn't capped by the client; scene days 2-13 / 17-28 only |
| Login Points | **yes** (`loginpoints`) | – | point cap 300 stops sign-in |
| Gacha shop | **yes** (`gacha`) | – | the Mall's 150-gold scroll |
| Jinchuriki Battle Mall | no | **simple**: a direct sender `ProcessorOnMallBuy(null, count, template)` on `TProcessorSummonBattle` (allowlist 14107010, 14107119), `count = min(points // price, stock gap)`, confirm `SC_SummonBattle_Buy_Ret` err 0 and points down by price × count in the next `Field_Ret`; window built once per load (`docs/jinchuriki-battle.md` section 7) | count never below 1 in the dialog; never "Snatch" |
| Warlord shop | no | one-off now: by hand (Mall → Shop → tab 3 → pills row → Purchase), or a direct call of `TProcessorLobby.ProcessorGotoOpenShop` + `PacketPerform_CS_NewShop_Buy(14300434)`; allowlist of ItemMall ids | reached through the **gold Mall window** (Recharge + Refresh buttons beside "Shop"); **Purchase buys at once, no dialog** |
| Top Kages Ninja Stars | no | **mapping**: the star window, `CS_NijiaStar_LevelUpReq` layout, `SC_NijiaStar_LevelUpRet`; decoder for `SC_NijiaStar_NijiaStarUpdate` (`[u16 n] × [u32 hero][10 × i32 star]`, read above) | "Mystical Shadow" and anything priced in gold (topkages' never list) |
| NWW shop | no | add a Shop step to `worldwar`: open Shop, `CS_KingWar_Buy_Req [template][qty]` for 14107010 / 14107022 with the bag's 14111337 count | betting, Enter, formation commits |
| Tournament Badge Shop | no | first a read: `CS_TopTeam_LoadPointShopInfo_Req` → NinjaPoint; then `CS_TopTeam_Charge_Req [template][qty]` for Jinchuriki Practice Pills | **Recharge button in the window** |
| UC shop | no | UC itself first (formation); then `CS_Challenge_CommonReq` buy (layout unmapped) | the "+" buys fights for 200 gold |
| Elite exchanges | no | `CS_CrossServerWar_EliteExchangeReq` layout; Pajeet has no orders yet | gold toasts (100 / 500), "+" challenges |
| Mystic Shop | no | after RI (`docs/shops.md`) | trial "+" (gold/coupons, don't-remind box), type 4 = 45M EXP |
| Awaken dust → cards | no | `C2S_Awaken_Exchange_Idolum_Info [u32 1]` inside `awaken` | – |

Rules every shop module should share (as in `docs/shops.md` section 3): one allowlisted sender per shop through
`direct.py`; quantity from server balances, never typed; gold **and coupons** read before and after every buy
(`bot.py` only exits on a gold drop); any mismatch writes a `data/<shop>_stopped` file and notifies.

---

## 7. To verify live

- **Jinchuriki Battle Points** balance and real daily yield (first `SC_SummonBattle_Field_Ret` after a release).
- **Tournament Ninja Badge** balance and badges per match (one look at the Badge Shop).
- Whether Lv98 / Lv106 gear is gated by the wearer's level or the main level.
- Whether the Name Hall accepts Colorful Soul; whether Ninja Star rows are increments or totals; the Ninja
  Star request layout and that it costs nothing but souls.
- Whether June Collections have any server-side use; when the Sept rows leave the shop.
- NWW points per war; Elite toast reward type 5 (prestige or Top Stones?); Super / Supreme Potency Box contents.
- Which currency the Endless Trial mall really takes (the client reads the Arena Token config).
- Snowflake Points: item and shop (Discord says they replaced Sakura Points; not in this client DB).
