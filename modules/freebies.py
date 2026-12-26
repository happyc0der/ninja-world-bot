"""Free daily actions inside the rotating events (More Events panel + event icons).

Each step only fires on a visible "this is free" signal, never on a price:
- Happy Scratch: Claim the 50 daily scratch points.
- Gold Ferris Wheel: Coupon Spin only while the "Free" tag is on it.
- Ancient Treasure: the wheel's Check-in, only while "You have not checked in today" shows.
- Wheel of Fate: Accept the 3 free daily quests; Start/Continue only while "Remaining
  chances" reads 1+ (at 0 the game asks "spend 100 Gold to buy it?": 10-22 00:59 the old
  template check missed at 150% and that dialog opened); then Claim Reward.
- Smash Egg: one egg only while "Daily Free Hammers" shows a single "1" (the help: "1 free
  hammer daily ... then 1 Hammer = 100 Gold", with no confirm text in the game data, so the
  digit must be certain). "Free Egg Countdown" is the free refresh of the 9 eggs, not a smash:
  left alone.
- Stamp Spree: the cell under the white "Click Check-in" bubble, checked by "Overall Check-in
  Times" going up.
- Cat's Giveback: the Daily Login Reward's Claim, only when the button is active.
  (Daily Bargain is out: its "Get for free!" needs an 80-gold top-up that day, rule 1.)
- Main Ninja Level (Jiraiya's "Main Level" in town): a glowing level chest is its free normal
  reward (Lv.90 waited unclaimed on 10-21); "Claim" there is the 400-gold-recharge tier: never.
  The server's SC_LeadLevelGifts_Info (state hook) says which chests are claimable: none until
  Lv.100 (then Lv.105, 110, 120, 1 RI...), so the step ends there without scanning.
Runs every 2 hours (Keshav 2026-10-22: free things refresh through the day); a step that
finished today is skipped (data/freebies_state.json), one that found nothing is retried up to
3 times a day. Windows are recognised by their OCR'd words, not title templates (the 175%
templates miss at 150%: 10-22 01:04 "no free hammer" / "not running" while all were up).
After any press, a new dialog mentioning Gold/Coupons is cancelled and the step stops.
Never: Gold Spin, Top Up, Auto Play, Refresh Rewards, Smash All, Late Check-in,
Purchase, Snap up (all in safety.FORBIDDEN), Big Prize Challenge, Wheel Shop.
"""
import json
import os
import re
import time

import numpy as np

import ocr
import statehook
import ui
import vision
from bot import server_day

NAME = "freebies"
EVERY = 2 * 3600

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "freebies_state.json")
MAX_MISSES = 3
COST_WORDS = ("gold", "coupon", "spend", "recharge", "top up", "top-up")


# More Events ids (CONST_SHORTCUTS.TYPE_NewActiveList_*) of the steps; main_level isn't an event
EVENT_IDS = {"happy_scratch": 28, "ferris_wheel": 55, "egg_smash": 59, "ancient_treasure": 61,
             "stamp_spree": 71, "wheel_of_fate": 76, "cats_giveback": 79, "christmas_checkin": 2026}


def running():
    """{event id: end (Unix s)} of the More Events the server announced open at the last login
    (one SC_BaseActivity_OpenActivityRet per event: [u32 id][u8 open][i32 end]), or None without them
    (10-26: 28, 55, 61, 71 open; 59 / 76 / 79, three misses a day each, weren't)."""
    import statehook
    login = statehook.latest("SC_Account_CharInfoNtf")
    if not login:
        return None
    ms = [d for _t, _n, d, _p in statehook.messages(login["_t"] - 5, {"SC_BaseActivity_OpenActivityRet"}) or [] if d]
    if not ms:                    # the page's queue gets drained: the store keeps one row per event
        import state              # (12-03 13:47: 520 s spent finding five events "not running")
        state.sync()
        ms = [d for d in state.stored_keyed("SC_BaseActivity_OpenActivityRet", since=login["_t"] - 5) if d]
    if not ms:
        return None
    return {d["event"]: d["end"] for d in ms if d.get("open") and (d["end"] <= 0 or d["end"] > time.time())}


def done_by_server(name):
    """The server's own word that a step's free thing is taken today (its window's load reply,
    only when it came today): Happy Scratch free_status -1, Ferris Wheel free 0, Ancient Treasure
    sign_status not 1, Smash Egg free 0, Main Level claimable False."""
    import state
    import statehook
    msg, test = {"happy_scratch": ("SC_GuaGuaLe_LoadInfoRet", lambda d: d.get("free_status") == -1
                                   and (d.get("points") or 0) < (((d.get("boxes") or [{}])[0].get("price")) or 100)),
                 "ferris_wheel": ("SC_FerrisWheel_LoadInfoRet", lambda d: d.get("free") == 0),
                 "ancient_treasure": ("SC_AncientTreasure_LoadInfoRet",
                                      lambda d: d.get("sign_status") not in (None, 1) and d.get("surprise_status") != 1),
                 "egg_smash": ("SC_CapsuleToys_LoadInfoRet", lambda d: d.get("free") == 0),
                 "stamp_spree": ("SC_LoginGift_LoadInfoRet", lambda d: d.get("sign_status") == -1),
                 "main_level": ("SC_LeadLevelGifts_Info", lambda d: not d.get("claimable")),
                 }.get(name, (None, None))
    if not msg:
        return False
    d = state.latest(msg, since=statehook.day_start())
    if name == "main_level" and d and not d.get("error"):
        cur_lv = statehook.level() or 0
        nxt_lv = d.get("next_level")
        if nxt_lv is not None and cur_lv >= nxt_lv:
            return False                      # leveled past a chest threshold (e.g. RI1 Lv.1001..1015)!
    return bool(d and not d.get("error") and test(d))


