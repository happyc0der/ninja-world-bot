"""Chakra Practice: daily target scaled by silver reserve (free practices included).

Direct (statehook __nwDipOne = the client's own TProcessorBigDipper.UpgradeOneTime, what Go sends,
type 1; never the x50): the day's count is the server's (SC_BigDipper_StartsInfoRet plays, asked
with the read-only __nwDipInfo), each practice is confirmed by SC_BigDipper_UpgradeStartsInfoRet
(its silver = what it cost, 0 for a free one), gold is checked after every one (a change stops the
module: data/chakra_stopped) and a practice costing more than MAX_SILVER ends the run. Paid ones
cost 100,000 silver (TConfigValue 60103003). The click flow below stays as the fallback (free only).

Opened from the town sidebar row "Chakra prac...", which reads "Free Practi..." while free
practices are left and "Practice av..." once they're used. In the window, "FreePractice: N
Times" counts what's left; after that each Go costs 100K silver, and "Adv Practice x50" is
never touched.

Keshav (2026-10-20): tick "Do not play the animation" first, then press Go. Go is pressed
only once the tick is confirmed.
"""
import json
import os
import threading
import time

import ui
import vision
from bot import server_day

NAME = "chakra"
EVERY = 30 * 60

NOANIM = (326, 364)                  # "Do not play the animation" checkbox
NOANIM_BOX = (306, 344, 346, 384)
GO = (371, 458)
FREE_BOX = (355, 318, 445, 346)      # "FreePractice: N Times"
COST_BOX = (355, 298, 460, 316)      # the value of "Click Cost: 0Silver" / "100000Silver"
MAX_PER_DAY = 3                      # free ones (the click fallback)
import config
TARGET = int(config.get("resources.chakra_daily_target", 20))
SILVER_FLOOR_CFG = int(config.get("resources.chakra_silver_floor", 50_000_000))
MAX_SILVER = 200_000                 # a paid practice is 100,000 (config 60103003); more: stop
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "chakra_state.json")
STOP = os.path.join(HERE, "data", "chakra_stopped")
TRAIL = os.path.join(HERE, "logs", "chakra")


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "practices": 0}
    return st


