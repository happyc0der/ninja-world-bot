"""Persistent game state: the tap's messages kept in data/state.db so they survive page reloads and
bot restarts (Keshav 10-25: "the bot currently does a lot of redundant checking which could be
skipped if it had a database to know its exact game state"; design docs/state-db-plan.md, step 1).

The tap (statehook) lives in the game page's memory and is emptied by every reload (the health
module reloads every 30-60 min), so a fact that arrives only when a window opens (the Ramen Shop's
friend list, the realm's kill counts, the Elite record...) was gone after each reload and modules
opened the window again to learn it. The Recorder (a thread in the bot process) copies every new
message from the page's queue into the `latest` table (one row per message name: its newest
payload, arrival time, page load) every few seconds, and right before the bot reloads the page.
state.latest() is statehook.latest() that falls back to that table: the live tap first (it is
always the freshest), else the stored payload decoded with today's decoders.

Read-only: nothing is drained from the page, nothing is sent. Chat and other players' lists are
never stored (docs/state-hook.md).

The item ledger (holdings / ledger tables): every gain and loss of an item or a wallet number,
taken from the tap's bag + worn gear + wallet whenever a new message arrives, with the module that
was running (state.SOURCE). `python state.py ledger [hours]` prints it.

The needs table: what each module must get before it can do more (Soul for the next S.Ability
point, Kazekage's Soul for the next star, power for a lost stage, Vitality for a capture, the next
level for fortify...), written by the modules (state.need) and cleared when met.
`python state.py needs` prints it. data/state.db* is in .gitignore: it holds account data.
"""
import os
import sqlite3
import threading
import time

import statehook

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "data", "state.db")
POLL = 10.0
NEVER = ("SC_Chat", "SC_Rank", "SC_Friend_LoadRecommend", "SC_TopTeam_Hall", "SocketBase", "KeepAlive")

_lock = threading.RLock()
_conn = None
_seq = 0                 # the last page-queue sequence number copied (resets with each page load)
_load = None             # the page load being copied (its first message's time)


def _db():
    global _conn
    if _conn is None:
        os.makedirs(os.path.dirname(DB), exist_ok=True)
        _conn = sqlite3.connect(DB, timeout=30, check_same_thread=False)
        _conn.execute("PRAGMA busy_timeout=30000")
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("CREATE TABLE IF NOT EXISTS latest (name TEXT PRIMARY KEY, t REAL, seq INTEGER, "
                      "load REAL, payload BLOB)")
        _conn.execute("CREATE TABLE IF NOT EXISTS loads (load REAL PRIMARY KEY, first_seen REAL, last_seq INTEGER)")
        # the item ledger (Keshav 10-26: "a db with it to keep inventory of all the items it gains/
        # losses"): holdings = what the account holds now, ledger = every change, with the module
        # running at the time
        _conn.execute("CREATE TABLE IF NOT EXISTS holdings (key TEXT PRIMARY KEY, name TEXT, qty INTEGER, t REAL)")
        _conn.execute("CREATE TABLE IF NOT EXISTS ledger (t REAL, key TEXT, name TEXT, delta INTEGER, "
                      "total INTEGER, source TEXT)")
        _conn.execute("CREATE INDEX IF NOT EXISTS ledger_t ON ledger (t)")
        # what each module must get before it can do more (Keshav 10-28: "make sure the bot has full
        # memory of what it has, what it obtains and what it must get to work further")
        _conn.execute("CREATE TABLE IF NOT EXISTS needs (module TEXT, key TEXT, what TEXT, have REAL, "
                      "want REAL, note TEXT, t REAL, PRIMARY KEY (module, key))")
        _conn.commit()
        try:
            _conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.OperationalError:
            pass
    return _conn


# messages the server sends once per thing (an open event each), stored per first-u32 key as well
KEYED = {"SC_BaseActivity_OpenActivityRet", "SC_BaseActivity_ChangeStatusRet"}


def stored_keyed(name, since=None):
    """Every stored `name#key` row (see KEYED), decoded, since `since`."""
    with _lock:
        rows = _db().execute("SELECT name, t, payload FROM latest WHERE name LIKE ?", (name + "#%",)).fetchall()
    out = []
    for key, t, payload in rows:
        if since is None or t >= since:
            d = statehook._decoded(name, t * 1000, bytes(payload))
            out.append(d)
    return out


