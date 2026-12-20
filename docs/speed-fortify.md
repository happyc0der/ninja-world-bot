# Faster Fortify: sending the client's own strengthen request (research, 2026-10-23)

**Status: research only, nothing built or sent.** Everything here comes from the offline disassembly of
`TApplication.swf` (`abcfile.py ... dis`) and from the tap recording of 10-22/10-23
(`.claude/worktrees/funny-curran-6ee9b5/logs/tap/*.jsonl`: 212 `SC_SmithyStrengthenResponse`, all from
the click flow). No game, CDP or lock was touched.

Short version:
- The request is `[u32 uid0][u32 uid1][i16 n][n x u8 option]`. The free press is **n = 0**: an empty
  options list.
- **The options are the gold boxes, and "0" is not the free value.** Option 0 is **Discount**, 1 is
  **2x Fortify** and 2 is the hidden "Cancel cooldown". Each costs 10 gold.
- The sender `TProcessorSmithy.PerformPacket_CS_Strengthen(uint, uint, Vector.<int>)` doesn't need
  the window, but its third argument can't come from JavaScript.
- So expose one small new wrapper method, `nwFortify(uid0, uid1)`. It always passes an empty
  `Vector.<int>` and repeats the client's own checks. Expose it next to the existing no-argument
  cooldown query `PerformPacket_CS_StrengthenColdTime`.
- A run would take about 15 s instead of 50-155 s.
- **Fortify itself gets no faster.** The server's cooldown allows about 30 presses an hour either
  way. What drops is the bot time: about 3 h a day becomes about 15-20 min.

## 1. The request: `CS_SmithyStrengthenRequest` (25234944)

### The sender

`Processors.Game.Lobby.Smithy::TProcessorSmithy.PerformPacket_CS_Strengthen(hi:uint, lo:uint, options:Vector.<int>)`
(m19890) does this:

```
FEquipIDHigh = hi; FEquipIDLow = lo           // kept for the reply (see 2)
p = SNetworkCore.PacketAcquire(PACKETID_CS_SmithyStrengthenRequest)
p.Data.writeUnsignedInt(hi)
p.Data.writeUnsignedInt(lo)
p.Data.writeShort(options.length)
for each o in options: p.Data.writeByte(o)
SNetworkCore.Transceiver.PacketTransmit(p)
```

The packet holds only these fields. It has **no hero, no slot and no silver amount**: the server finds
the piece by its 64-bit instance id alone.
- `hi` = `TEquipment.Identifier0` and `lo` = `Identifier1`.
- These are the two u32s at the start of every item record, in wire order (`TEntity64.Coerce`, called
  from `TUnstreamizerInventory.UnstreamizationPerform_CommonProperties`).
- They are exactly `statehook.equipment()`'s `uid = (uid[0], uid[1])`.

### Who calls it, and where the options come from

The only caller is the window. `TProcessorSmithy.ResourcesPerform_UILocations` wires
`FProcessorWindowSmithy.StrengthenNetWork = PerformPacket_CS_Strengthen`, which feeds
`SmithyWindowStrengthen.FStrengthenNetwork`. The press then goes like this:

1. **`SmithyWindowStrengthen.OnStrengthenBtnClick`** (the Fortify button):
   - It runs `VerificationStrengthen()`, the client-side refusals listed below.
   - It builds `FParameter`. For each of the 3 option boxes `FActivitysActiveTask[i]` whose frame
     label is `'ok'` (ticked), it pushes `CONST_SMITHY.STRENGTHTYPEARRAY[i]`.
   - It sets `FCostGold = FParameter.length * COST_CREDIT` (10).
   - If the cost is over 0, it shows the gold confirmation, unless that dialog's "don't ask again"
     (`IsSelected`) is set. Otherwise it calls `OnStrengthenConfirmationOk` directly.
