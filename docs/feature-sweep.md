# Feature sweep: free things the bot doesn't do yet (2026-10-22 evening)

Goal (Keshav 2026-10-22, "run as many sessions as you need for automating this game"): find
every free daily or claimable thing in Ninja World that the bot doesn't do yet, and build the
safe ones. **Vitality first** (the scarce EXP resource, `docs/vitality.md`; since 19:40 the main
session pauses Vitality replays while Keshav decides whether to save 8-10k for the monthly pet,
`data/vitality_policy.json`), then EXP that costs no Vitality, then anything else free.

Method: `docs/menus.md` (95 menus) against `modules/__init__.py` (42 modules), then the game's
own code (`abcfile.py` on TApplication.swf: every `CS_*Reward*/Receive*/Free*/Get*` request and
the window that sends it), the game database (config values, reward text), the state hook's
login messages, and short live probes on Pajeet (server 527, Lv95, 1,2xx Vitality).

## Built in this pass

| Module | What it does | Value | Gold-free? | Live check |
|---|---|---|---|---|
| `friends` | Friend window (person icon by the minimap): **Send All** gives Vitality to every friend; **Claim Vitality -> Claim All** takes the gifts friends sent. Every 30 min, but it only opens the window on the first run of the day, when the state hook shows a new gift (`SC_Friend_Share_Message_S2C`), or while today's send isn't done. | Up to **20 Vitality a day** (10 claims x 2; config 60111007 / 60111006). Sending (30 a day, config 60111005) gives us nothing directly but invites gifts back. | Yes: no dialog on either path. Sending verified free live: Vitality 1211 before and after, `SC_Friend_Share_S2C` error 0. | 10-22 19:19 sent to both friends ("Power attempts sent today: 2/30"); 19:22 module run: "already sent to all 2 friends; no gift waiting (0/10)". The claim path is mapped (panel, Claim All by OCR) but no gift has arrived yet. |
| `mail` | Receives mail attachments (Select All -> Receive) as soon as the state hook shows a mail with attachments (`SC_Mail_InitDataRep` at login, `SC_Mail_MailRecNtf` later), not only at the day's `daily` pass. Every 20 min; no clicks when nothing waits. | Event and rank rewards that arrive during the day (they expire after 15 days). | Yes (never Delete). | 10-22 19:24: the 13:30 "Suppress Senju Beast Damage Rewards" mail had waited 6 h; received: silver +296,230, S.Ability +1,290, 5 Thunder Spirit Chests (`SC_Mail_GetAttachmentRep` error 0). |
| `globalarenareward` | Global Arena's rank-reward chest (middle of the scene, "Receive"): on the 12th/13th and 27th/28th (server clock; "Rewards Claim Time", `TProcessorWorldMatch.IfDuringAwardPeriod`) it opens the scene once a day and presses the chest until the server says received. Other days it opens nothing. `globalarena` only fights; nobody took this reward before. | Rank reward twice a month (tier by rank; Pajeet No.943). | Yes: `CS_WorldMatch_Reward` has no payload or dialog. | 10-22 20:3x, forced outside the claim days: the click reached the server, `SC_WorldMatch_Reward` error 1433 "Not in reward collection time". First real claim: 10-27. |

All three read the game's own messages (the state hook) for every decision and fall back to looking
every 2-3 h without it (the Global Arena one only on claim days). None needs `ui.py`,
`statehook.py` or `safety.py` changes; the friend, mail and reward payloads are decoded inside
the modules. New template: `tpl/icon_friends.png` (150%),
with the icon's fixed game position as the fallback at 175%.

### Friend gifts: rules from the game code

- `TProcessorFriend`: `ListItemOnGiveTiLi` -> `CS_Friend_Share_C2S [1][id]` (one friend; the
  per-row "Send All" label), `OneKeyGiveTiLiOnClick` -> `[2][0][0]` (every friend, the bottom
  "Send All"); `GiveAndGetTiLiBtnBack` -> `CS_Friend_Get_Present_C2S [1][id]`, `OneKeyGetFun`
  -> `[2][0][0]` ("Claim All"). Strings: "Sent you %0 Vitality", "Power attempts sent today:
  %0/%1", "Power attempts claimed today %0/%1".
- Server error 1345: "Vitality toplimit reached, cannot receive the vitality which gifted by
  friends". The limit isn't in the client; with 1,2xx in stock a claim may be refused. The module
  logs the error and doesn't retry until another gift arrives.
- **Pajeet has only 2 friends** (snillBR 1 RI Lv5, Jetjet 2 RI Lv33; `SC_Friend_LoadFriendResult`).
  Ten active friends who send daily would fill the 10 claims. Adding friends ("Recommends",
  "Search", per-row "Add") is free but social, so it waits for Keshav (see "Next").

## Checked and not worth building (or not possible F2P)

