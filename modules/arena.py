"""Arena: use all of today's challenges (Keshav, 2026-10-20: "do all the fights every day";
arena fights can be skipped).

Top bar Arena -> Challenge board (10 tiles, own tile has a green name cell). Each run
challenges the player ranked just above us (the tile before ours), SKIPs the fight
(free here per Keshav; a skip-card/gold dialog would be cancelled and remembered),
confirms the result, and comes back after the challenge cooldown.
Never: "Add" (more chances, gold) or the cooldown skip (>>).
Every screen change is saved to logs/arena/ (first runs map the flow).
"""
import os
import time

import numpy as np

import ui
import vision

NAME = "arena"
EVERY = 60    # runs only when the sidebar says 'Able to challenge' (5-min cooldown over)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIL = os.path.join(HERE, "logs", "arena")

TILES_X = [433, 528, 623, 718, 813]
PORTRAIT_Y = [255, 372]
NAME_Y = [314, 432]


def trail(img, label):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{label}.jpg"), quality=75)


def on_board(img):
    return bool(vision.find(img, "title_arena", 0.85, region=(520, 5, 730, 55)))


def own_index(img):
    best, idx = 20.0, None
    for i in range(10):
        x, y = TILES_X[i % 5], NAME_Y[i // 5]
        c = np.asarray(img.crop((x - 40, y - 7, x + 40, y + 7)).convert("RGB")).astype(int)
        g = float((c[..., 1] - (c[..., 0] + c[..., 2]) / 2).mean())
        if g > best:
            best, idx = g, i
    return idx


STATE = os.path.join(HERE, "data", "arena_state.json")


def load_state():
    import json
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "losses": {}, "wins": 0, "fights": 0}
    return st


def save_state(st):
    import json
    json.dump(st, open(STATE, "w", encoding="utf-8"), indent=1)


ADD_BOX = (110, 302, 185, 328)          # "Challenges chance  0  [Add]"
GOLD_DIGITS = (1150, 113, 1186, 128)     # the board's player panel: Gold
COUPON_DIGITS = (1150, 134, 1186, 149)   # Coupons


def buy_chance(bot):
    """Daily Task Double Reward ("Spend Gold or Coupon 2 times"). Keshav 2026-10-21: when the
    coupon ramen makes are used up, spend coupons on Arena +1 challenge. Add -> "Do you want
    to spend 5 Gold or Coupons to add 1 challenge chance?" -> confirm. The player panel's Gold
    and Coupons digits are compared before and after (pixel diff, like ramen's tripwire): if
    the gold digits moved, buying stops for good ("buy_stopped"). Returns True when coupons
    were spent; the arena module then fights the new chance."""
    from modules.ramen import _changed, coupon_budget_left, note_coupon_spend
    import ocr
    import re
    st = load_state()
    if st.get("buy_stopped"):
        return False
    if coupon_budget_left() < 5:              # Keshav 10-24: 6 coupons a day, shared with ramen
        return False
    if not ui.open_icon(bot, "arena", "title_arena"):
        ui.to_town(bot)
        return False
    time.sleep(1.5)
    before = bot.shot()
    hit = ui.find_text(before, ADD_BOX, "Add")
    if not hit:
        ui.to_town(bot)
        return False
    import safety
    # "arena_add" is on the safety net's list (it opens a gold-or-coupons dialog); this one buy is
    # Keshav's (10-21), checked below by the dialog's text, the coupon budget and the gold digits
    # (11-20 06:10 the net stopped dailytask here: the buy had never been let through)
    with safety.allowing("arena_add"):
        bot.g.click(*hit)
    time.sleep(1.5)
    img = bot.shot()
    q = ocr.read(img, (490, 225, 770, 265)).lower()
    ok = ui.find_text(img, (520, 350, 620, 380), "confirm")
    if "gold or coupons" not in q or "challenge chance" not in q or not ok:
        trail(img, "buy-unexpected")
        c = ui.find_text(img, (640, 350, 750, 382), "cancel")
        if c:
            bot.g.click(*c)
        ui.to_town(bot)
        return False
    m = re.search(r"(\d+)\s*gold or coupons", q)
    cost = int(m.group(1)) if m else 5
    if cost > coupon_budget_left():           # the price is the dialog's own number, not a guess
        c = ui.find_text(img, (640, 350, 750, 382), "cancel")
        if c:
            bot.g.click(*c)
        ui.to_town(bot)
        return False
    import safety
    import statehook
    before_w = statehook.wallet()
    t_buy = time.time()
    with safety.allowing("cost_dialog"):       # approved by Keshav 10-21 (Double Reward); gold tripwire below
        bot.g.click(*ok)
    statehook.wait_for("SC_Account_CharBaseInfoUpdate", t_buy, timeout=3.5)
    time.sleep(0.5)
    after = bot.shot()
    after_w = statehook.wallet()
    st = load_state()
    if before_w and after_w and before_w.get("gold") is not None and after_w.get("gold") is not None:
        g0, g1 = before_w["gold"], after_w["gold"]
        c0, c1 = before_w.get("coupons"), after_w.get("coupons")
        trail(after, f"bought-srv-g{g0}to{g1}-c{c0}to{c1}")
        if g1 < g0:
            st["buy_stopped"] = f"gold dropped ({g0} -> {g1}) after buying a chance"
        if c0 is not None and c1 is not None:
            spent = (g1 >= g0) and (c1 < c0)
        else:
            spent = (g1 >= g0) and _changed(before, after, COUPON_DIGITS) > 4
    else:
        gold_px, coupon_px = _changed(before, after, GOLD_DIGITS), _changed(before, after, COUPON_DIGITS)
        trail(after, f"bought-g{gold_px}-c{coupon_px}")
        if gold_px > 6:
            st["buy_stopped"] = f"gold digits changed ({gold_px} px) after buying a chance"
        spent = gold_px <= 6 and coupon_px > 4
    st["done"] = False                           # a chance to fight
    st["bought"] = st.get("bought", 0) + 1
    save_state(st)
    if spent:
        note_coupon_spend(cost, cost)            # same daily budget as the coupon ramen
    ui.to_town(bot)
    return spent


