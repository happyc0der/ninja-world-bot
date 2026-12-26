"""Ramen Shop (Functions -> Ramen Shop), learned from Keshav's play 2026-10-20.

- Send: the "Send" icon top-left sends a ramen; 3 a day, then a 5-minute countdown
  replaces the icon between sends. Pressed whenever the "Send" label is showing.
- Make: one free ramen a day (and one more each time the shop levels up), worth
  ~2.14M silver. Pressed only while the button reads "Free Attempt" AND Cost reads
  "0 Gold". After that the button reads "Make Ramen".
- Receive: each waiting bowl -> "VIP 0 can get Silver 450000" -> Receive (receive_all).
- Paid makes ONLY for Daily Task's Double Reward task (Keshav, 2026-10-21: "make the first
  one which is free and then only spend if the daily task is the 2x one"); dailytask calls
  make_for_task(). The dialog says "spend 2 Gold or Coupons" and takes coupons (his test:
  4,025 -> 4,019 for two makes, gold untouched); the cost rises 2 per make (2, 4, 6...). Guards: never if a make costs more than PAID_MAX_COST; the top bar's
  gold digits are compared before and after every make, and ANY change stops paid makes
  for good (data/ramen_state.json "paid_stopped") - gold is never spent. "Make Ramen" stays
  in safety.FORBIDDEN and is allowed only inside paid_make().
- COUPON BUDGET (Keshav, 2026-10-24): at most DAILY_COUPONS (6) coupons a day, all of it on
  Double Reward. One Double Reward is exactly two makes = 2 + 4 = 6 coupons, so it is one
  Double Reward a day; the count is written to data/ramen_state.json after every spend, and
  ramen AND arena's +1 chance (5 coupons) both stop at the cap.
"""
import json
import os
import re
import time

import numpy as np

import ocr
import safety
import ui
import vision
from bot import server_day

NAME = "ramen"
EVERY = 300

SEND_ICON = (315, 202)
PAID_MAX_COST = 20                     # coupons per make
import config
DAILY_COUPONS = int(config.get("safety.coupons_daily_double_reward", 6))
# Keshav (2026-10-21): make only the free ramen; coupon-paid makes ONLY for Daily Task's
# Double Reward task ("Spend Gold or Coupon 2 times" - two makes double the day's task rewards).
COST_BOX = (290, 452, 600, 497)        # "Cost 6 Gold ... Chance 7 times"
GOLD_DIGITS = (176, 11, 240, 28)       # top bar
COUPON_DIGITS = (270, 11, 332, 28)
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ramen_state.json")


def load():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "sends": 0, "checked": 0, "coupons_spent": 0,
              "coupons_start": _wallet_coupons(),      # the server's own count, for the daily cap
              "paid_stopped": st.get("paid_stopped")}
    return st


def _wallet_coupons():
    """The coupon balance from the game state reader (None without the hook)."""
    try:
        import statehook
        w = statehook.wallet() or {}
        return int(w["coupons"]) if isinstance(w.get("coupons"), int) else None
    except Exception:
        return None


def _reconcile(st):
    """Take the server's word when it shows MORE spent than we recorded (a make whose digits
    didn't move enough, or a spend made by hand). Coupons earned during the day never lower it."""
    now, start = _wallet_coupons(), st.get("coupons_start")
    if now is not None and isinstance(start, int) and now <= start:
        st["coupons_spent"] = max(int(st.get("coupons_spent") or 0), start - now)
    return st


def coupon_budget_left():
    """Coupons the bot may still spend today (DAILY_COUPONS a day, Keshav 2026-10-24)."""
    st = _reconcile(load())
    return max(0, DAILY_COUPONS - int(st.get("coupons_spent") or 0))


def note_coupon_spend(n, cost=None):
    """Record coupons spent, at once, so a crash, a retry or another module can't pass the cap.
    Saved with a fresh load() so a caller's stale dict can't put the old count back."""
    st = load()
    st["coupons_spent"] = int(st.get("coupons_spent") or 0) + int(n)
    st["coupon_last"] = {"n": int(n), "cost": cost, "at": time.strftime("%m-%d %H:%M:%S")}
    save(st)
    return st["coupons_spent"]


def save(st):
    """Persist ramen state without losing what another writer just added: the day comes from
    load() and coupons_spent can only go up (note_coupon_spend may have saved mid-run)."""
    cur = load()
    cur.update({k: v for k, v in st.items() if k != "day"})
    cur["coupons_spent"] = max(int(cur.get("coupons_spent") or 0),
                               int(st.get("coupons_spent") or 0))
    json.dump(cur, open(STATE, "w", encoding="utf-8"))
    return cur


