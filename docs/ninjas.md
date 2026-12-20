# Ninjas: what to recruit and save for (F2P)

Researched 2026-10-22 from the client (TApplication.swf), the game database (01000000.bin) and the
10-22 tap recording (login bag and account state). Nothing was run live. Players' opinions are in
`docs/discord-intel.md` ("Ninjas to recruit / save for"); this is the data side, and the two agree.
Names: `data/heroes.json` (all 1,184 TBaseHero rows since this commit; it had 441).

## The short answer

| # | What | Cost (VIP0) | Pajeet has (10-22) | Short | Why |
|---|---|---|---|---|---|
| 1 | **Potency pills on Naruto and Neji** | pills | – | – | Both at potency 0; already automated (`modules/potency.py`, `docs/potency.md`) |
| 2 | **Neji → Gossip Neji** (Name Hall advance) | 300 Primary Proof + 100 Blue souls | 51 + 28 | **249 Primary, 72 Blue** | Gold quality now (growth 6.1 → 9.1); **its RI1 form is new-class** (see below) |
| 3 | **Naruto → Nine-Tail Naruto** (Name Hall advance) | 310 Mid Proof + 300 Purple souls | 285 + 228 | **25 Mid, 72 Purple** | Cheapest gain now (growth 6.9 → 10.2, skill 190 % → 235 %), but stays old-class even at RI3 |
| 4 | **Pain** (Lv.100) → **Six Paths Pain** (Lv.110), then its awakening | 300 Epic; then 648 Epic + 2,160 Golden souls; awakening 30 Universal Awakening Cards + 300 Epic | 0 Epic, **50 General**, 315 Golden, **20 Universal Awakening Cards** | ~1,250 Epic, 1,850 Golden, 10 cards | **RI1 form is new-class**; players' #1 F2P pick; the 20 cards Pajeet already has fit only him |
| 5 | **Itachi → Illusion God Itachi** | 320 Advanced; then 672 Advanced + 1,440 Golden souls | 24 Advanced | ~970 Advanced, 1,440 Golden | **RI1 form is new-class**; its awakening needs a card (players: gold), the advance doesn't |
| 6 | After Pajeet reincarnates | RI materials, RI proofs | – | – | Reincarnate 2, 4, 5; then S Club Immortal Madara |

**Don't:** Tavern ninjas, the Top Stone Exchange Kages, the Ninja Point shop (Sai, White Coat Cursed
Sasuke): all old-class forever. Don't spend Purple souls in the Tavern (Naruto needs them) or General
proofs on anything but Pain. The Ultimate Challenge shop is a separate question (section 4).

## The plan, step by step (live 10-22 22:40; tracked by the bot)

