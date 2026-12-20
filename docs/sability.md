# S.Ability points and Chakra Practice ("Seven Star")

Offline research, 2026-10-22, plus the 10-22 tap recording. Decoders: statehook `SC_GeneralStar_PointRet`, `SC_BigDipper_StartsInfoRet`, `SC_BigDipper_UpgradeStartsInfoRet` (the first two checked against recorded/synthetic messages).

Sources:
- TApplication.swf classes: TProcessorGeneralStar, TProcessorWindowEsoteric, TPoint, TUIMiddleBackground, TUnstreamizationEsotericPoint, TProcessorBigDipper, TUnstreamizerStarsInfor, TUnstreamizerUpgradeInfor, STRING_BIGDIPPER, CONST_BIGDIPPER.
- 01000000.bin tables:
  - TStarPoint (offset 13002076, 351 rows).
  - TStarMap (12996714, 24 rows).
  - TServenStarExp (11487160, 707 rows: 7 stars × 101 levels).
  - TServenStar names.
  - Config 60103001–60103013.
- The tap recording `logs/tap/2026-10-22.jsonl` (14:19–18:31).

## The dependency runs the other way

The earlier note said Kou 3 needs Seven Star level 36. That was wrong.

- "Seven Star" (TServenStar / TServenStarExp) **is** Chakra Practice, the window TProcessorBigDipper.
  - It has 7 stars: Wind 19110000, Wood 19120000, Earth 19130000, Water 19140000, Metal 19150000, Lightening 19160000, Fire 19170000.
  - Its help text says "Chakra practice level cap is related to S Ability Scroll".
- `TStarPoint.ServenStarLevelLimit` is **not a requirement to light the point**. It is the Chakra level cap the point *gives*.
  - TUnstreamizationEsotericPoint sets `LevelLimit = ServenStarLevelLimit + config 60103012 (= 20)`.
  - TProcessorBigDipper.UpdateStarCeilLevel sets every chakra star's `CurrentLevelCeiling` to the LevelLimit of the current point (`Character.StarMapIndex`).
- Pajeet's current point is 17113002 "Kou 2" (limit 34), so his chakra cap is **54**. Lightning is at 53, which agrees.
- When all 7 stars are at the cap, Go shows "All attributes have hit the level caps. Light more S. Abilities to raise the level caps!" (STRING_ArrivalMaxLevel, client check IsFull).
- In short:
  - **Lighting a point needs only soul.**
  - Chakra practice never gates S.Ability.
  - S.Ability points raise the chakra cap.

## Lighting a point

- **Which point is next:** `StarMapIndex + 1`, or after a map's last point, the next map's StartID (CheckPopTip).
- **Client condition.** The next point is clickable only when both hold:
  - `GeneralsSoul >= NeedFetch`
  - `AwakenGeneralsSoul >= NeedNewfetch`. NeedNewfetch is 0 up to the end of the Hi map; Earth/Heaven/Hollow also need Awakened S.Ability.
  - This is TUIMiddleBackground.updatePointStar setting the TPoint state to CanPoint, the only clickable state.
  - The client checks neither character level nor chakra level.
- **Server errors:**
  - 105 "Not enough number of S.Abilities" is the only related error code in `data/error_codes.json`.
  - 215 "Prerequisite ninja star not lightened yet" belongs to the Shinobi Star Chart, a different system.
- **The pop tip** "Now you have enough S. Abilities to light S. Points" (POPTIP_UpanishadsVolumeLv, TProcessorGeneralStar.CheckPopTip) checks exactly that soul condition and nothing else.
- **Click path:**
  1. Bottom bar "S.Ability" opens TProcessorWindowEsoteric (scroll pages).
  2. Click the glowing next point. TPoint.PointOnClick only fires when its frame is 2 (CanPoint).
  3. TProcessorGeneralStar.OnPointClick sends `CS_GeneralStar_PointReq` (25234179) with **no payload and no confirm dialog**. It lights the next point, whichever point was clicked.
- **Reply:** `SC_GeneralStar_PointRet` (18352899) is `[u32 error]`, then on 0 `[u32 new StarMapIndex]`.
  - The client then shows floating text GENERALSTAR_FORMAT_01 "S. Ability activated, obtained: %0+%1".
  - A skill point shows _02 instead; the end of a map shows _03 "Lighten a scroll and upgrade your ninja to %0".
  - The soul drop arrives as SC_Account_CharBaseInfoUpdate "soul" (type 4).
- **Pajeet now** (SC_Account_CharInfoNtf, all 8 logins 14:36–18:05): star_map **17113002 (Kou 2)**, soul **46,012**. Neither changed all afternoon, and no soul gain was recorded 14:19–18:31.
- **Kou 3 (17113003) costs 26,000, so it can be lit now.** That leaves 20,012 soul; Kou 4 needs 28,000.
- Cumulative soul from Kou 3: Kou 3: 26,000; Kou 4: 54,000; Kou 5: 84,000; Kou 10: 259,000; Kou 20: 989,000; Hi 20: 16,111,700.

