# Vitality (military orders)

Researched 2026-10-22 from the client code, the game database and the 10-22 tap recording
(14:19–18:49). statehook already decodes both counters: `SC_Account_CharBaseInfoUpdate` /
`SC_Account_CharInfoNtf` give `military_orders` (the stock) and `military_orders_buff` ("Extra
Vitality").

## The rules

| What | Value | Source |
|---|---|---|
| Story stage entry | 1 | tooltip `CAPTION_MilitaryOrders`; tap: −1 at every `SC_Enter_Hurdle`, whatever the number of fights |
| Realm round | **3** | same tooltip: "Realms costs 3 Vitality" |
| Regeneration | **+1 every 30 min (1,800 s), only while below 80** | config 60102003 = 1, 60102008 = 1800, 60102004 = 80 (ORDER_RECOVER_LIMIT) + the VIP's ActionLimit (0 at VIP0). The avatar shows "1431/80" (10-21 screenshot), and no timed +1 happened in 4.5 h at 1,2xx. |
| Extra Vitality | **5 at 12:00 and 5 at 18:00**, spent before the stock | config 60102009 = 5, 60102010 = [12, 18]; "Extra Vitality … Refresh at 12:00 and 18:00". Tap: buff 0 → 5 at 17:59:59, then the next 5 entries took it 5 → 0 while the stock stayed 1,234. |
| Stage chest drop | +1 now and then | 8 of ~125 stage runs (~6%) gave +1 with the post-stage chest (`SC_LOBBY_Hurdle_ReceiveChestRet`). |
| Buying | **gold: never** | "You can still buy Vitality %0 times. Do you want to spend %1 Gold to buy 10 Vitality" (70, 70, 140, 140, 210… gold, config 60102007); only below 300 (60102011). |

Other free sources exist but aren't steady: friends can send vitality ("Sent you %0 Vitality"),
and some sign-in / level / event rewards pay vitality (reward type 3, e.g. 5–20). There is no
vitality item in Pajeet's bag. The item "Vitality" (14100028) only exists as a reward.

## What happens at 0

`TNodalMission.OnEnter` checks `military_orders + military_orders_buff > 0` **before sending
anything**. At 0 it sends no `CS_Enter_Hurdle` and shows:
- the floating text "Not enough Power, please add it!" (STRING_WORLDMAP);
- a side pop tip "Not enough Vitality / Your Vitality is not enough. Please buy it!" with an
  "Ok" button (POPTIP_InsufficientMobility).

No gold dialog opens by itself. The buy dialog comes from the vitality "+" button next to the
avatar's Vitality bar (`TWindowAvatar.BtnMilitaryOrdersOnClick`). **Never click that "+", and never
click the vitality pop tip's button.** The Challenge Realm (KillHeros) checks the same way.

## What it means for the bot

- **The stock is finite.** 1,223 at 18:49 on 10-22. At ~40 entries an hour (1-army replays) minus
  ~6% chest refunds, it reaches 80 in about 30 hours.
- **Pacing above 80 gains nothing.** Regen only runs below 80, so every half hour spent above 80
  wastes a tick. Spending fast down to 80 is right.
- **Below 80 the income is about 60 entries a day:**
  - 48 regen ticks (24 h × 2).
  - 10 Extra Vitality.
  - About 6% chest refunds.
  - Story stages then give about **2.4M EXP a day**, against ~28M/day while the stock lasts.
- **EXP per vitality** decides where it goes once it's scarce:
  - A story-stage clear pays ~40k EXP for 1, the same for the 1-army and 3-army stages.
  - A realm round pays ~103k for 3, so ~34k per vitality, plus the realm's gear drops.
  - 25 realm rounds a day would need 75, more than the whole daily income. Keshav decides realms vs stages.
- **The guard before every Enter:**
  1. Read `statehook.latest("SC_Account_CharBaseInfoUpdate")`, falling back to the login
     `SC_Account_CharInfoNtf`.
  2. Require `military_orders + military_orders_buff ≥ cost` (1 for a stage, 3 for a realm round).
  3. If the tap isn't live, read the avatar's "Vitality N/80" with OCR.
  4. Stop the fights and realm modules when the stock is short. Check again after the next
     regen tick, or after 12:00 / 18:00.
- **Lv.100 ETA:**
  - The stock is worth about 1,223 × 40k ≈ 49M EXP. Lv.100 needs ~180M more (from 17:39, 10-22).
  - After the stock, stage EXP drops to ~2.4M/day.
  - The non-vitality EXP sources (Yggdrasil, trials, elite, arena, world war, the Lv.100 functions)
    will matter. The full-day ranking (`experiments/exp_by_module.py`, 10-23 recording) measures them.
- **Where the 1,2xx stock came from is unknown:** 1,431 on 10-21 at 14:16, 1,337 on 10-22 at 14:13.
  Daily sign-in, event rewards or the Daily Benefit get-back may add more; tomorrow's recording
  will show any jump of more than 1.

## Banking vitality? (researched 2026-10-22 night, after the Discord tips)

Two claims from Discord: "without gold, save vitality 8-10k to claim the monthly pet" (a mod), and
"140 [coupons] on vitality" listed as a daily coupon item (a player).

**1. No event that pays for spending or holding Vitality is in the client or its database.**
- **Database:** no "consume / spend / reach N Vitality" text in 01000000.bin. Its 45 "Vitality"
  strings are items, help texts and errors.
- **Welfare activities:** the table (TActiveList / TActivity, 33 kinds) covers top-up, consumption
  (Gold/Coupon), level, combat power, beast level and so on. "Daily Consumption" means "Buy Vitality 6
  times" (gold or coupons) or "Make Ramen 30 times".
- **Task-event rows** with vitality rewards ask for "attack normal stages N times", "Arena N times",
  "Trial N times" (pays 5 Vitality) or "fortify N times". None asks for vitality spent.
- **Event pets:** the only ones in the data are the holiday pets (Archangel / Ofanim / Seraph from
  Mid-Autumn and Valentine, Fuleco from the World Cup), worth +530 to +3,600 team stats.
- **Today's 20 open events** (SC_BaseActivity_OpenActivityRet ids) count no vitality: Recharge
  Exchange, Discount, Recharge Give, Happy Scratch, Everyday Sale, Activity B (shop), Single Top-up,
  One Worth Thousand, Ninja Bank, First Recharge, Daily Recharge, Ferris Wheel, Capsule Toys, Ancient
  Treasure, Cornucopia, Ninja Crystal, Login Gift, Fate Roulette, Cat's Giveback, Creation Ancestor.
- **So if the "monthly pet" event exists, the server defines it.** It would come as an ActivityA task
  event, whose name, description, tasks and rewards are text sent only while it runs.
  - statehook now decodes `SC_ActivityA_LoadInfoRet` (name, desc, begin/end, tasks with desc1/desc2
    and reward).
  - The bot should open any new event icon once and log that message. Then we'll know the
    thresholds, and whether it counts spending during the event only.

**2. "140 coupons on vitality" is coupon spending, not income.**
- Buying vitality is paid from gold and coupons together: the client checks
  `CreditGold + CreditGiftCertificate`, and `ORDER_BUY_TYPES` = [2, 1].
- The prices are 70, 70, 140, 140, 210… per purchase (config 60102007), so the first two buys a day
  cost 140.
- The dialog says 10 Vitality per buy; config 60102005 says 50. A live capture would settle it.
- Buying is refused while vitality is ≥ 300 (60102011) and after the VIP's daily buy count. Pajeet
  (1,2xx) can't buy at all.
- Spending coupons is Keshav's call (rule: coupons only where he said).

**3. Reaching 8-10k F2P isn't realistic on this account.** Above 80 nothing regenerates, so the stock only grows from:
- **Monthly check-in streak:** Vitality items of 50 (day 2), 70 (day 9), 50 (day 16; 100 with the
  VIP double) and 100 (day 23; 200 with the double). That is about 270 a month F2P (TSignContinuous).
- **Event and pack rewards:** Kage's Pack 100, Ninja Growth tiers 50-100, task events 5-15, the 7-Day
  Pack 10-20.
- **Activity Potions** (+5 / +20 / +50) and friend gifts.
- **Stage chests:** ~6% of entries give +1.
- At ~270 a month, 8k would take years. The 1,431 Pajeet had on 10-21 is what accumulated.

**What the bot should do daily** (until Keshav decides):
- **Always spend the Extra Vitality.** It refreshes to 5 at 12:00 and 18:00 and is spent before the
  stock, so 10 stage entries a day cost the bank nothing. Unspent, it is most likely lost at the
  next refresh.
- **The bank (1,2xx) is Keshav's choice:**
  - **(a) Spend it:** about 49M EXP over ~30 h; then ~60 entries a day from regen below 80.
  - **(b) Hold it:** keep the stock and spend only the Extra, waiting for a vitality event that may
    never come.
  - **(c) Hold a reserve** (e.g. 1,000) and spend the rest.
  - Holding costs no regen while the stock is above 80, but it delays ~40k EXP per vitality.
- **Never buy vitality.** It's gold, or coupons that need Keshav's OK, and impossible at ≥ 300 anyway.
- **Log every new event's `SC_ActivityA_LoadInfoRet`.** If a "consume Vitality" event appears, its
  tasks show the thresholds and whether only spending during the event counts.
