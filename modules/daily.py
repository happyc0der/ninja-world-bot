"""Daily login claims (all free; verified live 2026-10-20 on server 527):

- Check In: Sign-in, the 7/10-day sign-in pack, and every claimable Cumulative Check-in reward
  (via direct __nwSignNewGet when available, UI claimable_frame fallback otherwise).
  Never touches past calendar days (re-signing those costs gold).
- Daily Benefit: the free box, the second box only while its free option is ticked and
  the "50 Gold Receive" option is not, and Free Retrieve All (via direct __nwDailyRetrieveFree
  with hardcoded int32(1)=FREE in AS3, UI click fallback otherwise; never Gold Retrieve).
- Mail: Select All -> Receive.

Positions are inside each window, checked against the window title's position first.
"""
import json
import os
import time

import numpy as np

import ui
import vision
from bot import server_day

NAME = "daily"
EVERY = 30 * 60
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "daily_state.json")
RETRY_BACKOFF = 2 * 3600


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _sign_due(st):
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwSignNewGet"):
        return False
    if time.time() < st.get("sign_retry_at", 0):
        return False
    info = statehook.latest("SC_Reward_NewInfo")
    return bool(info and info.get("claimable") == 1)


def _retrieve_due(st):
    import lv100, statehook
    if lv100.stopped(NAME) or time.time() < st.get("retrieve_retry_at", 0):
        return False
    rec = statehook.latest("SC_DailyGetBackRecordRet", since=statehook.day_start())
    if not rec or (rec.get("retrievable") or 0) <= 0:
        return False
    got = statehook.latest("SC_DailyGetBackGroupRewardRet", since=rec["_t"])
    return not (got and got.get("ok"))


def ready(bot):
    st = _state()
    if st.get("base_day") != server_day():
        return True
    return _sign_due(st) or _retrieve_due(st)


def _title_at(bot, tpl, x, y, tol=6):
    hit = ui.wait_tpl(bot, tpl, 8)
    return bool(hit) and abs(hit[0] - x) <= tol and abs(hit[1] - y) <= tol


def ticked(img, cx, cy, r=8):
    """Fraction of near-white pixels in a checkbox: ~0.06 with a tick, 0.0 empty."""
    a = np.asarray(img.crop((cx - r, cy - r, cx + r, cy + r)).convert("L")).astype(int)
    return float((a > 200).mean())


def _claim_cumulative_direct(log, st):
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwSignNewGet"):
        return False
    info = statehook.latest("SC_Reward_NewInfo")
    if direct.available("__nwSignNewInfo") and (not info or time.time() - info["_t"] > 60):
        t0 = time.time()
        direct.call("__nwSignNewInfo")
        info = statehook.wait_for("SC_Reward_NewInfo", t0, timeout=4) or info
    if not info:
        return True
    claimed = 0
    for _ in range(30):
        if info.get("claimable") != 1:
            break
        nid = (info.get("last_id") or 0) + 1
        if not (10000001 <= nid <= 10001000):
            log.append(f"cumulative check-in: unexpected id {nid}")
            st["sign_retry_at"] = time.time() + RETRY_BACKOFF
            break
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwSignNewGet", nid)
        if rc is None:
            return False
        r = statehook.wait_for("SC_Reward_NewGet", t, timeout=5)
        if lv100.guard(NAME, before, "cumulative check-in"):
            log.append("STOP: gold/coupons fell on cumulative check-in")
            break
        if not r or r.get("error"):
            log.append(f"cumulative check-in {nid}: refused/no reply ({r})")
            st["sign_retry_at"] = time.time() + RETRY_BACKOFF
            break
        claimed += 1
        nxt = statehook.wait_for("SC_Reward_NewInfo", t, timeout=5)
        if not nxt:
            break
        info = nxt
    if claimed:
        st.pop("sign_retry_at", None)
        log.append(f"cumulative check-in: claimed {claimed} reward(s) (last {info.get('last_id')}, claimable={info.get('claimable')})")
    return True