def _save_state(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


def _row(img):
    icon = vision.find(img, "side_chakra_icon", 0.75, region=(0, 200, 40, 400))
    return int(icon[1]) if icon else None


def plays_today():
    """Practices done today by the server's count: the newest SC_BigDipper_StartsInfoRet since the
    daily reset plus the practices answered after it; falls back to persisted chakra_state.json
    if today's target was already reached before a Flash reload."""
    import statehook
    d = statehook.latest("SC_BigDipper_StartsInfoRet", since=statehook.day_start())
    if not d:
        st = load()
        if st.get("day") == server_day() and (st.get("practices") or 0) >= _target():
            return st["practices"]
        return None
    return d["plays"] + len(statehook.messages(d["_t"], {"SC_BigDipper_UpgradeStartsInfoRet"}) or [])


def _target():
    """Daily Chakra Practice target scaled by silver reserve."""
    import statehook
    silver = (statehook.wallet() or {}).get("silver")
    if silver is None:
        return MAX_PER_DAY
    if SILVER_FLOOR_CFG and silver < SILVER_FLOOR_CFG:
        return MAX_PER_DAY
    if silver < 50_000_000:
        return MAX_PER_DAY
    if silver >= 700_000_000:
        return TARGET
    if silver >= 150_000_000:
        return min(TARGET, 120)
    return min(TARGET, 60)


def ready(bot):
    """Direct: until the server's count reaches _target(). Else (clicks) only when the town sidebar
    says "Free Practi..."."""
    import direct
    if os.path.exists(STOP):
        return False
    if direct.available("__nwDipOne"):
        n = plays_today()
        return n is None or n < _target()
    if load()["practices"] >= MAX_PER_DAY:
        return False
    return True   # avoid bot.shot()/OCR in ready(); run() checks state/cost directly


def click_cost(img):
    """Silver per practice from "Click Cost: N Silver": 0 while free practices remain, 100000
    after. (The red digit in "FreePractice: N Times" is invisible to OCR, and the "0 Times"
    template, cut at 150%, also matched "3 Times" on the 175% monitor, so the day's 3 free
    practices were skipped on 2026-10-21.)"""
    import re
    import ocr
    t = ocr.read(img, COST_BOX, scale=4)
    m = re.search(r"([\dOoIl|.,]+)\s*Si", t)            # the digits before "Silver"
    if not m:
        return None
    num = m.group(1).translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1", ".": "", ",": ""}))
    return int(num) if num.isdigit() else None


def _free_left(img):
    return click_cost(img) == 0                  # unreadable -> not free: never pay by mistake


def _tick_noanim(bot):
    """Tick "Do not play the animation" and confirm it's ticked (templates, else the check
    mark's white pixels: the templates miss at the other monitor scale)."""
    for _ in range(3):
        img = bot.shot()
        if vision.find(img, "chakra_noanim_on", 0.85, region=NOANIM_BOX) or ui.ticked(img, *NOANIM) >= 8:
            return True
        bot.g.click(*NOANIM)
        time.sleep(0.8)
    return False


def _title(bot):
    import ocr
    return "chakra practice" in ocr.read(bot.shot(), (500, 40, 740, 95)).lower()


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


_busy = threading.Lock()


def _run_direct(bot):
    if not _busy.acquire(blocking=False):
        return "busy"
    try:
        return _run_direct_locked(bot)
    finally:
        _busy.release()


def _run_direct_locked(bot):
    import direct
    import statehook
    t = time.time()
    direct.call("__nwDipInfo")                   # read-only: what opening the window sends
    d = statehook.wait_for("SC_BigDipper_StartsInfoRet", t, timeout=4)
    if not d:
        return None
    target = _target()
    plays, free, paid, spent, log = d["plays"], 0, 0, 0, []
    while plays < target:
        w = statehook.wallet() or {}
        g0, s0 = w.get("gold"), w.get("silver")
        if SILVER_FLOOR_CFG and plays >= MAX_PER_DAY and (s0 or 0) - 100_000 < SILVER_FLOOR_CFG:
            log.append(f"silver floor {SILVER_FLOOR_CFG:,} reached")
            break
        t = time.time()
        if direct.call("__nwDipOne") is None:
            if not free and not paid:
                # the client's UpgradeOneTime throws until the Chakra Practice window has been
                # built in this game load (10-26 04:26 reload: the worker logged "sender gone"
                # every 90 s and no practice ran): None lets run() open the window once
                return None
            log.append("sender gone")
            break
        r = statehook.wait_for("SC_BigDipper_UpgradeStartsInfoRet", t, timeout=5)
        if not r:
            log.append("no server reply: stopped")
            break
        time.sleep(0.5)
        w = statehook.wallet() or {}
        g_now = w.get("gold")
        if g_now is not None and g0 is not None and g_now < g0:
            import notify
            msg = f"gold dropped during a chakra practice ({g0} -> {g_now})"
            open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
            notify.send("Ninja World bot", msg + ": chakra stopped.", key="chakra-gold", every=0)
            log.append("STOP: " + msg)
            break
        if g_now is not None and (g0 is None or g_now > g0):
            g0 = g_now
        plays += 1
        cost = r.get("silver") or 0
        if cost:
            paid, spent = paid + 1, spent + cost
        else:
            free += 1
        if cost > MAX_SILVER:
            log.append(f"a practice cost {cost:,} silver (more than {MAX_SILVER:,}): stopped")
            break
        time.sleep(0.4)
    try:
        st = load()
        if plays > (st.get("practices") or 0):
            st["practices"] = plays
            _save_state(st)
    except OSError:
        pass
    return f"{free} free + {paid} paid practices (silver {spent:,}); {plays}/{target} today" + \
        ("; " + "; ".join(log) if log else "")


def _open_once(bot):
    """Open Chakra Practice from the town sidebar and close it: that builds its window in this game
    load, which the client's own practice call needs. True if it opened."""
    if not ui.to_town(bot):
        return False
    y = _row(bot.shot())
    if y is None:
        return False
    bot.g.click(60, y)
    ok = bool(ui.wait_tpl(bot, "title_chakra_practice", 8) or _title(bot))
    time.sleep(1)
    ui.to_town(bot)
    return ok


def run(bot):
    import direct
    if os.path.exists(STOP):
        return "stopped (data/chakra_stopped: a gold change; delete it to resume)"
    if direct.available("__nwDipOne"):
        res = _run_direct(bot)
        if res is None and _open_once(bot):       # build the window in this load, then direct
            res = _run_direct(bot)
        if res is not None:
            return res
    st = load()
    if st["practices"] >= MAX_PER_DAY:
        return f"{MAX_PER_DAY} free practices done today"
    if not ui.to_town(bot):
        return "town not found"
    y = _row(bot.shot())
    if y is None:
        return "sidebar row not found"
    bot.g.click(60, y)
    if not ui.wait_tpl(bot, "title_chakra_practice", 8) and not _title(bot):
        ui.to_town(bot)
        return "Chakra Practice not found"
    time.sleep(1)
    if not _tick_noanim(bot):
        _trail(bot.shot(), "noanim-unconfirmed")
        ui.to_town(bot)
        return "stuck: couldn't confirm 'Do not play the animation' is ticked; nothing pressed"
    done = 0
    while st["practices"] < MAX_PER_DAY:
        img = bot.shot()
        if not _free_left(img):
            break
        bot.g.click(*GO)
        time.sleep(2.5)
        st["practices"] += 1
        done += 1
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        _trail(bot.shot(), f"practice{st['practices']}")
    if not _free_left(bot.shot()):
        st["practices"] = MAX_PER_DAY   # all free ones used (maybe by Keshav): done for today
        json.dump(st, open(STATE, "w", encoding="utf-8"))
    ui.to_town(bot)
    return f"{done} free practices" if done else "no free practices left"