def _off(name, run_set):
    if run_set is not None and name in EVENT_IDS and EVENT_IDS[name] not in run_set:
        return True
    if name in EVENT_IDS:
        import statehook
        ev_id = EVENT_IDS[name]
        vis = statehook.event_vis(ev_id)
        if vis is False:
            return True
    return False


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "done": [], "misses": {}}
    return st


def _close_popups(bot, keep_title=None, tries=3):
    """Close result popups on top of an event window, keeping the window itself."""
    for _ in range(tries):
        img = bot.shot()
        outs = ui.ways_out(img)
        if len(outs) <= 1:
            return
        x, y, _s = outs[0]  # innermost first
        bot.g.click(x, y)
        time.sleep(1.2)


def _words(img, box=(0, 0, 1259, 650)):
    return {t for t, _ in ocr.groups(img, box)}


def _cost_dialog(bot, before, box=(300, 150, 960, 500)):
    """A dialog that appeared after a press and mentions gold/coupons: press its cancel (by
    OCR, else ui.ways_out's cancel). Returns its text, or "" when there was none."""
    img = bot.shot()
    new = " ".join(t for t in _words(img, box) if t not in before).lower()
    if not any(w in new for w in COST_WORDS):
        return ""
    if "free chance" in new and not ui.find_text(img, box, "cancel") and not ui.find_text(img, box, "confirm"):
        import lv100
        if not lv100.dialog(img):
            bot.g.move(1230, 630)
            time.sleep(0.3)
            img2 = bot.shot()
            again = " ".join(t for t in _words(img2, box) if t not in before).lower()
            if not any(w in again for w in COST_WORDS):
                return ""
            img = img2
            new = again
    img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-freebies-cost-dialog.png")
    c = ui.find_text(img, box, "cancel") or next(((x, y) for x, y, _s in ui.ways_out(img)), None)
    if c:
        bot.g.click(*c[:2])
        time.sleep(1.2)
    return new


def _open(bot, name, title, words, box=(150, 0, 1259, 330)):
    """Open a More Events item (icon template, else its label) and recognise the window by
    one of `words` in its OCR'd text, or its title template (the title templates miss at some
    monitor scales and waiting on them cost ~70 s a step, 10-22 08:20)."""
    for attempt in range(2):
        opened = ui.open_event(bot, name) if attempt == 0 else (
            name in ui.EVENT_LABELS and ui.open_function(bot, ui.EVENT_LABELS[name], "more_events", "events_panel"))
        if not opened:
            continue
        time.sleep(1.5)
        img = bot.shot()
        if any(w in ocr.read(img, box).lower() for w in words) or (title and vision.find(img, title, 0.85)):
            return True
    return False


def _close(bot, xy, words, box=(150, 0, 1259, 330)):
    """Click a window's own X when ui.to_town's way-out templates miss it (Stamp Spree's red
    round X at 150%: to_town looked for a minute, 10-22 08:20)."""
    if any(w in ocr.read(bot.shot(), box).lower() for w in words):
        bot.g.click(*xy)
        time.sleep(1.5)


def happy_scratch(bot, log):
    import direct
    import lv100
    if direct.available("__nwGuaGuaLeInfo"):
        t = time.time()
        if direct.call("__nwGuaGuaLeInfo") == 0:
            info = statehook.wait_for("SC_GuaGuaLe_LoadInfoRet", t, timeout=5)
            if info and not info.get("error"):
                # 1. Free 50 daily points
                if info.get("free_status") == 1 and direct.available("__nwGuaGuaLeFreePoint"):
                    before = lv100.money()
                    tf = time.time()
                    rc = direct.call("__nwGuaGuaLeFreePoint")
                    if rc == 0:
                        statehook.wait_for("SC_AllActivity_Ret", tf, timeout=5)
                    if lv100.guard("freebies", before, "happy scratch free points"):
                        log.append("happy scratch: STOP gold/coupons fell on free points")
                        return None
                    if rc == 0:
                        log.append(f"happy scratch: claimed free points (+{info.get('free_points', 50)}, direct)")
                        t2 = time.time()
                        if direct.call("__nwGuaGuaLeInfo") == 0:
                            info = statehook.wait_for("SC_GuaGuaLe_LoadInfoRet", t2, timeout=5) or info
                # 2. Spend earned points on Box 0 only (hard AS3 F2P guard: 0 < price <= 100, points >= price)
                scratches = 0
                scratch_err = False
                if direct.available("__nwGuaGuaLeScratch0"):
                    for _ in range(5):
                        boxes = info.get("boxes") or []
                        b0 = boxes[0] if boxes else None
                        price = (b0 or {}).get("price") or 0
                        pts = info.get("points") or 0
                        if not (0 < price <= 100 and pts >= price):
                            break
                        before = lv100.money()
                        ts = time.time()
                        rc_s = direct.call("__nwGuaGuaLeScratch0")
                        if not direct.ok(rc_s):
                            break
                        r_s = statehook.wait_for("SC_AllActivity_Ret", ts, timeout=5)
                        if lv100.guard("freebies", before, "happy scratch box 0"):
                            log.append("happy scratch: STOP gold/coupons fell on scratch")
                            return None
                        if not r_s or r_s.get("error"):
                            scratch_err = True
                            break
                        scratches += 1
                        info["points"] = pts - price
                        time.sleep(0.4)
                if scratches:
                    log.append(f"happy scratch: {scratches} Box 0 scratch(es) (direct)")
                    t3 = time.time()
                    if direct.ok(direct.call("__nwGuaGuaLeInfo")):
                        info = statehook.wait_for("SC_GuaGuaLe_LoadInfoRet", t3, timeout=5) or info
                if scratch_err and not scratches:
                    return None
                if info.get("free_status") != 1:
                    log.append("happy scratch: 50 points claimed today (direct)")
                    return True
                return True if scratches else None
            elif info and info.get("error"):
                log.append(f"happy scratch: not running (direct err {info.get('error')})")
                return None
    if not _open(bot, "ev_happy_scratch", "title_happy_scratch", ("scratch",)):
        return log.append("happy scratch: not running")
    try:
        label = ocr.read(bot.shot(), (505, 434, 585, 460)).lower()     # stays red once "Claimed" (10-22)
        if "claimed" in label:
            log.append("happy scratch: 50 points claimed today")
            return True
        return ui.click_if_active(bot, (514, 438, 576, 456), "happy scratch 50 points", log, wait=2) or None
    finally:
        ui.to_town(bot)