The Name Hall cards (look-only page-through, `experiments/club_pages.py`) show each count **with
the 50 General proofs already added** (Primary 101/160 = 51 + 50). The bag alone holds General 50,
Primary 51, Mid 285, Advanced 24, Epic 0, RI 0; souls Blue 28, Purple 228, Golden 315, Red 0.
Recruit buttons lit on 10-22: Gaara and Orochimaru only (Mid), both skipped (old-class, and they
would eat Naruto's Mid proofs). Pain's card: "Lv.100 Recruit", 50/300 Epic, sources "Daily task,
Treasure Map, Shop".

| Step | Goal | Short (bag only) | Income that closes it | Rough ETA |
|---|---|---|---|---|
| 1 | **Nine-Tail Naruto** (advance) | 25 Mid, 72 Purple | Mid: Treasure Hunt, Login Points. Purple: Janken needs VIP1, so none steady at VIP0 | blocked on Purple |
| 2 | **Gossip Neji** (advance) | 249 Primary, 72 Blue | Primary: Treasure Hunt, Login Points. Blue: Janken needs VIP1 | blocked on Blue |
| 3 | **Pain** (recruit) | 250 Epic (General counts), **Lv.100** | General proofs (daily tasks + Login Points, ~150/month), Golem Treasure Epic | ~7 weeks |
| 4 | **Six Paths Pain** (advance, Lv.110) | ~600 Epic, ~1,850 Golden | as above + 5 Advanced → 1 Epic (Lv.100); Janken page 5 | months |
| 5 | Itachi → Illusion God Itachi | ~970 Advanced, ~1,100 Golden | Golem Treasure / Relic Shine Advanced | months |
| 6 | RI1 of Gossip Neji / Six Paths Pain / Illusion God Itachi | Pajeet reincarnates first (Lv.120) | – | long term |
| – | Ninja Treasure ninjas (Hanzo, Hashirama-Madara, Summer Pain in Nov) | VIP3 | `docs/vip.md` | Keshav's call |

**Login Points Redeem** (Check In → Redeem; 5 points a day from the sign-in, cap 300, 15 on 10-22)
is the steady proof source. Page 1, read by hovering (`experiments/redeem_look.py`):

| Row | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| 1 | Feather Crystal (5) | Potency EXP +500 item (5) | **General Recruit Proof (1)** | **Primary (1)** | **Mid (1)** | **Advanced (1)** |
| 2 | **Epic Recruit Proof (1)** | Colorful Spar (1) | Red Evolution Scroll (10) | locked Lv.100 (1) | a Lv.80 item (1) | locked Lv.100 (1) |

Page 2: three more locked until Lv.100 and a Gold Evolution Scroll (8). So **one point = one proof of
any tier**, 150 a month: Pain's 250 missing Epic ≈ 50 days of points alone, less with Golem Treasure.

**Bar pages** (Ninja Training → Become Stronger → Bar Recruitment; the arrows at (272, 240) /
(1000, 240) page the taverns): the 90-level tavern has GoldSoul Janken; the 70/80 pages also
GoldSoul (at another spot on the 70 page); the 50-level and lower pages have **PurpleSoul** and
**BlueSoul Janken**. Tavern ninjas cost 1,500 Golden (90), 1,200 / 1,000 (80/70), 200 Purple / 50 Blue
(50): all old-class, skip.

What the bot does about it:
- **Tracking** (`ninjagoals.py`, run by `bot.py` `_ninja_watch`): one row a day of every proof and
  soul count in `logs/ninja_goals.csv` (the income rates for the ETAs), one log line, and **one
  notification when a goal turns affordable** without gold. General proofs count only toward Pain.
  `uv run python ninjagoals.py` prints the status.
- **Souls:** `ninjagoals.soul_need()` names the colour the nearest goal lacks (Purple on 10-22),
  but **Purple and Blue Ninja Janken need VIP1** (tooltip 10-22 23:10: "Purple Ninja Janken ...
  Fee: 150000 Silver, Requires: Vip 1"), so at VIP0 janken stays on GoldSoul. The soul exchange
  only goes up (Blue → Purple → Golden → Red), so **Naruto's 72 Purple and Neji's 72 Blue have no
  steady VIP0 source**; `logs/ninja_goals.csv` will show whether events or rewards bring any.
- **Proofs:** Treasure Hunt already climbs to the best map; nothing spends proofs.
- **`modules/namehall.py` takes the steps** (10-29) once the bag covers them without gold, through
  the client's own confirm (nwEnlist = `HeroSLevel_CS_Enlist(type, base ninja)`). **An advance
  keeps the ninja's level** (10-29 13:32 Nine-Tail Naruto came out Lv.97; the Ninja Club help, read
  as a reset to the form's NeedLevel, was wrong). The server refuses it while the ninja wears
  anything ("Please remove equipment from the ninja first"): namehall takes the gear off with the
  Ninjas window's unequip-all (nwUnloadAll) and mounts it back on the new form. It sends no new hero
  list until the next login, so namehall records the advance (`data/hero_advances.json`) for
  statehook's roster and gear lists. Keshav can hold a step in `data/namehall_policy.json` "held".
  Recruits (Pain arrives at Lv.100) go ahead and stay benched.

## 1. Two power classes, and what reincarnation does

TBaseHero has two kinds of ninja:

| Class | Who | Base Force | Base HP | Growth sum (Force + AGI + Chakra + HP) |
|---|---|---|---|---|
| **Old** | Tavern, Name Hall, starter ninjas, all of Pajeet's team | 30-1,550 | 60-6,500 | 3-19 |
| **New** | Event / pack / gacha / UC-shop ninjas ("Other", source 8), most at Lv.90 | 13,000-46,000 | 100,000-440,000 | 44-155 |

- Reanimated Madara, Pajeet's best, is 600 / 1,200 with growth 14.7. A 1,500-shard UC-shop ninja is
  15,000 / 140,000 with growth 50.5.
- **Reincarnation (RI) keeps almost every ninja in its class.** RI1 and RI2 add 0.1-0.7 growth per
  stat; RI3 adds about +5 per stat (Madara 14.7 → 37.5, Konan 10.7 → 34.2). Base stats don't change.
- **Exactly three F2P ninjas jump to the new class at RI1** (DB check over every base form):

| Ninja | Now | RI1 form | RI1 base Force / HP | RI1 growth |
|---|---|---|---|---|
| Gossip Neji 11210001 | q5, growth 9.1 | 11300060 | 20,000 / 240,000 | 89 (RI3 95) |
| Six Paths Pain 11210012 | q6, growth 14.9 | 11300071 | 25,000 / 300,000 | 126 (RI3 146) |
| Illusion God Itachi 11210009 | q6, growth 12.7 | 11300068 | 33,000 / 340,000 | 126 (RI3 146) |

  (Two source-8 ninjas do it too: Cursed Seal Sasuke, sold for gold or Sakura Points, and Six Paths
  Sage, a first top-up reward.) This is the
  data behind the Discord line "for f2p, only pain and immortal madara are better than neji".
- **When:** a ninja's RI1 needs ninja Lv.120, potency 100 and 50 Feather Crystals, and the main
  character must reincarnate first ("Ninja's reincarnation level cannot exceed the main
  character"). Pajeet is Lv.95, so this is the long-term plan, and the advances (2, 4, 5) come first.

## 2. Pajeet's team

| Ninja | id | Quality | Type | Lv | Formation | Potency | Growth | Upgrade path | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Pajeet (main) | 11100001 | – | Taijutsu | 95 | 6 | 92 | – | potency, reincarnation (Lv.120) | – |
| Reanimated Madara | 11110047 | Red SSS | Genjutsu | 94 | 11 | 62 | 14.7 | potency only; RI line 11300080 → 11500080 (growth 37.5 at RI3) | keep, best old-class; no advance, no awakening |
| Warm Hinata | 11210311 | Gold S | Great Jutsu | 87 | 1 | 36 | 10.4 | potency only; RI line to 11500089 (35.2) | keep for now |
| Uzumaki Naruto | 11200004 | Purple A- | Taijutsu | 94 | 7 | 0 | 6.9 | **advance → Nine-Tail Naruto** 11210004 (then an RI line; base Naruto has none) | advance (#3) |
| Hyuuga Neji | 11200001 | Blue B | Taijutsu | 88 | 8 | 0 | 6.1 | **advance → Gossip Neji** 11210001, later RI1 = new class | **invest** (#2) |
| Hinata | 11110008 | Purple B+ | Great Jutsu | 60 | bench | 0 | 6.7 | RI only (6.7 → 8.3) | not worth materials |
| Kiba / Iruka | 11100102 / 11100101 | Green D- | Ninjutsu / Great Jutsu | 80 / 55 | bench | 0 | 3.5 / 4.2 | RI only | weakest in the game; ignore |

- Pajeet's Neji is the **Name Hall ("S Club") Neji** (11200001, source 2), the one players mean. The
  `docs/discord-intel.md` question "which Neji is this" is answered.
- **Slots:** Jonin·Beast allows 14 ninjas (Pajeet has 8) and fields 5. Every rank from Jonin up
  fields 5, so a new ninja only helps by replacing one. The weak fielded slots are Naruto and Neji.
- **Benched ninjas:** "Neji & Hinata" is a UC-shop pair ninja (11110120), not a bond with Pajeet's
  Hinata.

## 3. Where ninjas and their materials come from (no gold)

### Shinobi Name Hall / "Ninja Club" (TChangeHero; Lv.20)

- **Recruit or advance** with Recruit Proofs plus Ninja Souls; **no silver, no gold**. VIP0 pays the
  `AskOriginalNeed` price (+20 %); the VIP price is only a discount, not a lock.
- Send: `CS_HeroSLevel_EnlistReq` = [u8 0 recruit / 1 advance][u32 hero].
- The advanced form's NeedLevel is Pajeet's level the step needs (Gossip Neji 40, Nine-Tail Naruto 60, Six Paths Pain 110); the ninja keeps its own level.

| Base (recruit cost) | → Advanced (advance cost, VIP0) |
|---|---|
| Neji (150 Primary) | Gossip Neji (300 Primary + 100 Blue) |
| Zabuza (160 Primary) | Zabuza A (360 Primary + 100 Blue) |
| Naruto (150 Mid) | Nine-Tail Naruto (310 Mid + 300 Purple) |
| Gaara (160 Mid) | Gaara S (310 Mid + 300 Purple) |
| Orochimaru (240 Mid) | Orochimaru S+ (450 Mid + 400 Purple) |
| Kakashi (250 Advanced) | Divinity Kakashi (460 Advanced + 800 Golden) |
| Jiraiya (250 Advanced) | Sennin Jiraiya (588 Advanced + 1,200 Golden) |
| Itachi (320 Advanced, Lv.80) | Illusion God Itachi (672 Advanced + 1,440 Golden) |
| Minato (320 Advanced, Lv.90) | Temporal Watergate (672 Advanced + 1,800 Golden) |
| Pain / Gray Sasuke / Sennin Naruto (300 / 300 / 360 Epic, Lv.100) | Six Paths Pain / Rinnegan Sasuke / Rikudo Naruto (648 Epic + 2,160 Golden) |
| Susanoo Madara (900 RI proofs, after RI1) | Immortal Madara (1,800 RI proofs + 6,000 Red) |
| Reanimated Hashirama (1,200 RI proofs, RI2) | Sage Hashirama (2,400 RI proofs + 12,000 Red) |

**Recruit Proofs:**
- **Treasure Hunt** (Lv.31): 5 hunts a day, each with one roll. Death Coffin 20 % 10 Primary; Tree
  Cave 20 % 10 Mid / 10 % 10 Primary; Relic Shine 30 % 10 Mid / 10 % 10 Advanced; Golem Treasure 30 %
  10 Epic / 30 % 10 Advanced. Daimyo Tomb needs VIP6 or gold: never.
- **Proof Redeem** (upward only): 5 Primary → 1 Mid (Lv.50), 5 Mid → 1 Advanced (Lv.70), 5 Advanced →
  1 Epic (Lv.100), 20 General → 1 RI (after reincarnation). Old quest items convert too (Cursed Seal of
  Master Clan / Haku's Tears → 10 Primary; Hokage Proof → 6 General).
- **General Recruit Proof** (14107058) stands in for any proof except RI ("Universal items can
  replace required items"). Daily tasks and check-in points pay them (players: ~150 a month).
- **Epic is the bottleneck:** Pain's line needs ~1,250 and the only steady sources are Golem
  Treasure and 5 Advanced → 1 Epic.

### Tavern / Bar (Janken for souls)

- Janken costs silver per game and pays Ninja Souls of the beaten ninja's colour. At VIP0 only the
  normal wine works. No daily game cap in the client: silver is the limit.
  - Blue (100K) and Purple (150K) Ninja Janken **need VIP1** (live tooltip 10-22); at VIP0 only
    GoldSoul Janken plays.
  - Page 5 (gold, 300K): ~1.9 Golden souls a game, **~75K silver per Golden soul** (38 recorded
    games). Pain + Itachi need ~3,300 more: ≈ 250M silver, 8 % of Pajeet's 3.16B.
- Soul exchange (one way): 50 Blue → 10 Purple, 50 Purple → 10 Golden, 50 Golden → 10 Red.
- **Tavern ninjas themselves: skip.** Kisame / Konan / Tobi and the rest (1,000-1,500 Golden souls,
  growth ~10.7) stay old-class at RI3 (~34). Only a stop-gap.
- **Never:** "Auto Win" (gold), the WIN/cheat button (gold/coupons), Auto Janken (VIP), Raging Janken
  (Kaguya Power).

### Other shops (no gold)

| Shop | Currency | Ninjas | Class | Verdict |
|---|---|---|---|---|
| **Ultimate Challenge Redemption Shop** (ChallengeMall page 3) | Evil Shard 14111294 | 21 ninjas, once each, 1,500-3,300 shards | **all new-class** | section 4 |
| Top Team "Ninja Point" mall (PvpMall page 3) | Ninja Points | Sai 24,000 (q5, growth 10.9); White Coat Cursed Sasuke 60,000 (DB 11210306 "Haku Cursed Seal Sasuke", q6, 17.2) | old | skip |
| Top Stone Exchange (source 9) | Top Stones | 2nd Mizukage (Lv.90), 3rd Raikage, 2nd Tsuchikage (Lv.100); q6 SSS, growth ~17 | old (RI3 ~40) | skip |
| Warlord shop (ItemMall tab 4) | Sakura Points | 61 ninjas | mixed | no Sakura Point source in the client; Pajeet has 0 |
| Global Battle / Dafuben / New Year / Smelt | event points | crossovers, event ninjas | new | event-only; watch for them |

**Dead ends:** the Mall / NewMall ninja tab (gold), first top-up, Ninja Gacha / Draw Ninja (draws
stat cards, not ninjas), Soul Stones (beast EXP), "Recruit Purple/Golden Ninja" events (reward
*owning* one). Players add Ninja Treasure (VIP3 + coupons) as the main source of strong event
ninjas; Pajeet is VIP0, so it's out (`docs/vip.md`).

## 4. The Ultimate Challenge shop: the only new-class ninjas without reincarnation

Every one of its 21 ninjas is a Lv.90 new-class ninja, usable at once:

| Shards | Ninjas (base Force / growth) |
|---|---|
| 1,500 | Madara & Obito (15,000 / 50.5), Hidan & Kakuzu (56), Sasuke & Sakura (58), Minato & Kushina (61), Naruto & Sasuke (62), Final Sasuke (65.5), Tsunade & Terumi Mei (66), The Seventh Hokage (70), **Shisui & Itachi (16,000 / 72)** |
| 1,800 | Cheongsam Tenten (74), Sakura Uchiha (78), **Minato & Naruto (21,000 / 84)** |
| 2,000 | Neji & Hinata (86), Haku & Zabuza (87), **Kakashi & Obito (20,000 / 90)** |
| 2,300 | Hagoromo & Hamura (92), **Samehada Kisame (25,000 / 96)** |
| 3,000 | Gentle Haku (111), Cursed Kimimaro (119), **Temari (26,000 / 122)** |
| 3,300 | Indora (31,000 / 115) |

**But two things stand in the way:**
1. **UC is blocked for Pajeet.** The server refuses a formation with non-recommended ninjas
   (`docs/feature-sweep.md`, 10-22). This week's lists (`SC_Challenge_LoadInfoRet`, 10-22) name 25
   ninjas, none of them Pajeet's:
   - Vanguard: Nagato & Itachi, Madara & Obito, Final Sasuke, Reanimated Hanzou, 5-Tails Han.
   - Assaulter: Ohtsutsuki Kaguya, Hotaru, Kakashi & Gai, Hashirama & Madara, Sixth Mizukage,
     Samehada Kisame, Susanoo Kakashi, Konoha's Shadow Sasuke, Reanimated Hashirama, Alien Naruto.
   - Support: Mitsuki, Xmas Six Paths Sage, Awaken Mitsuki, Indra·Sasuke, Neji & Hinata, Yasaka
     Itachi, Ōtsutsuki Kinshiki, Deidara & Sasori, Tsunade & Terumi Mei, Natsu.
   - Untested: whether a formation of Pajeet alone passes (the refusal listed only the four
     partners). The daily reward counts fights, not damage, so that would be enough. Formation
     changes are Keshav's call.
2. **Income is slow.** The daily reward pays 1-5 shards for each of the 3 free fights (~9 a day);
   the weekly damage rank pays 20 (rank 1,001-2,000) up to 200. About 80 a week, so **~4 months
   for a 1,500 ninja**, ~8 months for a 3,000 one. Players spend shards on Lv.6 Jade Boxes (10
   shards) instead and call the ninja prices "extortionate".
   - Buying a recommended one (Madara & Obito, Final Sasuke, Samehada Kisame, Neji & Hinata,
     Tsunade & Terumi Mei) would also unlock UC for good, but needs UC running first.

So: **unblocking UC is worth a supervised test** (the shards are free income either way). Whether to
save shards for a ninja or buy jade boxes is Keshav's call.

## 5. Bot rules for recruiting and advancing

- **Gold prompts:** the Name Hall offers to buy missing items for gold ("Do you want to spend %0
  gold to buy %1 %2?"). Never press it. Read the cost text before any confirm.
- **General proofs may be taken automatically** for a missing proof ("Universal items can replace
  required items"). Read the dialog: an advance that eats General proofs spends Pain's budget.
- **An advance removes the ninja's gear to the bag** ("Ninjas' equipment will be removed and put in
  the bag after the upgrade"). Re-equip afterwards.
- **Check live once:** the help text says "After upgrading a ninja, the ninja's level will be
  equivalent to the upgrade level". Naruto is Lv.94 and Nine-Tail's level is 60. Whether level,
  potency and EXP carry over is server-side. Advance Neji first (Lv.88 vs 40, a smaller risk) and
  read the new hero record.
- **The hero id changes** on an advance (11200004 → 11210004). The client rebuilds its hero list only
  from `SC_Account_CharInfoNtf`, so the server resends it after a recruit or advance and
  `statehook.roster()` follows. The reply `SC_HeroSLevel_EnlistRet` is `[i32 error]`.
- **Never** buy a ninja slot (gold/coupons), and never feed Feather Crystals to potency (RI1 needs 50;
  Pajeet has 9; `modules/potency.py` only clicks pills).
- **Proof and soul priorities** for the Treasure Hunt and Janken modules:
  - Primary proofs (Death Coffin, Tree Cave) and Blue souls (Janken page 1-2) until Gossip Neji.
  - Mid proofs and Purple souls (page 3) until Nine-Tail Naruto.
  - Then Epic and Advanced (Golem Treasure) and Golden souls (page 5).
  - Keep General proofs for Pain.

## 6. Upgrade systems at a glance

| System | Where | Who on the team can use it now |
|---|---|---|
| Potency | Potency Advance → Upgrade | everyone; lowest fielded first (`docs/potency.md`) |
| Name Hall advance | Shinobi Name Hall | Naruto, Neji |
| Reincarnation | Potency → Reincarnation; RI1 = ninja Lv.120 + potency 100 + 50 Feather Crystals (RI2 100 more; RI3 100 Ancient Stones) | nobody until Pajeet reincarnates |
| Awakening (talent / skill) | Potency → Awake / Awake Skill | only 8 ninjas have it; none on the team usable now. Six Paths Pain's needs 30 Universal Awakening Cards + 300 Epic |
| Ninja Draw stars | Recruit (Lv.40) | +2 % to +8 % per star; the draw cost isn't in the client: don't press until a live read shows the currency |

The full research notes (every F2P ninja with stats, skills and talents; the source-8 list; every
shop and cost) are `ninjas-heroes.md` and `ninjas-sources.md` in the session notes folder, not in
the repo.