### Pajeet's next points (all 117 are in `data/sability_points.json`)

| id | name | soul | chakra cap after | gives |
|---|---|---|---|---|
| 17113001 | Kou 1 | 22,000 | 52 | Nets you Main Ninja Skill "13100009" (Increases captain's punch rate by 100%) |
| 17113002 | Kou 2 (current) | 24,000 | 54 | Captain's Force Growth Rate +0.2 |
| 17113003 | Kou 3 (next) | 26,000 | 56 | Captain's Chakra Growth Rate +0.2 |
| 17113004 | Kou 4 | 28,000 | 58 | Captain's Power Growth Rate +0.2 |
| 17113005 | Kou 5 | 30,000 | 60 | Captain's AGI Growth Rate +0.2 |
| 17113006 | Kou 6 | 30,000 | 62 | Nets you Main Ninja Skill "13100010" (Attacks the enemy vanguards and reduces th |
| 17113007 | Kou 7 | 32,500 | 64 | Captain's Force Growth Rate +0.2 |
| 17113008 | Kou 8 | 35,000 | 66 | Captain's Chakra Growth Rate +0.2 |
| 17113009 | Kou 9 | 37,500 | 68 | Captain's Power Growth Rate +0.2 |
| 17113010 | Kou 10 | 40,000 | 70 | Captain's AGI Growth Rate +0.2 |
| 17113011 | Kou 11 | 50,000 | 73 | Nets you Main Ninja Skill "13100011" (Attacks the enemy vanguards and reduces th |
| 17113012 | Kou 12 | 55,000 | 76 | Captain's Force Growth Rate +0.2 |
| 17113013 | Kou 13 | 60,000 | 79 | Captain's Chakra Growth Rate +0.2 |
| 17113014 | Kou 14 | 65,000 | 82 | Captain's Power Growth Rate +0.2 |
| 17113015 | Kou 15 | 70,000 | 85 | Captain's AGI Growth Rate +0.2 |
| 17113016 | Kou 16 | 75,000 | 88 | Nets you Main Ninja Skill "13100012" (Attacks the enemy assaulters with 210% gro |
| 17113017 | Kou 17 | 80,000 | 91 | Captain's Force Growth Rate +0.2 |
| 17113018 | Kou 18 | 85,000 | 94 | Captain's Chakra Growth Rate +0.2 |
| 17113019 | Kou 19 | 90,000 | 97 | Captain's Power Growth Rate +0.2 |
| 17113020 | Kou 20 | 100,000 | 100 | Captain's AGI Growth Rate +0.2; Improves captain's quality to red |
| 17114001 | Hi 1 | 200,000 | 100 | Nets you Main Ninja Skill "13100013" (Attacks all enemies with 158% growing rate |
| 17114002 | Hi 2 | 160,000 | 100 | Captain's Force Growth Rate +0.3 |
| 17115001 | Earth 1 | 320,000 + 30,000 awakened | 100 | Captain's Force Growth Rate +0.4 |

The Hi map's points cost 160k-1.6M soul each and keep the cap at 100; Earth, Heaven and Hollow also need Awakened S.Ability.

## Chakra Practice (Big Dipper)

- **Unlock and cost:**
  - It unlocks at Lv.30 (config 60103001).
  - **3 free practices a day** (60103002 = 3).
  - After that, each Go costs **100,000 silver** (60103003). The 10-21 screenshot taken after the free ones read "Click Cost: 10000Silver", probably a truncated 100000.
  - "x50" costs 5,000,000 silver (help text).
  - "Adv Practice" needs VIP4 (60103011 = 4).
  - Nothing in this window costs gold.
- **How a practice works:** it spins 3 reels of star symbols. Result ids (CONST_BIGDIPPER):
  - 1 = no match ("Practice failed! You get %0 Attributes +%1 EXP")
  - 2 = two match ("Hooray!")
  - 3 = three match ("Lucky you!")
  - 50 = the x50
- Every result gives EXP. The amounts come from the server and are not in the client data.
- **Configs that look like odds:** 60103008 [0.12,0.24,0.4,0.56,0.72,0.86,1] (cumulative pick per star?), 60103009 = 0.3, 60103010 = 0.35.
- 60103013 [0,0,0,10000,20000,40000,80000,100000] is the silver returned by VIP level ("Try harder next time! You get %0 Silver returned").
- **EXP per level** (one table for all 7 stars, TServenStarExp; row id = star + level + 1): L40->41: 75, L41->42: 80, L42->43: 85, L43->44: 90, L44->45: 95, L45->46: 100, L46->47: 105, L47->48: 115, L48->49: 120, L49->50: 130, L50->51: 135, L51->52: 145, L52->53: 155, L53->54: 165, L54->55: 175, L55->56: 190, L56->57: 200, L57->58: 215, L58->59: 230, L59->60: 245. Max level 100.
- **Pajeet's stars** (SC_BigDipper_StartsInfoRet, every login today):

  | Star | Level | EXP |
  |---|---|---|
  | Wind | 47 | 0 |
  | Wood | 47 | 25 |
  | Earth | 40 | 15 |
  | Water | 47 | 5 |
  | Metal | 47 | 10 |
  | Lightning | 53 | 80 |
  | Fire | 46 | 55 |

  - Free practices used today: 3 of 3. The "plays" counter reads 4.
  - The cap is 54 (Kou 2).
  - EXP still needed to reach cap 54: {'Wind': 965, 'Wood': 940, 'Earth': 1580, 'Water': 960, 'Metal': 955, 'Lightning': 85, 'Fire': 1015}.
  - EXP to cap 56 (after Kou 3): {'Wind': 1330, 'Wood': 1305, 'Earth': 1945, 'Water': 1325, 'Metal': 1320, 'Lightning': 450, 'Fire': 1380}.
- **What a free practice gives:**
  - The 3 free practices on 10-21 (`logs/chakra/1021-0958*.jpg`) left every displayed level unchanged. So a free practice gives less than ~115 EXP to any one star.
  - The exact amount per practice will show up in tomorrow's recording as `SC_BigDipper_UpgradeStartsInfoRet`. The 30-hour recorder started at 18:33 on 10-22.
- **Days to the cap:** unknown until that EXP is measured.
  - At these levels each star needs 115–200 EXP per level, so the chakra cap (54, or 56 after Kou 3) won't be the binding limit for a long time.
  - The exception is Lightning: it's at 53 with 80 EXP and needs 85 more to reach 54.

## Messages (decoders)

- **`SC_BigDipper_StartsInfoRet`** (18352640; sent at login and when the window opens), read by TUnstreamizerStarsInfor:
  - Layout: `[i8 free_used] [i16 n] n × ([u32 star id][u32 exp][u32 level]) [u32 plays]`, plus 1 trailing byte (0x0f) that the reader doesn't use.
  - free_left = 3 − free_used.
  - Recorded: `03 0007 01239870 00000000 0000002f ...`.
- **`CS_BigDipper_UpgradeStartInfoReq`** (25233921): `[u8 type]`. Go sends UPGRADE_REQ_ONE_TIME; the 50-button sends the x50 type. The client refuses on its own when every star is at the cap (IsFull).
- **`SC_BigDipper_UpgradeStartsInfoRet`** (18352641), read by TUnstreamizerUpgradeInfor:
  - Layout: `[i8 result 1/2/3/50] [u32 silver cost] [i8 free_used] [i16 n] n × ([u32 star id][u32 exp gained][u32 exp now][u32 level now])`.
  - Cost 0 means a free practice was used.
- **`CS_GeneralStar_PointReq`** (25234179): no payload.
- **`SC_GeneralStar_PointRet`** (18352899): `[u32 error][u32 star_map]`.
- **`SC_Account_CharInfoNtf`** already carries `star_map` and `soul`; statehook decodes both.

## Rule for the bot

1. **Light points when soul allows.** At each login, or after any soul gain:
   - Next = TStarPoint[star_map + 1], or the next map's first point.
   - If `soul >= next.NeedFetch` (and Awakened soul >= NeedNewfetch, which is 0 until the Hi map ends):
     1. Open S.Ability from the bottom bar.
     2. Click the glowing next point once.
     3. `wait_for("SC_GeneralStar_PointRet", t)`. Error 0 with the new star_map equal to the next id confirms it. Error 105 means not enough soul: stop.
   - Repeat while soul covers the next point. Today that is exactly one point: Kou 3 (26,000 of 46,012).
2. **Chakra: keep the 3 free practices** (no change).
   - Paid practices cost silver only, 100k each. Pajeet has ~3.17 billion silver (tap), falling ~2.1M/h from fortify.
   - Whether silver practices are allowed is Keshav's call. They would raise the chakra stars (team-wide attributes) up to the cap: 54 now, 56 after Kou 3.
3. **Soul income:** none seen 14:19–18:31. Sources per the help text:
   - The high-rank ninja salary ("Salary obtained: silver +%0 S.Ability +%1"; the claims log reads "Ability 130").
   - First clears of stages.
   - The guild event Seal Beast.
   - Rebel Ninja's Attack rewards.
   - S.Ability chests.

## Side notes (outside this task)

- claims logs "salary received (Silver Ability 15320 130)" every ~30 min (15:45, 16:16 … 18:22). But soul stayed 46,012 in every login message, so those repeats receive nothing; it is probably reading the panel text again.
- Pajeet has 3.17 billion silver. The Summoned Beast's silver boosts (150,000 silver for 1,500 beast EXP) would be affordable at scale; worth asking Keshav.