def tentail(bot, log):
    """Ten-Tail event (zero-UI via TProcessorTenTail): claim every reward with status == 0."""
    import direct
    import lv100
    if not (direct.available("__nwTenTailInfo") and direct.available("__nwTenTailClaim")):
        return None
    t = time.time()
    if not direct.ok(direct.call("__nwTenTailInfo")):
        return None
    info = statehook.wait_for("SC_TenTail_LoadInfoRet", t, timeout=5)
    if not info or info.get("error"):
        log.append(f"tentail: not active ({(info or {}).get('error')})")
        return True if info and info.get("error") else None
    end = info.get("end") or 0
    if end > 0 and end < time.time():
        log.append("tentail: event ended")
        return True
    claimed = 0
    for idx, rw in enumerate(info.get("rewards") or []):
        if rw.get("status") != 0:
            continue
        before = lv100.money()
        tc = time.time()
        rc = direct.call("__nwTenTailClaim", idx)
        r = statehook.wait_for("SC_TenTail_GetRewardRet", tc, timeout=5) if rc == 0 else None
        if lv100.guard("freebies", before, "tentail claim"):
            log.append("tentail: STOP gold/coupons fell")
            return None
        if r and not r.get("error"):
            claimed += 1
    log.append(f"tentail: {claimed} reward(s) claimed (direct)" if claimed else "tentail: nothing claimable (direct)")
    return True


def ferris_wheel(bot, log):
    """Coupon Spin switches the wheel to coupon prizes; Start Roulette spins it.
    Only while the "Free" tag is on Coupon Spin (1 free spin a day; verified +88 coupons)."""
    if not _open(bot, "ev_gold_ferris_wheel", "title_ferris_wheel", ("ferris", "roulette", "coupon spin")):
        return log.append("ferris wheel: not running")
    time.sleep(2)
    if not vision.find(bot.shot(), "ferris_free_tag", 0.85, region=(610, 490, 720, 540)):
        log.append("ferris wheel: no free spin")
        return None
    bot.g.click(637, 563)   # Coupon Spin: select coupon mode (doesn't spin)
    time.sleep(2)
    if not vision.find(bot.shot(), "ferris_free_tag", 0.85, region=(610, 490, 720, 540)):
        return log.append("ferris wheel: free tag gone after selecting coupon mode; not spinning")
    before = _words(bot.shot(), (300, 150, 960, 500))
    bot.g.click(535, 307)   # Start Roulette
    time.sleep(10)
    if _cost_dialog(bot, before):
        return log.append("ferris wheel: a gold dialog appeared: cancelled")
    log.append("ferris wheel: free coupon spin")
    _close_popups(bot)
    return True


def ancient_treasure(bot, log):
    import lv100, statehook
    t_open = time.time()
    if not _open(bot, "ev_ancient_treasure", "title_ancient_treasure", ("ancient", "treasure")):
        return log.append("ancient treasure: not running")
    info = statehook.wait_for("SC_AncientTreasure_LoadInfoRet", t_open, timeout=3)
    acted = False
    if vision.find(bot.shot(), "ancient_not_checked", 0.85):
        bot.g.click(968, 343)  # Check-in in the wheel's centre
        log.append("ancient treasure: check-in")
        time.sleep(6)          # dice + camel walk
        _close_popups(bot)
        acted = True
        info = statehook.latest("SC_AncientTreasure_LoadInfoRet", since=t_open) or info
    if info and info.get("surprise_status") == 1:
        img = bot.shot()
        before_m = lv100.money()
        before = _words(img, (300, 150, 960, 500))
        btn = ui.find_text(img, (200, 180, 1080, 580), "Get", exact=True) or ui.find_text(img, (200, 180, 1080, 580), "Claim", exact=True)
        if btn:
            bot.g.click(*btn)
            time.sleep(2.5)
            if _cost_dialog(bot, before):
                log.append("ancient treasure: surprise box asked for gold: cancelled")
                return None
            if lv100.guard("freebies", before_m, "ancient treasure surprise box"):
                log.append("ancient treasure: STOP gold/coupons fell")
                return None
            _close_popups(bot)
            log.append("ancient treasure: claimed surprise box")
            acted = True
    if not acted:
        log.append("ancient treasure: already checked in")
    return True


WOF_CHANCES = (470, 218, 640, 242)         # "Remaining chances 3"
WOF_BUTTONS = (840, 200, 1000, 500)        # Start / Claim Reward / Continue (never Auto Play)
WOF_DIALOG = (440, 230, 820, 420)          # "Are you sure you want to spend 100 Gold to buy it?"


def _chances(img):
    t = ocr.read(img, WOF_CHANCES, scale=4).replace("O", "0").replace("o", "0")
    m = re.search(r"chances\D{0,3}(\d+)", t, re.I)
    return int(m.group(1)) if m else None