2. **`OnStrengthenConfirmationOk`** calls
   `FStrengthenNetwork(FReciveEquipment.Identifier0, FReciveEquipment.Identifier1, FParameter)` and
   sets `FCurrentState = STATE_STRENGTHEN` (1).

The option boxes:

| Box (index) | On screen (fortify.py `GOLD_BOXES`) | Option byte (`STRENGTHTYPEARRAY = [1, 0, 2]`) | Description string | Cost |
|---|---|---|---|---|
| 0 | "2x Fortify" (614, 362) | **1** | "2x Fortify, to fortify 2 levels at a time!" | 10 gold |
| 1 | "Discount" (614, 401) | **0** | "Discounted Fortify, charges 80% Silver of the normal fortify!" | 10 gold |
| 2 | hidden (`ActivityUIDispath` sets `visible=false` on `StrengthenItem_2`) | **2** | "Cancel cooldown, won't add cooldown after the fortification!" | 10 gold |

**Which UI states set the options:**
- `OnActivitysActiveTaskClick` toggles a box between `'ok'` and `'cancle'`.
- Box 0 also sets `SLogicsCore.KaguyaData.IsSelectDoubel`, which is used only to pick the fly text.
- Box 1 also shows the 80% price label (`FMC_Discount`).
- `ResetActivity()` unticks all three and empties `FParameter`. It runs from `Reset`, which happens
  when the panel is shown or hidden (`Visible` → `OnEquipSlotClick`) or the piece slot is clicked.
  Choosing another piece (`ReciveEquipment`) does **not** reset the boxes, so a ticked box can stay
  ticked across pieces. That is why fortify.py checks the boxes before every press.

**Pinning the free value:** the free press is an **empty list** (`i16 0`, no option bytes). The 10-gold
choices are **any** entries, including the byte 0 (Discount). If the list stays empty, no gold flag
can be sent.

The client sends 3 more requests, none of them for fortifying:
- **The cooldown query** `CS_SmithyRequestColdTime` (25231621) from `PerformPacket_CS_StrengthenColdTime`
  (m19891). It takes no arguments and carries the fixed payload `[i16 1][u8 6]`: a list of one
  cooldown type, 6 = strengthen (`BASE_INFO[6]`). The window sends it in `TProcessorSmithy.Mount`
  (every time Fortify opens), and the lobby's `ProcessorAccountOnUserUpdateStrengthenCD` sends it via
  `UpdateCDTime`. It is a read-only query.
- **The gold cooldown clear** `CS_SmithyStrengthClearTime` (25234948), from
  `PerformPacket_CS_ClearTime` (m19899). It is empty and sets `FClearTimeWating`. The window wires
  it as `ClearTime`/`OnClearTime` in `TProcessorSmithy.<init>`, and the sidebar `>>` path
  (`TWindowConstantly.StrengthenClearTime`) sends it too. The cost is
  "Clearing cooldown costs %count% Gold" (`ConsumerConfirm_Smithy_ClearCD`, ceil(minutes left)).
  **Never expose or call it.**
- **The Kaguya privilege query** `C_S_Privilege(1)`, which `SmithyWindowStrengthen.Update` sends.
  Its answer is `SC_Dark_Bright_Privilege`.

### The client's own refusals (`VerificationStrengthen`, m44127)

The client refuses a press itself, so nothing is sent, in these cases:

| Check | Fly text |
|---|---|
| `FStrengthenNetwork` is null (UI not wired yet) | none, just returns |
| The Fortify button shows `'Disable'` (no piece selected) | none, just returns |
| Cooldown text red, i.e. `TimingTime > CHANGEREDMINUTETIME*60` = **1200 s**, while hidden box 2 is unticked and Kaguya's free no-CD count `KaguyaData.Type_Count_Vector[1] == 0` | STR102 "Please fortify after the cooldown!" |
| `CreditSilverCoin < FStrengthenConsume` (TBuildConsume `Quality*1000 + level`) | STR106 "Not enough Silver, cannot fortify!" |
| `GetMainLevel() <= piece.UpgradingLevel` | STR107 "...cannot surpass character level..." |
| (`ReciveEquipment`) piece level ≥ `StrengthenMaxLevel` 220 | STR112 "Already the level cap, cannot upgrade!" |

