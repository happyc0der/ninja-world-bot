# VIP for free? (researched 2026-10-22)

From the client code and the game database. Pajeet: **VIP0** (no top-up), **SVIP1** (1,626 gold
spent in total, per `SC_ConsumeVip_InfoRet`). Never gold, never top-up.

## 1. What a VIP Card does

Items "VIP1/2/3 Card": 14111296-98, and a second set 14111358-67 for VIP1-10.
- **Effect:** item function 20, value 100 / 500 / 1000. The item text reads "After use, can become
  VIP1 directly, and cannot be used when the current VIP level is higher than this card."
- **The value is the VIP's top-up threshold** (TVipConfig ChargeCount: VIP1 100, VIP2 500,
  VIP3 1,000, VIP4 2,000, VIP5 5,000, VIP6 10,000, … VIP10 200,000).
- **So a card raises VIP EXP to that threshold permanently.** No duration field exists; it is not
  a timed trial.
- **Stacking:** later top-ups count from there (VIP EXP is cumulative). Using a VIP2 card at VIP3
  is refused.

## 2. Ways to get one without gold, per the client data: none steady

- **No shop, task or event config in the database gives VIP1-3 Cards.** They appear only in the
  item table itself and inside:
  - **VIP Regression Pack** (14126288-97: VIP1-10 Card + Toad Sage + 999 Vitality + 999 Coupons…).
    It's a returning-player ("regression") reward the server hands out. It doesn't apply to an
    active account.
  - **VIP4 Pack / VIP5 Pack** (VIP4/VIP5 Card + the next Exchange Proof).
- **The Exchange Shop** (TItemMall, tab 4) sells:
  - VIP4 Pack for **42 VIP Shards**
  - VIP5 Pack for **63 Shards + VIP5 Exchange Proof**
  - VIP6 Card for **107 Shards + VIP6 Exchange Proof**
  - each once per account.
- **VIP Shards come only from top-up rewards.** They sit in the Material, S Weapon and Jade Packs
  (1 shard each) of a top-up event, config 60380125-60380129:
  - **windows 2026-10-15 → 10-24 and 2026-11-04 → 11-13**
  - tiers "needrecharge" 80 / 200 / 400 gold
  - **Not free.** The second window is the "anniversary" dates from Discord.
- **"VIP3 free at the anniversary"** isn't anywhere in the client data. If it happens, the server
  grants it (mail or an event reward) and it lands in the bag as one of the card items above.

## 3. What VIP1-3 unlock (TVipConfig; VIP0 → 1 → 2 → 3)

| Perk | VIP0 | VIP1 | VIP2 | VIP3 |
|---|---|---|---|---|
| Top-up needed (VIP EXP) | 0 | 100 | 500 | 1,000 |
| Daily Gold Instance resets (Trials reset) | 0 | 1 | 1 | 1 |
| Daily Realms resets | 0 | 0 | 1 | 1 |
| Skip battle in Realms | – | – | yes | yes |
| Daily Vitality purchases | 0 | 5 | 10 | 15 |
| Vitality regen limit (80 +) | +0 | +5 | +10 | +15 |
| Trial chest free look | – | – | – | yes |
| Top Kages practice attempts | 1 | 3 | 6 | 10 |
| Daily Silver redemption tries | 10 | 20 | 30 | 40 |
| Eight Gates purchase times | 0 | 10 | 11 | 12 |
| Ninja Hotel slots | +0 | +0 | +2 | +4 |
| Bag capacity | +0 | +10 | +20 | +30 |
| Daily VIP gift (coupons + items) | – | 2 coupons + 3 Skip Cards + 1 Channeling Scroll + 2 items | same, 4 items | 5 coupons + 3 + 2 + 6 |
| Advanced Janken / Auto Janken | – | adv | adv | adv + auto |
| Lost Tower buy HP / one-key summon refining | – | – | – | yes |

Higher levels:
- **VIP4:** Arena skip, cancel stage auto-play time, Adv Chakra Practice.
- **VIP5:** Trial auto-play, Stage battle skip.
- **VIP6:** Treasure Map Daimyo Tomb.
- **VIP8:** Firewing Cave reset.

The VIP window's 41 perk names are in STRING_VIP.STRING_Captions.

## 4. "Dark_Bright" = Ohtsutsuki Kaguya Power

- **What it is:** a gold-bought privilege subscription (TProcessorOhtsutsukiKaguya; config
  90400001-90400010). It opens at Lv.26. It costs **688 / 1,888 / 6,688 gold for 30 / 90 / 360
  days** and grants Kaguya EXP 150 / 450 / 1,800.