def wheel_of_fate(bot, log):
    """3 free chances a day. Start = first spin; then Continue spends another chance
    (stars can go down: the wheel has -1..-3 slots) and Claim Reward banks the stars
    for diamonds (Wheel Shop currency). Strategy: use every chance, then claim.
    Quests 1-3 are accepted (free); they complete via stages/arena/trial and are
    submitted when done. Quests 4-5 need gold and are never touched."""
    import statehook
    opened = time.time()
    if not _open(bot, "ev_wheel_of_fate", "title_wheel_of_fate", ("lucky stars", "remaining chances", "wheel of fate")):
        return log.append("wheel of fate: not running")
    time.sleep(2)
    img = bot.shot()
    srv_q = statehook.latest("SC_FateRoulette_LoadInfoRet", since=opened)
    q_by_id = {q["id"]: q.get("status") for q in (srv_q or {}).get("quests") or [] if isinstance(q, dict) and "id" in q}
    for n, y in enumerate((248, 311, 375), 1):     # quests 1-3 only: 4 and 5 are the gold ones
        if q_by_id and q_by_id.get(n) not in (0, 1):
            continue                               # already submitted (-1) or unknown status (0=accept, 1=submit/in-progress)
        # by the button's label: the lit Submit measured saturation 32-37 and was skipped as
        # "inactive" all day (10-23: "Attack normal stages" sat at 5/5 with Submit lit)
        for word in ("Submit", "Accept"):
            box = (418, y - 11, 470, y + 11)
            hit = ui.find_text(img, box, word)
            if hit and (word != "Submit" or ui.active(img, (424, y - 7, 464, y + 7), min_sat=25)):
                bot.g.click(*hit)
                time.sleep(1.5)
                log.append(f"wheel of fate quest {n}: {word.lower()}")
                img = bot.shot()
                break
    spin_t = time.time()
    srv0 = statehook.latest("SC_FateRoulette_LoadInfoRet", since=opened)
    srv_left = srv0.get("chances") if srv0 and "chances" in srv0 else None
    for _ in range(4):
        img = bot.shot()
        left = _chances(img)
        srv = statehook.latest("SC_FateRoulette_LoadInfoRet", since=spin_t)   # only fresh post-submit state
        if srv and srv.get("chances") == 0:
            left = 0                           # the server says none: never press, whatever OCR read
        if srv_left is not None:
            if srv_left <= 0:
                break
            if left is not None:
                left = min(left, srv_left)
        if not left:                           # 0, or unreadable: never press (0 = a 100-gold buy)
            if left is None:
                log.append("wheel of fate: chances unreadable, no spin")
            break
        btn = ui.find_text(img, WOF_BUTTONS, "Continue") or ui.find_text(img, WOF_BUTTONS, "Start")
        if not btn:
            log.append("wheel of fate: no Start/Continue")
            break
        before = _words(img, WOF_DIALOG)
        spin_t = time.time()
        bot.g.click(*btn)
        bot.g.move(1230, 630)
        cost_hit = False
        for _w in range(14):
            time.sleep(1)
            if _cost_dialog(bot, before, WOF_DIALOG):
                cost_hit = True
                break
            cur_im = bot.shot()
            if _w >= 5 and (ui.find_text(cur_im, WOF_BUTTONS, "Continue")
                            or ui.find_text(cur_im, WOF_BUTTONS, "Start")
                            or ui.find_text(cur_im, WOF_BUTTONS, "Claim", exact=False)):
                break
        if cost_hit:
            log.append("wheel of fate: a gold dialog appeared: cancelled, stopped")
            return None
        if srv_left is not None:
            srv_left -= 1
        log.append(f"wheel of fate: spin ({left} chances before)")
    img = bot.shot()
    claim = ui.find_text(img, WOF_BUTTONS, "Claim", exact=False) or vision.find(img, "wof_claim_reward", 0.85)
    if claim:
        before = _words(img, WOF_DIALOG)
        bot.g.click(claim[0], claim[1])
        bot.g.move(1230, 630)
        time.sleep(3)
        if _cost_dialog(bot, before, WOF_DIALOG):
            log.append("wheel of fate: a gold dialog after Claim Reward: cancelled")
            return None
        log.append("wheel of fate: claimed stars")
    return True if _chances(bot.shot()) == 0 else None


EGG_COUNT = (1092, 175, 1145, 192)         # the digit under "Daily Free Hammers"
EGGS = [(670, 150), (770, 150), (865, 150), (975, 150),
        (630, 265), (725, 265), (820, 265), (905, 265), (1000, 265)]


def one_hammer(img):
    """True only when the count box holds a single narrow "1" stroke (2 px wide, 9 tall on
    10-21's screen); a "0" or any other digit is wider, an empty box has no stroke. Faint
    glyph (~60 grey levels over the box), so read from pixels: OCR returns nothing here."""
    a = np.asarray(img.convert("L").crop(EGG_COUNT)).astype(int)
    m = a > np.median(a) + 35
    m[:, :3] = m[:, -3:] = False               # the box's frame
    m[:2, :] = m[-2:, :] = False
    cols, rows = np.where(m.any(0))[0], np.where(m.any(1))[0]
    if not len(cols) or not len(rows):
        return False
    x0 = EGG_COUNT[0]
    two_strokes = any(np.count_nonzero(np.diff(np.r_[0, row.astype(int), 0]) == 1) > 1 for row in m)
    return (not two_strokes and cols[-1] - cols[0] + 1 <= 4 and rows[-1] - rows[0] + 1 >= 5
            and 1100 <= x0 + cols[0] and x0 + cols[-1] <= 1120)


