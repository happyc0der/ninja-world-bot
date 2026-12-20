# Jinchuriki Battle (Lv.90): how it works, and how to automate the free part

Offline research, 2026-10-25, from the client code (`%TEMP%\nwswf\TApplication.swf`, via `abcfile.py`)
and the game database (`01000000.bin`, decompressed; offsets below are into the decompressed
file). One look-only probe the same day (the coordinator's) opened the window and captured
`SC_SummonBattle_Field_Ret`; nothing was sent by this research. Packet ids are in
`data/packet_ids.json`; payloads are big-endian. **Check each layout against the first live
capture.**

**In one line:** it is not a PvE floor ladder. It is a **PvP territory map** (the Chinese
original's string group is `ziyuanzhan`, 资源战 "resource war"). There are 200 pages of 9 tailed
beasts. A player holds one beast at a time. Every 5 minutes a held beast drops **Points**, and
Points buy items in the feature's **Mall**. The "floor counter 1" is the page number. **"Skip"
jumps to the typed page and costs nothing.** No button in this feature spends gold or coupons.

| | |
|---|---|
| Opens from | Functions panel, label "Jinchuriki Battle" (unlock Lv.90) |
| Free | browsing pages; **occupying an empty beast**; releasing your beast (collects its Points); Mall purchases (Points only) |
| Costs to avoid | **Grab** (attacks another player's beast: a PvP fight against their formation). No gold path exists. Possible Vitality cost per occupation: unknown, see "Not determined" |
| Limits in the client | none. The server allows **one beast per player** (error 1442 "Already occupying resources"). No daily counter, reset packet or attempt count exists |
| Worth it | **yes, probably**: passive Points → Talent Enchant Stones, Jade of Sage, Colorful Spar… for one request every 8–24 h |

## 1. Which feature this is (confirmed)

- The Functions-panel entry is config `UNLOCK_SummonBattle` **60130068** = `[2,54,2,90,"Jinchuriki Battle"]` (group 2, slot 54, level 90).
- Slot 54 is `CONST_SHORTCUTS.TYPE_Activity_SummonBattle` = 54 (icon `Shortcuts_Activity_SummonBattle`).
- A click runs `TProcessorLobby.ProcessorsShortcutsOnActivitySummonBattle` → `ProcessorPlateSwitch(FProcessorSummonBattle)`.
- Package `Processors.Game.Lobby.SummonBattle`:
  - `TProcessorSummonBattle`: the map plate and all packets.
  - `TWindowSummonBattle`: the beast panel ("Info").
  - `TSummonBattleItem`: one map cell.
  - `TProcessorSummonBattleMall` + `Processors.Game.Windows.Information::TUIWindowSummonBuyGoods`: the Mall.
  - Data classes: `Logics.SummonBattle::TSummonBattleData` and `TSummonBattleReport`, read by `TUnstreamizerSummonBattle`.
- Help text (DB `SummonBattle_STRING_001`, id 70170123), in summary:
  - It unlocks at Lv.90.
  - Capturing a tailed beast provides resources.
  - "Resources will drop once in every 5 minute intervals (Ex. If time occupied is 14 minutes 59 seconds, only 2 drops will be received)".
  - Players from the same platform holding beasts on the same page get a bonus once there are 3 or more of them.
- The Ninjutsu Collection help says "Talent Enchant stone can be exchange in Tailed Beast Jinchuriki Battle shop".
- **Not this feature:**
  - `CS/SC_*FightPet*` (`TProcessorFightPet`) is "Suppress Beasts", a scene boss whose Inspire and speed-up cost gold ("Are you sure you want to spend %0 Gold to inspire?").
  - `SC_TenTail_*` (`Exercise.TenTail`) is an event.
  - `SC_FightingShow_SinglePetRank*` is unrelated.
  - The Inspire/Resurrection/Reborn buttons in the old candidate list all belong to FightPet. Jinchuriki Battle has none of them.
- Older notes need fixing:
  - `docs/menus.md` calls it "Tailed-beast map battles".
  - `docs/progression.md` line 49 calls it "floors".
  - `docs/feature-sweep.md` item 7 says the label was missing. The 10-25 probe found it.

## 2. The map window (`TProcessorSummonBattle`, MovieClip `MC_SummonBattle`)

| Element | What it does | Cost |
|---|---|---|
| `MC_Field_1..9` (9 cells, `TSummonBattleItem`) | The beast picture (`summon_Img_<level>`), the holder's platform flag (`summon_flag_<AgentStr.Pic>`, the "FB" banner) and a "self" icon on your own beast. Its button `BTN_Occupy` (labelled **"Info"** on screen) opens the beast panel | free (no packet) |
| `TF_Score` ("Points: N") | your Points, from the last `Field_Ret` | — |
| `BTN_Shop` ("Mall") | opens the Mall | free |
| `BTN_Myself` ("My Jinchuriki") | jumps to the page holding your beast. Visible only when `my_field_id > 0` | free (`Field_Req`) |
| `BTN_Prev` / `BTN_Next` (arrows), `TF_Page` (the "1", digits only) | page ±1 / the typed page. 200 pages (`TSummonBattle` row count × 9, `PAGE_NUM` = 9) | free (`Field_Req`) |
| `Btn_Page` (**"Skip"**) | goes to the page typed in `TF_Page` (`OnTurntoPage`). It is a "go to page" button, not a battle skip | free (`Field_Req`) |
| `MC_Report.TF_Report_0..4` | the last 5 defence reports: "%who% challenged you %when%, You lost/You won," (STRING_ARENA). `IsWin` = the attacker won | — |
| `BTN_Help` (hover), `BTN_Close` | help tip; back to town | — |

Opening (`Mount`) sends `CS_SummonBattle_Field_Req [page]` for the page last viewed this session (1 at first). Nothing about this feature is sent at login.

## 3. The beast panel (`TWindowSummonBattle`, MovieClip `MC_sumonPanel`)

Text fields:
- `TF_Username`, `TF_Level`.
- `TF_FightValue`: the holder's **PvP** power.
- `TF_ColdTime`: the occupation countdown.
- `TF_Basic`: the base Points per drop.
- `TF_Addition`: the platform bonus %.
- `TF_Output`: the Points per drop with the bonus.

Which button shows depends on who holds the beast:

| Beast state | Button shown | Sends | Notes |
|---|---|---|---|
| empty (holder id 0/0; name "--") | **`BTN_Occupy`** | `CS_SummonBattle_Occupy_Req [option][page][slot]` | the options `MC_opt_1..3` can be ticked only here (default 1) |
| another player's | **`BTN_Grab`** (= attack) | the same request. The reply's fight flag = 1 starts a PvP battle (`BattleType_SummonBattle` = 34, arena background) against the holder's formation; afterwards `TurnBackSummonBattle` returns to the map | options are locked (sent as 1). **Never press it in the free recipe.** |
| yours | **`BTN_Cancel`** (= release) | a confirm "Confirmed to released tailed beast?" (80002371), then OK → `CS_SummonBattle_Finish_Req` | when the countdown reaches 0 with the panel open, the client opens this confirm by itself |

- No dialog in the window mentions gold, coupons or silver. The client checks nothing (no level, Vitality or currency checks) before sending Occupy/Grab.
- **Options 1–3** are probably the occupation length. Server config 99000004 = `[[8,1],[16,2],[24,3]]` reads as hours → option. The client never reads it, so this is unverified.
  - It fits the probe: both page-1 holders' end times were 16.7 h and 17.6 h after the capture, longer than 16 h, so they had picked 24 h.

## 4. Data (game database)

**`TSummonBattle`** (RESOURCEID 16777452, count at offset **22491167**, 200 rows):
- Layout: `[u32 page][S Level json]`. Level = the 9 slots' beast levels.
- A beast's level picks its picture and its base output (config 99000005).
- Output is Points per 5-minute drop = 12 drops an hour. "Best" is slot 1 of the band's first page.

| Pages | Slot levels 1–9 | Points/drop by slot | Best slot: per hour / per 24 h |
|---|---|---|---|
| 1 | 1,2,2,2,3,3,3,4,4 | 100,90,90,90,80,80,80,70,70 | 1,200 / 28,800 |
| 2–3 | 2,3,3,3,4,4,4,5,5 | 90 … 60 | 1,080 / 25,920 |
| 4–5 | 3,4,4,4,5,5,5,6,6 | 80 … 50 | 960 / 23,040 |
| 6–10 | 4,5,5,5,6,6,6,7,7 | 70 … 40 | 840 / 20,160 |
| 11–20 | 5,6,6,6,7,7,7,8,8 | 60 … 30 | 720 / 17,280 |
| 21–50 | 6,7,7,7,8,8,8,9,9 | 50 … 20 | 600 / 14,400 |
| 51–100 | 7,7,7,8,8,9,9,9,10 | 40 … 10 | 480 / 11,520 |
| 101–150 | 7,8,8,8,9,9,9,10,10 | 40 … 10 | 480 / 11,520 |
| 151–200 | 8,9,9,9,9,10,10,10,10 | 30 … 10 | 360 / 8,640 |

- **Config 99000005** (base output): `[[1,100],[2,90],[3,80],[4,70],[5,60],[6,50],[7,40],[8,30],[9,20],[10,10],[11,10]]`.
- **Config 99000006** (platform bonus by how many beasts on the page belong to the holder's platform group, the holder included): `[[1,0],[2,0],[3,10],[4,10],[5,20],[6,30],[7,40],[8,50],[9,60]]`, in %.
  - Output = base + base × bonus / 100 (`TWindowSummonBattle.UpText`).
- **Config 99000002**: the platform groups (agent ids that count as one platform). The first group lists most agents; others include `[53,65]`, `[54]`, `[70,109]` …
- **`AgentStr`** (16777453, offset 22496921, 125 rows): `[u32 agent][S name][u32 Pic]`.
  - Agent 70 = "facebook", Pic 10004, which is the "FB" banner. Agent 109 is in the same group.
  - Both page-1 holders in the probe were agent 70.
- **Config 99000001** = 90: the unlock level.
- **Config 99000003** = `[{"type":3,"code":0,"amount":20}]` and **99000007** = 14100010 ("Lv.5 Silver Card"): the client never reads either, so their purpose is unknown.
  - Reward type 3 is Vitality (`docs/vitality.md`), so 99000003 might be a 20-Vitality cost or reward.

**Mall, `TSummonBattleMall`** (16777454, offset **22499214**, 8 rows):
- Layout: `[u32 id][u32 item][u32 price in Points][u32 amount][u32 tab][u32 hero]`.
- All rows have amount 1, tab 1 and hero 0. No daily limit is in the table or the client.

| Item | Price (Points) |
|---|---|
| Colorful Spar 14107010 | 100 |
| Jade of Sage 14107119 | 200 |
| Soul Refining Pill 14100021 | 200 |
| Fairy 14107003 | 600 |
| Artifacts Core 14111311 | 1,000 |
| Chakra Nature Pack 14111390 | 2,000 |
| Badge Refine Talisman 14111341 | 2,000 |
| Talent Enchant Stone 14111424 | 2,000 |

Buy window (`TUIWindowSummonBuyGoods`):
- Its text is "Confirm to use %0 Points to exchange?" (80002365), with %0 = price × count.
- The count is capped at floor(Points / price), but **never below 1**, so with too few Points the client still sends 1 and the server refuses.
- The toast on success is "Redeemed successfully".
- Jade of Sage feeds the Forbidden Jutsu Lab practice. Colorful Spar feeds Enchant (`docs/enchant.md`).

## 5. Packets

| Message | Layout |
|---|---|
| CS_SummonBattle_Field_Req 25263206 | `[i32 page 1-200]`. Sent on open, on every page change, and after every Occupy/Finish/Buy reply. Read-only |
| SC_SummonBattle_Field_Ret 18381926 | `[u32 err]` (≠0 → error toast), then `[i16 n]` n× beast, then `[i16 r]` r× report, then `[i32 points][i32 my_field_id]` (the page holding your beast, 0 = none). See the two lists below |
| CS_SummonBattle_Occupy_Req 25263207 | `[i32 option 1-3][i32 page][i32 slot 1-9]` (`PerformPacket_CS_SummonBattle_Occupy(page, slot, option)` writes the option first). Occupy and Grab are the same request |
| SC_SummonBattle_Occupy_Ret 18381927 | `[u32 err][u32 ?][u32 ?][u32 fight]`. On err 0 the client hides the panel and re-requests the page. **fight = 1 → a battle follows** (type 34). The two middle fields are unused by the client |
| CS_SummonBattle_Finish_Req 25263209 | (empty). Releases your beast |
| SC_SummonBattle_Finish_Ret 18381929 | **no error field**: `[u32 seconds_held][u32 points_obtained]`. Shows "Occupation finished\nOccupation time：%0\nObtain recource：%1" (80002370), then re-requests the page |
| CS_SummonBattle_Buy_Req 25263208 | `[u32 item template id][u32 count]` (`ProcessorOnMallBuy(_, count, item)`; the item id, not the Mall row id) |
| SC_SummonBattle_Buy_Ret 18381928 | `[i32 err]`. 0 → page refresh + "Redeemed successfully" |

Beast entry in `Field_Ret` (`TUnstreamizerSummonBattle`):

```
[i32 page][i32 slot][i32 agent][i32 occupy_end (Unix s)]
[u32 id_hi][u32 id_lo]                       (holder; 0/0 = empty; ours = SLogicsCore.Character.Identifier0/1)
[u32 len + UTF-8 tag, skipped]               (e.g. "facebook1")
[u32 len + UTF-8 name][u32 level][u32 pvp_hi][u32 pvp_lo]
[u32 ?][i16 m] m×[u32]                       (probably the holder's formation hero ids)
[u32 ?]
```

Report entry: `[u32 ×4][u8][u32][u32][u32 len + UTF-8 nick][u32][u32 when (Unix s)][u16 attacker_won]`.

- The client's `SC_SummonBattle_Reward` handler is not registered (dead code). The packet range has only these 4+4 ids (`PACKETID_*_SummonBattle_Base..End`).
- **Probe check (10-25):** the captured page 1 decodes with this layout.
  - n = 9 (the 2 bytes `0009`). Slot 1 = page 1, agent 70, ends 1793027853 (10-26 15:17 UTC), tag "facebook1", name "Yatagarasu", level 3050 (shown raw; probably RI×1000 + level, unverified), PvP 1×2³² + 0x419c88c0 = 5,395,744,960, m = 5 (11100023, 11500257…).
  - Slot 2: page 1, agent 70, ends 10-26 16:10 UTC.
  - The note listed the count as `00000009`. The client reads an i16 there, so check the raw bytes.

**Server error codes** (TErrorCode; the client has no feature-specific ones). Codes 1440–1443 sit together after the Global Battle codes and fit this feature; the mapping is unconfirmed:

| Code | Text |
|---|---|
| 1440 | "Unable to occupy personal resources" |
| 1441 | "Unable to find player information" |
| 1442 | "Already occupying resources" (one beast per player) |
| 1443 | "Protection shield activated on player, unable to snatch" (a Grab target can be shielded) |
| 1448 | "No enough points!": possibly the Mall |

## 6. Costs

- **Gold/coupons: none.** No class in the feature reads gold or coupons, opens a gold confirmation or has a "don't remind" box. The Mall spends Points only.
- **Silver: none.**
- **Vitality: unknown.** No client check exists. The unused config 99000003 (20 × reward type 3 = Vitality) could be a per-occupation cost. Measure it on the first live occupy.
- **Grab** costs a PvP fight against a much stronger holder (page 1's holder shows 5.4 billion PvP power). Whether a lost grab costs anything is unknown. Leave it out.

## 7. Bot recipe (free part only)

Open the window once per game load before any direct send. `UpdateUI` writes to `FMainPanel`, so a reply arriving before the window has been built would throw, the same guard as `nwFortify`.

A statehook sender set could expose the client's own methods on `TProcessorSummonBattle`:
- `PerformPacket_CS_SummonBattle_Info(page)`: read-only.
- `PerformPacket_CS_SummonBattle_Occupy(page, slot, option)`: Python checks the slot is empty first.
- `PerformPacket_CS_SummonBattle_Finish()`.
- `ProcessorOnMallBuy(null, count, item)`.

Clicking works too: Info → Occupy, or Release → OK.

1. **Open** with `ui.open_function(bot, "Jinchuriki Battle")`. Wait for `SC_SummonBattle_Field_Ret` (page 1, err 0). Read `points` and `my_field_id`.
2. **If `my_field_id > 0`** (a beast is held):
   - `Field_Req [my_field_id]` and find our slot (id = ours, or our name).
   - If `occupy_end ≤ server time`: release it. `Finish_Req` (or Release → OK) → `Finish_Ret [seconds][points]`; then the next `Field_Ret` shows `my_field_id = 0` and points raised by that amount.
   - Otherwise stop and come back at `occupy_end`.
3. **If `my_field_id == 0`** (none held): if the last run had a beast, look at the reports first (`attacker_won` = it was taken), and log the change in points.
   - Find an empty slot (id 0/0) with `Field_Req`, page by page from page 1, and pick the highest-output empty slot on the first page that has one.
   - Cap the scan (e.g. 20 pages a run) and remember where empties were.
   - Optionally prefer a page with ≥ 2 other same-group holders (+10% at 3).
4. **Occupy** it with `Occupy_Req [option][page][slot]`.
   - First live run: use option 1. Check that `occupy_end − now` ≈ 8 h, and that `military_orders` (SC_Account_CharBaseInfoUpdate) and gold did not change.
   - After that, use the longest option that proves free.
   - Confirm: `Occupy_Ret` err 0 **and fight = 0**, then the refreshed `Field_Ret` shows our name in that slot and `my_field_id = page`.
   - If fight = 1 on an "empty" slot (an NPC or someone took it first): let the battle finish, record it, and stop for the day.
   - Errors:
     - 1442 → go to step 2.
     - 1440 / 1441 / 1443 → try the next empty slot.
     - Anything else → stop and log it.
5. **Mall** (Keshav picks the items and their order): `Buy_Req [item][count]` with `count = points // price`, never when `points < price`. Confirm `Buy_Ret` err 0 and a points drop of price × count in the next `Field_Ret`.
6. **Schedule:** the module runs at `occupy_end` (or hourly); one beast at a time; no daily reset to wait for.
7. **Never:** `BTN_Grab` on a held beast, or ticking options on someone else's beast (they are locked anyway).
   - Stop the module for the day if gold or coupons ever change around a send. Do the same for Vitality, until it is known to be free.

## 8. Worth it?

**Probably yes.**
- It costs one occupy and one release per 8–24 h, plus Mall buys. It needs no fights, and no gold path exists.
- A level-6 beast (page 21–50, slot 1) held for 24 h = 288 drops × 50 = 14,400 Points: 7 Talent Enchant Stones, or 72 Jade of Sage, or 144 Colorful Spar. The platform bonus can add 10–60%.
- The real yield depends on:
  - which empty beasts exist (page 1 was full of FB-platform players on 10-25);
  - whether someone grabs ours (then we lose the remaining time, and possibly the Points; unknown);
  - whether occupying costs Vitality.
- Our Battle Points (~699k PVE) are not comparable with `TF_FightValue` (PvP). For a later "is a grab winnable" check, compare our PvP value (`SC_Account_UserFightVauleRet` `pvp`, statehook `_fight_value`) with the holder's.

## 9. Not determined offline

- **Option 1/2/3:** what each means (8/16/24 h is likely), and whether occupying costs **Vitality** (config 99000003) or anything else server-side.
- **Empty beasts:** whether occupying one ever starts a fight (the fight flag).
- **End of an occupation:** whether the server pays out and frees the beast by itself at `occupy_end` (pushing `Finish_Ret`?), or only when the holder releases it.
- **When grabbed:** what happens to the Points the beast had built up.
- **Server rules:** shield length (1443), any grab or daily caps, and cooldowns. The client has no such counters.
- **Our agent id/platform group**, and so whether the bonus can apply to us.
- **The error-code mapping** (1440–1443, 1448).
- **The unknown `u32` fields:** the two in `Occupy_Ret`, and the ones in the beast and report entries.
- **Screen positions** of `MC_Field_1..9`, the options' labels and the panel buttons. The art is in the lobby texture SWF, not in TApplication.swf, so clicking needs a live mapping pass.
- **How many pages have empty beasts** on this server.

Statehook decoders worth adding: `SC_SummonBattle_Field_Ret`, `SC_SummonBattle_Occupy_Ret`, `SC_SummonBattle_Finish_Ret`, `SC_SummonBattle_Buy_Ret` (layouts above).
