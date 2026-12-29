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


def _next_cumulative_id(info):
    """Next claimable TSignContinuous ID in the current 28-day round, or None.
    Each round m has 28 IDs: 10000000 + (m-1)*28 + 1 .. 10000000 + m*28.
    On calendar days 29-31 the server leaves claimable=1 even after day 28 (round_end) is
    claimed, so sending round_end+1 fails with error 448 (Incorrect parameter)."""
    if not info or info.get("claimable") != 1:
        return None
    month = int(info.get("month") or 0)
    last_id = int(info.get("last_id") or 0)
    total_days = int(info.get("total_days") or 0)
    if month < 1 or total_days < 1:
        return None
    r_start = 10000000 + (month - 1) * 28 + 1
    r_end = 10000000 + month * 28
    nid = r_start if last_id < r_start else last_id + 1
    day_in_round = nid - r_start + 1
    if nid > r_end or day_in_round > min(28, total_days):
        return None
    return nid


def _sign_due(st):
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwSignNewGet"):
        return False
    if time.time() < st.get("sign_retry_at", 0):
        return False
    info = statehook.latest("SC_Reward_NewInfo")
    return _next_cumulative_id(info) is not None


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
        nid = _next_cumulative_id(info)
        if nid is None:
            st.pop("sign_retry_at", None)
            break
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


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _retrieve_free_direct(bot, log, st):
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwDailyRetrieveFree"):
        return False
    before = lv100.money()
    t = time.time()
    rc = direct.call("__nwDailyRetrieveFree")
    if not _ok(rc):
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


def _checkin_direct(log, st):
    """Zero-UI Check-In: today's sign-in (date computed inside AS3), sign-in/circle pack, and
    all claimable Cumulative Check-in rewards. Returns False if direct hooks aren't loaded."""
    import datetime as dt
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not (direct.available("__nwSignToday") and direct.available("__nwSignPack")):
        return False
    from bot import SERVER_TZ
    day_num = dt.datetime.now(SERVER_TZ).day
    sload = statehook.latest("SC_Sign_Load", since=statehook.day_start())
    signed = bool(sload and sload.get("bitmask") is not None and (sload["bitmask"] & (1 << (day_num - 1))))
    if not signed:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwSignToday")
        if rc is None:
            return False
        if _ok(rc):
            r = statehook.wait_for("SC_Sign_Commit", t, timeout=5)
            if lv100.guard(NAME, before, "check-in sign-in"):
                log.append("STOP: gold/coupons fell on check-in sign-in")
                return True
            if r and not r.get("error"):
                log.append(f"check-in sign-in day {r.get('day')} (direct)")
            else:
                log.append(f"check-in sign-in: refused/no reply ({r})")
        elif rc == 2:
            log.append("check-in sign-in: already signed (direct)")
        else:
            log.append(f"check-in sign-in: not sent ({rc})")
    else:
        log.append(f"check-in sign-in: day {day_num} already signed (server)")
    circle = statehook.latest("SC_Load_CircleRet", since=statehook.day_start())
    if circle and circle.get("can_get") == 1:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwSignPack")
        if _ok(rc):
            r = (statehook.wait_for("SC_Sign_Reward", t, timeout=4)
                 or statehook.wait_for("SC_Reward_CircleRet", t, timeout=2))
            if lv100.guard(NAME, before, "sign-in pack"):
                log.append("STOP: gold/coupons fell on sign-in pack")
                return True
            if r and not r.get("error"):
                log.append("sign-in pack claimed (direct)")
            else:
                log.append(f"sign-in pack: refused/no reply ({r})")
    _claim_cumulative_direct(log, st)
    return True


def _daily_benefit_direct(bot, log, st):
    """Zero-UI Daily Benefit: free boxes 1 & 2 (GET_TYPE_Free=0 hardcoded in AS3) + Free Retrieve All."""
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not (direct.available("__nwDailyWelfareClaim") and direct.available("__nwDailyRetrieveFree")):
        return False
    info = statehook.latest("SC_DailyWelfare_LoadInfo_Ret", since=statehook.day_start())
    boxes = (info or {}).get("boxes") or {}
    for box_id in (1, 2):
        if info and boxes.get(box_id, 1) != 0:
            continue
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwDailyWelfareClaim", box_id)
        if rc is None:
            return False
        if not _ok(rc):
            log.append(f"benefit box {box_id}: not sent ({rc})")
            continue
        r = statehook.wait_for("SC_DailyWelfare_GetReward_Ret", t, timeout=5)
        if lv100.guard(NAME, before, f"benefit box {box_id}"):
            log.append(f"STOP: gold/coupons fell on benefit box {box_id}")
            return True
        if r and not r.get("error"):
            log.append(f"benefit box {box_id} claimed (direct)")
        else:
            log.append(f"benefit box {box_id}: refused/no reply ({r})")
    if _retrieve_due(st):
        _retrieve_free_direct(bot, log, st)
    return True


def checkin(bot, log, st):
    if _checkin_direct(log, st):
        return False
    if not ui.open_icon(bot, "checkin") or not _title_at(bot, "title_daily_signin", 620, 74):
        log.append("check-in: window not found")
        _claim_cumulative_direct(log, st)
        return True
    ui.click_if_active(bot, (452, 460, 566, 494), "check-in sign-in", log, wait=2)
    ui.click_if_active(bot, (844, 496, 956, 530), "sign-in pack", log, wait=2)
    if _claim_cumulative_direct(log, st):
        return True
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
    return True


def daily_benefit(bot, log, st):
    if _daily_benefit_direct(bot, log, st):
        return False
    if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_daily_benefit") \
            or not _title_at(bot, "title_daily_benefit", 607, 147):
        log.append("daily benefit: window not found")
        return True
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
    return True


def mail(bot, log):
    import direct
    if direct.available("__nwMailReceive"):
        from modules import mail as mail_mod
        res = mail_mod.run(bot)
        log.append(f"mail (direct): {res}")
        return False
    if not ui.open_icon(bot, "mail"):
        log.append("mail: icon not found")
        return True
    if not ui.wait_tpl(bot, "mail_select_all", 6):
        log.append("mail: window not found")
        return True
    bot.click_tpl("mail_select_all", wait=1)
    hit = vision.find(bot.shot(), "mail_receive", 0.85)
    if hit:
        bot.g.click(hit[0], hit[1])
        time.sleep(2.5)
        log.append("mail: select all + receive")
    return True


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
            used_ui = True
            try:
                used_ui = bool(fn(bot, log))
            finally:
                if used_ui:
                    ui.to_town(bot)
            if not any(bad in m.lower() for m in log[start_len:] for bad in ("not found", "not sent", "refused/no reply", "no reply")):
                st[key] = today
        if all(st.get(k) == today for k in ("checkin_day", "benefit_day", "mail_day")):
            st["base_day"] = today
        elif st.get("benefit_day") == today and _retrieve_due(st):
            _retrieve_free_direct(bot, log, st)
    else:
        if _sign_due(st):
            _claim_cumulative_direct(log, st)
        if _retrieve_due(st):
            _retrieve_free_direct(bot, log, st)
    _save(st)
    return "; ".join(log) or "nothing claimable"