def egg_smash(bot, log):
    import direct
    import lv100
    import statehook
    t_open = time.time()
    if not _open(bot, "ev_egg_smash", "title_egg_smash", ("smashing eggs", "free egg", "smash egg")):
        return log.append("egg smash: not running")
    srv = statehook.wait_for("SC_CapsuleToys_LoadInfoRet", t_open, timeout=4)
    srv_free = srv.get("free") if (srv and not srv.get("error") and "free" in srv) else None
    refreshed = False
    if (srv and not srv.get("error") and (srv.get("fresh_time") or 0) > 0
            and srv["fresh_time"] <= time.time()
            and (any(e != 0 for e in (srv.get("eggs") or [])) or statehook.event_lit(59) is True)
            and direct.available("__nwCapsuleFreeReset")):
        before_m = lv100.money()
        t_rst = time.time()
        rc_r = direct.call("__nwCapsuleFreeReset")
        if rc_r == 0:
            r_rst = statehook.wait_for("SC_AllActivity_Ret", t_rst, timeout=5)
            time.sleep(1.5)
            if lv100.guard("freebies", before_m, "egg smash free refresh"):
                log.append("egg smash: STOP gold/coupons fell on free refresh")
                return None
            if r_rst and not r_rst.get("error"):
                log.append("egg smash: free 12h board refresh (direct)")
                refreshed = True
                srv = dict(srv, eggs=[0] * 9)
                if srv_free == 0:
                    return True
    if srv_free == 0:
        log.append("egg smash: 0 free hammers (server; countdown running)")
        return "countdown"
    time.sleep(1)
    img = bot.shot()
    if srv_free is None and not one_hammer(img):
        if "countdown" in ocr.read(img, (100, 150, 290, 200)).lower():
            # the free egg comes back on a timer (10-22: 10 h, its digits don't OCR)
            log.append("egg smash: free egg already used; \"Free Egg Countdown\" running")
            return "countdown"
        img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-freebies-egg-count.png")
        log.append("egg smash: no free hammer (count isn't a clear 1; screen saved)")
        return None
    if srv and isinstance(srv.get("eggs"), list) and len(srv["eggs"]) == 9:
        order = ([i for i in range(9) if srv["eggs"][i] == 0]
                 + [i for i in range(9) if srv["eggs"][i] != 0])
    else:
        order = list(range(len(EGGS)))
    rem = min(srv_free if srv_free is not None else 1, 3)
    smashed = 0
    tried = set()
    while rem > 0:
        hit = False
        for i in order:
            if i in tried:
                continue
            tried.add(i)
            x, y = EGGS[i]
            before_m = lv100.money()
            before = _words(bot.shot(), (300, 150, 960, 500))
            t_click = time.time()
            bot.g.click(x, y)
            bot.g.move(1230, 630)
            time.sleep(3.5)
            if _cost_dialog(bot, before):
                log.append("egg smash: a gold dialog appeared: cancelled, stopped")
                return True if smashed else None
            if lv100.guard("freebies", before_m, "egg smash"):
                log.append("egg smash: STOP gold/coupons fell")
                return True if smashed else None
            r_act = statehook.wait_for("SC_AllActivity_Ret", t_click, timeout=2)
            if (r_act and not r_act.get("error")) or (srv_free is None and not one_hammer(bot.shot())):
                smashed += 1
                rem -= 1
                log.append(f"egg smash: free hammer used on egg {i + 1}")
                _close_popups(bot)
                hit = True
                break
        if not hit:
            break
    if smashed:
        return True
    log.append("egg smash: the hammer count didn't change after 9 eggs")
    return None


STAMP_XS = (303, 388, 472, 557, 641)       # the 5x4 stamp grid (cell centres)
STAMP_YS = (302, 382, 461, 540)
STAMP_COUNT = (300, 218, 590, 245)         # "Overall Check-in Times: 2"


def _stamp_count(img):
    t = ocr.read(img, STAMP_COUNT).replace("O", "0").replace("o", "0")
    m = re.search(r"times\D{0,3}(\d+)", t, re.I)
    return int(m.group(1)) if m else None


def stamp_bubble(img):
    """The cell under the white "Click Check-in" bubble (40% white pixels over it on 10-21,
    0% elsewhere), or None."""
    a = np.asarray(img.convert("RGB")).astype(int)
    best = None
    for cy in STAMP_YS:
        for cx in STAMP_XS:
            w = float((a[cy - 58:cy - 40, cx - 22:cx + 22].min(2) > 215).mean())
            if w > 0.2 and (best is None or w > best[0]):
                best = (w, cx, cy)
    return best[1:] if best else None


def _stamp_open(img):
    t = ocr.read(img, (150, 0, 1259, 330)).lower()
    return ("overall check" in t or "stamp" in t or bool(vision.find(img, "title_stamp_spree", 0.85)))


def _stamp_cell(img):
    cell = stamp_bubble(img)
    if not cell:
        hit = vision.find(img, "stamp_click_checkin", 0.85)
        cell = (hit[0], hit[1] + 50) if hit else None
    return cell


def _stamp_step(bot, log):
    import lv100
    if not _open(bot, "ev_stamp_spree", "title_stamp_spree", ("overall check", "stamp", "check-in")):
        return log.append("stamp spree: not running")
    time.sleep(1)
    img = bot.shot()
    cell = _stamp_cell(img)
    if not cell:
        cnt = _stamp_count(img)
        if _stamp_open(img):
            log.append(f"stamp spree: already checked in today (no Click Check-in, count {cnt})")
            return True
        log.append(f"stamp spree: no Click Check-in (window lost? count {cnt})")
        return None
    n = _stamp_count(img)
    before_m = lv100.money()
    before = _words(img, (300, 150, 960, 500))
    bot.g.click(*cell)
    time.sleep(2.5)
    if _cost_dialog(bot, before):
        log.append("stamp spree: a gold dialog appeared: cancelled")
        return None
    if lv100.guard("freebies", before_m, "stamp spree"):
        log.append("stamp spree: STOP gold/coupons fell")
        return None
    _close_popups(bot)
    img2 = bot.shot()
    after = _stamp_count(img2)
    bubble_gone = _stamp_open(img2) and not _stamp_cell(img2)
    inc = n is not None and after is not None and after > n
    log.append(f"stamp spree: check-in ({n} -> {after}{', bubble cleared' if (bubble_gone and not inc) else ''})")
    return True if (inc or bubble_gone) else None