The client checks only the **main** character's level. The lower cap on bench ninjas (Warm Hinata
Lv87 on 10-22) must therefore come from the server, with an error code that was never recorded:
it happened at 09:24, before the tap recording starts at 14:37.

## 2. The reply and the cooldown

### `SC_SmithyStrengthenResponse` (18353664)

The handler is `TProcessorSmithy.PerformPacket_SC_Strengthen` (m19887). It reads
**`[u32 result]`**, and on 0 also **`[u16 new level][u32 cooldown seconds left]`**. Payloads are 16
bytes: 10 used plus padding.
- **Error:** `EffectGenerateTextByErrorCode(result)` (a floating text) and return.
- **Success:**
  1. `window.StrengthenLevel`, then `window.StrengthenCDTime`. This sets the shared
     `TTimeCoolDown(TIME_COOLDOWN_Strengthen)`, the same digest the account messages update.
  2. `window.Update()`. On the Strengthen tab this sends the Kaguya privilege query. It shows a fly
     text and refreshes the piece only if `FCurrentState == STATE_STRENGTHEN`.
  3. If `CheckEquipOnFieldHero()` (FEquipIDHigh/Low worn by a `Mounted`, i.e. fielded, hero, as
     equipment or S.Wpn), it calls `FOnUserTotalFightingPowerReq`, the BP refresh.
- A level jump of +2 is the 2x box (STR103) or Kaguya's "Enhancement Crit" (STR113, no text). F2P
  presses are +1.

**The existing decoder** `statehook._smithy_strengthen` reads exactly these fields: `{level, cooldown}`
or `{error, error_text}`. That is complete.

**What arrives with each reply.** Every one of the 212 recorded replies came with these, all success:
- **In the same batch (same ms, before the reply):**
  - `SC_Account_CharBaseInfoUpdate` (silver only, the new total);
  - `SC_Account_UserFightVauleRet` (BP);
  - `SC_Backpack_InventoryNtf` (the piece with its new level; `statehook.equipment()` applies it
    by uid).
- **About 0.1-0.3 s later**, the answers to the client's follow-up requests:
  `SC_Dark_Bright_Privilege`, `SC_Account_CharBaseAttributeRet`, `SC_Heros_Pvp`.
- **Silver** went down 2,880 for Lv19→20, ~325k at Lv85 and ~545k at Lv95. Silver is ~3.16 B, so it
  is no constraint.

### Cooldown mechanics (from the 212 replies)

- **The server's rules:**
  - Each press adds **120 s**. The recorded value is ~118 because about 2 s pass between presses.
  - From 0, the replies read 120, 237, 355 ... 1301.
  - The client allows a press while `cd ≤ 1200 s`, so a burst from 0 is **11 presses**, ending at
    ~1290-1314 s.
  - The timer counts down in real time.
  - The sustained limit is **one press per 120 s = 30 per hour**, however the presses are sent.
- **The cooldown query** (`CS_SmithyRequestColdTime`) is answered by `SC_Account_CharBaseInfoUpdate`
  with type 6 = `[u32 seconds][u32 25231621][u32 0]`. The middle word was the request's own id in
  all 50 recorded entries.
  - That type is decoded already: `_char_base_info` puts it in `strengthen_cd`.
  - It arrives at login and each time Fortify opens (e.g. 14:37:23 → 96 s, 15:10:15 → 711 s).