def can_double_reward(have=0, need=2):
    """Would today's Double Reward still fit in the coupon budget? True when the rising coupon
    makes (2, 4, 6... for the makes left) fit, or Arena's +1 chance (5 coupons each) does.
    have/need are the task's "1/2" count, so a half-done task costs only its remaining makes."""
    st = _reconcile(load())
    left = max(0, DAILY_COUPONS - int(st.get("coupons_spent") or 0))
    have, need = int(have or 0), int(need or 2)
    rem = max(0, need - have)
    if not rem:
        return False
    if not st.get("paid_stopped") and not st.get("paid_day_done"):
        if sum(2 * k for k in range(have + 1, need + 1)) <= left:
            return True
    from modules import arena                     # lazy: arena imports this module
    if not arena.load_state().get("buy_stopped") and 5 * rem <= left:
        return True
    return False


def _changed(a, b, box):
    x = np.asarray(a.convert("L").crop(box)).astype(int)
    y = np.asarray(b.convert("L").crop(box)).astype(int)
    return int((np.abs(x - y) > 35).sum())


def _dialog_gone(bot, timeout=6):
    end = time.time() + timeout
    while time.time() < end:
        img = bot.shot()
        if "gold or coupons" not in ocr.read(img, (470, 240, 790, 290)).lower():
            return img
        time.sleep(0.5)
    return None


def paid_make(bot, st, log, keep=0):
    """One coupon-paid make, unless only `keep` chances are left. Returns True if it should
    go on with the next one."""
    img = bot.shot()
    text = ocr.read(img, COST_BOX)
    cost = re.search(r"Cost\s*(\d+)", text)
    chance = re.search(r"Chance\s*(\d+)", text)
    if not cost or not chance:
        st["paid_day_done"] = True                # e.g. "Chance 0" unreadable: try again tomorrow
        log.append(f"paid: couldn't read cost/chance ({text[:40]!r}); done for today")
        return False
    cost, chance = int(cost.group(1)), int(chance.group(1))
    if chance == 0 or cost > PAID_MAX_COST:
        st["paid_day_done"] = True
        log.append(f"paid makes done for today (cost {cost}, chances {chance})")
        return False
    left = coupon_budget_left()
    if cost > left:
        log.append(f"paid: a make costs {cost} coupons, {left} left of today's {DAILY_COUPONS}")
        return False
    if chance <= keep:
        log.append(f"{chance} paid makes left")
        return False
    hit = vision.find(img, "ramen_make_gold", 0.85) or ui.find_text(img, (380, 505, 520, 545), "Make Ramen")
    if not hit:
        return False
    before = img
    with safety.allowing("ramen_make_gold"):
        bot.g.click(hit[0], hit[1])
    time.sleep(1.2)
    img = bot.shot()
    if "gold or coupons" in ocr.read(img, (470, 240, 790, 290)).lower():
        ok = ui.find_text(img, (500, 360, 760, 410), "confirm")
        if not ok:
            st["paid_stopped"] = "confirm button not found"
            return False
        with safety.allowing("cost_dialog"):   # approved by Keshav 10-21 (Double Reward); gold tripwire below
            bot.g.click(*ok)
        time.sleep(1.2)
    after = _dialog_gone(bot)
    if after is None:
        st["paid_stopped"] = "dialog didn't close"
        return False
    time.sleep(1.0)
    after = bot.shot()
    gold_px, coupon_px = _changed(before, after, GOLD_DIGITS), _changed(before, after, COUPON_DIGITS)
    if gold_px > 6:
        st["paid_stopped"] = f"gold digits changed ({gold_px} px) after a make"
        after.save(os.path.join(os.path.dirname(STATE), "..", "logs", f"ramen-gold-{time.strftime('%m%d-%H%M%S')}.png"))
        log.append("STOP: gold changed after a paid make; paid ramen disabled")
        return False
    if coupon_px <= 4:
        log.append("paid: coupons didn't change; stopping for now")
        return False
    log.append(f"paid ramen made (cost {cost} coupons)")
    st["coupons_spent"] = note_coupon_spend(cost, cost)
    return True


RECEIVE_ICON = (313, 268)                 # the bowl under "Send" (alone once the sends are used)
RECEIVE_BTN_BOX = (470, 325, 565, 358)    # dialog "VIP 0 can get Silver: 450000": its Receive