STAMP_X = (1090, 80)                       # the window's red round X


def stamp_spree(bot, log):
    try:
        return _stamp_step(bot, log)
    finally:
        _close(bot, STAMP_X, ("overall check",))


XMAS_TOP = (300, 60, 1259, 300)             # the town's top icon rows ("Christmas coming" label)
XMAS_CHECKIN = (250, 505, 358, 550)         # "Check In" only: "Late Check-In" (gold) sits right of it
XMAS_COUNT = (540, 545, 650, 585)           # "Login 0/20 day(s) to claim."
XMAS_X = (1093, 44)                         # the window's red round X


def xmas_icon(img):
    """The Christmas Carnival icon in town (its "Christmas" label), or None. A template first: from
    12-15 OCR stopped reading that icon row over the animated snow (check-ins missed 12-16/17 with
    "no Christmas icon", the Match tab failed half its runs); it matched 33 saved town screens at
    0.94-0.97 (the icon moved from x 928 to 864) and nothing else."""
    hit = vision.find(img, "lbl_christmas", 0.85, region=XMAS_TOP)
    return hit[:2] if hit else ui.find_text(img, XMAS_TOP, "Christmas", exact=False)


def _xmas_count(img):
    m = re.search(r"(\d+)\s*/\s*20", ocr.read(img, XMAS_COUNT))
    return int(m.group(1)) if m else None


def _xmas_active(img):
    """True when the golden Check In button in XMAS_CHECKIN is lit (safely left of paid Late Check-In)."""
    a = np.asarray(img.convert("RGB").crop(XMAS_CHECKIN)).astype(int)
    sat = float((a.max(2) - a.min(2)).mean())
    yel_frac = float(((a[..., 0] > 180) & (a[..., 1] > 130) & (a[..., 2] < 80)).mean())
    return sat >= 55.0 and yel_frac >= 0.04


def christmas_checkin(bot, log):
    """Christmas Carnival (event 2026 "Christmas2016", 12/4-12/23; mapped 12-10, Keshav: "map out any new
    features"): the Xmas Check-In tab's free daily "Check In" (the client's ACTIVITY_1_SIGN). Never
    "Late Check-In" (ACTIVITY_1_BUY_SIGN, gold) or the Xmas Sale (top-ups). Done when the window's
    "Login N/20" count goes up; any gold dialog is cancelled and gold must not move."""
    if not ui.to_town(bot):
        return log.append("christmas check-in: town not found")
    hit = xmas_icon(bot.shot())
    if not hit:
        return log.append("christmas check-in: not running (no Christmas icon)")
    try:
        bot.g.click(hit[0], hit[1] - 28)       # the icon sits above its label
        time.sleep(3.5)
        img = bot.shot()
        if not any(w in ocr.read(img, (150, 0, 1259, 330)).lower() for w in ("christmas", "xmas", "carnival")):
            return log.append("christmas check-in: the window didn't open")
        btn = ui.find_text(img, XMAS_CHECKIN, "Check In", exact=False)
        n = _xmas_count(img)
        if not btn:
            if "checked" in ocr.read(img, XMAS_CHECKIN).lower():
                log.append(f"christmas check-in: already checked in today (login {n}/20)")
                return True
            if n is not None and _xmas_active(img):
                btn = (304, 527)
            else:
                log.append(f"christmas check-in: no Check In button (login {n}/20)")
                return None
        gold = (statehook.wallet() or {}).get("gold")
        bot.g.click(*btn)
        time.sleep(2.5)
        # only a real confirm dialog (a Cancel button) that names gold/coupons counts: the Xmas Sale
        # panel's own "Top up ... Gold" text read differently between shots and was taken for one
        # on the first live run (12-10 19:26, which in fact checked in: "You get: Mid Fury Jade*1")
        import lv100
        d = lv100.dialog(bot.shot())
        if d and any(w in " ".join(t for t, _ in d).lower() for w in COST_WORDS):
            lv100.cancel(bot, d)
            log.append("christmas check-in: a gold dialog appeared: cancelled")
            return None
        _close_popups(bot, keep_title="christmas")
        after = _xmas_count(bot.shot())
        if (statehook.wallet() or {}).get("gold") not in (gold, None) and gold is not None:
            log.append("christmas check-in: STOP, gold changed")
            return None
        after_img = bot.shot()
        still_btn = ui.find_text(after_img, XMAS_CHECKIN, "Check In", exact=False) or _xmas_active(after_img)
        log.append(f"christmas check-in: checked in (login {n} -> {after}/20)")
        if (n is not None and after is not None and after > n) or not still_btn:
            return True
        return None
    finally:
        _close(bot, XMAS_X, ("christmas", "xmas", "carnival"))


def daily_bargain(bot, log):
    if not _open(bot, "ev_daily_bargain", "title_daily_bargain", ("bargain", "for free")):
        return log.append("daily bargain: not running")
    return ui.click_if_active(bot, (564, 460, 642, 488), "daily bargain claim", log, wait=2) or None


