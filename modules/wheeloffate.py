"""Wheel of Fate event (More Events), re-checked through the day. Keshav 2026-10-22: "after
doing everything for the day this menu might have more options so you need to check it".

freebies opens it once a day (~01:00): accepts the 3 free daily quests, spends the chances and
banks the Lucky Stars. The quests complete later (normal stages, Arena, the trial), and the
window then holds more: the quests' rewards, new Lucky Stars to bank (07:47 that day: 13 stars,
the 12-16 tier = 7 diamonds, unclaimed) and "Collections reach 50 / 150 / 250, can receive"
gifts. Every 2 hours this module runs the same free steps again (freebies.wheel_of_fate:
quest buttons, spins while "Remaining chances" isn't 0, Claim Reward) and then presses any
gift chip whose label says "can receive". (10-23: those labels describe the next milestone of the
collection score, MyScore in SC_FateRoulette_LoadInfoRet, 20 that day: "Collections reach 50,
can receive" isn't a claimable gift, and the faint label rarely OCRs anyway.)
ready(): not on a day the event was found not running (data/wheeloffate_state.json; 10-26 it
opened More Events 10 times, ~50 s each, for an event that had ended), unless the server has sent
the wheel's SC_FateRoulette_LoadInfoRet since; a wheel message that says it ended (its end time
passed) also stops it.
Never: the gold quests ("Cumulative consumption reaches 1000 Gold", "Top up any amount of
Gold"), the Wheel Shop (Keshav's diamonds), Records / Details.
"""
import json
import os
import time

import ocr
import ui

NAME = "wheeloffate"
EVERY = 2 * 3600

GIFTS = (930, 410, 1259, 570)        # the gift chips at the bottom right and their labels
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "wheeloffate_state.json")


def _state():
    """Today's persisted wheeloffate state dict."""
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    return st if st.get("day") == server_day() else {"day": server_day()}


def _save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _off_since():
    """When the event was last found not running today, or None."""
    return _state().get("off")


def ready(bot):
    from modules import freebies
    import statehook
    run_set = freebies.running()
    if run_set is not None and freebies.EVENT_IDS["wheel_of_fate"] not in run_set:
        return False                          # not announced open at login (SC_BaseActivity_OpenActivityRet)
    ev_id = freebies.EVENT_IDS["wheel_of_fate"]
    if statehook.event_vis(ev_id) is False:
        return False
    import state
    d = state.latest("SC_FateRoulette_LoadInfoRet")
    if d and 1.6e9 < (d.get("end") or 0) < time.time() and not d.get("error"):
        return False                          # the server's own end time has passed
    if d and d.get("_t", 0) >= statehook.day_start() and not d.get("error"):
        chances = d.get("chances")
        stars = d.get("lucky_stars")
        score = d.get("score") or 0
        quests = [q for q in (d.get("quests") or []) if isinstance(q, dict) and q.get("id") in (1, 2, 3)]
        actionable_q = any(q.get("status") in (0, 1) for q in quests)
        if chances == 0 and (stars or 0) == 0 and score < 50 and not actionable_q:
            return False
        if statehook.event_lit(ev_id) is False and chances == 0 and (stars or 0) == 0 and not actionable_q:
            return False
    st = _state()
    done_ts = st.get("done_ts")
    if done_ts and statehook.event_lit(ev_id) is False:
        chg = state.latest("SC_BaseActivity_ChangeStatusRet#76")
        if (not d or d.get("_t", 0) <= done_ts) and (not chg or chg.get("_t", 0) <= done_ts):
            return False
    off = st.get("off")
    return off is None or bool(d and d["_t"] > off)


def run(bot):
    from modules import freebies
    log = []
    st = _state()
    wof_done = freebies.wheel_of_fate(bot, log)          # opens the window; leaves it open
    if log and log[0].endswith("not running"):
        st["off"] = time.time()
        _save(st)
        ui.to_town(bot)
        return log[0]
    import re
    import state
    import statehook
    day = statehook.day_start()
    srv = statehook.latest("SC_FateRoulette_LoadInfoRet", since=day) or state.latest("SC_FateRoulette_LoadInfoRet", since=day) or {}
    score = srv.get("score") or 0
    for _ in range(3 if score >= 50 else 0):
        img = bot.shot()
        labels = []
        for t, b in ocr.groups(img, GIFTS):
            tl = t.lower()
            if "receive" not in tl or re.search(r"[ce=z]?an\s*receive", tl):
                continue
            m = re.search(r"reach\s*(\d+)", tl)
            if m and score < int(m.group(1)):
                continue
            labels.append((t, b))
        if not labels:
            break
        t, (x1, y1, x2, y2) = labels[0]
        bot.g.click((x1 + x2) / 2, y1 - 32)    # the chip sits above its two-line label
        time.sleep(2.5)
        log.append(f"gift: {t.strip()}")
        if any(("receive" in t2.lower()) and abs(b2[1] - y1) < 5 for t2, b2 in ocr.groups(bot.shot(), GIFTS)):
            break                              # still offered: the click didn't take it
    ch_now = srv.get("chances") if (srv and srv.get("_t", 0) >= day and not srv.get("error")) else None
    stars_now = srv.get("lucky_stars") or 0
    act_q = any(q.get("status") in (0, 1) for q in (srv.get("quests") or []) if isinstance(q, dict) and q.get("id") in (1, 2, 3))
    if (wof_done is True and stars_now == 0) or (
            not any("gold dialog" in m for m in log) and ch_now == 0 and stars_now == 0 and not act_q):
        st["done_ts"] = time.time()
        _save(st)
    ui.to_town(bot)
    return "; ".join(log) or "nothing new"