- **Does the server reject presses during cooldown? Not verified.** All 212 recorded replies are
  successes, because the client never sends above 1200 s.
  - `TErrorCode` has the likely answers: **15 "Enhancement CD"**, 13 "Not enough silver",
    16 "Not enough gold or coupons", 243 "Highest enhancement level reached", 4 "Item not found",
    19 "Equipment level too low", 42 "Enhancement CD is 0" (for the clear).
  - An error reply probably costs nothing, but nobody has seen one.
  - The design below never relies on the server for this: it repeats the client's 1200 s rule before
    every send.
  - A deliberate over-cap probe would send something the real client never does. It needs Keshav's
    explicit OK and isn't needed.

## 3. Does the sender need the window?

- **The sender: no.** `PerformPacket_CS_Strengthen` only stores the uid halves and writes the
  packet. It reads no selection or UI state. `TProcessorSmithy` is built with the lobby
  (`TProcessorLobby.ConstructProcessorsWindows`), so it exists from login.
- **The reply handler: needs the window to have been opened once in this game load.**
  - The handler's routines are registered at construction (`TProcessorGame.<init>` →
    `PacketRegisterRoutines`). The lobby forwards the whole `SC_Smithy_*` range to the processor
    (`PacketPerform_ProcessorSmithy`), so replies are always handled.
  - `TProcessorWindowSmithy.Update` uses `FTabs`, and `OpenUpdate` uses `FMC_Kaguy_Icon`. Both are
    created only in `ResourcesPerform_UIDispatch`, the first time Fortify opens.
  - **If Fortify was never opened**, the handler throws a null reference after storing level and
    cooldown. The BP refresh and the Kaguya query are then skipped.
  - **The server isn't affected,** and the tap still captures the reply (the tap runs before
    `PacketProcess`). It is still untidy, so the wrapper refuses until the UI exists.
  - The loaded flag is `TProcessorGame.FIsResourcesLoadCompleted`. It is set at the end of
    `ResourcesPerform_UILocations` and stays set after the window closes.
- **When the UI was loaded once (window closed now):**
  - A direct send leaves `FCurrentState` at `STATE_READY`, so `Update` shows no fly text and doesn't
    touch `FReciveEquipment`. That field is null after a close (`ResetInterface`), and touching it
    would throw.
  - The BP refresh and the Kaguya query still run, so the traffic after each press matches the click
    flow.
  - The client's own copy of the piece is updated by the server's `SC_Backpack_InventoryNtf`, as for
    a click.
- **JavaScript can't call it directly.** `ExternalInterface` passes a JS array as an AS3 `Array`,
  which fails the `Vector.<int>` coercion.
  - Passing null would get through the coercion and then throw at `options.length`, **after**
    `PacketAcquire` (a leaked pooled packet).
  - So `PerformPacket_CS_Strengthen` must **not** be registered as a callback. It needs a wrapper
    that builds the empty vector in AS3.

## 4. Proposal

### What to expose

This follows the pattern of the 10-22 test (`statehook._patch_send_test`), behind a new flag
`statehook.SEND_FORTIFY`, off by default.

| Callback | Implementation | Arguments | Why it is safe |
|---|---|---|---|
| `__nwSmithyCD()` | existing `TProcessorSmithy.PerformPacket_CS_StrengthenColdTime` | none | the fixed `[1][6]` query the window sends when it opens; read-only |
| `__nwFortify(uid0, uid1)` → int | **new** instance method `TProcessorSmithy.nwFortify(hi:uint, lo:uint):int` | two u32 | it can only send the free press, through the client's own sender, for formation gear, under the client's cooldown rule |

`nwFortify` in AS3 terms. Every name it uses already exists in the ABC: reuse the multinames from
`PerformPacket_CS_Strengthen`, `CheckEquipOnFieldHero`, `Mount` and `PerformPacket_SC_ClearTime`.
The only new strings are the method and callback names.

