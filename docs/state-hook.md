# Reading game state as data (state hook)

**Status (2026-10-21): works in the live client** (one test load, with Keshav's OK; see "Live test" below).
The game loaded normally, and all 111 login messages were captured, including the full bag. Three decoders
(the bag, with item names; daily tasks; arena cooldown) were checked against the real messages.
There was no measurable CPU cost while idle in town.
Merged into `main` on 2026-10-22 and `fpsboost.STATE_HOOK` is `True`: the bot's interceptor adds the tap on every game load.

The bot currently works out state (bag, cooldowns, daily tasks, events) from screenshots and OCR.
The game client already receives all of that state from the server as messages. This hook copies every
incoming message into the game page, where the bot can read it over DevTools. The hook only reads:
nothing is sent, changed or blocked, and outgoing messages are never touched.

## What's in the game code

`TApplication.swf` holds all of the game's code in one DoABC tag: 3,082 classes and 57,211 methods.
The names are not obfuscated (`abcfile.py SWF classes` lists them). These are the parts that matter here:

| Class / method | Role |
|---|---|
| `Foundation.Network::TTransceiver` | Owns the `flash.net.Socket` (`FSocket`). `ReceivingPerform_*` is a small state machine: length, data, cipher, packet ID. |
| `TTransceiver.ReceivingPerform_PacketCipher` | Decrypts with `TPacketCipher.CrevasseNetBuffer` when `FIsCipher` is set. |
| `TTransceiver.ReceivingPerform_PacketID` | Reads the ID, gets a `TPacket` from `TPoolPacket.Acquire(id)`, copies the payload into `packet.Data`, and queues it. |
| `TApplication.Process_Network` | **The only consumer:** `while (ReceivedPacketCount > 0) FProcessorGameRoot.PacketProcess(PacketReceive())`. |
| `Processors.Game::TProcessorGame.PacketPerform` | Looks up `FPacketRoutines.GetRoutineByIndentifier(packet.Identifier)` and calls the handler. Every processor fills its table in `PacketRegisterRoutines`. |
| `Resources.Constants::CONST_NETWORK` | 2,305 `PACKETID_*` constants: names for 2,055 IDs (1,136 server-to-client `SC_*` messages). |
| `Foundation.Crypto::TBase64.encodeByteArray` | Base64 encoder that ships with the game. The hook reuses it. |
| `Externals::TExternalCore` | The game's own `ExternalInterface` calls to the page (for example `load_finish`), so calling out to JavaScript is known to work. |

There is a single game socket. `TSocketSpeed` opens another one, but only to time connections and pick the fastest server; it reads no data.

## Message format

On the wire (socket, big-endian): `[u32 total length, including these 4 bytes][body]`. The body may be
ciphered. After decryption it is `[u32 packet ID][payload]`.

- **IDs:** server-to-client IDs are `0x01180000 + module + n`, and client-to-server IDs are `0x01810000 + module + n`.
  Module bases are the `MODULARID_*` constants (Backpack `0xF00`, Task `0x1200`, ...).
  For example, `SC_Backpack_LoadBagResult` = 18353920 and `SC_DailyTask_InfoRet` = 18358272.
  The full table is in `data/packet_ids.json`.
- **Payload:** there is no general schema (no AMF or JSON). Each handler reads its own fields with
  `readInt` / `readShort` / `readByte` / `readUnsignedInt` / `readUTF`... Usually it does this through a
  `TUnstreamizer*` class, field by field, with counted lists.
  **Payloads are big-endian:** `packet.Data` is a fresh `ByteArray` whose `endian` is never changed
  (only the transceiver's receive buffer is switched to little-endian).
- **Which code decodes a message:** `data/packet_handlers.json` maps 938 message names to their handlers. It was
  extracted from every `PacketRegisterRoutines`. Disassemble a handler to see the reads, for example:
  `uv run python abcfile.py TApplication.swf dis TProcessorDailyQuest PerformPacket_SC_DailyTask_InfoResponse`.
  A `TUnstreamizer*` class does the actual reads.

Here is one message worked through. `SC_DailyTask_InfoRet` reads `i32 error`, then (via `TUnstreamizerDailyTasks`):
`i16 FreshCount, i8 IsDouble, i16 Point, i16 IsAward, u32 CurrentID, i8 CurrentProgress, i8 FinishCount`,
then `u16 n` task IDs (u32 each), then `u16 n` targets (`i8 EventType, i8 IsFinish`), then `i8 IconIsLight`.
That decoder and the arena cooldown one (`SC_Arena_ColdTime_Ret`: u32 Unix time in seconds) are in
`statehook.DECODERS`. Both were checked against real messages from the live test.

### The bag (`SC_Backpack_LoadBagResult`)

The full bag arrives at every login, so the bot never has to open the bag window. The handler is
`TProcessorBackpack.PerformPacket_SC_LoadBagResult`, and the reads come from the
`TUnstreamizerInventories` → `TUnstreamizerInventoryReference` → `TUnstreamizerEquipment` / `TUnstreamizerAppliance` chain.
The message has this layout:

- `u8 error`, then `u16 n` items, then `u16 m` items in the temporary bag. Between the two lists the game only sorts items into tabs; it reads nothing.
- **Each item** starts with `u8 category`:

  | Value | Category |
  |---|---|
  | 1 | normal |
  | 2 | equipment |
  | 3 | gem |
  | 4 | treasure |
  | 5 | material |
  | 6 | accessory |
  | 7 | medal |

- **Every item then has a 26-byte header:**
  - `u32, u32` instance ID;
  - `u32 template` (the item's ID in the item table);
  - `u16 quantity`;
  - `u8` upgrade level, `u8` timing category, `u8` timing state;
  - `u32` timing time;
  - `u32` timer end (Unix seconds, 0 = none);
  - `u8` obtain type.
- **Categories 2, 4, 6 and 7 continue as equipment:**
  - `u16 n` attributes of `(u32, u32, u16)`;
  - `u32` weapon skill;
  - `u16 n` gems of `(u8 category, u32 template)`;
  - `i32` suit, `u8` extra holes, `i32` enchant.

  Medals use the same 10-byte attribute record.
- **All other categories** are followed by 17 bytes that the client reads and drops.

`statehook.decode("SC_Backpack_LoadBagResult", payload)` returns `{"items": [...], "temporary": [...]}`, and each item carries its `name`.
On the captured bag it read 153 items and stopped 3 bytes before the end of the 6,740-byte payload (word padding), so every field lines up.
Every item was named. Some examples:

- Skip Card ×1,382 (two stacks);
- Lost Jade ×729;
- Colorful Spar ×541;
- Ninja Books ×500;
- Spar ×328;
- Equipment Update Stone ×110.

None of the 27 equipment-type items in that bag had attributes or gems, so those two loops haven't been exercised by real data yet.

**Item names** come from the game's item database: `TArticle` records are the first table in
`Resources/Bin/CombinServer/01000000.bin`. That's a public zlib file; the client fetches it via `resource_<build>.xml`.
`uv run python statehook.py items [URL|FILE]` parses it into `data/items.json`: 7,055 items, each with name, quality,
stack size, sell price and the usable / can-sell / can-discard flags.
`statehook.items()` loads that file. When the game updates the database (its folder in the manifest changes), regenerate the file.

**Payloads carry extra bytes at the end.** Every payload length is a multiple of 4: the cipher
(`TPacketCipher.CrevasseDataEx`) works in 4-byte words. Payloads end with bytes that the game's handlers
never read. For example, daily-task info is 48 B but its fields use 44, and the arena cooldown is 12 B but its field uses 4.
Decoders read from the front and must not expect to use up the whole payload.
**Server times are Unix seconds.** For example, `SC_Inspector_QuertServerTimeRet` has the current time at bytes 8-11.

Messages that are good candidates for the bot:

- **Bag:** `SC_Backpack_LoadBagResult` (the full bag, through `TUnstreamizerCharacter.UnstreamizeInventories`),
  plus the deltas `SendThings`, `ReduceThings`, `InventoryNtf` and `UseAppliance`.
- **Daily tasks:** `SC_DailyTask_*`.
- **Quests:** `SC_Task_*`.
- **Events:** `SC_Activity_*` (40 messages, including `ActivityStatusRet` and `ActivityNotify`).
- **Other modules:** `SC_Ramen_QueryInfoRet`, `SC_Mail_*`, `SC_Sign_*`.
- **Character:** `SC_Account_CharInfoNtf`.

## The hook

`statehook.patch(swf)` inserts this into `TApplication.Process_Network`, between `PacketReceive()` and `PacketProcess()`:

```
pos = 0
try {
    if (ExternalInterface.available) {
        pos = packet.Data.position
        ExternalInterface.call(JS_TAP, packet.Identifier, TBase64.encodeByteArray(packet.Data))
        packet.Data.position = pos        // also done after an error, so the handler reads from the start
    }
} catch (e) {}                            // the hook can never break message handling
```

`JS_TAP` is the source of a JavaScript function. `ExternalInterface` pastes it into the page as-is, so the page needs no setup.
In the game frame (`narutous.plaync100.net`, main world), it:

- appends `[seq, time_ms, id, base64]` to `window.__nwq` (at 20,000 entries it drops the oldest 5,000, which shows up as a gap in `seq`);
- keeps `window.__nwlast[id] = [seq, time_ms, base64]`, the latest message of each kind, which is never dropped;
- calls `window.__nwPush("seq,time,id,base64")` if a DevTools binding with that name exists. This would allow push-based reading later.

The size of the change:

- **One method body:** 75 bytes of code, one try/catch entry, one extra local, and `max_stack` raised from 2 to 5.
- **The pool:** one new string; every name the hook uses (ExternalInterface, available, call, Data, Identifier, position, TBase64, encodeByteArray) already existed.

`abcfile.insert_code` moves the loop's two branches across the insertion point.

**Reading it from Python** (`statehook.Tap` opens its own DevTools connection and does not interfere with the bot's session or lock):

```python
tap = statehook.Tap()
tap.hooked()                              # messages since the frame loaded; None = hook not in this load
for seq, t, pid, name, payload in tap.drain():
    print(name, statehook.decode(name, payload))
tap.last("SC_DailyTask_InfoRet")          # (seq, time_ms, payload) of the latest one, any time
```

`uv run python statehook.py watch 60` prints messages live, decoding them where a decoder exists.

## Verified offline

- **The parser round-trips exactly.** `abcfile.py` parses and re-serialises both SWFs byte for byte (index.swf: 114 methods; TApplication: 57,211), and every method body decodes.
- **The checker is validated.** `abcfile.check_body` statically checks stack and scope depth in the same way the player's verifier does (consistent at every merge point, no underflow, within `max_stack`/`max_scope`/locals). All 57,211 original bodies pass it. It catches injected faults: an extra value left on the stack, a scope push with no room, a pop on an empty stack, an out-of-range local, and a catch handler that doesn't restore the scope.
- **The patched SWF checks out.** `uv run python statehook.py check TApplication.swf`:
  - It re-parses, and all 57,211 bodies pass, including the patched `Process_Network`.
  - Only that one body changed.
  - swfabc's minimal parser still finds `STAGE_FrameRate`, and fpsboost's own edits (60 fps, MEDIUM quality) still apply on top with the hook intact.
- **The JS tap was run in Node,** wrapped exactly as Flash wraps an `ExternalInterface.call`. It covers: queueing, the latest-per-ID map, drain, the 20k cap, the binding path, and a throwing binding (swallowed).

The offline checks could not cover the real Flash verifier and JIT, ExternalInterface behaviour in this Pepper Flash, or live CPU cost.
The live test below answered all three.

## Live test (2026-10-21, 10:28-10:35, Keshav's OK)

**Setup.** The main session stopped bot.py so that only one interceptor ran. `experiments/statehook_live.py`
held the game lock and did two loads, measuring each one for 3 minutes idle in town with `perf.sample` every 15 s:

1. Its own interceptor with the hook on, then a reload.
2. The same with the hook off, which was also the rollback.

The bot was then restarted. Both loads also had fpsboost's 60 fps / MEDIUM edits. index.swf was on a new build that day (`public/2026102124`), and fpsboost patched it fine.

| | Hooked load | Plain load |
|---|---|---|
| Reload to town | 17 s | 16 s |
| Flash CPU, idle (median / mean of 12 samples) | 66.4% / 67.4% | 85.9% / 88.1% |
| Flash memory | 358-367 MB | 366-375 MB |
| Messages | 111 at login (27 KB), 78 kinds; 1 in 3 min idle | not captured |

**Results.**

- **The verifier accepted the patch.** The patched `Process_Network` passed the real verifier and the game played normally.
- **Function-expression `ExternalInterface.call` works** in this Pepper Flash. The page's embed has `allowScriptAccess=always`.
- **No measurable CPU cost while idle.** The sample-to-sample spread (49-129%) swamps any difference. The plain load being higher is noise, not a hook effect.
  An idle town sends about 0.01 messages/s, so at idle the hook does almost nothing. Message rates in a busy town or a fight were not measured.

**What arrives at login without opening any window** (sizes in bytes):

- **Bag:** `SC_Backpack_LoadBagResult` 6,740.
- **Character:** `SC_Account_CharInfoNtf` 5,648 and `SC_Account_CharBaseAttributeRet`.
- **Events:** `SC_Activity_LoadActivityInfoRet` 2,640 and `SC_Activity_ActivityStatusRet`, plus about 10 `*_OpenActivityRet`/`OpenActive*` messages (which events are open).
- **Daily tasks and quests:** `SC_DailyTask_InfoRet` and `SC_Task_AlreadyFinishTaskRet` 904.
- **Arena:** `SC_Arena_Update` 568 and `SC_Arena_ColdTime_Ret`.
- **Mail:** `SC_Mail_InitDataRep` 1,020.
- **Other features:** `SC_Sign_Load`, `SC_DailyWelfare_LoadInfo_Ret`, `SC_DailyGetBackRecordRet`, `S2C_OnLineLiBao_InforMation` (online pack), `SC_Organization_*` (guild), `SC_PetInfoResponse`, `SC_Magic_InitEnergyRet`, `S2C_Dungeons_Get_BaseInfo`, `SC_Counter_CounterRet`.
- **Server time:** `SC_Inspector_QuertServerTimeRet`.

The two `SocketBase` (ID `0xFF000000`) entries are not server messages: the transceiver injects them itself when the socket connects.

**Decoders checked against real messages.**

- **`SC_DailyTask_InfoRet`:** `point 4, finish_count 1, fresh_count 1`, five task IDs (`16300021, 16300005, 16300018, 16300029, 16300007`), one target (`event_type 16`, not finished).
- **`SC_Arena_ColdTime_Ret`:** `cooldown_until 1792570189` = 04:09:49 that morning, already past, so no cooldown was running.
- **`SC_Backpack_LoadBagResult`:** 153 named items. Details are in "The bag" above.

The capture is in `logs/statehook/capture-*.jsonl` in the worktree. It's local and gitignored because it includes account data.

**Repeating it:** stop bot.py, then run `uv run python experiments/statehook_live.py 180 both`, then restart the bot.
To keep the hook on for real, merge this branch and set `fpsboost.STATE_HOOK = True` (or pass `fpsboost.py --state`).

## Level-up messages (2026-10-22)

`statehook.level_up(since)` gives the character's new level only when the main hero is in an
`SC_Account_CharUpgradeNtf`. That message lists every hero that levelled, ninjas included.
New decoders, checked against the recorded messages:
- `SC_LeadLevelGifts_Info`: the Main Level chests, with `claimable` and `next_level`.
- `SC_SmithyStrengthenResponse`: one Fortify press, giving the new level and the cooldown.
- `SC_PetInfoResponse`: the Summoned Beast.
- `SC_BigDipper_StartsInfoRet` / `SC_BigDipper_UpgradeStartsInfoRet`: the 7 Chakra stars and one practice (`docs/sability.md`).
- `SC_GeneralStar_PointRet`: an S.Ability point lit, giving the new star_map or error 105.

**Worn gear and jades (2026-10-22).**
- `SC_Account_CharInfoNtf` now also gives `hero_list`: every hero's record with skills and worn items.
- `statehook.equipment()` turns that into `{hero id: {name, level, position, items}}`.
- Each item has kind (equipment / treasure = S.Wpn / accessory / medal = badge), slot and
  slot_name, uid, template, name, level (fortify level), gems and gem_names, and holes.
- Holes = base `TBaseEquip.HoleCount` + drilled `extra_holes`.
- Names come from `data/heroes.json` and `data/equip_holes.json`.
- Later `SC_Backpack_InventoryNtf` updates (now decoded) are applied by uid, the way the client
  updates worn gear after a jade inlay or removal.
- The jade replies (`SC_JadeEquipMount` / `UnMount` / `JadeCombine` / `OneKeyJadeHeCheng`) carry only
  a result byte; the request layouts are noted next to their decoders.
- Equipping and unequipping are tracked since 10-23 (decoded from the client; no live capture
  yet). `bag()`, `equipment()` and `potency_grid()` share one replay (`_inventory`):
  - `SC_Heros_Mount` = [u16 error][u32 hero][u32 ×2 uid of the bag item now worn]. The piece it
    replaces isn't in the message. The client takes the hero's item in the slot for the new item's
    minor type and puts it back in the bag.
  - `SC_Heros_Dismount` = [u32 error][u32 hero][u16 n] × [u8 slot = minor type 1-21]. Those slots'
    items go back to the bag.
  - Both re-sort the touched bag tab with `SortField`, not the `SortFieldCopy` the bag uses at
    login. So after an accessory mount the accessory tab (and the potency grid's accessory cells)
    runs in sort-index order until the next `SendThings` or login.
  - `SC_Heros_OneKeySwap` carries only an error code. A one-key swap leaves `equipment()` and
    `bag()` stale until the next login.

The Lv.100 functions' messages are documented in `docs/lv100-functions.md` but not decoded yet:
they need a live capture first.

What opens per level and the EXP figures are in `docs/level-up.md`. `experiments/exp_by_module.py`
ranks the bot's modules by EXP per minute from a tap recording.

## Main and side quests (2026-10-22)

`TProcessorQuest` keeps the story quests. Its handlers, with the reads ported to `statehook.DECODERS`:

| Message | Layout | When |
|---|---|---|
| `SC_Task_AlreadyAcceptTaskRet` | `[u16 n] x [u32 quest][u16 count]` (TUnstreamizerQuests) | login: the accepted quests and their stage clears so far |
| `SC_Task_AlreadyFinishTaskRet` | `[i16 n] x [i32 quest]` (TUnstreamizerFinishedQuests) | login: every quest ever handed in (226 on 10-22) |
| `SC_Task_CompleteSendInfor` | nothing read | login, last: the client then sorts the quest table by state |
| `SC_Task_QuestActionRet` | `[u32 result][u32 quest][i8 action]` (TUnstreamizerQuestAction) | the answer to an accept (0), hand-in (1) or abandon (2) |
| `SC_LOBBY_Hurdle_Assessment` | `[u32 error]`, then `[u32 city][u32 stage][u8 stars]` | a story stage cleared |

**There is no progress message.** On `SC_LOBBY_Hurdle_Assessment` the client calls
`TProcessorQuest.NotifyKillMonster(stage, 1)` (via TProcessorBattleScene's `OnCheckTask`), which adds 1
to every accepted kill quest (EventType 2) whose `CampId` is that stage. The server keeps the same count:
on the 10-22 recording every login count equals the previous login's count plus the clears in between
(Collect Algae 11 + 4 = 15, 15 + 3 = 18, 30 + 6 = 36, 69 + 7 = 76, 77 + 1 = 78). Counts go past the need
(Algae read 78/10 because it was never handed in).

**The quest table** (`TTask`, in the game database after TDailyTask) is in `data/tasks.json`
(`statehook.py tasks [URL|FILE]`): 397 rows, 166 main (type 1) and 231 side (type 2). `Complete`
JSON = `{"task":[{"campId": stage, "value": clears}]}`; `Accept` = level; `PreTaskId` = the main quest
that must be handed in first. Main quests clear their level's first new stage once; side quests
("Collect …") clear one of the level's two new stages 10 times. Rewards: type 0 code 0 silver, type 2 EXP.
Start / finish NPC names (TNPC records `[u32 id][u32 length][name]…`, e.g. 22200007 "Gaara") are added
as `start_npc_name` / `finish_npc_name`.

**What the client offers** (`SeleteMainQuestCanAccept` / `SelectSubQuestCanAccept`, run after login,
each hand-in and each level-up):
- main: the first main quest (by id) not accepted or handed in, if its previous main quest is handed
  in. If its level isn't reached it is only shown, and only when no other main quest is pending.
- side: side quests in id order, not accepted or handed in, while their main quest is handed in; the
  scan stops at the first one whose main quest isn't. There is no level check on side quests (the main
  quest's level gates them).

`statehook.quests()` rebuilds that state from the tap: `accepted` (with `progress`), `completable`,
`available`, `next_main` (waiting for its level), `changed` (the newest message that changed it).
`uv run python statehook.py quests` prints it. `modules/quests.py` acts on it (hand in, accept), and
`fights.enter_stage` clears accepted quests' stages before the 1-army replay.

**Found on 10-22:** the main quest "Top of the World" (1/1) and "Collect Algae" (78/10) had been
complete since at least 14:36 and were never handed in: fights' green-text check on the tracker
missed them all day, while it replayed the 1-army stage 15110007 (Algae's stage) and the 3-army
15110010.

## Risks

- **Verifier rejection: resolved.** The live client accepted the patch on 2026-10-21. If a later edit to the hook were ever rejected, messages would stop being processed and the game would hang at loading. Rollback is to turn the flag off and reload; nothing persists.
- **CPU.** Each message costs one synchronous `ExternalInterface` round trip plus a base64 encode. The game's encoder allocates an Array per 3 bytes.
  - At login this is 111 messages and 27 KB, once per load. At idle it is about 0.01 messages/s.
  - Fights and busy towns weren't measured. If they show up in `perf.py`, batch the messages: collect `[id, b64]` pairs during the loop and make one call per frame after it. Or filter IDs in the AS3.
- **Function-expression calls: resolved.** They work in this Pepper Flash (checked live). If they ever stopped working, nothing would be captured (`hooked()` returns None) but the game would be unaffected.
- **Game updates.** `patch()` finds the loop by pattern, not by offset. If it can't, it raises, and fpsboost loads the SWF unhooked. After an update, re-run `statehook.py check` and `statehook.py ids`.
- **Privacy.** Messages include chat and other players' data. The queue lives only in the page's memory; don't log raw payloads to disk wholesale.

## Next steps

1. Merge this branch and turn `STATE_HOOK` on in the bot. That is the main session's and Keshav's call.
2. Write the rest of the decoders, using `data/packet_handlers.json` with `abcfile.py dis`. Use the saved capture to check each one.
   - **Bag changes:** `SC_Backpack_SendThings`, `ReduceThings`, `InventoryNtf` and `UseAppliance`. These keep the login bag current. None arrived while idle, so they need a capture taken while items change.
   - **Events:** `SC_Activity_*`.
   - **Everything else:** the modules the bot runs.
3. Optionally, add pull-style queries. `ExternalInterface.addCallback("nwGet", ...)` would let the bot read the game's decoded objects directly (for example the character's `Appliances` and `Equipments`). The game already contains a describeType-based dumper (`Logging::TLogger.ParseObject(obj, depth)`). This avoids writing decoders for state that the client keeps.

## Direct-send experiment (10-22, Keshav's test, Manual permission mode)

Keshav asked for one independent test of sending a request as a packet instead of pressing its
button, limited to Chakra Practice. `statehook.SEND_TEST` (off by default) registers two of the
client's own no-argument senders as ExternalInterface callbacks, so nothing else can be sent:
`__nwDipInfo` = `TProcessorBigDipper.PerformPacket_CS_BigDipperStartsInfoReq` (the empty
`CS_BigDipper_StartsInfoReq` the window sends when it opens) and `__nwDipOne` = `UpgradeOneTime`
(`CS_BigDipper_UpgradeStartInfoReq` with type byte 1; the x50 is type 50 and isn't exposed).
Every client send is `SNetworkCore.PacketAcquire(id)` → write `Data` → `SNetworkCore.Transceiver.
PacketTransmit(packet)`, so the cipher stays the client's.

Results (`experiments/direct_send.py`, 23:4x):
- Info: `SC_BigDipper_StartsInfoRet` in 0.11-0.14 s (free_left 0, used 3).
- One practice (all free ones used, so a paid one; Keshav OK'd it): `SC_BigDipper_UpgradeStartsInfoRet`
  in 0.26 s, result 1, "Try harder next time! You get 14000 Silver returned!"; silver −6,000 net
  (cost 20,000, refund 14,000; the next price shown was 40,000: paid practices escalate), gold 353
  unchanged. The client showed the result banner as after a Go. Opening the window by clicks took 3.9 s.
- No disconnect, no error code. The reply's "silver" field read 6000, the net cost.

## Direct sends in production (10-23)

`statehook.SENDERS` / `NEW_METHODS` (patched into every load while `SENDERS_ON`), called only through
`direct.py` (allowlist + per-argument checks; a missing callback means "use the clicks"):

| Callback | Client method | Used by | Live check |
|---|---|---|---|
| `__nwDipInfo`, `__nwDipOne` | `TProcessorBigDipper` own senders | experiment only | 10-22 23:46 |
| `__nwSmithyCD` | `TProcessorSmithy.PerformPacket_CS_StrengthenColdTime` (read-only) | fortify | 10-23 |
| `__nwFortify(hi, lo)` | **new** `TProcessorSmithy.nwFortify`: 4 = UI not built, 1 = not fielded gear, else the free press (options list always empty) | fortify (1200 s rule, caps and gold checked in Python) | 10-23 10:2x: Naruto's shoe 7 -> 8 in 1.7 s, gold unchanged |
| `__nwEnterStage(city, stage)` | **new** `TProcessorLobby.nwEnterStage`: 2 = a battle is running, else the 8 bytes a card click sends | fights, cleared replays only, cities learned from `SC_Enter_Hurdle` (`data/stage_cities.json`), 2-4 s town pause first | 10-23 10:42: quest stage 15110009 entered directly, the run 55 s vs 137 s by clicks |

Not done on purpose: Crusade / Trials / Lost Tower callbacks. Their remaining time is battle playback
(and Crusade's 4-5 s ready countdown); the research's savings there come from skipping those before
the client would, which a real client can't do (docs/speed-fights.md "Ban-risk notes").
