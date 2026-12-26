"""Five Kages (10/30-11/3): a watcher that plays the event only with what came for free (Keshav 10-30:
"Yes, add a watcher": if Energy Scrolls ever show up for free, attack with them and redeem Kage
Spirit in the Kage Shop, never gold).

The event (docs/menus.md, client TProcessorWanSheng2): every attack on the current Kage costs an
Energy Scroll, kills fill each Kage's kill box (Kage Spirit and items), Kage Spirit buys Kage Shop
items. Scrolls come from gold (eggs 200 gold, a missing scroll 100 gold, top-up boxes), so on
10-30 we held none and there was nothing to do. The server's state arrives as the window opens
(SC_WanSheng2_LoadInfoRet: scrolls, spirit, the attack icons, the kill boxes); each action is the
client's own send under its own free test (statehook nwKage), confirmed by SC_AllActivity_Ret:
1. kill boxes the server says are ready;
2. attacks while the scrolls exceed the icon's price (the client's free path; with fewer, the same
   packet buys the scroll with gold, so nwKage refuses);
3. on the event's last day, the Kage Shop items Kage Spirit pays for, in the shop's order (the
   spirit is gone after the event).
Gold and coupons are read around every send; a change stops the module for good
(data/fivekages_stopped). Never: eggs, 10 Attacks, Gold / Silver Refresh, top-up or consumption
boxes, the hero exchange (Momoshiki, 600 spirit).
"""
import json
import os
import time

import statehook
import ui

NAME = "fivekages"
EVERY = 3 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "fivekages_state.json")
STOPPED = os.path.join(HERE, "data", "fivekages_stopped")
EVENT = 77                             # TYPE_NewActiveList_WanSheng2 (data/event_types.json)
ENDS = "2026-11-03"                    # this run's last day, used only without the server's data
LOOK_EVERY = 12 * 3600                 # a look at the server's numbers with nothing known to do
ENERGY_SCROLL = 14126444
MAX_SENDS = 80


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f)


def _work(d, last_day):
    """Something the server's numbers say can be done for free."""
    if not d or d.get("error"):
        return False
    return (any(b["count"] > 0 for b in d.get("bosses", []))
            or any(s["status"] == 1 and d["scrolls"] > s["price"] for s in d.get("sweets", []))
            or (last_day and d.get("spirit", 0) > 0))


def _end():
    """The event's end (Unix s): the server's open list, else its own state, else ENDS."""
    from modules import freebies
    running = freebies.running() or {}
    if running.get(EVENT, 0) > 0:
        return running[EVENT]
    d = statehook.latest("SC_WanSheng2_LoadInfoRet")
    if d and d.get("end"):
        return d["end"]
    return time.mktime(time.strptime(ENDS + " 23:59", "%Y-%m-%d %H:%M"))


def _last_day():
    return 0 < _end() - time.time() < 24 * 3600


def ready(bot):
    """While the server announces the event open (it can come back with the monthly rotation)."""
    from modules import freebies
    if os.path.exists(STOPPED):
        return False
    running = freebies.running()
    if (EVENT not in running) if running is not None else time.time() > _end():
        return False
    if statehook.event_vis(EVENT) is False:
        return False
    d = statehook.latest("SC_WanSheng2_LoadInfoRet")
    held = sum(it["quantity"] for it in (statehook.bag() or {}).values() if it["template"] == ENERGY_SCROLL)
    if _work(d, _last_day()) or held > 0:
        return True
    if statehook.event_lit(EVENT) is False and not _last_day():
        return False
    return time.time() - _state().get("looked", 0) > LOOK_EVERY


CLOSE_X = (1005, 108)                  # the window's faded round X (10-30 13:55: to_town missed it and
                                       # every module after the first look failed behind the window)


def _leave(bot):
    """Close the event window by its own X when it's still up, then back to town."""
    import ocr
    if "kage" in ocr.read(bot.shot(), (250, 120, 1000, 260)).lower():
        bot.g.click(*CLOSE_X)
        time.sleep(1.5)
    ui.to_town(bot)


def _money():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons")


def _send(op, i, log):
    """One nwKage action, waited out and checked: 0 once the server took it, else nwKage's code
    (2 no such entry, 3 its free test says no, 4 / 5 not ready) or -1 (refused / no reply)."""
    import direct
    import notify
    for _ in range(8):                  # 5 = a reply or the attack animation is still running
        money, t = _money(), time.time()
        rc = direct.call("__nwKage", op, i)
        if rc != 5:
            break
        time.sleep(1.5)
    if rc != 0:
        return rc
    r = statehook.wait_for("SC_AllActivity_Ret", t, timeout=6)
    time.sleep(1.0)
    after_m = _money()
    if any(b is not None and a is not None and a < b for b, a in zip(money, after_m)):
        open(STOPPED, "w").write(f"{time.ctime()}: gold/coupons {money} -> {after_m} after nwKage({op}, {i})\n")
        notify.send("Ninja World bot", "Gold or coupons changed during a Five Kages action: fivekages is "
                    "stopped (data/fivekages_stopped).", key="fivekages-gold", every=0)
        log.append("gold/coupons changed: stopped for good")
        raise StopIteration
    if not r or r.get("error"):
        log.append(f"refused ({(r or {}).get('error_text') or (r or {}).get('error') or 'no reply'})")
        return -1
    return 0


def run(bot):
    import direct
    import notify
    import ocr
    st = _state()
    t = time.time()
    if not ui.open_icon(bot, "five_kages"):
        ui.to_town(bot)
        return "Five Kages not on the event row (over or moved)"
    d = statehook.wait_for("SC_WanSheng2_LoadInfoRet", t, timeout=8)
    if not d or d.get("error") or "kage" not in ocr.read(bot.shot(), (250, 120, 1000, 260)).lower():
        _leave(bot)
        return f"the Five Kages window or its numbers didn't come ({(d or {}).get('error_text', 'no reply')})"
    st["looked"] = time.time()
    _save(st)
    head = f"Energy Scrolls {d['scrolls']}, Kage Spirit {d['spirit']}"
    held = sum(it["quantity"] for it in (statehook.bag() or {}).values() if it["template"] == ENERGY_SCROLL)
    if held:
        notify.send("Ninja World bot", f"{held} Energy Scroll item(s) in the bag but the event counts "
                    f"{d['scrolls']} scrolls: check how they're used.", key="fivekages-items", every=24 * 3600)
    if not _work(d, _last_day()):
        _leave(bot)
        return f"{head}: nothing free to do (scrolls only come from gold)"
    if not direct.available("__nwKage"):
        _leave(bot)
        return f"{head}: the senders come with the next game load"
    log, done = [], {"kill boxes": 0, "attacks": 0, "shop items": 0}
    try:
        sends = 0
        steps = [(2, "kill boxes"), (1, "attacks"), (2, "kill boxes")]
        if _last_day():
            steps.append((3, "shop items"))   # the spirit is gone after the event
        for op, key in steps:
            for i in range(50):         # entries in the client's order; 2 = past the last one
                rc = 0
                while sends < MAX_SENDS and (rc := _send(op, i, log)) == 0:
                    done[key] += 1
                    sends += 1
                if rc in (2, -1, 4):
                    break
    except StopIteration:
        pass
    info = direct.call("__nwKageInfo")
    _leave(bot)
    got = ", ".join(f"{n} {k}" for k, n in done.items() if n) or "nothing taken"
    return f"{head}: {got}" + (f"; {'; '.join(log)}" if log else "") + (f"; now scrolls,spirit = {info}" if info else "")
