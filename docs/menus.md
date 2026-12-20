# Menu catalog (mapped 2026-10-20 on Lv93 "Pajeet", server ID 527)

Screenshots of every window are in `shots/map/<name>/` (local only, not in git): 317 screens, including
158 inner tabs/sub-pages of 60 windows (`tab-*.png`), mapped 2026-10-20.
Keshav is and will stay **free-to-play**: the bot never spends gold or real money.
Silver and coupons are fine to spend where noted.

**Verdicts:**
- **AUTO**: a free daily or timed claim, or a fight. Fully automatable.
- **AUTO-SILVER**: automatable, and spends silver or materials, never gold.
- **MANUAL**: needs judgement; the bot leaves it to you.
- **PAID**: only does something with gold or top-up. The bot never touches it.

## Totals

| Verdict | Count |
|---|---|
| AUTO | 47 |
| AUTO-SILVER | 15 |
| MANUAL | 7 |
| PAID (skip) | 19 |
| **Actionable menus** | **88** |

The other 7 are just navigation or info (Functions, More Events, Discord, Rank, VIP Info, the training guide, an ended event).

So **62 of 88 actionable menus (70%) can be automated away**. All 19 paid ones are skipped for F2P,
and the 7 manual ones (team, formation, guild choice and so on) stay yours.

## Top row

| Menu | What it is | Verdict |
|---|---|---|
| Functions | Panel of 33 more menus (below) | n/a |
| Arena | 1v1 ladder; challenges plus a rank chest | AUTO |
| Realm | Elemental realm stages; vitality; S weapons | AUTO |
| Check In | Daily sign-in, Redeem points, Cumulative rewards | AUTO |
| Treasure Map | Treasure hunts (opens over the world map) | AUTO |
| Ninja Club | Recruit/upgrade ninjas with souls | AUTO-SILVER (souls) |
| Mall | Gold shop | PAID |
| Daily Task | 10 tasks a day, bonus points, Double Rewards, Receive | AUTO |
| Activity | Clan beast battles 12:59-13:30, Konoha Conquest/Defense, Rebels' Attack (server time) | AUTO (scheduled) |

## Functions panel