def cats_giveback(bot, log):
    """Granny Cat's Giveback: only the Daily Login Reward chest's Claim (free); the top-up
    chests and discounts are never touched."""
    try:
        if not ui.open_icon(bot, "cats_giveback", "title_cats_giveback"):
            # the icon template misses at the other monitor scale (10-22: "not running" while the
            # event ran and its login chest waited): its label under the town icon instead
            ui.to_town(bot)
            img = bot.shot()       # two-line label ("Cat's" / "Giveback"): a wide box drops it, strips don't
            hit = next((h for y in (125, 135, 145) for h in [ui.find_label(img, (480, y, 1060, y + 30), "Giveback")] if h), None)
            if not hit:
                return log.append("cat's giveback: not running")
            bot.g.click(hit[0], hit[1] - 22)
            time.sleep(2.5)
            if "giveback" not in ocr.read(bot.shot(), (500, 130, 950, 200)).lower():
                ui.to_town(bot)
                return log.append("cat's giveback: window didn't open")
        if "claimed today" in ocr.read(bot.shot(), (395, 235, 530, 268)).lower():
            log.append("cat's giveback: daily login reward claimed today")
            return True
        return ui.click_if_active(bot, (428, 276, 488, 294), "cat's giveback daily login", log, wait=2) or None
    finally:
        bot.g.move(1230, 630)      # dismiss chest hover tooltip before ui.to_town looks for X
        time.sleep(0.4)


LEVEL_TITLE = (500, 45, 760, 85)           # "Main Ninja Level"
LEVEL_CHEST_X = 302                        # the level chests (left column); "Claim" (x 725) is paid
LEVEL_ROWS = (197, 266, 335, 404, 473, 530)  # the 6th is half under the list's edge (Lv.100 on 10-22)
LEVEL_LIST_BOTTOM = 546                    # below: the red "Single recharge 400 gold" line


def chest_glow(img, cy):
    """Share of glowing gold pixels on a level chest: 0.06 on the claimable Lv.90 chest,
    0.02-0.04 on claimed (red stamp) or not-yet-reached ones (10-21 screens)."""
    a = np.asarray(img.convert("RGB").crop((252, cy - 30, 352, min(cy + 30, LEVEL_LIST_BOTTOM)))).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    stamp = float(((r > 150) & (g < 80) & (b < 80)).mean())
    return 0.0 if stamp > 0.005 else float(((r > 200) & (g > 170) & (b < 120)).mean())


def main_level(bot, log):
    """Main Ninja Level: tries zero-UI __nwLeadGiftInfo + __nwLeadGiftClaim(id, 1) first (Wave P),
    falling back to clicking the town icon "Main Level" only if direct hooks aren't live.
    Never claims recharge rewards (type=1 only)."""
    import direct
    if direct.available("__nwLeadGiftInfo") and direct.available("__nwLeadGiftClaim"):
        t = time.time()
        rc = direct.call("__nwLeadGiftInfo")
        info = statehook.wait_for("SC_LeadLevelGifts_Info", t, timeout=5) if rc is not None else None
        if info is not None:
            if not info.get("claimable"):
                log.append(f"main level: no chest ready (server, direct; next at Lv.{info.get('next_level')})")
                return True
            lv = statehook.level() or 0
            claimed = 0
            for row in info.get("rows", []):
                if row.get("reward") != 0:
                    continue
                rlv = row.get("level")
                if rlv is not None and lv and rlv > lv:
                    continue
                before = statehook.wallet() or {}
                tc = time.time()
                rc_c = direct.call("__nwLeadGiftClaim", row["id"], 1)
                r = statehook.wait_for("SC_LeadLevelGifts_Reward", tc, timeout=6) if rc_c is not None else None
                after = statehook.wallet() or {}
                if (before.get("gold") is not None and after.get("gold") is not None and after["gold"] < before["gold"]) or (
                        before.get("coupons") is not None and after.get("coupons") is not None and after["coupons"] < before["coupons"]):
                    log.append(f"main level: STOP gold/coupons dropped on {row['id']}")
                    return None
                if r and not r.get("error"):
                    claimed += 1
                else:
                    log.append(f"main level: direct claim {row['id']} -> {rc_c}, {r}")
            if claimed:
                log.append(f"main level: {claimed} level chest(s) claimed (direct)")
                tr = time.time()
                if direct.ok(direct.call("__nwLeadGiftInfo")):
                    statehook.wait_for("SC_LeadLevelGifts_Info", tr, timeout=4)
            else:
                log.append("main level: no eligible chest claimed (direct)")
            return True
    if not ui.to_town(bot):
        return log.append("main level: not in town")
    try:
        return _main_level_ui(bot, log)
    finally:
        ui.to_town(bot)