- **Perks by Kaguya level** (TNightPowerPrivilege, 48 rows):
  - **Lv1:** the first 5 fortifies without cooldown; the first 3 arena fights without cooldown;
    PvP stat boost.
  - **Lv2:** **normal-stage EXP +10%**; 10 cooldown-free fortifies; a fortify crit chance; extra
    Crusade buys.
  - **Lv3:** stage EXP **+20%**; fortify with no cooldown at all; Samsara Land auto-challenge.
- **Daily pack:** an active subscription has one to claim each day.
- **Free part:** Pajeet has never activated it (`SC_Dark_Bright_Get_Info` state 0, all zeros).
  - In that state the window shows a **"Free Trial" frame** ("Total Value: X Gold / Price Now:
    Y Gold"). Its button sends `CS_Dark_Bright_Get_Free` with **no confirm dialog**
    (TPFreeCell → FreeBackFun).
  - The reply `SC_Dark_Bright_Get_Free` is a u32 error, then a refresh.
  - The trial's length and level are server-side.
  - **Worth one supervised try** (Keshav's OK). Afterwards check that gold didn't change and read
    the new `SC_Dark_Bright_Get_Info` (state, end_time, level).
- `SC_Dark_Bright_Privilege` (121 recorded) is the per-perk usage counter the client asks for
  around fortify and arena, all 0 for Pajeet.

**SVIP ("Consume VIP")** comes from gold *spent*, so it's out for growth.
- Its help text says "You can claim daily benefit every day".
- Pajeet is SVIP1 with `daily_award` 0 on 10-22, so a free daily SVIP benefit claim may be
  waiting: the Consume VIP window's reward button sends `CS_ConsumeVip_AwardReq`.
- Check it live once, and if it's free, add it to the daily claims.

## The plan for the bot

1. **Watch the bag — done 2026-10-23** in `modules/bagclock.py` (`vip_watch`, every 30 min):
   VIP Card items 14111296-98 (and 14111358-67), VIP4/5 Packs (14120770-71) and VIP Regression
   Packs (14126288-97) are logged for a use/open the moment they appear (a card is free and
   permanent; it's used only when it beats the current VIP level). The VIP level isn't in any
   login packet the tap decodes today (VIP0 is assumed; the card check compares against it).
2. **Anniversary window 2026-11-04 → 11-13:**
   - Open every new event icon once and log its `SC_ActivityA_LoadInfoRet` (decoded).
   - Check mail daily.
   - Claim only free rewards. The recharge tiers (80 / 200 / 400 gold for VIP Shards) are out.
3. **Kaguya Power Free Trial — done 2026-10-23, see below.**
4. **SVIP daily benefit:** verified 10-22 — it runs daily (`claims.svip`), free.
5. **Never:** top-up, gold purchases, the Kaguya paid activation ("Are you sure you want to spend
   %0 Gold to activate Kaguya Power"), the VIP Shard exchange (it needs shards from top-ups anyway).

## The Kaguya trial, live notes (2026-10-23)

- **The trial worked** (`experiments/kaguya_free.py`, pressed 14:12): reply
  `SC_Dark_Bright_Get_Free` error 0, gold unchanged (353), state 0 → 1 with
  **Kaguya Power Lv1 for 24 h** (ends 10-24 14:12). A "Daily Benefit Pack" chest with a free
  Claim appeared; pressed 14:58 (`experiments/kaguya_claim.py`): reply error 0 and
  "Kaguya Power Lv1 Daily Pack" (item 14107159) landed in the bag (the bag module's rules
  open such packs on their own).
- **Perks at Lv1 in practice:** the client shows the perks as "Activated" and the town sidebar
  gained "Fortify Equ... Able to fortify" / "Chakra prac... Free Pract..." rows, but the fortify
  cooldown still grew +118 s per press during the trial — **the no-CD perk was not observed**;
  the bot's 1200 s rule stays.
- **`modules/kaguya.py`** (daily): claims the Daily Benefit Pack while a trial/subscription runs
  and logs the time left; when it lapses it reports "not active" — never Renew (500 gold).

statehook decodes `SC_Dark_Bright_Get_Info` (Kaguya state) and `SC_ConsumeVip_InfoRet` (SVIP),
both checked against the 10-22 recording, plus `SC_ActivityA_LoadInfoRet`.