def pick_target(me, st):
    """Prefer the weakest unbeaten rival above us using SC_Arena_Update board levels (RI tier,
    then level, then military rank), falling back to rank-1..-8 if no board packet is cached."""
    import state, statehook
    cands = [k for k in range(1, min(me, 9) + 1) if st["losses"].get(str(k), 0) < 2]
    if not cands:
        return me - 1, 1
    d = statehook.latest("SC_Arena_Update") or state.latest("SC_Arena_Update")
    board = sorted((d or {}).get("board") or [], key=lambda p: p.get("rank", 999999))
    my_rank = (d or {}).get("rank")
    if board and my_rank is not None:
        my_pos = next((i for i, p in enumerate(board) if p.get("rank") == my_rank), None)
        if my_pos is not None:
            scored = []
            for k in cands:
                bi = my_pos - k
                if 0 <= bi < len(board):
                    lv = int(board[bi].get("level") or 9999)
                    mil = int(board[bi].get("military") or 99999999)
                    scored.append(((lv // 1000, lv % 1000, mil, -k), me - k, k))
            if scored:
                scored.sort()
                return scored[0][1], scored[0][2]
    return me - cands[0], cands[0]


def failure_glow(img):
    """Cyan FAILURE banner pixels above the result panel (glow animates, so templates
    score 0.7-1.0; colour is steady: ~1700-2200 px on a loss, ~0 on a win)."""
    a = np.asarray(img.crop((520, 210, 740, 290)).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return int(((b > 190) & (g > 160) & (r < 170) & (b - r > 50)).sum())


def result_confirm(img):
    """Where the result panel's Confirm is, or None (ui.result_confirm holds the one
    implementation: templates of the word itself, a hit only near the panel's centre)."""
    return ui.result_confirm(img)


def result_screen(img):
    if not result_confirm(img):
        return None
    return "lose" if failure_glow(img) > 800 else "win"


CHALLENGE_CD = 300      # the client's challenge cooldown ("Able to challenge" 5 min later)


def ready(bot):
    """Cheap check from the town sidebar, then the server's own numbers; no window opened."""
    st = load_state()
    if st.get("done"):
        return False                             # all of today's challenges used
    import statehook
    import state                                       # survives reloads (state.py)
    d = state.latest("SC_Arena_Update") or state.latest("SC_Enter_Arena")
    if d and d.get("_t", 0) >= statehook.day_start():
        # yesterday's numbers say nothing about today (the reset may not be pushed)
        if d.get("fight_times") == 0 and not d.get("add_times"):
            st["done"] = True
            save_state(st)
            return False
    if st.get("retry_at", 0) > time.time():
        return False                             # the last run found no fight: one cooldown first
    # the server's own numbers first (Keshav 11-08): today's data with fights left and the
    # cooldown over means ready, whatever the sidebar picture says (11-20/21 its "Able to" text
    # scored 0.786 against the 0.8 template threshold over a new town background: 1 fight in 24 h
    # with 14 left)
    if d and d.get("_t", 0) >= statehook.day_start() and (d.get("fight_times") or 0) > 0:
        return d.get("cooldown_until", 0) + CHALLENGE_CD <= time.time() + 5
    # Pure game-state ready(): avoid bot.shot()/OCR inside the idle poll loop.
    # The row isn't on screen. cooldown_until is the server's clock when the challenge was taken
    # (10-24: message at 00:37:55, cooldown_until 00:37:59, win logged 00:38:06), not its end, so
    # the challenge is back CHALLENGE_CD later. Before this the board was opened just to wait out
    # the cooldown (5 runs on 10-20..10-23, 35-181 s each, "no fight (cooldown or no chances left)").
    if d and d.get("cooldown_until", 0) + CHALLENGE_CD > time.time() + 5:
        return False
    return True


def run(bot):
    if not ui.open_icon(bot, "arena", "title_arena"):
        ui.to_town(bot)
        return "arena not found"
    time.sleep(1)
    st = load_state()
    img = bot.shot()
    me = own_index(img)
    if me is None:
        trail(img, "no-own-tile")
        ui.to_town(bot)
        return f"own tile not found (index {me})"
    if me == 0:
        ui.to_town(bot)
        return "already rank 1"
    target, k = pick_target(me, st)
    tx, ty = TILES_X[target % 5], PORTRAIT_Y[target // 5]
    bot.g.click(tx, ty)
    res, log, clicks = None, [], 1
    clicked_at = time.time()
    end = clicked_at + 60
    while time.time() < end:
        time.sleep(0.5)
        img = bot.shot()
        cancel = vision.find(img, "skipcard_cancel", 0.8)
        if cancel and not vision.find(img, "arena_skip_dialog", 0.85):
            import ocr
            text = ocr.read(img, (480, 220, 780, 300)).lower()
            bot.g.click(cancel[0], cancel[1])    # never pay: cancel either way
            if "cooldown" in text:               # "spend 5 Gold or Coupons to clear the cooldown?"
                trail(img, "cooldown-dialog")
                log.append("still on cooldown")
                break
            trail(img, "buy-chance-dialog")      # "spend 5 Gold or Coupons to add 1 challenge chance?"
            st["done"] = True                    # no chances left: stop for today
            save_state(st)
            log.append("no challenges left today")
            break
        hit = vision.find(img, "arena_skip_dialog", 0.85)
        if hit:                                  # "skip battles and show results?": tick "Don't remind
            box = np.asarray(img.crop((552, 329, 568, 345)).convert("L")).astype(int)
            if (box > 150).sum() < 8:            # me again" (Keshav), then confirm
                bot.g.click(560, 337)
                time.sleep(0.5)
            bot.g.click(hit[0] - 20, hit[1] + 118)   # confirm sits at a fixed offset from the question
            continue
        res = result_screen(img)
        if res:
            trail(img, res)
            bot.g.click(*result_confirm(img))    # the panel's height varies; Confirm moves with it
            time.sleep(1.5)
            break
        did = ui.battle_step(bot, "arena", img)   # a fight that plays out: SKIP / confirm
        if did == "confirm":                     # result panel confirmed (banner was still animating)
            res = "lose" if failure_glow(img) > 800 else "win"
            trail(img, res)
            time.sleep(1.5)
            break
        if did:
            continue
        if on_board(img) and time.time() - clicked_at > 8:
            if clicks < 3:                       # a click is sometimes swallowed, e.g. the first one
                clicks += 1                      # after a page reload (10-24 00:58: no dialog at all)
                clicked_at = time.time()
                bot.g.click(tx, ty)
                continue
            trail(img, "no-fight")
            st = load_state()
            st["retry_at"] = time.time() + CHALLENGE_CD   # 11-19 11:12-11:45: 17 empty runs 2 min apart
            save_state(st)
            log.append("no fight (cooldown or no chances left)")
            break
    else:
        trail(bot.shot(), "no-result")           # cooldown, no chances, or an unknown screen
        log.append("no fight (cooldown or no chances left)")
    if res:
        st["fights"] += 1
        if res == "win":
            st["wins"] += 1
        else:
            st["losses"][str(k)] = st["losses"].get(str(k), 0) + 1
        save_state(st)
        log.append(f"{res} vs rank -{k}; today {st['wins']}/{st['fights']} won")
    ui.to_town(bot)
    return "; ".join(log)