```
function nwFortify(hi:uint, lo:uint):int {
    if (!FIsResourcesLoadCompleted) return 4;        // Fortify UI never built this load: reply handler would throw
    FEquipIDHigh = hi; FEquipIDLow = lo;
    if (!CheckEquipOnFieldHero()) return 1;          // not worn by a fielded hero (equipment / S.Wpn)
    if (SLogicsCore.Character.TimeCoolDowns.GetDigestByIdentifier(CONST_COMMON.TIME_COOLDOWN_Strengthen)
            .TimingTime > CONST_SMITHY.CHANGEREDMINUTETIME * 60) return 2;   // the client's red-timer rule
    PerformPacket_CS_Strengthen(hi, lo, new Vector.<int>());   // always empty: no gold option can exist
    return 0;
}
```

Bytecode notes:
- Copy `init_scope`/`max_scope` (14/15) from `PerformPacket_CS_StrengthenColdTime`.
- Use `max_stack` 5 and 3 locals.
- `new Vector.<int>()` = `getlex Vector; getlex int; applytype 1; construct 0`, exactly as in
  `SmithyWindowStrengthen.ActivityLocation`.
- Register both callbacks in `TProcessorSmithy.<init>`, right after `constructsuper 2`, inside the
  same try/`ExternalInterface.available`/catch block as `_patch_send_test`. That runs once per lobby
  construction, so a re-login re-registers them on the new instance.
- **New infrastructure:** `abcfile` needs an `add_method(abc, cls, name, params, ret, code, ...)`
  helper. It appends a `methods` entry, a `bodies` entry and an instance trait (kind 1, disp_id 0).
  The ABC parser and writer already round-trip all of these.
- Check it with `check_body` and `statehook.py check`: only the two bodies change, plus one new
  body.
- If any name or pattern is missing after a game update, the patch must raise, so fpsboost loads
  the SWF without it and the bot falls back to the click flow.

Done in Python before each call:
- the level cap (min of main level, hero level and the learned cap; under 220);
- the formation order;
- the uid range check (two ints in [0, 2^32)).

Optional later: the level check inside `nwFortify`, through
`FProcessorWindowSmithy.FWindowStrengthen.GetEquipmentByID(hi, lo).UpgradingLevel` against
`GetMainLevel()` (private fields; same-ABC namespaces).

### The fortify.py loop (direct mode, click flow as the fallback)

```
ready(): cd_est() <= 1200 (or == 0 to keep today's cadence) from the tap: newest of
         SC_SmithyStrengthenResponse.cooldown and CharBaseInfoUpdate.strengthen_cd, minus elapsed.
run(bot):
  tap hooked and __nwFortify present?            else -> click flow (today's run())
  t = now; __nwSmithyCD(); cd = wait CharBaseInfoUpdate.strengthen_cd (1 s)   # what opening the window sends
  if cd > 1200: return "cooldown"
  main = roster()[0].level; team = statehook.team()  (in_team only, list order)
  pieces = for hero in team: equipment()[hero] items with kind == "equipment", slots 0..5
  for piece in pieces:                             # Keshav's order: character, then weapon top to bottom
      cap = min(main, hero.level, learned cap)     # data/fortify_caps.json as today
      while piece.level < cap and presses < MAX_CLICKS:
          if cd_est > 1200: stop run (cooldown)
          t = now; rc = __nwFortify(*piece.uid)
          rc 4 -> click flow this lap (it builds the UI); rc 1 -> formation changed: re-read team, next piece;
          rc 2 -> stop run (cooldown)
          r = wait_for("SC_SmithyStrengthenResponse", t, 3 s)
          None -> stop direct mode, trail + log, click flow next lap
          r.error: 15 -> stop (cooldown); 13 -> stop (silver); anything else -> learn cap = piece.level, next piece
          verify (same batch): InventoryNtf has piece.uid at r.level; r.level == old+1 (+2: log loudly);
                 CharBaseInfoUpdate silver went down; **no gold change** (else: stop fortify for the day + notify);
                 r.cooldown ≈ cd_est + 120
          piece.level = r.level; cd_est = r.cooldown at reply time
          sleep(PACE)                               # 1.0-1.5 s, see below
```

