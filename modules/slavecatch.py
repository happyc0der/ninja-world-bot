"""Slave catching (Functions -> Master&Slave, the local one), Keshav 2026-10-21: fill empty
slave slots with free catches.

Master Slave Contract shows STATUS (Free / Master / Slave), "Captured N [+]" (catches left
today, 10 a day; the "+" buys more) and three slots. An empty slot has "Catch", which opens the
catch list: Defeated (players you beat in the Arena, top ten, within 10 levels) and Stealer
(players who took your slave). Each row: name, level, Free / Master / Slave, and a button.
From the game code (TProcessorWindowSlaveArrest.ProcessorOnArrestPlayer, TProcessorSlave):
- a Free player's button sends the catch at once (no dialog, no cost) and starts a fight the
  server decides (SC_Slave_ArrestDiscipleRet: won? + catches left); winning adds the slave;
- a Master or someone's Slave first asks "fight against the slave master %0?"; the bot skips them.
Mapped live 2026-10-21 with both lists empty ("You don't have any defeated opponent"), so the
catch-and-fight part has not run live yet: it clicks only a row reading "Free" whose button
reads a catch word, waits the fight out without touching anything, then confirms the result.
Once a day (Keshav 10-26: "only check once a day for it, use game state"): the server's
SC_Mentorship_LoadBaseDataRet (every login) holds Identity (TProcessorWindowSlave.IDENTITY_*: 0 Free,
1 Master, 2 Slave), TodayArrestCount (the window's "Captured N" text: catches left today) and the
slaves held (3 slots, CAPACITY_DiscipleStatus). ready() is one look per server day, after the
Arena's day is done (its wins fill the Defeated list; it finishes early, 05:35 on 10-26) or from
12:00, and not at all while we are a Slave, have no catches left or hold three slaves. run() reads
status and catches from the same message, OCR only without it.
The catch list comes from the server too: SC_Mentorship_CatchListRet (as the list opens: each row's
list 0 Defeated / 1 Stealer and identity 0 Free / 1 Master / 2 Slave); the list is empty only when
the server says so.
Never: the "+" by Captured (buys catches), Release, Press (gold), Save Your Buddy, Rank, SKIP,
a Master / Slave row (fights their master).
"""
import os
import re
import time

import ocr
import statehook
import ui
from modules import arena

NAME = "slavecatch"
EVERY = 60 * 60          # ready() lets one look a day through

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "slavecatch_state.json")
ARENA_STATE = os.path.join(HERE, "data", "arena_state.json")

TITLE = (510, 85, 750, 118)               # "Master Slave Contract"
STATUS = (320, 170, 385, 202)             # Free / Master / Slave
CAPTURED = (485, 145, 552, 165)           # catches left today (stops short of the "+")
SLOT_CATCH = (300, 435, 720, 470)         # "Catch" under each empty slot
LIST = (250, 150, 1010, 460)              # catch list rows
PAGE = (590, 455, 660, 480)               # "0/0" when the list is empty
CATCH_WORDS = ("catch", "seize", "capture", "arrest")
CATCH_X, ROW0_Y, ROW_DY = 825, 205, 32    # Defeated list: the first row's Catch button (10-26 shot)


def _lit(img, x, y):
    """A Catch button at (x, y): bright (HSV value ~127 on the button, ~60 on an empty brown row)."""
    import numpy as np
    a = np.asarray(img.convert("HSV").crop((x - 30, y - 9, x + 30, y + 9)))[..., 2]
    return a.mean() > 100


def _title_ok(img):
    return "slavecontract" in ocr.read(img, TITLE).lower().replace(" ", "")


def _open(bot):
    if _title_ok(bot.shot()):
        return True
    if not ui.open_function(bot, "Master Slave"):
        return False
    time.sleep(3)
    return _title_ok(bot.shot())