def _retrieve_free_direct(bot, log, st):
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwDailyRetrieveFree"):
        return False
    before = lv100.money()
    t = time.time()
    rc = direct.call("__nwDailyRetrieveFree")
    if rc == 4:
        if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_daily_benefit"):
            log.append("free retrieve all: window not found")
            st["retrieve_retry_at"] = time.time() + RETRY_BACKOFF
            return True
        for _w in range(4):
            time.sleep(1.5)
            t = time.time()
            rc = direct.call("__nwDailyRetrieveFree")
            if rc != 4:
                break
    if rc != 0:
        log.append(f"free retrieve all: not sent ({rc})")
        st["retrieve_retry_at"] = time.time() + RETRY_BACKOFF
        return True
    r = statehook.wait_for("SC_DailyGetBackGroupRewardRet", t, timeout=6)
    if lv100.guard(NAME, before, "free retrieve"):
        log.append("STOP: gold/coupons fell on free retrieve")
        return True
    if r and r.get("ok"):
        st.pop("retrieve_retry_at", None)
        log.append("free retrieve all (direct)")
    else:
        st["retrieve_retry_at"] = time.time() + RETRY_BACKOFF
        log.append(f"free retrieve all: refused/no reply ({r})")
    return True


def checkin(bot, log, st):
    if not ui.open_icon(bot, "checkin") or not _title_at(bot, "title_daily_signin", 620, 74):
        log.append("check-in: window not found")
        _claim_cumulative_direct(log, st)
        return
    ui.click_if_active(bot, (452, 460, 566, 494), "check-in sign-in", log, wait=2)
    ui.click_if_active(bot, (844, 496, 956, 530), "sign-in pack", log, wait=2)
    if _claim_cumulative_direct(log, st):
        return
    bot.g.click(492, 119)  # Cumulative Check-in tab
    time.sleep(2)
    for _ in range(12):
        # the frame glows and pulses: 10-23 it matched at 0.85 and the 2nd reward sat unclaimed
        # (the only match on the tab at any threshold down to 0.6)
        hits = vision.find_all(bot.shot(), "claimable_frame", 0.8)
        if not hits:
            break
        x, y, _s = hits[0]
        bot.g.click(x + 30, y + 27)  # cell centre is below-right of the frame's corner
        time.sleep(1.5)
        log.append("cumulative reward: clicked")


def daily_benefit(bot, log, st):
    if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_daily_benefit") \
            or not _title_at(bot, "title_daily_benefit", 607, 147):
        log.append("daily benefit: window not found")
        return
    bot.g.click(524, 190)  # Daily Benefit tab
    time.sleep(1.5)
    ui.click_if_active(bot, (408, 452, 486, 478), "benefit box 1 (free)", log, wait=2)
    img = bot.shot()
    free, gold = ticked(img, 551, 401), ticked(img, 551, 427)
    if free >= 0.03 and gold < 0.01:
        ui.click_if_active(bot, (579, 452, 657, 478), "benefit box 2 (free option)", log, wait=2)
    else:
        log.append(f"benefit box 2: skipped (free tick {free:.2f}, gold tick {gold:.2f})")
    if not _retrieve_free_direct(bot, log, st):
        bot.g.click(418, 190)  # Retrieve Resources tab
        time.sleep(1.5)
        ui.click_if_active(bot, (696, 226, 770, 250), "free retrieve all", log, wait=2)


def mail(bot, log):
    if not ui.open_icon(bot, "mail"):
        log.append("mail: icon not found")
        return
    if not ui.wait_tpl(bot, "mail_select_all", 6):
        log.append("mail: window not found")
        return
    bot.click_tpl("mail_select_all", wait=1)
    hit = vision.find(bot.shot(), "mail_receive", 0.85)
    if hit:
        bot.g.click(hit[0], hit[1])
        time.sleep(2.5)
        log.append("mail: select all + receive")


def run(bot):
    st = _state()
    log = []
    today = server_day()
    if st.get("base_day") != today:
        for key, fn in (("checkin_day", lambda b, l: checkin(b, l, st)),
                        ("benefit_day", lambda b, l: daily_benefit(b, l, st)),
                        ("mail_day", mail)):
            if st.get(key) == today:
                continue
            start_len = len(log)
            try:
                fn(bot, log)
            finally:
                ui.to_town(bot)
            if not any("not found" in m.lower() for m in log[start_len:]):
                st[key] = today
        if all(st.get(k) == today for k in ("checkin_day", "benefit_day", "mail_day")):
            st["base_day"] = today
    else:
        if _sign_due(st):
            _claim_cumulative_direct(log, st)
        if _retrieve_due(st):
            try:
                _retrieve_free_direct(bot, log, st)
            finally:
                ui.to_town(bot)
    _save(st)
    return "; ".join(log) or "nothing claimable"