**What to verify at each step:**
- the reply's result and level;
- that the InventoryNtf has the same uid;
- the silver delta. It can be checked exactly against TBuildConsume `Quality*1000 + level` if that
  table is parsed into `data/`; otherwise check that silver went down;
- that gold is unchanged;
- that the cooldown grew by about 120.

**The click fallback:** today's `run()` as it is now. It is used:
- when the tap or the callbacks are missing;
- when the wrapper returns 4;
- when a reply doesn't arrive or doesn't match.

### Timing

| | Click flow (now) | Direct (proposed) |
|---|---|---|
| Overhead per run | ~30-40 s: to town, open, tab, character, OCR | ~0.2 s cooldown query, no navigation |
| Per press | 1.6-4.7 s apart, plus ~13-15 s per piece switch (tap, 10-22) | 0.1-0.3 s round trip (10-22 test: 0.11-0.26 s) + pacing |
| 11-press run | 50-107 s on the 10-22 evening; 155 s average (caller's figure) | ~12-18 s at 1.0-1.5 s pacing; ~3 s unpaced |
| Per day | ~181 min | ~15-20 min (about 70 runs) |
| Fortify levels per hour | ~30 (cooldown-bound) | **~30, unchanged** |

### Things that would happen faster than the normal client allows

1. **Press rate.** The client has no minimum gap: `OnStrengthenBtnClick` doesn't check
   `FCurrentState`, so a person can press as fast as replies come back. Still, wait for each reply
   and pace at **≥1.0 s**. The click flow's fastest gap was 1.6 s.
2. **Fortify without the window open.** The real client can't do this: the button lives in the
   window. The server only sees the window open through `CS_SmithyRequestColdTime` (plus the Kaguya
   query on Update). Sending `__nwSmithyCD()` at the start of each run reproduces that.
3. **Instant piece switching.** The client needs two clicks to change piece. The server sees only
   the timing.
4. **No client-side `VerificationStrengthen`.** The wrapper repeats the cooldown and fielded-hero
   checks, and Python does the level cap. Without them, the server would be the only judge.
5. **Kaguya's free no-CD presses** (`Type_Count_Vector[1]`, paid privilege) would let the client go
   past 1200 s. The wrapper doesn't (that is deliberately conservative).
6. **Exposure.** Any script in the game frame could call `__nwFortify`, the same as the 10-22
   callbacks. The worst it can do is a free fortify of formation gear under the cooldown rule.

### Before it goes live (needs Keshav's OK, Manual mode)

1. Offline: the patch, `statehook.py check`, and a byte diff showing only the intended bodies
   changed.
2. One load with `SEND_FORTIFY`:
   - Check that `__nwSmithyCD()` is answered by `strengthen_cd` within 0.3 s.
   - Check a refused call first: with cd > 1200, expect rc 2 and no reply.
3. Then one `__nwFortify` on a formation piece below its cap, with cd ≤ 1080. Expect error 0,
   level +1, cooldown +~120, the InventoryNtf, silver −expected and gold unchanged, plus a
   screenshot showing no stray UI.
4. Then a watched full run.

### Files

- `TApplication.swf`, cached at `%TEMP%\nwswf\TApplication.swf`. Classes:
  - `Processors.Game.Lobby.Smithy::TProcessorSmithy`;
  - `TProcessorWindowSmithy`;
  - `SmithyWindowStrengthen`;
  - `Resources.Constants::CONST_SMITHY`;
  - `Resources.Strings::STRING_SMITHY`.
- `statehook.py`: `_smithy_strengthen` and `_char_base_info` (`strengthen_cd`) are already enough;
  `_patch_send_test` is the model for the new patch.
- `modules/fortify.py`: the click flow and the fallback.