def _main_level_ui(bot, log):
    img = bot.shot()                           # "Jiraiy.Main Level" under a round town icon; OCR
    hit = (ui.find_label(img, (900, 200, 1050, 232), "Main Level")     # varies ("Main Luel")
           or ui.find_label(img, (820, 170, 1100, 260), "Main Level"))
    if not hit:
        return log.append("main level: its label not found")
    t = time.time()
    bot.g.click(hit[0], hit[1] - 25)           # the icon sits above its label
    # Opening the window brings SC_LeadLevelGifts_Info: each chest's state from the server. The
    # OCR title check alone said "window didn't open" on 10-22 14:28 while the message arrived.
    info = statehook.wait_for("SC_LeadLevelGifts_Info", t, timeout=4)
    if info is None:
        time.sleep(2.5)
        img = bot.shot()
        if "level" not in ocr.read(img, LEVEL_TITLE).lower() or "normal" not in ocr.read(img, (360, 110, 560, 140)).lower():
            return log.append("main level: window didn't open")
    elif not info.get("claimable"):
        log.append(f"main level: no chest ready (server; next at Lv.{info.get('next_level')})")
        return True
    else:
        time.sleep(1.5)
    import direct
    if info and direct.available("__nwLeadGiftClaim"):
        lv = statehook.level() or 0
        claimed = 0
        for row in info.get("rows", []):
            if row.get("reward") != 0:
                continue
            rlv = row.get("level")
            if rlv is not None and lv and rlv > lv:
                continue
            before = statehook.wallet() or {}
            tc = time.time()
            rc = direct.call("__nwLeadGiftClaim", row["id"], 1)
            r = statehook.wait_for("SC_LeadLevelGifts_Reward", tc, timeout=6) if rc is not None else None
            after = statehook.wallet() or {}
            if (before.get("gold") is not None and after.get("gold") is not None and after["gold"] < before["gold"]) or (
                    before.get("coupons") is not None and after.get("coupons") is not None and after["coupons"] < before["coupons"]):
                log.append(f"main level: STOP gold/coupons dropped on {row['id']}")
                return None
            if r and not r.get("error"):
                claimed += 1
            else:
                log.append(f"main level: direct claim {row['id']} -> {rc}, {r}")
        if claimed:
            log.append(f"main level: {claimed} level chest(s) claimed (direct)")
            return True
    claimed = 0
    for cy in LEVEL_ROWS:
        glow = 0.0
        for _ in range(3):                     # the glow pulses: the brightest of 3 frames
            glow = max(glow, chest_glow(bot.shot(), cy))
            time.sleep(0.3)
        if glow < 0.045:
            continue
        before = _words(bot.shot(), (300, 150, 960, 500))
        bot.g.click(LEVEL_CHEST_X, cy)
        time.sleep(2)
        if _cost_dialog(bot, before):
            log.append("main level: a gold dialog appeared: cancelled")
            return None
        claimed += 1
    log.append(f"main level: {claimed} level chest(s) claimed" if claimed else "main level: no chest ready")
    return True


STEPS = [happy_scratch, tentail, ferris_wheel, ancient_treasure, egg_smash, stamp_spree,
         cats_giveback, main_level, christmas_checkin]   # wheel_of_fate runs in modules/wheeloffate.py; daily_bargain needs 80g top-up


def _egg_due(st):
    if time.time() < st.get("egg_retry_at", 0):
        return False
    import state
    import statehook
    lit = statehook.event_lit(59)
    if lit is True:
        return True
    chg = state.latest("SC_BaseActivity_ChangeStatusRet#59")
    login = state.latest("SC_Account_CharInfoNtf") or {}
    fresh_chg = bool(chg and chg.get("_t", 0) > max(st.get("egg_last_smashed", 0), st.get("egg_last_chg", 0))
                     and not (login.get("_t") and abs(chg.get("_t", 0) - login["_t"]) < 15))
    if fresh_chg:
        return True
    if lit is False or done_by_server("egg_smash"):
        return False
    return st.get("egg_checked_day") != server_day()


def _scratch_has_points():
    import state
    d = state.latest("SC_GuaGuaLe_LoadInfoRet", since=statehook.day_start())
    if not d or d.get("error"):
        return False
    price = ((d.get("boxes") or [{}])[0].get("price")) or 100
    return 0 < price <= 100 and (d.get("points") or 0) >= price


def ready(bot):
    """Something left today: a step neither done nor given up on (MAX_MISSES), whose event the server
    says is running and whose free thing it doesn't already show taken."""
    st, run_set = _state(), running()
    return any((_egg_due(st) if s.__name__ == "egg_smash"
                else (_scratch_has_points() if s.__name__ == "happy_scratch" and s.__name__ in st["done"]
                      else s.__name__ not in st["done"]))
               and st["misses"].get(s.__name__, 0) < MAX_MISSES
               and not _off(s.__name__, run_set)
               and (s.__name__ == "egg_smash" or not done_by_server(s.__name__)) for s in STEPS)


def run(bot, only=None):
    st, run_set = _state(), running()
    log = []
    for step in STEPS:
        name = step.__name__
        if only and name not in only:
            continue
        if not only and ((not _egg_due(st) if name == "egg_smash"
                          else (False if (name == "happy_scratch" and _scratch_has_points())
                                else name in st["done"]))
                         or st["misses"].get(name, 0) >= MAX_MISSES):
            continue
        if not only and (_off(name, run_set) or (name != "egg_smash" and done_by_server(name))):
            continue                                  # not running / taken: the server says so
        try:
            done = step(bot, log)
        except Exception as e:  # one broken event must not stop the rest
            log.append(f"{name}: error {type(e).__name__}: {e}")
            done = None
        finally:
            if name not in ("happy_scratch", "tentail", "main_level"):
                ui.to_town(bot)
        if name == "egg_smash":
            import state
            import statehook
            chg = state.latest("SC_BaseActivity_ChangeStatusRet#59")
            if chg and chg.get("_t"):
                st["egg_last_chg"] = max(st.get("egg_last_chg", 0), chg["_t"])
            if done is True:
                st["egg_checked_day"] = server_day()
                st["egg_last_smashed"] = time.time()
                st.pop("egg_retry_at", None)
                st["misses"].pop(name, None)
            elif done == "countdown" or any("countdown" in m.lower() for m in log[-2:]):
                st["egg_checked_day"] = server_day()
                if statehook.event_lit(59) is True:
                    st["egg_retry_at"] = time.time() + 1800
            else:
                st["misses"][name] = st["misses"].get(name, 0) + 1
                if statehook.event_lit(59) is True:
                    st["egg_retry_at"] = time.time() + 1800
        elif done:
            if name not in st["done"]:
                st["done"].append(name)
        else:
            st["misses"][name] = st["misses"].get(name, 0) + 1
        json.dump(st, open(STATE, "w", encoding="utf-8"))
    return "; ".join(log) or f"nothing left today ({len(st['done'])} done)"
