# Arena Token shop and Saint's Road shop: research for automation (2026-10-25)

Keshav: "automate the arena token, saints road shops". This is offline research: the client code
(`TApplication.swf`, `abcfile.py dis`), the game database (`01000000.bin` tables) and the read-only
tap (10-25 ~16:00). Nothing was sent to the game. Payloads are big-endian, like every other packet.
**Unverified** marks things the code doesn't settle; the first live run must check them.

## Summary

| | Global Arena shop (Arena Tokens) | Saint's Road shop ("Mystic Shop") |
|---|---|---|
| Open at Lv99? | **Yes.** Global Arena unlocks at Lv90 | **No.** The NPC only appears after main quest 16100166, which needs 1 RI Lv.50. Pajeet is Lv99 with 0 RI |
| Currency | Arena Token 14111405 (a bag item). **81** in the bag on 10-25 | `MyScore` Saint's Road points (not a bag item; drawn with Saint's Water's icon). Balance unknown: no MasterRoad message has ever reached the tap |
| Earned by the bot today | 1 per Global Arena fight, win or lose (`globalarena`: 20 a day), plus 10 per rank chest at rank 201+ | nothing |
| Buy request | `CS_WorldMatch_Buy` 25263199 `[u32 item][u32 qty]` | `CS_MasterRoad_CommonReq` 25259266 `[u32 5][i16 2][u32 row][u32 qty][u32 0]` |
| Reply | `SC_WorldMatch_Buy` 18381919 `[i32 err]` | `SC_MasterRoad_CommonRet` 18377986 (layout below) |
| Client sender | `TProcessorWorldMatch.ProcessorOnMallBuy(null, qty, item)` | `TProcessorMasterRoad.ProcessorOnGetBoxClick(5, row, qty)` |
| Gold in the shop itself | none, but the quantity box isn't capped by the client | none; one tab costs character EXP |
| Buy | **Super Potency Pill, with every token** | later (needs RI); list in section 4 |

---

## 1. Global Arena shop (the Arena Token shop)

### Where it is and how it opens
- **Functions → Global Arena** opens the scene (`TProcessorWorldMatch`, a full-screen plate; `modules/globalarena.py`
  already opens it every day).
  - The scene only opens on server days **2-13 and 17-28**. On other days it shows `STRING_WorldMatch_03` instead
    (`TProcessorWorldMatch.IfEnterWorldMatch`, called from `TProcessorLobby.ProcessorsShortcutsOnActivityWorldMatch`).
    So the shop can't be reached on the 1st, 14th-16th or 29th-31st.
- **The shop is the scene's "Mall" button**, top right, under "Add" and next to "Ranking" (about (1207, 209) on
  `shots/map/fn_global_arena/0-main.png`).
  - In the code it is `BTN_Shop` → `OnBTNShopClick` → `FProcessorWorldMatchMall.Visible = true; .Update()`.
  - **It is not the gold Mall.** `globalarena.py`'s docstring lists "Mall" as never pressed; that note predates this
    finding.
  - safety's `mall` template is the lobby's Mall icon, a different picture. Check on the first click that it doesn't
    match this text button (unverified).
- **Window:** `TProcessorWorldMatchMall` (`TProcessorWindowTemplate`, resource `worldMatchMall`): one tab, a page of
  `TUIMallItem` slots, and the token count `TF_NinjaPoint`.
  - Clicking a slot opens the quantity dialog `TUIWindowWorldMatchBuyGoods` (`MC_buyGoodsFrame`): "Confirm to use %0
    Points to exchange?" (`STRING_ItenMall` 80002365, %0 = price × qty).
  - "Points" here means Arena Tokens. There is no separate honor/points currency.
- **The same table and packet are used by the Global Boss mall** (`TProcessorGlobalbossMall`, `TProcessorGlobalBoss.
  ProcessorOnMallBuy`, module `Dafuben` "大副本", unlock Lv90). It is a second route that hasn't been mapped.

### Currency
- `TConfigValue` 97000005 `WorldMatchMall` = `[14111405, 3]`. `TProcessorWorldMatchMall.ResourcesPerform_UILocations`
  takes `Value[0]` as `FPointId`.