def receive_all(bot, log, limit=80):
    """Claim every waiting bowl: each opens "VIP 0 can get Silver 450000" -> Receive.
    "BecomeVip" is never pressed. (2026-10-21: 35 bowls had piled up, ~15.7M silver - the
    module only ever pressed Send.)"""
    n = 0
    for _ in range(limit):
        img = bot.shot()
        if "can get" in ocr.read(img, (590, 213, 760, 235)).lower():
            hit = ui.find_text(img, RECEIVE_BTN_BOX, "Receive")
            if not hit:
                log.append("receive dialog without its button")
                break
            bot.g.click(*hit)
            n += 1
            time.sleep(1.2)
            continue
        icon = [t for t, (x1, y1, x2, y2) in ocr.groups(img, (270, 180, 360, 320))
                if "receive" in t.lower() and y1 > 240]
        if not icon:
            break
        bot.g.click(*RECEIVE_ICON)
        time.sleep(1.5)
    if n:
        log.append(f"received {n} bowls")
    return n


def make_for_task(bot, times):
    """Daily Task's Double Reward ("spend Gold or Coupon N times"): N coupon-paid makes now,
    from the reserve. Returns how many were made."""
    st = load()
    if st.get("paid_stopped") or st.get("paid_day_done"):
        return 0
    if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_ramen_shop", "title_ramen_shop"):
        ui.to_town(bot)
        return 0
    time.sleep(1)
    log, made = [], 0
    for _ in range(times):
        if not paid_make(bot, st, log):
            break
        made += 1
    st["double_done"] = made >= times
    save(st)                                    # keeps coupons_spent that paid_make just saved
    ui.to_town(bot)
    return made


def _makes_today():
    """Ramen made today (SC_Counter_CounterRet key 6, CONST_COUNTER.KEY_MAKE_RAMEN), from the newest
    counter message that carries it; None if unseen today (most counter messages are other keys)."""
    import statehook
    for _t, _n, d, _p in reversed(statehook.messages(statehook.day_start(), {"SC_Counter_CounterRet"}) or []):
        if d and 6 in d.get("counters", {}):
            return d["counters"][6]
    return None


def ready(bot):
    """Server state from the last shop open today (SC_Ramen_QueryInfoRet; not sent at login): with
    3 sends, no bowls and today's free make done nothing changes until midnight (bowls move only
    with our own Send / Receive; a shop level-up is the only other free make), so the window is
    opened every 2 h at most instead of every 30 min. 10-23: 19 opens, all "nothing free right
    now", because SC_Counter's make count often never arrives - our own free make is remembered."""
    import state
    st = load()
    q = state.latest("SC_Ramen_QueryInfoRet", today=True)     # survives reloads (state.py)
    if q is None or "sends" not in q:
        return st["sends"] < 3 or time.time() - st["checked"] >= 1800
    if max(q["sends"], st["sends"]) < 3 or q["bowls"] > 0 or _friends_to_feed(q):
        return True
    made = _makes_today()
    if not made and st.get("free_day") == server_day():
        made = 1                             # the free one was made by us today
    if made:
        # the day is done (3 sends, today's make, no bowls, every friend fed): nothing changes until
        # midnight. It used to look again every 2 h for a shop level-up's free make, and Keshav saw
        # the shop open "randomly ... for no reason" (11-17: 6 opens, all "nothing free right now")
        return False
    return True


def _friends_to_feed(q):
    """Friend-panel shops not sent a ramen today (SC_Ramen_QueryInfoRet friends, sends == 0)."""
    return [f for f in (q or {}).get("friends", []) if not f.get("sends") and tuple(f["uid"]) not in _fed]


_fed = set()                                  # friends sent to this process (no repeat on a refusal)