def _empty_slots(img):
    return [((x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in ocr.groups(img, SLOT_CATCH)
            if t.strip().lower() == "catch"]


def _free_target(img):
    """(button x, y, player name) of the first row reading "Free" with a catch button, or None;
    also the number of rows seen (rows are counted by their status word)."""
    groups = ocr.groups(img, LIST)
    rows = [g for g in groups if g[0].strip().lower() in ("free", "master", "slave")]
    for status, (x1, y1, x2, y2) in rows:
        if status.strip().lower() != "free":
            continue
        cy = (y1 + y2) / 2
        line = [g for g in groups if abs((g[1][1] + g[1][3]) / 2 - cy) < 12]
        btn = [g for g in line if any(w in g[0].lower() for w in CATCH_WORDS) and g[1][0] > x2]
        if btn:
            bx1, by1, bx2, by2 = btn[0][1]
            name = min(line, key=lambda g: g[1][0])[0].strip()
            return ((bx1 + bx2) / 2, (by1 + by2) / 2, name), len(rows)
    return None, len(rows)


def _fight_out(bot, timeout=240):
    """Wait for the catch fight's result panel (pressing nothing in the fight), confirm it.
    Returns "win" / "lose" / None (no result panel showed up)."""
    start = time.time()
    end = start + timeout
    while time.time() < end:
        img = bot.shot()
        res = arena.result_screen(img)
        if res:
            bot.g.click(*arena.result_confirm(img))
            time.sleep(2)
            return res
        if time.time() - start >= 8 and _title_ok(img):  # grace period while battle scene loads
            return None
        time.sleep(3)
    return None


def _arena_wins():
    """Today's Arena wins from the arena module's own state, or None without it. The catch list's
    Defeated tab is the players we beat there, so the list can't grow without a win."""
    import json
    from bot import server_day
    try:
        st = json.load(open(ARENA_STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    return st.get("wins", 0) if st.get("day") == server_day() else 0


def _mark_empty():
    import json
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        st = {}
    st.update({"empty_day": server_day(), "looked_day": server_day(),
               "empty_ts": time.time(), "wins": _arena_wins() or 0})
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _mark_looked():
    import json
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        st = {}
    st["looked_day"] = server_day()
    st["looked_ts"] = time.time()
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _server():
    """(identity, catches left, slaves held) from the newest SC_Mentorship_LoadBaseDataRet; catches
    left is None when that message is from before today's reset. None without the message."""
    import state
    import statehook
    m = state.latest("SC_Mentorship_LoadBaseDataRet")
    if not m or "identity" not in m:
        return None
    left = m["arrests"] if m["_t"] >= statehook.day_start() else None
    return m["identity"], left, len(m.get("slaves") or [])


def _arena_done():
    import json
    from bot import server_day
    try:
        st = json.load(open(ARENA_STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return False
    return st.get("day") == server_day() and bool(st.get("done"))


def ready(bot):
    import datetime as dt
    import json
    from bot import SERVER_TZ, server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        st = {}
    srv = _server()
    if srv:
        identity, left, held = srv
        if identity == 2 or left == 0 or held >= 3:
            return False                              # a Slave / no catches left / slots full
        if held >= 1 and time.time() < st.get("full_ts", 0):
            return False                              # saw all slots full recently (max < 3 unlocked)
        # Re-check mid-day when a slave expired and slots opened (respect 2h cooldown on empty list/last check)
        if time.time() - max(st.get("looked_ts", 0), st.get("empty_ts", 0)) < 2 * 3600:
            return False
        if st.get("empty_day") == server_day() and (_arena_wins() or 0) <= (st.get("wins") or 0):
            return False
        return _arena_done() or dt.datetime.now(SERVER_TZ).hour >= 12
    if server_day() in (st.get("looked_day"), st.get("empty_day")):
        return False                                  # once a day without server state
    return _arena_done() or dt.datetime.now(SERVER_TZ).hour >= 12


def run(bot):
    import direct
    import json
    import state as _st_mod
    from bot import server_day
    srv = _server()
    if srv is None and direct.available("__nwSlaveInfo"):
        t_i = time.time()
        if direct.ok(direct.call("__nwSlaveInfo")):
            statehook.wait_for("SC_Mentorship_LoadBaseDataRet", t_i, timeout=5)
            srv = _server()
    if srv and (srv[0] == 2 or srv[1] == 0 or srv[2] >= 3):
        _mark_looked()
        return ("can't catch (status: slave)" if srv[0] == 2 else
                "no catches left today" if srv[1] == 0 else "all slots full")
    if direct.available("__nwSlaveCatchList"):
        t_cl = time.time()
        if direct.ok(direct.call("__nwSlaveCatchList")):
            lst0 = statehook.wait_for("SC_Mentorship_CatchListRet", t_cl, timeout=5)
            if lst0 and "players" in lst0:
                try:
                    _st0 = json.load(open(STATE, encoding="utf-8"))
                except (OSError, ValueError):
                    _st0 = {}
                lost0 = set(_st0.get("lost", [])) if _st0.get("lost_day") == server_day() else set()
                free0 = [p for p in lst0["players"] if p["list"] == 0 and p["identity"] == 0 and p["name"] not in lost0]
                if not free0:
                    _mark_empty()
                    return f"no Free defeated opponent ({len(lst0['players'])} listed, direct)"
                if (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                        or getattr(bot, "direct_only", False)):
                    return f"worker_direct: {len(free0)} Free opponent(s) waiting for town catch"
    elif (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
            or getattr(bot, "direct_only", False)):
        return "worker_direct: __nwSlaveCatchList unavailable"
    if not _open(bot):
        ui.to_town(bot)
        return "Master/Slave not found"
    _mark_looked()
    log = []
    for _ in range(3):
        img = bot.shot()
        srv = _server()
        if srv:
            if srv[0] == 2:
                break                             # a slave can't catch (Free or Master can)
            left = srv[1]
        else:
            status = ocr.read(img, STATUS).strip().lower()
            if "slave" in status:
                break
            m = re.search(r"\d+", ocr.read(img, CAPTURED, scale=4).replace("O", "0"))
            left = int(m.group()) if m else None
        if left == 0:
            log.append("no catches left today")
            break
        slots = _empty_slots(img)
        if not slots:
            import json
            try:
                _st_f = json.load(open(STATE, encoding="utf-8"))
            except (OSError, ValueError):
                _st_f = {}
            if srv and srv[2]:
                _st_f["last_full_held"] = srv[2]
            _st_f["full_ts"] = time.time() + 6 * 3600
            json.dump(_st_f, open(STATE, "w", encoding="utf-8"))
            log.append("all slots full")
            break
        t_list = time.time()
        bot.g.click(*slots[0])                    # opens the catch list (Defeated tab)
        lst = statehook.wait_for("SC_Mentorship_CatchListRet", t_list, timeout=5)
        time.sleep(1.5)
        img = bot.shot()
        target, n_rows = _free_target(img)
        import json
        from bot import server_day
        try:
            _st = json.load(open(STATE, encoding="utf-8"))
        except (OSError, ValueError):
            _st = {}
        lost_today = set(_st.get("lost", [])) if _st.get("lost_day") == server_day() else set()
        free = [p for p in (lst or {}).get("players") or [] if p["list"] == 0 and p["identity"] == 0 and p["name"] not in lost_today]
        if lst and "players" in lst and not free:
            _mark_empty()                         # the server's list: no Free player we beat
            log.append(f"{len(slots)} empty slots, no Free defeated opponent "
                       f"({len(lst['players'])} listed)")
            break
        if free and not target:
            # 10-26 01:57 the server listed a Free Lv.91 player while the OCR read an empty list and
            # the day was given up: the row's place comes from the server's order instead
            defeated = [p for p in lst["players"] if p["list"] == 0]
            i = defeated.index(free[0])
            x, y = CATCH_X, ROW0_Y + ROW_DY * i
            if i < 8 and _lit(img, x, y):
                target = (x, y, free[0]["name"])
            else:
                img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-slavecatch-list.png")
                log.append(f"server lists {len(free)} Free player(s) ({free[0]['name']} Lv{free[0]['level']}), "
                           "no lit Catch at its row (saved)")
                break
        if not lst and (not n_rows or ocr.read(img, PAGE).replace(" ", "").startswith("0/0")):
            # "You don't have any defeated opponent..." / "You had not defeated. Please go to the Arena"
            _mark_empty()
            log.append(f"{len(slots)} empty slots, no defeated opponents (beat players in the Arena first)")
            break
        if not target:
            img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-slavecatch-list.png")
            log.append(f"{n_rows} players listed, none Free with a catch button (screen saved)")
            break
        x, y, who = target
        bot.g.click(x, y)                         # a Free player: catch + fight, no dialog
        time.sleep(3)
        res = _fight_out(bot)
        if res == "lose" and who:
            import json
            from bot import server_day
            try:
                _st = json.load(open(STATE, encoding="utf-8"))
            except (OSError, ValueError):
                _st = {}
            if _st.get("lost_day") != server_day():
                _st["lost_day"], _st["lost"] = server_day(), []
            if who not in _st.setdefault("lost", []):
                _st["lost"].append(who)
            json.dump(_st, open(STATE, "w", encoding="utf-8"))
        log.append(f"catch {who or '?'}: {res or 'no fight result seen'}")
        if not res or not _open(bot):
            break
    ui.to_town(bot)
    return "; ".join(log) or "can't catch (status: slave)"