| Menu | What it is | Verdict |
|---|---|---|
| Road to Hokage (Hokage Path) | Growth Path tiers (level-up task rewards) + Daily Course | AUTO |
| Master/Slave Contract | Catch, Rescue, Interact; daily counts in Hokage Path | AUTO |
| Top Kages | Kage challenges, Practice/Auto | AUTO |
| Elite Match | Seasonal PvP; registration + join | AUTO (scheduled) |
| Mount Myoboku | Challenge Colossus / Senjutsu practice | AUTO |
| Lost Tower | Daily explores (Lv-gated towers) | AUTO |
| Daily Benefit | Free Retrieve All, Daily reward (free tier), Supreme Retrieve (gold) | AUTO (free parts only) |
| Ninja Clash | Rank rewards sent by mail | AUTO (via Mail) |
| Ramen Shop | Free Attempt cooking (10/day) and receiving | AUTO |
| Strongest Guild | Guild ranking | MANUAL |
| Ninja Crusade | Co-op boss runs: Quick Join, 10 battles a day | AUTO |
| Occult Techniques | Elemental spirits; activate with material | AUTO-SILVER |
| Tournament | 12:30-12:59 and 20:30-20:59; 20 attempts | AUTO (scheduled) |
| Help (Sakura's Tutorial) | Rec / Class / **Q&A level quiz (pays silver)** | AUTO (quiz) |
| Trials | Genin/Akatsuki/Kage/Warlord trials; Auto-Battle, Reset | AUTO |
| Ninja Bond | Team bonds | MANUAL |
| Ninja Hotel | Park ninjas | MANUAL |
| Eight Gates | Open gates with Vigor | AUTO-SILVER (vigor) |
| Yggdrasil | Idle EXP tree + Doll adventure | AUTO |
| Ultimate Challenge | Weekly boss damage, 3 challenges; daily/rank reward | AUTO |
| Collections | Set bonuses; Exchange/Upgrade | AUTO-SILVER |
| Ninja World War | Monthly event; Register / Enter / Shop | AUTO (scheduled) |
| Badge | Equip/Upgrade/Refine badges | AUTO-SILVER |
| Invitation | Lv120+ invite codes (pays on invitees' top-up) | MANUAL |
| Chakra Nature | Activate natures / Chakra Practice | AUTO-SILVER |
| Clan Badge | Upgrade with clan badge stones | AUTO-SILVER |
| Global Arena | Cross-server arena; 20 challenge chances, Receive chest | AUTO |
| Jinchuriki Battle | PvP territory map: hold an empty tailed beast for Points (20/40/60 Vitality for 8/16/24 h); docs/jinchuriki-battle.md | AUTO (modules/jbattle.py) |
| Ninjutsu Collection | Upgrade with talent enchant stones | AUTO-SILVER |
| Ninja Training | 10 stages, weekly reset; Challenge, special + victory rewards | AUTO |
| Endless Trial | Chounin Trial / Rank / Six Path Trial | AUTO |
| Ninja Gacha | Draws cost Common recruit scrolls (not gold); activate / ascend cards; docs/gacha.md | AUTO (modules/gacha.py) |
| Master Slave (global) | Cross-server catch / Save Your Buddy | AUTO |

## Event row (dates seen 2026-10-20; events rotate, new ones replace expired ones)

| Menu | Ends | Verdict |
|---|---|---|
| More Events | Panel of 19 events (below) | n/a |
| Momentary Sakura | Top-up rebates | PAID |
| Recharge Rebates / 1st Top-Up / Recharge | Top-up | PAID |
| Cornucopia | 10/29; needs Super Pack purchases | PAID |
| Black Friday | 10/24; every 400 gold recharged | PAID |
| Cat's Giveback | 10/24; **Daily Login Reward is free**, the rest is top-up | AUTO (login reward) |
| Ninja Growth | Level reward chests (normal rewards free) | AUTO |
| Collect Pack | 7 Days Pack + Merge Pack popup | AUTO |
| Gift Code (CDKey Rewards) | Enter a code | AUTO (codes module) |
| Discord | Opens Discord | n/a |
| Online Pack (timer at top) | Countdown chest, claim each tier | AUTO |
| Kaguya Power | 500-gold 30-day pass | PAID |
| Daily Events | Shortcut to Hokage Path Daily Course | AUTO |
| Rank | Naruto Rank leaderboards | n/a |
| Main Level (Jiraiya) | Level rewards: normal free, recharge rewards paid | AUTO (normal) |
| Reach Lv.90 tracker | Shortcut to Hokage Path | AUTO |
| Main Ninja Level | Same as Main Level | AUTO |
| 7-Tails / Summon | Boost the summon (Boost / Bulk / Adv / Rapid boost items) | AUTO-SILVER |
| VIP Info | VIP privileges; daily VIP reward (VIP0: nothing) | n/a |
| Wealth (SVIP) | SVIP1 "Claimable Daily" rewards | AUTO |
| Upgrade (Ninja Training guide) | Links: Become Stronger / Earn Money / Level Upgrade; Bar | n/a |

### More Events panel

**Event types (10-30):** each window's load reply names its type (`SC_<Type>_LoadInfoRet`, first u32 =
the TYPE_NewActiveList id the server lists open at login; `experiments/event_sweep.py` records it):
FrogWallet 2, Feedback 13 (VIPFreeBuy), Juubi's Present 19 (RechargeExchange), Weapon Guide 20
(OrangeEquipment), Flash Sale 22 (Discount), Giveaways 23 (RechargeGive), Daily Bargain 30
(EverydaySale), VIP Benefits 31 (VipTreasure), Gold Change 39 (FortuneCat), Treasure Pagoda 41
(TowerLottery), Recharge Rebates 43 (SingleTopUp), Konoha Izakaya 44 (MuYeJuJiuWu), Valued Buy 46
(OneWorthThousand), 1st Top-Up 49, Top-up Everyday 53 (DailyRecharge), Ancient Treasure 61, Money
Tree 63 (GoldTree), Five Kages 77 (WanSheng2), Cat's Giveback 79 (CatWomen), Witch's Trial 80
(WitchProving, missing from the client's table). `data/events_known.json` holds the verdicts;
`modules/eventwatch.py` flags any open type not in it.
**11-04 rotation:** VIP Pack 3, Tsunade's Dice 4 (free guesses: not automated yet), Group Buying 17, Ninja's Gift 35 (ActivityA), Be Quick 36 (ActivityB), Blackmarket 37, Cornucopia 62, Cute Ninja Fund 78, Anniversary 85 (Double11Mall). Happy Scratch 28 and Gold Ferris Wheel 55 returned and freebies picked them up by itself.

**Swept again 10-30 (`experiments/event_sweep.py`, read-only; the panel had rotated):** FrogWallet
(ended; lucky cats need a 5,000-gold top-up), Feedback (VIP), Juubi's Present (cumulative top-up),
Flash Sale (gold/coupon shop), Giveaways (daily gold spending), Konoha Izakaya (gold/coupons into
cooking points), Valued Buy (even its free gift needs a top-up), Daily Bargain (free item needs an
80-gold top-up), Top-up Everyday, Treasure Pagoda (50 gold a draw), Money Tree (waterings from
top-ups / spending) and VIP Benefits are all PAID; **Weapon Guide ("Redeem Rare Orange Set", to
11/8) gives 3 free Treasure House draws a day: `modules/weaponguide.py`**. Top row: Witch's Trial and
Five Kages (500-gold top-up per free draw, 38,000-gold lotus) are PAID.

**Five Kages (10/30-11/3) checked in depth 10-30** (client `TProcessorWanSheng2`; the server's
`SC_WanSheng2_LoadInfoRet` = [u32 77][u32 0][begin][end][i16 n x (u32 len + UTF-8)] then u32
ShopExchangePoint (Kage Spirit), RankPoint, CurMyRank, Score (Energy Scrolls), ScorePrice, TenPrice,
CurBoss, MaxHP, CurHP, LimitTimes, EggPrice, CoinCost, GoldCost, TotalRechargeGold, TotalConsumeGold,
then ConsumeBox, RechargeBox list, SweetList, BossList, shop): every attack costs 1 Energy Scroll
(10 Attacks = 10), and scrolls come only from gold: Daily Egg Smash = 200 gold an egg (cost type 0
= SWEET_TYPE_GOLD, behind the client's gold confirmation; 20 a day), a missing scroll = 100 gold,
top-up rewards = 2 scrolls per 1,000 gold. We hold 0 (item 14126444 "Energy Scroll", none in the
bag). The only non-gold button is Silver Refresh (500,000 silver), which only swaps the boss.
Kills give Kage Spirit for the Kage Shop. So: PAID for F2P. Keshav 10-30 asked for a watcher anyway:
`modules/fivekages.py` looks twice a day and acts only on what is free (statehook nwKage refuses any
attack the scrolls don't cover, the case where the same packet would buy a scroll with gold). Giveaways, Money Tree and
Witch's Trial close with round X variants (`tpl/close_x_round3-5`).

| Event | Ends | Verdict |
|---|---|---|
| Treasure (Ninja Treasure) | 4 days left | AUTO if free draws exist, else PAID |
| FrogWallet (Lucky Cat) | ended | PAID |
| Feedback (VIP Great Feedback) | 40 days | PAID |
| Juubi's Present | 10/24 | PAID |
| Flash Sale (Konoha Discount Shop) | 22h | PAID (gold/coupon shop) |
| Giveaways | 10/24; spend gold | PAID |
| Happy Scratch | 10/24; **free 50 scratch points a day** | AUTO |
| Be Quick | 10/24; spend gold for points | PAID |
| Konoha Izakaya | ended | n/a |
| Valued Buy (Top-Up Offer) | 10/24 | PAID |
| Daily Bargain | 11/3; "Get it for free!" once a day | AUTO (if it stays free) |
| Top-up Everyday | top-up | PAID |
| Gold Ferris Wheel | 10/24; **free Coupon Spin** | AUTO |
| Konoha Bank | funds | PAID |
| Progenitor of the World | bloodline top-up | PAID |
| Ancient Treasure | 11/8; **daily check-in** | AUTO |
| Wheel of Fate | 10/24; **3 free chances + daily quests** | AUTO |
| Smash Egg | 10/24; **free egg every 12 h** | AUTO |
| Stamp Spree | 10/29; **daily check-in** + Super Fund (paid) | AUTO (check-in) |

## Bottom bar

| Menu | Verdict |
|---|---|
| Team | MANUAL (equip/titles) |
| S.Ability | AUTO-SILVER (light points) |
| Formation | MANUAL |
| Bag | AUTO (use EXP scrolls/packs; sell junk only by rule) |
| S.Wpn | AUTO-SILVER (enhance) |
| Summon | AUTO-SILVER |
| Fortify | AUTO-SILVER (**never** the 10-gold 2x Fortify/Discount boxes) |
| Mail | AUTO (Select All → Receive) |
| Spiritual Beast | AUTO-SILVER |
| Guild | MANUAL (join/create); donate silver = AUTO |
| Potency Advance | AUTO-SILVER |

## Bar (janken), from Ninja Training → Become Stronger → Bar Recruitment

- **GoldSoul Janken**: 300K silver per game. Round 1 loss refunds 180K (120K after one win). Three opponents; a win gives 3-6 yellow souls.
- **Raging Janken ×50**: locked (Kaguya Power Lv3, paid). **AutoWin / AutoJanken**: VIP-only. **WIN** button: gold. All four are skipped.
- **Soul shop**: ninjas for 1,500 yellow souls; Epic EXP Scroll for 3. The 80/90-level tavern pages switch with the arrows.
- **Opponent tendencies:** first 12 throws are logged in `data/janken.csv`. Tobi threw rock 2 and scissors 4 (never paper); Onoki threw paper 2, rock 1; Konan threw rock 2, scissors 1. Too few to trust yet; the module keeps logging and adapts per opponent.

## Sakura's Q&A (the level questions)

Help → Sakura's Q&A. New questions unlock as you level up ("Answer the question after upgrading" when none are left).
Each correct answer pays silver directly (4 answers = +6.3M). The question bank is in `data/quiz.json` (text plus images for matching).

## Close buttons

One template (`tpl/close_x.png`, a tight crop of the red square X) closes every square-X window.
Exceptions: `close_x_brush` (Ninja World War), `close_x_round*` (Clan Badge, Black Friday, Giveaways, Stamp Spree, Online Pack),
`return_btn` (Arena), `map_exit` (world map after Trials / Treasure Map).

## Timed events (Activities window; times are the in-game "naruto time" clock = US Eastern)

| Event | When | Rewards |
|---|---|---|
| Uchiha / Uzumaki / Senju Beast | 12:59-13:30 daily | Silver + prestige for joining; extra silver for the kill; top-10 healers get S.Ability + material chest |
| Tournament | 12:30-12:59 and 20:30-20:59, 20 attempts | Ranking rewards at 00:30 |
| Konoha Conquest | Register 19:30-19:50, battle 20:00 | Silver, EXP, coupons, potency pills by rank; top-10 guilds get a guild chest |
| Konoha Defense | 20:59-21:30 | Silver, EXP; top 3 attackers get a guild chest |
| Rebels' Attack | 21:59-22:30 | Silver, EXP, S.Ability, common + epic material chests, jade, coupons, Treasure Talisman |
| Arena rank chest | 19:30 | By rank |

The clan beasts and Konoha Conquest/Defense need a guild (clan). This account needs to be in one for them to count.

## Discord CDK codes

The #cdk channel's codes go in the **Discord icon** (top right) → "Discord CDK" window, not Gift Code.
All 19 codes from #cdk were tried on server 527 on 2026-10-20: 8 received, 11 already used. See `data/cdk.json` and `data/cdk_state.json`.
That window has no close button; it closes itself after a successful claim, otherwise the bot reloads the game.

## Strategy notes (Discord #pve-guide / #pvp-guide by Dadenge, 2026-10-12)

- **Build a tank formation, not DPS.** PvE enemies can't be out-sped or one-shot at your tier, and tank investment carries over to PvP.
- **Water nature**, with **Hanzo** as the main damage-over-time dealer (Kakuzu if no Hanzo). Gear Hanzo for Attack and Avoid Injury Rate; everyone else for defenses.
- Value Superarmor (Vylon gear, Branded Agility), CC resistance and cleansing. Same-icon buffs overwrite (last applied wins), they don't stack.
- Skip PvP-only stats for PvE: Final Damage, Resist Ignore Defense, S.Block, S.Crit.
- Jades: Force/Chakra/Power are must-haves; Hit Rate (cap ~470%), S.Attack to 90%, Fury to 122 to skill from round 1; ignore Dodge and Block for now.

## Next automation leads (from the progression guide research, 2026-10-20)

Guide: https://claude.ai/artifact/9QYdJ5zN75ATnhvtvdW2af

- **Guild events are now open** (the account joined guild DSS): beasts, Konoha Conquest (register 19:30-19:50,
  battle 20:00-20:30; `timed` presses join in both windows), Defense, Rebels. Map their in-event scenes from
  `logs/events/<event>/`.
- **Chakra Practice:** 3 free spins a day (S.Ability window → Training; after that 100K silver a spin).
  The town sidebar shows a "Chakra prac... Practice av..." row when spins are left.
- **Guild Camp:** spend feats (97,930 on 2026-10-20) on Attack/Defense/Speed/HP. Check whether Donate costs
  silver or gold before automating it. Treasure Tree and the Spiritual Beast unlock at guild level 5.
- **Bag:** pick-one equipment boxes default to quantity 6 (Discord #ninja-function): the bag module must set 1
  or skip them.
- **S.Weapons:** reload the game before opening the S.Weapon screen; it can freeze the client.
- **Wheel of Fate:** its daily quests lead to the "Perfect Jinchuriki" title (team +30% Damage Rate, +30% Avoid
  Injury), valid until 2026-11-25.
- **Salary:** collect it after every rank-up, because a rank-up resets it.

## Built on 2026-10-20 evening (state at 23:30)

| Module | What it does | Live status |
|---|---|---|
| chakra | Chakra Practice free spins, after ticking "Do not play the animation" | ran with 0 free left (nothing pressed) |
| guildcamp | Watches Guild Camp; all 5 attributes locked until the camp is Lv10 | works |
| dailytask | Hands in "Finish", accepts Fortify/Janken/Clear Stage/Boost Summoned Beast, does them | works (9/10 on 10-20) |
| bag | Uses silver/coupon/vitality items and boxes by tooltip name | no such items yet |
| sellstale | Sells bag equipment below the level tier and duplicate accessories (keep one) | nothing matched yet |
| ramen | + coupon-paid makes with a gold tripwire | 7 makes, 84 coupons |
| timed | Ticks Auto Enter (Conquest) / Auto Battle (Defence, Rebels, beasts) | works |
| elite | Elite Match "Join" for tomorrow | already registered |
| trials | Genin/Akatsuki/Kage/Warlord (map site -> window -> Battle) | Genin Hard cleared; Akatsuki stuck mid-run (reload) |
| globalarena | 20 free challenges; each pays an Arena Token win or lose | 19 fights, all lost |

Not automatable yet: Master/Slave catching needs players beaten in the Arena (none);
Lost Tower (0 explores left today; Lv75/85 floors open at Lv93); Ultimate Challenge (weekly,
label split over two lines); Yggdrasil (idle scene, time costs "Buy").

## Safety incident (2026-10-20) and fix

While mapping, a "Recharge" button inside Juubi's Present opened the site's payment page (nothing was bought;
gold stayed 80). Now every click goes through `safety.check_click` inside `Game.click`, the paid buttons seen so far
are templates (`recharge`, `recharge_top`, `buy_pack`, `mall`, `first_topup`, `recharge_rebates`, `janken_win_gold`),
and any payment overlay is closed automatically.

### 12-10 sweep (Keshav: "map out any new features")

Client: `index.swf` build 2026120814, `TApplication.swf` 2026113014; no new window classes since the
11-20 seed (`experiments/menu_scan.py`), one new server family, `RechargeRank` (a top-up ranking: PAID).
The game database moved to `public/2026120814` (`statehook.items_url()` now follows the live build; it
was pinned to 10-14): +78 items (Halloween halo proofs, ~70 S.Wpn "Weapon Pack" R0-R2 pick packs,
Thanksgiving "Turkey" title packs), no new quests or daily tasks.

| Event | Ends | Verdict |
|---|---|---|
| Christmas Carnival (type 2026 "Christmas2016", town icon "Christmas coming") | 12/23 | Xmas Check-In: **AUTO** (`freebies.christmas_checkin`, the free daily "Check In"; first run 12-10: Mid Fury Jade x1). Late Check-In (gold), the 20-login gift (unreachable without Late Check-In: started 12/4) and Xmas Sale (top-ups): PAID |
| Christmas Match (tab 2 of the same window, from 12/9) | 12/23 | 5 daily tasks (Accept / Go): 5 stage attacks, 5 Arena challenges, 1 trial attack, 1,000 gold spent, 10 fortifies -> Christmas Hearts -> open the heart grid ("Open All"; "Reset" is gold) -> Christmas Badges -> Christmas Shop (epic equipment title, pet). 4 of 5 tasks are free and done daily anyway. **AUTO since 12-11: `modules/xmasmatch.py`** (tasks 1/2/3/6 taken and finished, task status 1 = taken; hearts opened by cell clicks only while `FreeCount` > 0; **the grid is a pairs game** (12-17: TUIChristmas2_2016.MovieEnd: each heart turns one cell, a turn's second cell either matches the first, cell value -1 = won, or both turn back to 0; until 12-17 the bot turned the first face-down cell every time, the same non-matching pair, 14 hearts for nothing), so the bot remembers every picture in `data/xmasmatch_state.json` and flips remembered pairs; open reply = SC_AllActivity_Ret [i32 2026][i32 error][u32 tab 2][i16][u32 op 1][u32 cell 1-based][i32 picture][u32 the turn's first cell, 0 = none][u32 badges won]; finish (op 7) proven live 12-12; badges into Samsara Stone, Colorful Spar, Super Potency Pill, Fairy, Jade of Sage, Feather Crystal). Task rows (game data ActivityTask, key 51): 1 Attack Stage 5, 2 Arena Battle 5, 3 Trial 1, 5 Cumulative Consumption 1,000 gold, 6 Fortify Equipment 10, 11 Top up Gold. Server: `SC_Christmas2_2016_LoadInfoRet` (1,724 bytes); client ops (TProcessorChristmas2016): 6 accept task, 7 finish task, 8 gift, 1/2 open, 3 reset, 4 title, 5 exchange |
| Christmas tab 3 "Xmas Sale" = Christmas Tree Wish | 12/14-12/23 | **1 free wish a day: AUTO since 12-17** (`xmasmatch._wish`; `SC_Christmas3_2016_LoadInfoRet` free = Count). Further wishes 200 gold, "Auto Wish" 10x 2,000 gold: PAID. Wishing Stars redeem ninjas/items (720 stars for the ninja): out of reach at 1 a day |
| Christmas tab 4 "Christmas Deal" | 12/19-12/23 | **PAID (swept 12-19):** four "Christmas Funds" (2,000 / 8,000 / 20,000 / 40,000 gold, each needing that much topped up first) and Smash Eggs (TUIChristmas4_2016.ProcessorOnEggUp always goes through FOnBuyBox: 1,000 gold a smash, `SC_Christmas4_2016_LoadInfoRet` Price 1000, LimitCount 1). Nothing free |
| Magic Box (More Events, NEW) | 12/13 | PAID (200 gold an open, 1,600 for ten) |
| FrogWallet, Top-up Everyday (NEW tags) | | PAID (as on 10-30) |