def sync():
    """Copy the page's new messages into the store now; the number copied (0 without the tap)."""
    global _seq, _load
    with _lock:
        tap = statehook._get_tap()
        if tap is None:
            return 0
        try:
            # the frame's load time names the page load: a reload starts its queue (and seq) over
            load_js = "null" if _load is None else repr(_load)
            pair = tap.eval(f"(() => {{ const o = performance.timeOrigin; const s = o !== {load_js} ? 0 : {int(_seq)}; return [o, (window.__nwq || []).filter(e => e[0] > s)]; }})()")
            if not pair:
                return 0
            origin, q = pair
            if origin != _load:
                _seq, _load = 0, origin
        except Exception:
            return 0
        if not q:
            return 0
        import base64
        db = _db()
        db.execute("INSERT OR IGNORE INTO loads VALUES (?, ?, ?)", (_load, time.time(), 0))
        rows = {}
        for seq, t, pid, d in q:
            name = tap.names.get(pid, hex(pid))
            if name.startswith(NEVER):
                continue
            payload = base64.b64decode(d)
            rows[name] = (name, t / 1000, seq, _load, payload)   # the newest wins
            if name in KEYED and len(payload) >= 4:   # one row per key too (12-04: the login's 17 open
                key = f"{name}#{int.from_bytes(payload[:4], 'big')}"   # events kept only the last)
                rows[key] = (key, t / 1000, seq, _load, payload)
        db.executemany("INSERT INTO latest VALUES (?, ?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET "
                       "t=excluded.t, seq=excluded.seq, load=excluded.load, payload=excluded.payload "
                       "WHERE excluded.t >= latest.t", list(rows.values()))
        _seq = max(e[0] for e in q)
        db.execute("UPDATE loads SET last_seq=? WHERE load=?", (_seq, _load))
        db.commit()
        return len(q)


def stored(name, since=None):
    """The stored newest `name` message, decoded like statehook.latest() (with "_t" and "_stored":
    True), or None."""
    with _lock:
        row = _db().execute("SELECT t, payload FROM latest WHERE name=?", (name,)).fetchone()
    if not row or (since is not None and row[0] < since):
        return None
    d = statehook._decoded(name, row[0] * 1000, bytes(row[1]))
    d["_stored"] = True
    return d


def latest(name, since=None, today=False):
    """statehook.latest() that survives page reloads and bot restarts: the live tap's message, else
    the stored one. `today=True` = since today's 00:00 US Eastern (the game's daily reset)."""
    if today:
        since = max(since or 0, statehook.day_start())
    return statehook.latest(name, since=since) or stored(name, since=since)


SOURCE = None           # the module running now (bot._run_module sets it); None = idle / Keshav
DIRECT = None           # the direct module running inside yggdrasil_idle (_tick_direct)
WORKER_DIRECT = None    # the direct sender the DirectWorker thread is on (bot.DirectWorker sets it)


def source():
    return "+".join(s for s in (SOURCE, DIRECT and f"direct:{DIRECT}", WORKER_DIRECT and f"worker:{WORKER_DIRECT}") if s) or None
WALLET = ("silver", "gold", "coupons", "military_orders", "military_orders_buff", "blue_soul",
          "purple_soul", "gold_soul", "orange_soul", "prestige", "integral")
_ledger_key = None       # the tap counter the holdings were last taken at


def _holdings():
    """{key: (name, qty)} the account holds now: every bag stack (temporary bag too) and every worn
    piece, summed per item template ("item:<template>"), plus the wallet's numbers; None while the
    tap lacks the bag, the worn gear or the wallet (right after a reload) - a partial picture would
    log the missing part as lost."""
    b, worn, _info = statehook._inventory()
    w = statehook.wallet()
    if b is None or worn is None or not w:
        return None
    out = {}
    pieces = list(b.values()) + [it for items in worn.values() for it in items.values()]
    for it in pieces:
        k = f"item:{it['template']}"
        name, q = out.get(k, (it.get("name") or str(it["template"]), 0))
        out[k] = (name, q + (it.get("quantity") or 1))
    for k in WALLET:
        if isinstance(w.get(k), int):
            out[k] = (k, w[k])
    return out


LEDGER_PACKETS = (
    "SC_Account_CharInfoNtf", "SC_Account_CharBaseInfoUpdate",
    "SC_Backpack_LoadBagResult", "SC_Backpack_InventoryNtf",
    "SC_Backpack_SendThings", "SC_Backpack_ReduceThings",
    "SC_Backpack_SellItem", "SC_Backpack_UseAppliance", "SC_Backpack_DepotToBag",
    "SC_Heros_Mount", "SC_Heros_Dismount", "SC_Heros_OneKeySwap",
    "SC_Mail_GetAttachmentRep", "SC_Equip_Make", "SC_Smithy",
    "SC_Organization_UpGrade", "SC_LeadLevelGifts_Reward", "SC_TrainSoulResponse",
)