| Feature | Why not |
|---|---|
| Endless Trial (Chounin Trial / Six Path Trial) | Stage 1-1 recommends 14,000,000 BP (Six Path 20,000,000); Pajeet has 585,042. Its progress chests (10/20/30 stars, `CS_GlobalBoss_Reward_Req`) need clears. |
| EXP scrolls in the bag (Epic EXP Scroll x8) | "Add 500000 EXP to the specified ninja, can't use it on the main char": ninja EXP, not character EXP. |
| Activity Potions (Small/Large/Epic: +5/+20/+50 Vitality) | None in the bag (login bag via the hook). Note for `bag`: its name filter wants "vitality" in the name, so an "Activity Potion" would be skipped. Using one early gains nothing while the stock is above 80 anyway. |
| Kaguya Power "benefit pack every day" (`CS_Dark_Bright_Get_Free`) | Only while Kaguya Power is activated (500 gold). |
| Lottery | Gold draws. (The Ninja Gacha / Recruit costs scrolls, not gold: docs/gacha.md, modules/gacha.py.) |
| VIP daily reward (`CS_Vip_ReceiveReq`) | Nothing at VIP0. SVIP1's daily chest is already in `claims`. |
| Ninja Growth (level reward chests) | Next free tier at Lv120 (`docs/level-up.md`). |
| Collect Pack (7-day pack: Vitality 10-20 a day) | Not running on Pajeet any more (no icon in town on 10-22). |
| Daily Bargain | "Get for free!" needs an 80-gold top-up that day. |
| Guild Treasure Tree "Water All" | Members' trees; DSS has no other members. |
| Bind Email reward, Invitation (Lv120), Married | One-off / not applicable. |
| Story chapter chests (`CS_LOBBY_WorldMap_ReceiveChest`) | The same post-stage chest window `fights` already handles; all 164 open stages are 5-star. |

## Next candidates (not built yet)

1. **Ultimate Challenge** (Functions), **blocked by the formation (Keshav's call)**:
   - Open 06:00-23:00; 3 free boss fights a day ("Challenges: 3/3"; the "+" beside it buys more
     for 200 gold: never). `SC_Challenge_LoadInfoRet` = [i32 error], three [u16 n][u32 hero]
     lists (the recommended Vanguard / Assaulter / Support ninjas), then [u32 boss][price]
     [buy limit][free fights left][max 3][fights today][begin][end][rank][point][UTF damage].
   - Daily Reward (table 40000001-13, by fights done): 1 -> 20k silver, 2 -> 30k, 3 -> 50k,
     each with 1-5 Evil Shards (quality 7). Weekly damage rank reward on top.
   - Tried live 10-22 20:0x: "Challenge" -> the free "skip battles and display results
     directly?" dialog (confirmed) -> refused by the client: "The current Reanimated Madara,
     Hyuuga Neji, Uzumaki Naruto, Warm Hinata, doesn't meet the requirement, cannot challenge.
     Please readjust your formation." Only recommended ninjas (Obito, Konan, Kaguya, Toneri...)
     may be in the formation, so it needs a formation change (MANUAL in `docs/menus.md`) or
     ninjas Pajeet doesn't have. Nothing was spent; the 3 fights are still unused.
2. **More friends for Vitality** (needs Keshav's OK): add ~10 active players (high level,
   recently online) through Recommends; the module already sends to all of them daily.
   Unknown: whether a friend link is one-way (then they must add Pajeet too before their gifts
   can reach him); watch `SC_Friend_Share_Message_S2C` after adding.
3. **The "140 coupons on Vitality" daily reward** from `docs/discord-intel.md` #9: find which
   window pays coupons for spending Vitality, so `fights` reaches the threshold every day even
   while replays are paused. Not in the game text: no string pairs "Vitality" with
   spend/consume/use except the paid "Buy Vitality 6 times" event task, so it is probably an
   event's or the Daily Task's points ladder, not a fixed reward.
4. **AUTO-SILVER upgrades with no module**: Ninja Club (souls), Collections exchange/upgrade,
   Badge / Clan Badge / Ninjutsu Collection (stones), S.Weapon enhance, Potency Advance. Power,
   not EXP; each spends materials, so Keshav picks which.
5. **Global Master/Slave** (the second "Master&Slave", cross-server): `slavecatch` and
   `masterslave` only do the local one. Catching needs opponents beaten in the Global Arena,
   and Pajeet loses every Global Arena fight (No.943), so it does nothing yet.
6. **Check In -> "Redeem" (Login Points)**: each sign-in adds 5 Login Points, and **sign-in
   stops once they reach 300** ("You can not sign in when your point reach maximum 300 point").
   Pajeet has 15/300 (10-22), so about 57 days of margin. The Redeem tab is a 2-page shop of
   1/5/10-point items (two locked until Lv.100), bought with `CS_Mall_Buy`. Keshav picks what to
   buy (hover each item for its name); then a module spends points before the cap.
7. **Jinchuriki Battle**: listed in `docs/menus.md`, but no such label in the Functions panel on
   10-22 (OCR); likely renamed or moved (Lv100 brings "Jinchuriki Awakening").