def feed_friends(bot, log):
    """Keshav 10-25: "in ramen shop we need to [feed] the ramen to everyone": the friend panel's Send
    to every friend shop the server lists as not sent today, one by one (statehook nwRamenSend), each
    confirmed by SC_Ramen_SendMaterialRet; gold checked after each."""
    import direct
    import statehook
    if not direct.available("__nwRamenSend"):
        return
    t = time.time()
    q = statehook.wait_for("SC_Ramen_QueryInfoRet", t - 20, timeout=3) or statehook.latest("SC_Ramen_QueryInfoRet")
    sent = 0
    for f in _friends_to_feed(q):
        g0 = (statehook.wallet() or {}).get("gold")
        t = time.time()
        rc = direct.call("__nwRamenSend", f["uid"][0], f["uid"][1])
        _fed.add(tuple(f["uid"]))
        if rc != 0:
            log.append(f"friend send not made ({rc})")
            break
        r = statehook.wait_for("SC_Ramen_SendMaterialRet", t, timeout=5)
        time.sleep(0.6)
        g1 = (statehook.wallet() or {}).get("gold")
        if g0 is not None and g1 is not None and g1 < g0:
            log.append("STOP: gold dropped during a friend ramen send")
            break
        if not r:
            log.append("no reply to a friend ramen send: stopped")
            break
        sent += 1
    if sent:
        log.append(f"ramen given to {sent} friend shop(s)")


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _run_direct(bot, st):
    import direct, lv100, statehook
    needed = ("__nwRamenInfo", "__nwRamenCountReq", "__nwRamenMakeFree", "__nwRamenSendSelf", "__nwRamenReceive", "__nwRamenSend")
    if lv100.stopped(NAME) or not all(direct.available(k) for k in needed):
        return None
    log = []
    t0 = time.time()
    if not _ok(direct.call("__nwRamenInfo")):
        return None
    q = statehook.wait_for("SC_Ramen_QueryInfoRet", t0, timeout=5)
    if not q or q.get("error"):
        return f"Ramen Shop: no info reply ({q})"
    t_cnt = time.time()
    if _ok(direct.call("__nwRamenCountReq")):
        deadline = t_cnt + 4.0
        makes = None
        while time.time() < deadline:
            for _t, _n, d, _p in reversed(statehook.messages(t_cnt, {"SC_Counter_CounterRet"}) or []):
                if d and 6 in d.get("counters", {}):
                    makes = d["counters"][6]
                    break
            if makes is not None:
                break
            time.sleep(0.1)
        if makes == 0:
            time.sleep(0.05)  # let AS3 LogicsPerform latch FCostGold = -777
            before = lv100.money()
            tm = time.time()
            rc = direct.call("__nwRamenMakeFree")
            if _ok(rc):
                r = statehook.wait_for("SC_Ramen_MakeNooldeRet", tm, timeout=5)
                if lv100.guard(NAME, before, "ramen free make"):
                    return "STOP: gold/coupons fell on ramen free make"
                if r and not r.get("error"):
                    st["free_day"] = server_day()
                    log.append("free ramen made (direct)")
                else:
                    log.append(f"free ramen refused/no reply ({r})")
            elif rc == 2:
                log.append("free ramen skipped by AS3 latch (not armed for 0 makes)")
            else:
                log.append(f"free ramen not sent ({rc})")
    sends = q.get("sends", 0)
    st["sends"] = max(st.get("sends", 0), sends)
    if sends < 3 and q.get("send_cd", 0) <= time.time():
        before = lv100.money()
        ts = time.time()
        rc = direct.call("__nwRamenSendSelf")
        if _ok(rc):
            r = statehook.wait_for("SC_Ramen_SendMaterialRet", ts, timeout=5)
            if lv100.guard(NAME, before, "ramen self send"):
                return "STOP: gold/coupons fell on ramen self send"
            if r and not r.get("error"):
                st["sends"] = sends + 1
                log.append(f"ramen sent ({st['sends']}/3, direct)")
            else:
                log.append(f"ramen send refused/no reply ({r})")
    bowls = q.get("bowls", 0)
    got_bowls = 0
    for _ in range(min(bowls, 80)):
        before = lv100.money()
        tr = time.time()
        rc = direct.call("__nwRamenReceive")
        if not _ok(rc):
            break
        r = statehook.wait_for("SC_Ramen_GiveNoodleRet", tr, timeout=5)
        if lv100.guard(NAME, before, "ramen receive"):
            return "STOP: gold/coupons fell on ramen receive"
        if not r or r.get("error"):
            break
        got_bowls += 1
    if got_bowls:
        log.append(f"received {got_bowls} bowl(s) (direct)")
    feed_friends(bot, log)
    st["checked"] = time.time()
    save(st)
    return "; ".join(log) or "nothing free right now (direct)"


def run(bot):
    st = load()
    import state
    q = state.latest("SC_Ramen_QueryInfoRet", today=True)     # survives reloads (state.py)
    if st["sends"] >= 3 and time.time() - st["checked"] < 1800 and q is not None and not _friends_to_feed(q):
        return "3 sends done today; shop checked within the half hour"
    res = _run_direct(bot, st)
    if res is not None:
        return res
    if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_ramen_shop", "title_ramen_shop"):
        ui.to_town(bot)
        return "Ramen Shop not found"
    time.sleep(1)
    log = []
    img = bot.shot()
    if vision.find(img, "ramen_free_attempt", 0.85) and vision.find(img, "ramen_cost0", 0.85):
        hit = vision.find(img, "ramen_free_attempt", 0.85)
        bot.g.click(hit[0], hit[1])
        time.sleep(2)
        log.append("free ramen made")
        st["free_day"] = server_day()        # ready() won't open the shop again for it
        img = bot.shot()
    if st["sends"] < 3 and vision.find(img, "ramen_send_label", 0.85):
        bot.g.click(*SEND_ICON)
        time.sleep(2)
        st["sends"] += 1
        log.append(f"ramen sent ({st['sends']}/3)")
    receive_all(bot, log)
    feed_friends(bot, log)
    st["checked"] = time.time()
    save(st)
    ui.to_town(bot)
    return "; ".join(log) or "nothing free right now"