def ledger_sync():
    """Log what changed in the holdings since the last look (only when an inventory/wallet/gear
    packet advanced in state.db or the page load changed); ignores chat/keepalive ticks."""
    global _ledger_key
    with _lock:
        db = _db()
        likes = " OR ".join("name LIKE ?" for _ in LEDGER_PACKETS)
        args = [_load] + [p + "%" for p in LEDGER_PACKETS]
        row = db.execute(
            f"SELECT MAX(t), MAX(CASE WHEN load=? THEN seq ELSE 0 END), COUNT(*) FROM latest WHERE {likes}",
            args,
        ).fetchone()
        key = (_load, row[0] or 0, row[1] or 0, row[2] or 0)
        if _load is None or key == _ledger_key:
            return 0
        now = _holdings()
        if now is None:
            return 0
        _ledger_key = key
        db, t = _db(), time.time()
        old = {k: (n, q) for k, n, q in db.execute("SELECT key, name, qty FROM holdings")}
        rows = []
        if old:
            for k in set(old) | set(now):
                n0, q0 = old.get(k, (None, 0))
                n1, q1 = now.get(k, (n0, 0))
                if q1 != q0:
                    rows.append((t, k, n1, q1 - q0, q1, source()))
        if old and not rows:
            return 0
        db.executemany("INSERT INTO ledger VALUES (?, ?, ?, ?, ?, ?)", rows)
        new_h = {k: (n, q) for k, (n, q) in now.items() if q}
        to_del = [(k,) for k in old if k not in new_h]
        to_up = [(k, n, q, t) for k, (n, q) in new_h.items() if old.get(k) != (n, q)]
        if to_del:
            db.executemany("DELETE FROM holdings WHERE key=?", to_del)
        if to_up:
            db.executemany("INSERT OR REPLACE INTO holdings VALUES (?, ?, ?, ?)", to_up)
        db.commit()
        return len(rows)


def ledger(since=None, key=None):
    """[(t, key, name, delta, total, source)] oldest first."""
    q, args = "SELECT * FROM ledger WHERE t >= ?", [since or 0]
    if key:
        q += " AND key = ?"
        args.append(key)
    with _lock:
        return _db().execute(q + " ORDER BY t", args).fetchall()


def held(key):
    """How many of `key` ("item:<template>" or a wallet name) the account held at the last look."""
    with _lock:
        row = _db().execute("SELECT qty FROM holdings WHERE key=?", (key,)).fetchone()
    return row[0] if row else 0


def need(module, key, what, have, want, note=""):
    """Record that `module` needs `want` of `what` (key: "item:<template>", a wallet name such as
    "soul", "vitality", "level", "power", or the module's own word) and has `have`; a met need
    (have >= want) is cleared."""
    with _lock:
        db = _db()
        if have is not None and want is not None and have >= want:
            cur = db.execute("DELETE FROM needs WHERE module=? AND key=?", (module, key))
            if cur.rowcount:
                db.commit()
        else:
            prev = db.execute("SELECT what, have, want, note FROM needs WHERE module=? AND key=?",
                              (module, key)).fetchone()
            if prev == (what, have, want, note):
                return
            db.execute("INSERT OR REPLACE INTO needs VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (module, key, what, have, want, note, time.time()))
            db.commit()


def clear_need(module, key=None, prefix=None):
    with _lock:
        db = _db()
        if prefix is not None:
            db.execute("DELETE FROM needs WHERE module=? AND key LIKE ?", (module, prefix + "%"))
        elif key is None:
            db.execute("DELETE FROM needs WHERE module=?", (module,))
        else:
            db.execute("DELETE FROM needs WHERE module=? AND key=?", (module, key))
        db.commit()


def needs(module=None):
    """[(module, key, what, have, want, note, t)], oldest first."""
    with _lock:
        q, args = "SELECT * FROM needs", ()
        if module:
            q, args = q + " WHERE module=?", (module,)
        return _db().execute(q + " ORDER BY module, t", args).fetchall()


_last_ckpt = [0.0]


def checkpoint(force=False):
    """Run passive WAL checkpoint at most once an hour to keep state.db-wal bounded."""
    now = time.time()
    if not force and now - _last_ckpt[0] < 3600:
        return False
    _last_ckpt[0] = now
    try:
        with _lock:
            _db().execute("PRAGMA wal_checkpoint(PASSIVE)")
        return True
    except Exception:
        return False


class Recorder(threading.Thread):
    """The bot's copier: sync() every POLL seconds, read-only; never stops the bot."""

    def __init__(self, log=None):
        super().__init__(daemon=True, name="state-recorder")
        self.log = log

    def run(self):
        while True:
            try:
                copied = sync()
                if copied or _ledger_key is None:
                    ledger_sync()
            except Exception as e:                       # a bad moment (reload mid-read): next poll
                if self.log:
                    self.log.debug("state sync: %s", e)
            time.sleep(30.0 if SOURCE == "yggdrasil_idle" else POLL)


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["needs"]:
        for m, k, what, have, want, note, t in needs():
            h = f"{have:,.0f}" if have is not None else "?"
            w = f"{want:,.0f}" if want is not None else "?"
            print(f"{m:14s} {what}: have {h} / need {w}" + (f"  ({note})" if note else "")
                  + f"  [{time.strftime('%m-%d %H:%M', time.localtime(t))}]")
    if sys.argv[1:2] == ["ledger"]:
        hours = float(sys.argv[2]) if len(sys.argv) > 2 else 24
        for t, k, n, d, tot, src in ledger(time.time() - hours * 3600):
            print(f"{time.strftime('%m-%d %H:%M:%S', time.localtime(t))}  {d:+,} {n} (now {tot:,})  [{src or '-'}]")