- The count shown is `SLogicsCore.Character.Appliances.GetAllCountByTempletID(14111405)` (`UpdateNinjaPoint`).
- **Arena Token** 14111405 (TArticle): "Use to exchange items in the Global Arena shop". Stack 999, Lv90, can be sold for
  1,000 silver. `GoldNumberA` (the gold price per missing unit, used by Make Equip's AdvMake) is 0.
- **How tokens come in:**
  - 1 per fight, win or lose (`TConfigValue` 97000006 = `[14111405, 1]`; seen live 10-20). That is 20 a day on fight
    days.
  - The rank chest (`globalarenareward`, twice a month; `TGlobalArena`, Battletype 1) pays 10 tokens at rank 201+,
    30 at 101-200, up to 100 at rank 1. It also pays Super Potency Pills: 10 at rank 201+.
- **Balance:** 81 (tap, `statehook.bag()`, 10-25 ~16:00).

### Item list (`TGlobalArenaMall`, 5 rows, all Page 1, Amount 1 per unit)

| Row | Item | Price (tokens) | What it is |
|---|---|---|---|
| 11101002 | **Super Potency Pill** 14107022 | **1** | 500 Potency EXP (`docs/potency.md`) |
| 11101005 | Kaguya wings shards 14111450 | 12 | 100 shards = 1 Kaguya's Guard (`TItemMall` 14400034, "exchange shop") |
| 11101001 | Warlord myth 14300229 | 40 | Upgrade material for Warlord weapons [R3] and later (`TEquipUpgrade`) |
| 11101004 | Kaguya's Guard 14111444 | 1,200 | 15-day Ninja Wings illusion (`TWingAdvanced` 2000019) |
| 11101003 | Global Arena Halo Proof 14111408 | 6,000 | Unlocks the "Global Arena Halo" emblem (`TEmblem` 400100003, `[[29, 0.02]]`: +2 % of attribute 29; the attribute name is unverified) |

- **Limits:** the client has none. `TGlobalArenaMall` has no times/limit field (unlike `TPvpMall.Times`), and the dialog
  checks nothing. Whether the server has a limit is unverified.
- **Refresh:** none. The list is the static table: no refresh button, no refresh packet, no rotation.
- The prices come from the client's copy of the table. The first live buy (quantity 1) must confirm that the token
  count drops by exactly the price.

### The quantity dialog (why the client doesn't protect us)
`TUIWindowWorldMatchBuyGoods`:
- **`+`** (`AddOnClick`) caps the quantity at `floor(tokens / price)`, with a minimum of 1.
- **`−`** has a minimum of 1.
- **The quantity is a typed text field** (`FText`, restricted to "0-9"). OK sends `Value` = `uint(FText.text)` with
  **no cap**: `TProcessorWorldMatchMall.WindowOnOk` → `FOnMallBuy(this, Value, sample.TemplateID)`.
  - Quantity 1 with 0 tokens is also allowed.
  - **The server alone decides** whether an unaffordable buy fails. Its likely errors are 21 "Not enough items" and
    58/167 "Points not enough" (unverified).
  - Whether the server ever fills a shortfall with gold is unverified. The packet has no currency field, and the
    token's `GoldNumberA` is 0, so probably not. Treat it as possible anyway.

### Packets
| Message | Layout |
|---|---|
| `CS_WorldMatch_Buy` 25263199 | `[u32 item template (TGlobalArenaMall.Itemid, e.g. 14107022)][u32 qty]`, 8 bytes. `TProcessorWorldMatch.ProcessorOnMallBuy(sender, qty, template)` writes the template first, then the quantity. |
| `SC_WorldMatch_Buy` 18381919 | `[i32 err]`. 0 → `FProcessorWorldMatchMall.UpdateNinjaPointUI()`; else `EffectGenerateTextByErrorCode(err)` (`TProcessorWorldMatch.PerformPacket_SC_Buy`). Tokens leave and items arrive through the usual bag messages. |

statehook has no decoder yet. Add `"SC_WorldMatch_Buy": lambda r: _error_or(r.i32(), done=True)`.

### Direct-call wrapper
- **The client's own sender takes plain ints:** `TProcessorWorldMatch.ProcessorOnMallBuy(sender:Object, qty:uint,
  template:uint)` (m19403). `sender` isn't used, so call it as `(null, qty, template)`.
  - It only does `PacketAcquire` → `writeUnsignedInt(template)` → `writeUnsignedInt(qty)` → `PacketTransmit`. It
    touches no UI.
- **Does the reply need a window built? Yes.**
  - On success the reply handler calls `UpdateNinjaPointUI` → `UpdateNinjaPoint` → `FTF_NinjaPoint.text = …`.
    `FTF_NinjaPoint` is only created in the mall's `ResourcesPerform_UIDispatch`.
  - The mall object itself exists from `TProcessorWorldMatch.<init>`, and mounting the scene calls
    `FProcessorWorldMatchMall.Load()` (`TProcessorWorldMatch.Mount`). So opening the Global Arena scene once per game
    load is probably enough. Pressing "Mall" once is certain.
- **Suggested wrapper**, following the existing convention:
  - Add `nwWorldMatchBuy(template:uint, qty:uint)` on `TProcessorWorldMatch`, registered as `__nwWorldMatchBuy` in
    `statehook.SENDERS["TProcessorWorldMatch"]` (the class has `PacketRegisterRoutines`, m19375).
  - Return 4 until the mall's resources are loaded, else call `this.ProcessorOnMallBuy(null, qty, template)`.
  - `FIsResourcesLoadCompleted` is the mall's own (protected) field, so give `TProcessorWorldMatchMall` a tiny public
    getter for it.
- **direct.py entry:** `"__nwWorldMatchBuy": (lambda t: t == 14107022, lambda q: 1 <= q <= 999)`. Allow the pill only;
  add the Halo Proof later only if Keshav says so.
- **Click fallback:** Mall → pill slot → press `+` until the count stops rising (it caps at what the tokens cover) →
  OK. **Never type into the quantity field.**

---

## 2. Saint's Road shop ("Road to Mastery", 9 Budokan; Discord's "Mystic Shop")

### What Saint's Road is
- **Nine venues** (`TMasterRoadVenue`): Rin, Pyou, Tou, Sya, Kai, Retsu, Jin, Zai, Zen Budokan. Each has:
  - **achievements** on other features (`TMasterRoadEvent`, 321 rows, e.g. "Spend %0 Silver", "Check in %0 times");
  - **Saint's Trial battles** (`TMasterRoadBattle`, 147 rows, 5 attempts each).
  - A fully completed venue (`allAchievePoint`, 1,035-1,590 AP) activates its medal, which gives an attribute.
- **Client:**
  - `Processors.Game.Lobby.MasterRoad.TProcessorMasterRoad` (plate);
  - panels `TUIMasterRoadMain` / `Palace` / `Temple` / **`Shop`** (`UI_TYPE_SHOP` = 3) / `Achievement`;
  - data in `SLogicsCore.MasterRoad` (`TMasterRoad`: `MyScore`, `VenuesData`, `MallData`).

### Where it is, and why it's closed at Lv99
- **It is a town NPC, not a menu:** "1st Hokage", title "Road to Mastery" (`TNPC` 22200030, UserType 11 =
  `NPC_FUNCTION_MASTERROAD`, Konoha Village 23200001, x=750).
  - `TProcessorLobby.ProcessorShortcutsOnNpcUserType`: the first visit (`MasterRoad.IsFirst == 0`) opens the intro
    window `TProcessorMasterRoadOld` (`C2S/S2C_DaShiDianShu`). Later visits open the plate (`ProcessorPlateSwitch`).
  - `Mount` sends `CS_MasterRoad_LoadInfoReq`.
- **The NPC's StartTime is 16100166, main quest "Arrival of Madara":** Accept 150, TransLevel **1050**. That is
  **1 RI Lv.50**, using the level encoding `statehook.LEAD_LEVEL_GIFTS` documents ("1001 = 1 RI Lv.1").
  - Pajeet is Lv99, 0 RI, and his next main quest is 16100116 "The team Taka" (Lv100; `statehook.quests()`, 10-25).
  - **So Saint's Road is closed and stays closed until after reincarnation.**
- The trials themselves carry `needLevel` 2050 (= 2 RI Lv.50). The server checks it; the client never reads the
  field.
- The tap agrees: no `SC_MasterRoad_*` or `S2C_DaShiDianShu` message has been seen, so there is **no visible
  balance**. The bot earns none of this currency today.

### Currency
- **`TMasterRoad.MyScore`**: Saint's Road points. It is not a bag item.
  - The server sends it in `SC_MasterRoad_LoadInfoRet` and after each exchange.
  - The client draws it with **Saint's Water**'s icon (14107166): `TMasterRoadBattle.AwardItems` maps award type 23 →
    14107166. Discord calls it the "blue currency".
- **Earned from:**
  - Saint's Trial wins: "Win to receive %0 points" (`MASTERROAD_STRING_003`), 200-1,100 per trial, 107,700 over all
    147 trials;
  - achievements: `getReward` 200-2,000, 121,200 over all 321.
  - **Whether trial points repeat** (5 attempts per trial, daily reset) **is unverified.**
- **Achievement points (AP)** are a separate per-venue counter (`CurPoint`). They only unlock the type 2/3 rows and the
  venue medals.

### Item list (`TMasterRoadMall`, 36 rows; shop tab = `type`, tab 0 shows all; 9 boxes a page)

`dailyLimit` is `[a, n]`. The server sends the purchases left for every row (`LimitCount`, where 255 = unlimited), and
the client caps the quantity at it (`TUIMasterRoadShop.OnTextInput`). Reading `a = 0` as "per day" and `a = 1` as "once
ever" is inferred (unverified), so trust `LimitCount`.

**Type 1 (no venue condition, limit `[0,3]`):** each row gives the amount shown for the price shown.

| Row | Item × amount | Points | Use |
|---|---|---|---|
| 10000001 | LV 4 Jade Box 14800004 ×10 | 3,000 | random Lv4 jade |
| 10000002 | S Weapon Enhance Talisman 14100019 ×10 | 3,000 | S.Wpn enhance (`docs/swpn.md`) |
| 10000003 | Perfect Fruit Pack 14100117 ×10 | 6,000 | Perfect Force/AGI/Chakra/Power Fruit; the system they feed is unverified |
| 10000004 | King's Stone 14510001 ×50 | 6,000 | King's Jade stars; **King's Jade costs 1,000-2,000 gold to create** (`docs/power.md`) |
| 10000005 | Lost Jade 14111282 ×10 | 6,000 | Lost Artifacts (unlock 1001 = 1 RI) |
| 10000006 | Jinchuriki Awakening General Material 14111293 ×2 | 7,000 | Awakening skills (Lv100) |
| 10000007 | Super Potency Pill 14107022 ×10 | 3,000 | 500 Potency EXP each |
| 10000008 | Samsara Stone 14107082 ×50 | 3,000 | Samsara Land / Six-Path Rebirth (Lv100) |
| 10000009 | Fairy 14107003 ×20 | 3,000 | Senjutsu training without gold |
| 10000010 | Colorful Soul 14101021 ×10 | 5,000 | "can replace any soul": Purple/Blue/Golden ninja goals |
| 10000011 | Socket Jade 14107001 ×10 | 6,000 | extra socket holes (the first extra hole needs 2, 6 on Lv90 gear; `docs/power.md`) |
| 10000012 | Jade of Sage 14107119 ×20 | 3,000 | Forbidden Jutsu Lab practice (Lv100) |
| 10000013 | Hermit Diamond 14300198 ×20 | 3,000 | RI Hermit gear / Fortify Update |
| 10000014 | Hermit Jade 14300199 ×10 | 4,000 | same |
| 10000015 | Bloodline: Magnetism 14111001 ×5 | 3,000 | Bloodline Limit (1 RI) |
| 10000016 | Vigor 14111273 ×200 | 2,000 | Eight Gates |
| 10000017 | Reanimation Stone 14111299 ×50 | 3,000 | Six-Path Rebirth II (RI) |
| 10000018 | Deity 14111270 ×20 | 3,000 | Senjutsu training (RI item) |

**Type 2:** row 20000001, [Saint's Road] Title Pack 14107167 ×1, 115,000 points. It needs Zen Budokan at 1,110 AP
(full), limit `[1,1]`.

**Type 3:** each row needs its venue at full AP and has limit `[1,1]`.

| Item (×1, Lv106) | Points |
|---|---|
| Warlord Kunai / Shuriken / Scroll / Headband / Armor / Cloak / Boots / Belt (14210401-08) | 72,000-83,000 |
| Saint's Headgear / Jade / Bangle / Gloves / Necklace / Amulet / Bracelet / Ring (14850501-08) | 58,000-67,000 |

**Type 4:** row 40000001, Saint's Water ×10 for **45,000,000 character EXP**.
- The client compares `consume` against `MainHero.Experience`, not the points.
- Limit `[0,10]`. Error 1364 is "Not enough character EXP; cannot redeem".

**Refresh:** none (no button or packet). Counters reset on the server.

### Packets
| Message | Layout |
|---|---|
| `CS_MasterRoad_LoadInfoReq` 25259264 | empty (sent by `Mount`) |
| `SC_MasterRoad_LoadInfoRet` 18377984 | `[i32 err][u32 MyScore][u16 nVenue] × {[u32 venue][u32 CurPoint (AP)][i32 status][i32 active_time][u16 nEvent] × {[u32 event][u32 progress]} [u16 nBattle] × {[u32 battle][i32 status][i32 battle_status][i32 attempts_left][i32 buy_price]}} [u16 nMall] × {[u32 mall row][u32 LimitCount]}` (`TUnstreamizerMasterRoad.UnstreamizationPerform`) |
| `CS_MasterRoad_CommonReq` 25259266 | `[u32 req_type][i16 n][u32 × n][u32 utf_len][utf bytes]` (`PerformPacket_CS_AllReq`; `TUtilityString.FlushUTF` = u32 length + bytes). **Exchange = `[u32 5][i16 2][u32 mall row][u32 qty][u32 0]`.** Request types: 1 fight, **2 buy fight attempts (gold/coupons)**, 3 claim a trial award, 4 activate a medal, **5 exchange**, 6 edit motto. |
| `SC_MasterRoad_CommonRet` 18377986 | `[i32 err][u32 req_type][i16 (skipped)]`. For type 5 it continues `[u32 mall row][u32 MyScore][i32 LimitCount][i32 exp_high][i32 exp_low]`, then the "FORMAT_EXCHANGE" toast, `UpdateUI()` and `OnUpdateCharInfo()` (`ProcessorOnCommonRet`). |

### Direct-call wrapper
- **The client's own sender takes plain ints:** `TProcessorMasterRoad.ProcessorOnGetBoxClick(type:int, a:int, b:int,
  text:String = "")` (m18674). The shop's Confirm calls it as `(5, row, qty)`
  (`TUIMasterRoadShop.ProcessorOnConfirmUp` → `FOnGetBox`).
  - It **only pushes non-zero ints**, so `qty` must be ≥ 1.
  - It has a one-request-in-flight latch, `FIsClicked`, which `CommonRet` clears. A second call before the reply is
    silently dropped.
- **Never `ProcessorOnBuyBoxClick`:** that is the gold/coupon path.
- **The reply needs the plate built:** `CommonRet` → `UpdateUI()` works on the plate's panels.
- **Suggested wrapper:** `TProcessorMasterRoad.nwSaintExchange(row, qty)`, registered as `__nwSaintExchange` (the
  class has `PacketRegisterRoutines`, m18660). It returns 4 until `FIsResourcesLoadCompleted`, then calls
  `this.ProcessorOnGetBoxClick(5, row, qty)` with **5 hard-coded**.
- **direct.py entry:** a row allowlist (type-1 rows Keshav approves, later type 2/3; **never 40000001**) and
  `1 <= qty <= 3`.
- **Not buildable until Saint's Road is open:** the NPC, plate positions and the tap layouts above all need a first
  live capture.

---

## 3. Every gold/coupon path, and the no-gold rule

### Global Arena
| Path | Cost | Where |
|---|---|---|
| **"Add"** (buy a challenge) | gold 50 → 240 per buy (`TConfigValue` 97000003 `WorldMatch_AddCost`); confirmation `STRING_WorldMatch_01` | `OnClickAddTimes` → `OnAddTimes` → `CS_WorldMatch_AddCount` 25263200 (empty). `globalarena` already Cancels the "buy a chance?" dialog |
| The lobby's **Mall** icon (`tpl/mall.png`) | gold shop | not the scene's "Mall" button |
| **The shop itself** | no gold price, no refresh, no "buy missing tokens" button. **But the typed quantity isn't checked by the client**, so only the server stands between an over-quantity buy and whatever it does about the shortfall | `TUIWindowWorldMatchBuyGoods.Value` |

### Saint's Road
| Path | Cost | Where |
|---|---|---|
| **Saint's Trial "+"** (buy attempts) | **gold or coupons** (`SWEET_TYPE_GOLD_GIFT`, `FORMAT_ConfirmGoldOrGift`), price per trial from the server | `TUIMasterRoadPalaceFight.ProcessorOnAddUp` → `ProcessorOnBuyBoxClick(2, Price, battle, 4)`. The dialog has a **"don't remind" box**: once it is ticked (`FUIGoldConfirmation.IsSelected`), later presses spend with **no dialog**. With too little gold + coupons it opens **the Recharge window** (`FUIGotoRecharge` = `TUIWindowRecharge`), i.e. the payment page |
| **Shop type 4** (Saint's Water) | **45M character EXP** per 10 points. Not money, but a trap while levelling | `TUIMasterRoadShop.OnTextInput` (type 4 reads `MainHero.Experience`) |
| Shop types 1-3 | points only; no gold field in the packet | request type 5 |

### The rule a bot must enforce (both shops)
1. **One sender per shop, through `direct.py` only, with allowlists:**
   - Global Arena: template ∈ {14107022}.
   - Saint's Road: row ∈ approved rows, request type fixed at 5 inside the wrapper (never 2), never row 40000001.
   - No generic send, ever.
2. **Affordability from server data before every call:**
   - Global Arena: `qty × price ≤ tokens`, where tokens = the `statehook.bag()` count of 14111405.
   - Saint's Road: `qty × consume ≤ MyScore` (from the newest `LoadInfoRet`/`CommonRet`), `qty ≤ LimitCount` (unless
     255), and the venue AP ≥ `venueCondition[1]`.
   - Never send a shortfall.
3. **Never type a quantity.** The click flow uses `+` only.
4. **Before and after each call:**
   - read `statehook.wallet()` gold and coupons;
   - require reply err 0, the currency down by exactly `qty × price`, and the item in the bag;
   - **any gold or coupon change, or any mismatch:** write `data/shops_stopped`, send a toast, stop (as
     `bagspace`/`makeequip` do).
   - `bot.py` exits with code 42 on a gold drop but not on a coupon drop, so the module must check coupons itself.
5. **Never press:** Global Arena "Add", the lobby Mall, Saint's Trial "+", or any "don't remind" box. Any dialog that
   mentions gold, coupons or Recharge gets Cancel (`safety.cost_dialog`).

---

## 4. Buy policy for Pajeet (Lv99, F2P)

### Global Arena (now): every token on Super Potency Pills
1. **Super Potency Pill, 1 token each, all tokens, no reserve.**
   - **Room to fill:** the formation's potency room is 2,866,976 EXP (tap 10-25). That is 5,734 pills, about 287 days
     of 20 tokens.

     | Ninja | Potency / cap | EXP to cap |
     |---|---|---|
     | Pajeet | 92/99 | 155,622 |
     | Madara | 62/95 | 543,671 |
     | Neji | 24/92 | 725,600 |
     | Naruto | 34/95 | 758,360 |
     | Warm Hinata | 36/92 | 683,723 |

   - **No new work to use them:** `potency` already feeds pills to the lowest-potency fielded ninja.
   - **Today's 81 tokens:** 81 pills = 40,500 EXP. That takes Neji's potency from 24 to about 35: +1,070 near/strategy
     attack and speed, +3,200 HP.
   - **The only guard:** stop when `(pills held + qty) × 500` would exceed the formation's total `exp_to_cap`
     (`statehook.potency()`), because EXP above the cap is lost.
   - When to run it: after the day's Global Arena fights, on scene days (2-13, 17-28).
2. **Traps, not to be bought now:**
   - **Warlord myth (40):** only for Warlord weapon upgrades [R3] → [SSR4] and up (`TEquipUpgrade` 14210431…, 50 /
     170 / 500 each). Those are 1-RI weapons that start from the Saint's Road Lv106 gear Pajeet can't get. Discord's
     "Warlord shards first" is for accounts that already own that gear.
   - **Kaguya wings shards (12) / Kaguya's Guard (1,200):** a Ninja Wings illusion (`needStage` 30000003; Wings unlock
     at Lv110). One Guard = 15 days; it only becomes permanent after **36 activations = 43,200 tokens**. 100 shards
     cost the same 1,200 tokens as one Guard.
   - **Global Arena Halo Proof (6,000):** a permanent +2 % of attribute 29, but it costs 300 days of tokens, the same
     as 6,000 pills (3M potency EXP). Consider it only once the formation's potency is capped. **That is Keshav's
     call; the bot never saves up for it on its own.**

### Saint's Road (after reincarnation; nothing to build before then)
Suggested order once it opens, from Keshav's goals (`docs/ninjas.md`, `docs/power.md`). Each type-1 row is bought up
to its limit only when the points cover it.
1. **Colorful Soul** ×10 (5,000): "replaces any soul". It closes the Purple (Nine-Tail Naruto), Blue (Gossip Neji) and
   Golden (Pain) soul gaps.
2. **Super Potency Pill** ×10 (3,000). This is 300 points a pill, a poor rate next to the Global Arena's 1 token, so
   buy it only after #1.
3. **Socket Jade** ×10 (6,000): extra sockets on the formation's gear.
4. **S Weapon Enhance Talisman** ×10 (3,000), **LV4 Jade Box** ×10 (3,000), **Vigor** ×200 (2,000; Eight Gates).
5. **The Lv100/RI materials** as those features open: Samsara Stone, Jade of Sage, Jinchuriki Awakening Material,
   Hermit Diamond/Jade, Fairy.
6. **Long-term:** the type-3 Warlord gear and Saint's accessories (58k-83k each, one-time, each needs its Budokan at
   full AP). This is the F2P Warlord route players describe. Keshav picks which piece for which ninja, as with
   `makeequip`.

**Never or useless for this account:**
- **King's Stone:** the King's Jade line needs 1,000-2,000 gold to create.
- **Saint's Water (type 4):** burns 45M EXP per 10 points while Pajeet still levels.
- **Bloodline: Magnetism, Reanimation Stone, Deity, Lost Jade:** RI-only systems; buy only once they are actually
  open.
- **The Title Pack (115k):** cosmetic plus title stats; worth it only after everything above.

### Related, out of scope
- **The 1v1 Arena (`TProcessorArena`) has no shop.**
- **`TPvpMall`** (38 rows priced in "Integration") is the **Top Kages Ninja Point Mall** (`TUnstreamizerTopTeam` →
  `TProcessorWindowNinjaPointMall`), not an Arena shop.
- **Elite Match has its own Token Exchange** (`TProcessorWindowTokenExchange`). Elite tokens were 0 on 10-25
  (`SC_CrossServerWar_EliteRecRet.tokens`).

## Still to verify live
- **Global Arena shop:**
  - the server's real prices and any purchase limit (buy 1 pill, compare the token count);
  - the error code for an unaffordable quantity;
  - that `Load()` at scene mount builds the mall UI (else press Mall once);
  - that safety's `mall` template doesn't match the scene's Mall button;
  - the Global Boss route.
- **Saint's Road:** everything live (closed at Lv99), including:
  - whether trial points repeat daily;
  - the meaning of `dailyLimit[0]`;
  - attribute 29 (the Halo's).
