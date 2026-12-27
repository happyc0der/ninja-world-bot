"""Daily Task (top-right "Daily Task" icon): 10 tasks a day for points; the points ladder pays
up to Lost Jade at 150 (Vitality x20 at 75). Keshav (2026-10-20): maximise the points.

The window shows 5 task cards; up to 3 can be accepted at once (the Target Task slots).
Selecting a card shows its name, condition ("0/2"), points and buttons, read with OCR and
clicked by their words, because the same spot holds different buttons:
- not accepted: "Accept"
- accepted, in progress: "Finish Now" (instant, costs gold: never) above "Abandon" (never)
- condition met: "Finish" (hand in: pressed)
"Complete Now" and "Refresh" are never pressed.

Tasks are accepted only if the bot can do them, and the bot does them right away:
Fortify (the fortify module runs all day anyway), Janken (modules.janken), Clear Stage
(modules.fights, the latest story stage), Refine Ninja Tool (Normal Refine; better rolls kept). Every task name seen is logged to
data/dailytask_seen.json so new ones can be added.

TODO (Keshav): a doubled task that needs coupons spent: spend them on the cheapest thing,
upgrading the tailed beast twice. Not built yet: the task's name and the beast's upgrade
screen still need mapping.
"""
import json
import os
import re
import time

import ocr
import ui
from bot import server_day

NAME = "dailytask"
EVERY = 15 * 60

CARDS = [(280, 252), (372, 252), (464, 252), (556, 252), (648, 252)]
TARGETS = [(250, 132), (310, 132), (370, 132)]
NAME_BOX = (308, 364, 428, 388)
COND_BOX = (312, 414, 428, 438)   # from 308 the field's left border read as a 1 ("10/3" for 0/3)
POINTS_BOX = (430, 389, 545, 412)
BTN_BOX = (520, 440, 700, 520)   # to 515 OCR dropped the bottom row (Go / Accept / Abandon) on some cards
ABANDON_BOX = (500, 430, 720, 530)   # wider: on 10-22 BTN_BOX missed Janken's Abandon that the scan had read
DONE_BOX = (548, 185, 702, 210)       # "Completed Tasks 3/10"
RECEIVE = (900, 500, 1015, 535)

DOABLE = {"fortify ninja tool": "fortify", "janken": "janken", "clear stage": "fights",
          "boost summoned beast": "beast", "arena": "arena", "refine ninja tool": "refine",
          "double reward": "coupons"}      # "Spend Gold or Coupon 2 times": two coupon ramen makes
# (realms left out: the realm module stops for the day after its first loss, so a Realms task
#  accepted later sat unfinished in a slot)   # arena / realms: done by their own modules
BEAST_BOOST = (577, 535)
REFRESH = (646, 320)              # "Refresh": free with a Quest Refresh Card, else 10 gold (never)          # Summon -> Boost: 150K silver a boost. Never Bulk/Adv (gold)/Rapid.
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEN = os.path.join(HERE, "data", "dailytask_seen.json")
TRAIL = os.path.join(HERE, "logs", "dailytask")


def _server_state():
    """The Daily Task as the server last told it (statehook's tap), or None without the tap:
    {"quest": the accepted quest {id, name, need, points, have} or None, "offers": the five cards
    in window order [{id, name, need, points, pos}], "targets": Target Task event types not yet
    finished}. Names, needs and points come from the game data (data/daily_tasks.json); the
    count from InfoRet (login), then TaskRet (accept / hand-in / give up) and FinishCountRet."""
    import state
    import statehook as S
    info = S.latest("SC_DailyTask_InfoRet") or state.latest("SC_DailyTask_InfoRet", today=True)
    if not info or info.get("error") or "tasks" not in info:
        return None
    tasks = info["tasks"]
    fresh = S.latest("SC_DailyTask_FreshRet", since=info["_t"])
    if fresh and fresh.get("tasks"):
        tasks = fresh["tasks"]
    targets = info["targets"]
    tf = S.latest("SC_DailyTask_TargetTaskFreshRet", since=info["_t"])
    if tf and "targets" in tf:
        targets = tf["targets"]
    cur, have, t_cur = info["current_id"], info["current_progress"], info["_t"]
    ret = S.latest("SC_DailyTask_TaskRet", since=info["_t"])
    if ret and ret.get("op") in (1, 2, 3, 4):
        cur, have, t_cur = (ret["current_id"] if ret["op"] == 1 else 0), 0, ret["_t"]
    fc = S.latest("SC_DailyTask_FinishCountRet", since=t_cur)
    if cur and fc and "progress" in fc:
        have = fc["progress"]

    def task(tid, i=None):
        t = S.daily_task(tid) or {}
        nm = _norm(t.get("name", ""))
        return {"id": tid, "name": nm, "need": t.get("need"),
                "points": f"{t.get('points', 0)} Points", "event": t.get("event"),
                "double": "double" in nm,
                "pos": CARDS[i] if i is not None and i < len(CARDS) else None}
    quest = None
    if cur:
        quest = task(cur, tasks.index(cur) if cur in tasks else None)
        quest["have"] = have
    fresh_count = fresh.get("fresh_count") if fresh and "fresh_count" in fresh else info.get("fresh_count", 0)
    return {"quest": quest, "offers": [task(t, i) for i, t in enumerate(tasks)],
            "targets": [t["event_type"] for t in targets if not t.get("finished")],
            "fresh_count": fresh_count}


def _norm(s):
    return " ".join("".join(ch for ch in s.lower() if ch.isalnum() or ch == " ").split())


def _numbers(text):
    m = re.search(r"(\d+)\s*/\s*(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def _open(bot):
    if not ui.open_icon(bot, "daily_task"):
        return False
    time.sleep(1.5)
    return "daily task" in _norm(ocr.read(bot.shot(), (520, 25, 720, 65)))


KNOWN = ["fortify ninja tool", "janken", "clear stage", "boost summoned beast", "arena", "realms",
         "refine ninja tool", "double reward"]


def _canon(name):
    """OCR reads task names noisily ("aeams", "atena"): snap to the closest known name."""
    import difflib
    best = difflib.get_close_matches(name, KNOWN, n=1, cutoff=0.6)
    return best[0] if best else name


def _select(bot, x, y):
    bot.g.click(x, y)
    time.sleep(0.8)
    img = bot.shot()
    name = _canon(_norm(ocr.read(img, NAME_BOX)))
    have, need = _numbers(ocr.read(img, COND_BOX, scale=4))
    buttons = [_norm(t) for t, _ in ocr.groups(img, BTN_BOX)]
    return img, {"name": name, "have": have, "need": need, "buttons": buttons,
                 "points": ocr.read(img, POINTS_BOX)}


def _remember(name):
    try:
        seen = json.load(open(SEEN, encoding="utf-8"))
    except FileNotFoundError:
        seen = {}
    if name and name not in seen:
        seen[name] = server_day()
        json.dump(seen, open(SEEN, "w", encoding="utf-8"), indent=1)


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=75)


SUMMON_TITLE = (560, 28, 710, 60)     # "Summon"
BOOST_TAB = (330, 78, 425, 104)       # its first tab, "Boost"


def beast_boost(bot, times):
    """Press the silver "Boost" in the Summon window `times` times (150K silver each), using
    __nwPetTrainSilver zero-UI when available, else clicking Summon."""
    import direct
    import lv100
    import statehook
    if lv100.stopped("dailytask"):
        return "boosts stopped (data/dailytask_stopped: gold/coupons moved on a boost once)"
    if direct.available("__nwPetTrainSilver") and 1 <= times <= 10:
        done = 0
        for _ in range(int(times)):
            before, t = lv100.money(), time.time()
            rc = direct.call("__nwPetTrainSilver", 1)
            if rc in (2, 5):
                return f"{done} boosts (direct); stopped (rc={rc})"
            if rc != 0:
                if done:
                    return f"{done} boosts (direct); stopped (rc={rc})"
                break
            r = statehook.wait_for("SC_PetTrainResponse", t, timeout=6)
            time.sleep(0.25)
            if lv100.guard("dailytask", before, "beast boost direct", silver_max=150_000):
                return f"{done} boosts; STOP: gold/coupons moved on a boost"
            if not r or r.get("error"):
                return f"{done} boosts; boost refused ({(r or {}).get('error_text') or r or 'no reply'})"
            done += 1
        if done:
            return f"{done} boosts (direct)"
    if not ui.open_icon(bot, "summon"):
        ui.to_town(bot)
        return "Summon not found"
    time.sleep(2)
    img = bot.shot()
    # only the title: the Boost tab's label OCRs differently run to run ("B06St", 11-06..11-11, the
    # task given up 4 days); each press is confirmed by the server's SC_PetTrainResponse anyway
    if "summon" not in ocr.read(img, SUMMON_TITLE).lower():
        _trail(img, "not-summon-boost")
        ui.to_town(bot)
        return "Summon window's Boost tab not recognised"
    done, why = 0, ""
    for _ in range(times):
        before, t = lv100.money(), time.time()
        bot.g.click(*BEAST_BOOST)
        r = statehook.wait_for("SC_PetTrainResponse", t, timeout=5)
        time.sleep(0.8)
        if lv100.guard("dailytask", before, "a beast boost"):
            why = "STOP: gold/coupons moved on a boost"
            break
        if not r or r.get("error"):
            why = f"boost refused ({(r or {}).get('error_text') or 'no reply'})"
            _trail(bot.shot(), "boost-refused")
            break
        done += 1
    ui.to_town(bot)
    return f"{done} boosts" + (f"; {why}" if why else "")


REFINE_TAB = (428, 140)
REFINE_HERO = (319, 177)          # Pajeet
REFINE_PIECES = [(470, 192 + 58 * k) for k in range(6)]   # his six pieces, weapon first
REFINE_STATE = os.path.join(HERE, "data", "refine_state.json")
REFINE_BTN_BOX = (670, 465, 760, 495)
IGNORE_BOX = (830, 465, 935, 495)  # "BulkRefine" before a refine, "Ignore" after one
REFINE_MAX = 15                    # refines per run (18,000 silver each)


def _refine_cost():
    """Observed Normal Refine Silver cost (learned from Fortify->Refine OCR; level fallback)."""
    try:
        c = int(json.load(open(REFINE_STATE, encoding="utf-8")).get("cost") or 0)
        if c >= 1000:
            return c
    except (OSError, ValueError, TypeError):
        pass
    try:
        import statehook
        lv = statehook.logic_level(statehook.level() or 0)
        if lv >= 120:
            return 42_000
    except Exception:
        pass
    return 18_000


def refine(bot, times):
    """Refine Pajeet's gear until the server confirms the Refine Ninja Tool task is done (or
    `times` better rolls are kept, capped at REFINE_MAX). Each result is first answered with
    "Ignore": if the new stats are better the game asks "The new stats are higher than the
    original stats. Would you like to give up?", and then the bot cancels and presses "Replace"
    instead, so a refine can only make the piece stronger. Stops immediately if Silver is below
    the displayed cost (learning the exact per-tier cost into data/refine_state.json). Refine is
    pressed only with Normal ticked, Advanced (5 gold) empty and the cost reading Silver;
    BulkRefine and "Don't remind me again" are never pressed."""
    import statehook
    if not ui.open_icon(bot, "fortify", "title_fortify"):
        ui.to_town(bot)
        return "Fortify not found"
    try:
        rst = json.load(open(REFINE_STATE, encoding="utf-8"))
    except (OSError, ValueError):
        rst = {}
    piece = int(rst.get("piece", 0)) % len(REFINE_PIECES)
    obs_cost = rst.get("cost")
    for x, y in (REFINE_TAB, REFINE_HERO, REFINE_PIECES[piece]):
        bot.g.click(x, y)
        time.sleep(1.2)
    done = kept = 0
    why = ""
    for _ in range(2 * REFINE_MAX + 2):
        img = bot.shot()
        ign = ui.find_text(img, IGNORE_BOX, "Ignore")
        if ign:                                   # a result is waiting: evaluate before stopping
            bot.g.click(*ign)
            time.sleep(1.5)
            img = bot.shot()
            if "higher" in ocr.read(img, (480, 235, 780, 285)).lower():
                bot.g.click(*(ui.find_text(img, (640, 370, 750, 400), "cancel") or (693, 386)))
                time.sleep(1.2)
                img = bot.shot()
                rep = ui.find_text(img, REFINE_BTN_BOX, "Replace")
                if not rep:
                    _trail(img, "refine-no-replace")
                    break
                bot.g.click(*rep)
                time.sleep(1.5)
                kept += 1
            continue
        srv_now = _server_state()
        q_now = (srv_now or {}).get("quest") if srv_now else None
        if (q_now and q_now.get("name") == "refine ninja tool"
                and q_now.get("need") and (q_now.get("have") or 0) >= q_now["need"]):
            break
        if kept >= times or done >= REFINE_MAX:
            break
        hit = ui.find_text(img, REFINE_BTN_BOX, "Refine")
        cost = ocr.read(img, (800, 388, 965, 410)).lower()
        if not hit or "silver" not in cost or ui.ticked(img, 638, 398) < 8 or ui.ticked(img, 638, 424) > 2:
            _trail(img, "refine-unsure")
            break
        m_cost = re.search(r"(\d[\d,]*)", cost)
        unit_cost = int(m_cost.group(1).replace(",", "")) if m_cost else _refine_cost()
        if unit_cost >= 1000:
            obs_cost = unit_cost
        sil = (statehook.wallet() or {}).get("silver")
        if sil is not None and sil < unit_cost:
            why = f"not enough silver ({sil:,} < {unit_cost:,})"
            break
        bot.g.click(*hit)
        time.sleep(2)
        done += 1
    ui.to_town(bot)
    # A piece with a good roll is hard to beat (10-21: 15 refines, nothing better): next piece.
    nxt = piece if kept else piece + 1
    out_st = {"piece": nxt % len(REFINE_PIECES)}
    if obs_cost:
        out_st["cost"] = int(obs_cost)
    json.dump(out_st, open(REFINE_STATE, "w", encoding="utf-8"))
    return f"{done} refines on piece {piece + 1}, {kept} better rolls kept" + (f"; {why}" if why else "")


def _pts(d):
    import re as _re
    m = _re.search(r"(\d+)\s*Point", d.get("points", ""))
    return int(m.group(1)) if m else 0


def _choose(offers, targets):
    """Keshav's order: Double Reward > a Target Task match (most points) > most points."""
    dbl = [d for d in offers if d["name"].startswith("double reward")]
    if dbl:
        return dbl[0]
    doable = [d for d in offers if DOABLE.get(d["name"])]
    match = [d for d in doable if any(t and (t in d["name"] or d["name"] in t) for t in targets)]
    pool = match or doable
    return max(pool, key=_pts) if pool else None


def _target_names(bot):
    """Names of the tasks in the Target Task slots, from their tooltips ("Realms(Incomplete)")."""
    import bagread
    names = []
    for tx, ty in TARGETS:
        bot.g.move(900, 600)
        time.sleep(0.3)
        before = bot.shot()
        bagread.hover(bot, tx, ty)
        after = bot.shot()
        box = bagread.tooltip_box(before, after, tx, ty)
        if not box:
            continue
        for line in ocr.read(after, box).split("|"):
            m = re.match(r"\s*([A-Za-z ]+)\((?:in)?complete", line.strip(), re.I)
            if m:
                names.append(_norm(m.group(1)))
    return names


REFRESH_CARD = 14107071


def _free_refresh(bot):
    """Refresh the task cards without gold: with Quest Refresh Cards in the bag (11-23: 28 held, never
    used: the gold-free tooltip check never passed and the card dialog was never confirmed) the client
    asks to use a card (STRING_UseCardRefresh); only a dialog naming the card and not gold is
    confirmed, then SC_DailyTask_FreshRet, exactly one card fewer and gold/coupons unchanged must
    follow. With no card: only when the tooltip doesn't mention gold, as before."""
    import bagread
    import lv100
    import safety
    import statehook
    cards = lv100.count(REFRESH_CARD)
    if cards >= 1:
        money, t = lv100.money(), time.time()
        bot.g.click(*REFRESH)
        time.sleep(1.5)
        img = bot.shot()
        groups = lv100.dialog(img)
        text = " ".join(g[0] for g in groups or [])
        if groups:
            okb = ui.find_text(img, safety.DIALOG_REGION, "OK") or ui.find_text(img, safety.DIALOG_REGION, "Confirm")
            if "card" not in text or "gold" in text or "coupon" in text or not okb:
                lv100.cancel(bot, groups)
                return False
            t = time.time()
            with safety.allowing("cost_dialog"):
                bot.g.click(*okb)
        r = statehook.wait_for("SC_DailyTask_FreshRet", t, timeout=5)
        time.sleep(1.0)
        if lv100.guard("dailytask", money, "a task refresh"):
            return False
        if not r or r.get("error"):
            return False
        after_cards = lv100.count(REFRESH_CARD)
        if groups and after_cards != cards - 1:
            return False
        if not groups and after_cards < cards - 1:  # daily free refresh uses 0 cards; card refresh uses 1
            return False
        time.sleep(0.5)
        return True
    bot.g.move(900, 600)
    time.sleep(0.4)
    before = bot.shot()
    bagread.hover(bot, *REFRESH)
    after = bot.shot()
    box = bagread.tooltip_box(before, after, *REFRESH)
    tip = ocr.read(after, box).lower() if box else ""
    if not tip or "gold" in tip:
        return False
    bot.g.click(*REFRESH)
    time.sleep(1.5)
    return True


PROGRESS = os.path.join(HERE, "data", "dailytask_progress.json")


def _progress():
    """{"day", "seen": {name: [have, runs the work didn't move it]}, "skip": [names]}."""
    try:
        st = json.load(open(PROGRESS, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "seen": {}, "skip": []}
    return st


def _stalled(d):
    """True once the bot's work on this ongoing task moved its count in neither of the last two
    runs (2026-10-22: "Boost Summoned Beast" stayed 1/3 through 8 boosts that each worked)."""
    st = _progress()
    have, runs = st["seen"].get(d["name"], [None, 0])
    runs = runs + 1 if have == d["have"] else 0
    st["seen"][d["name"]] = [d["have"], runs]
    if runs >= 2 and d["name"] not in st["skip"]:
        st["skip"].append(d["name"])
    json.dump(st, open(PROGRESS, "w", encoding="utf-8"))
    return runs >= 2


def can_do(name, left=1):
    """Can the bot finish this task today? (Only one task can be ongoing, so accepting one it
    can't finish blocks the whole ladder - 2026-10-21 an Arena task stuck at 1/3 all day.)
    A task whose count the bot's work didn't move is skipped for the rest of the day."""
    if name in _progress()["skip"]:
        return False
    kind = DOABLE.get(name)
    left = max(1, int(left or 1))
    if kind == "arena":
        from modules import arena
        return not arena.load_state().get("done")
    if kind == "fortify":
        # every formation piece at its cap OR fortify already hit Not Enough Silver: don't
        # deadlock the daily task ladder for hours waiting on silver (12-26: stuck 16h at 4/10)
        from modules import fortify
        return fortify._all_capped() is not True and not fortify._silver_blocked()
    if kind == "janken":
        import statehook
        sil = (statehook.wallet() or {}).get("silver")
        if sil is not None and sil < 400_000:
            return False
        return True
    if kind == "beast":
        import statehook
        sil = (statehook.wallet() or {}).get("silver")
        if sil is not None and sil < 150_000 * left:
            return False
        return True
    if kind == "refine":
        import statehook
        sil = (statehook.wallet() or {}).get("silver")
        if sil is not None and sil < _refine_cost() * left:
            return False
        return True
    if kind == "fights":
        import vitalityplan
        v = vitalityplan.spendable("daily")
        if v is not None and v < left:
            return False
        return True
    if kind == "coupons":                 # 2 coupon ramen makes, else Arena +1 chance (Keshav),
        from modules import ramen         # all inside the 6-coupon-a-day budget
        return ramen.can_double_reward()
    return False


def _has_alternative(srv, skip_id=None):
    """True if another doable offer is on the board or a free/card refresh is available."""
    import lv100
    if any(d["pos"] and d.get("id") != skip_id and can_do(d["name"], d.get("need"))
           for d in (srv.get("offers") or [])):
        return True
    return (srv.get("fresh_count") or 0) == 0 or lv100.count(REFRESH_CARD) >= 1


def _scan(bot):
    cards, shots = [], []
    for cx, cy in CARDS:
        img, d = _select(bot, cx, cy)
        _remember(d["name"])
        d["pos"] = (cx, cy)
        cards.append(d)
        shots.append(img)
    for i, d in enumerate(cards):        # the selected card flashes white: its icon comes from
        cx, cy = d["pos"]                # the shot taken while the next card was selected
        d["icon"] = shots[(i + 1) % len(shots)].crop((cx - 35, cy - 35, cx + 35, cy + 35))
    return cards


TARGET_ICONS = [(250, 125), (310, 125), (370, 125)]


def _target_matches(img, cards):
    """Names of the cards whose icon is in a Target Task slot (the slot shows the same icon,
    smaller). The slots' tooltips never read, so this compares pictures: an empty slot is
    flat (std < 5), a filled one correlates ~0.9 with its card and < 0.5 with the rest."""
    import numpy as np
    from PIL import Image

    def corr(a, b):
        a = np.asarray(a).astype(float).ravel()
        b = np.asarray(b).astype(float).ravel()
        a -= a.mean()
        b -= b.mean()
        return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))

    names = []
    for tx, ty in TARGET_ICONS:
        t = img.convert("RGB").crop((tx - 22, ty - 22, tx + 22, ty + 22))
        if np.asarray(t.convert("L")).std() < 5:
            continue
        scores = [(corr(t, d["icon"].convert("RGB").resize((44, 44), Image.LANCZOS)), d["name"]) for d in cards]
        best = max(scores)
        if best[0] >= 0.7:
            names.append(best[1])
    return names


def _ongoing(d):
    return any(b in d["buttons"] for b in ("abandon", "finish now", "finish"))


def _abandon(bot, d, log):
    """Give up a task the bot can't finish today ("Give up this Quest?" - no cost). Through the
    window's own Give Up (OnTaskReq(task, 2)) when the server named the task, else by clicks."""
    import direct
    import statehook as S
    if d.get("id") and direct.available("__nwDailyAbandon"):
        t = time.time()
        direct.call("__nwDailyAbandon", d["id"])
        r = S.wait_for("SC_DailyTask_TaskRet", t, timeout=5)
        if r and not r.get("error"):
            log.append(f"abandoned {d['name']} ({d['have']}/{d['need']}, can't finish today)")
            return True
        log.append(f"abandon {d['name']}: {(r or {}).get('error') or 'no server reply'}; trying the window")
    def abandon_btn(img):          # OCR of one frame can miss it: a wider box and a second frame
        return (ui.find_text(img, ABANDON_BOX, "Abandon")
                or ui.find_text(bot.shot(), ABANDON_BOX, "Abandon"))

    if not d.get("pos"):
        log.append(f"couldn't abandon {d['name']}: direct abandon failed and no card position")
        return False
    img, cur = _select(bot, *d["pos"])
    hit = abandon_btn(img) if cur["name"] in (d["name"], "") else None
    if not hit:
        # 10-22: the scan position can hold another card by now, or one OCR frame misses the
        # button (Janken showed Abandon in the scan, not in _abandon). Only the ongoing task's card
        # shows Abandon and only one task is ongoing, so a card with Abandon is the one even when
        # its name doesn't OCR (10-28: "boost summoned beast" stayed ongoing all day, 2/10 done)
        for pos in CARDS:
            img, cur = _select(bot, *pos)
            if cur["name"] in (d["name"], "") or "abandon" in cur["buttons"]:
                hit = abandon_btn(img)
                if hit:
                    break
        else:
            _trail(img, "abandon-not-found")
            log.append(f"couldn't abandon {d['name']}: no card with that name shows Abandon")
            return False
    bot.g.click(*hit)
    time.sleep(1.5)
    img = bot.shot()
    text = ocr.read(img, (480, 240, 780, 300)).lower()
    if "give up" not in text or "gold" in text or "coupon" in text:
        _trail(img, "abandon-dialog")
        c = ui.find_text(img, (640, 365, 750, 405), "cancel")
        if c:
            bot.g.click(*c)
        return False
    c = ui.find_text(img, (520, 365, 620, 405), "confirm") or (569, 385)
    bot.g.click(*c)
    time.sleep(1.5)
    log.append(f"abandoned {d['name']} ({d['have']}/{d['need']}, can't finish today)")
    return True


def _work(bot, name, have, need, log):
    """Do what the accepted task counts (fortify / arena tasks are done by their own modules)."""
    kind = DOABLE.get(name)
    left = max(1, (need or 2) - (have or 0))
    if have is not None and need and have >= need:
        return                                        # done: handed in on the next run
    if kind == "janken":
        from modules import janken
        log.append(f"janken x{left}: {janken.run(bot, games=left)}")
    elif kind == "beast":
        log.append(f"beast boost x{left}: {beast_boost(bot, left)}")
    elif kind == "refine":
        log.append(f"refine x{left}: {refine(bot, left)}")
    elif kind == "coupons":
        from modules import arena, ramen
        made = ramen.make_for_task(bot, left)
        bought = 0
        while made + bought < left and arena.buy_chance(bot):   # Keshav: once ramen is out
            bought += 1
        log.append(f"double reward: {made} coupon ramen, {bought} arena chances bought "
                   f"({ramen.coupon_budget_left()}/{ramen.DAILY_COUPONS} coupons left today)")
    elif kind == "fights":
        from modules import fights
        log.append(f"clear stage x{left}: {fights.run(bot, stages=left, budget_min=20, daily=True)}")


def _hand_in(bot, q, log):
    """Press the free "Finish" of the accepted quest. The window opens on the accepted card, so
    nothing else is clicked first: drawing a card with a smaller need lowers the window's shared
    progress (TProcessorWindowTask.UpdateText clamps it to that card's need) until the next login,
    and then only the gold "Finish Now" shows (10-22: Boost x3 was done at 11:10 and read "1/3"
    until a reload at 14:13). If it's hidden that way, the page is reloaded once."""
    import statehook as S
    from modules import health
    import direct
    info = S.latest("SC_DailyTask_InfoRet")
    if (direct.available("__nwDailyFinish") and q.get("id")
            and q["need"] and q["have"] >= q["need"]):
        # the server's current task, complete: its free Finish through the client's own sender
        t = time.time()
        direct.call("__nwDailyFinish", q["id"])
        r = S.wait_for("SC_DailyTask_TaskRet", t, timeout=5)
        if r and r.get("op") == 3:
            log.append(f"handed in {q['name']} {q['have']}/{q['need']}")
            return True
        log.append(f"direct Finish of {q['name']}: {r}")
    for attempt in (0, 1):
        img = bot.shot()
        name = _canon(_norm(ocr.read(img, NAME_BOX)))
        hit = ui.find_text(img, BTN_BOX, "Finish")   # exact word group: never "Finish Now"
        # the window opens on the accepted card; its purple name reads '' to OCR (10-23: "Fortify
        # Ninja Tool" 4/4 sat unfinished from 07:54 to 11:44 with Finish lit), so a blank read is
        # trusted to the server's quest and the reply's task id checks the hand-in
        if hit and name in (q["name"], ""):
            t = time.time()
            bot.g.click(*hit)
            r = S.wait_for("SC_DailyTask_TaskRet", t, timeout=5)
            _trail(bot.shot(), "finished")
            ok = bool(r and r.get("op") in (3, 4))
            log.append(f"handed in {q['name']} {q['have']}/{q['need']}" + ("" if ok else " (no server reply)"))
            return ok
        if attempt:
            _trail(img, "finish-hidden")
            log.append(f"{q['name']} is {q['have']}/{q['need']} on the server but its Finish didn't show")
            st = _progress()
            st["finish_hidden"] = {"id": q["id"], "have": q["have"], "t": time.time()}
            json.dump(st, open(PROGRESS, "w", encoding="utf-8"))
            return False
        ui.to_town(bot)
        if not health.reload_game(bot) or not _open(bot):
            log.append("reload for a fresh Daily Task window failed")
            return False
    return False


def _direct_refresh():
    """Zero-UI task refresh via __nwDailyRefresh() (free refresh or 1 Quest Refresh Card, guarded in AS3)."""
    import direct, lv100, statehook
    cards = lv100.count(REFRESH_CARD)
    money, t = lv100.money(), time.time()
    rc = direct.call("__nwDailyRefresh")
    if rc != 0:
        return False
    r = statehook.wait_for("SC_DailyTask_FreshRet", t, timeout=5)
    time.sleep(0.4)
    if lv100.guard("dailytask", money, "a task refresh (direct)"):
        return False
    if not r or r.get("error"):
        return False
    return lv100.count(REFRESH_CARD) >= cards - 1


def _run_server(bot, srv):
    """Daily Task by the server's numbers: zero-UI via Wave N __nwDaily* hooks when available,
    else window clicks. Hand in, ladder chest, give up a stuck task, accept the next, then do it."""
    import direct
    import statehook as S
    log = []
    zero_ui = all(direct.available(k) for k in (
        "__nwDailyInfo", "__nwDailyReward", "__nwDailyRefresh",
        "__nwDailyAccept", "__nwDailyFinish", "__nwDailyAbandon"))
    if zero_ui:
        t_i = time.time()
        direct.call("__nwDailyInfo")
        if S.wait_for("SC_DailyTask_InfoRet", t_i, timeout=4):
            srv = _server_state() or srv
    else:
        if not _open(bot):
            ui.to_town(bot)
            return "Daily Task not found"
    q = srv["quest"]
    # 1. Hand in first, before any card is drawn.
    if q and q["need"] and q["have"] >= q["need"]:
        if zero_ui:
            t_f = time.time()
            rc = direct.call("__nwDailyFinish", q["id"])
            r = S.wait_for("SC_DailyTask_TaskRet", t_f, timeout=5) if rc == 0 else None
            if r and r.get("op") == 3:
                log.append(f"handed in {q['name']} {q['have']}/{q['need']} (direct)")
                t_i = time.time()
                direct.call("__nwDailyInfo")
                S.wait_for("SC_DailyTask_InfoRet", t_i, timeout=4)
                srv = _server_state() or srv
                q = srv["quest"]
            else:
                log.append(f"direct Finish of {q['name']}: {r}")
        elif _hand_in(bot, q, log):
            srv = _server_state() or srv
            q = srv["quest"]
    # 2. Ladder rewards.
    if zero_ui:
        import lv100 as _lv100
        claimed = 0
        for _ in range(10):
            if _ladder_waiting() is False:
                break
            money, t_r = _lv100.money(), time.time()
            rc = direct.call("__nwDailyReward")
            if rc != 0:
                if rc != 3:
                    log.append(f"points reward not sent (rc={rc})")
                break
            r = S.wait_for("SC_DailyTask_RewardRet", t_r, timeout=5)
            time.sleep(0.25)
            if _lv100.guard("dailytask", money, "daily ladder reward"):
                log.append("STOP: gold/coupons moved on daily ladder reward")
                break
            if not r or r.get("error"):
                break
            claimed += 1
        if claimed:
            log.append(f"received {claimed} points reward(s) (direct)")
    else:
        img = bot.shot()
        if ui.active(img, RECEIVE, min_sat=60):
            bot.g.click((RECEIVE[0] + RECEIVE[2]) / 2, (RECEIVE[1] + RECEIVE[3]) / 2)
            time.sleep(1.5)
            log.append("received points rewards")
    done, total = (_done_today(), 10) if (_done_today() is not None or zero_ui) else _numbers(ocr.read(bot.shot(), DONE_BOX))
    # 3. A task the bot can't finish today is given up (only one can be ongoing).
    if q:
        _remember(q["name"])
        if DOABLE.get(q["name"]) in ("janken", "beast", "refine", "fights") and _stalled(q):
            log.append(f"{q['name']} stuck at {q['have']}/{q['need']} though the work is done: giving it up for today")
        left_q = max(1, (q.get("need") or 1) - (q.get("have") or 0))
        if (not can_do(q["name"], left_q) and not (q.get("need") and q.get("have", 0) >= q["need"])
                and _has_alternative(srv, q.get("id")) and (q["pos"] or zero_ui) and _abandon(bot, q, log)):
            q = None
    #    Keshav's order (2026-10-21): Double Reward, then a Target Task match (most points),
    #    then most points; nothing doable -> Refresh, only while it is free.
    if q is None and (done is None or done < (total or 10)):
        # RI1 sprint: separate pass for up to 5 free Quest Refresh Cards (14107071) so refreshes
        # never exhaust the accept loop below.
        for _rc in range(5):
            srv = _server_state() or srv
            offers = [d for d in srv["offers"] if d["pos"] and can_do(d["name"], d.get("need"))]
            targets = [d["name"] for d in srv["offers"] if d["event"] in srv["targets"]]
            pick = _choose(offers, targets)
            if not pick or pick.get("double") or any(o["name"] in targets for o in offers) or not srv.get("targets"):
                break
            import lv100 as _lv100
            info_today = S.latest("SC_DailyTask_InfoRet", since=S.day_start()) or {}
            if "point" not in info_today or info_today["point"] >= 150 or _lv100.count(REFRESH_CARD) < 1:
                break
            _pst = _progress()
            used_rc = _pst.get("target_refreshes", 0)
            if used_rc >= 5:
                break
            ok_ref = (_direct_refresh() if zero_ui else _free_refresh(bot))
            if not ok_ref:
                break
            _pst["target_refreshes"] = used_rc + 1
            json.dump(_pst, open(PROGRESS, "w", encoding="utf-8"))
            log.append(f"card refresh for Target Task ({used_rc + 1}/5, pts {info_today['point']}/150)")
        for _ in range(4):
            srv = _server_state() or srv
            offers = [d for d in srv["offers"] if d["pos"] and can_do(d["name"], d.get("need"))]
            targets = [d["name"] for d in srv["offers"] if d["event"] in srv["targets"]]
            pick = _choose(offers, targets)
            if pick and pick.get("id") and direct.available("__nwDailyAccept"):
                t = time.time()
                direct.call("__nwDailyAccept", pick["id"])
                r = S.wait_for("SC_DailyTask_TaskRet", t, timeout=5)
                if r and r.get("op") == 1 and r.get("current_id") == pick["id"]:
                    q = dict(pick, have=0)
                    log.append(f"accepted {pick['name']} x{pick['need']} ({pick['points']})"
                               + (" [target]" if pick["name"] in targets else ""))
                else:
                    log.append(f"accept {pick['name']}: {(r or {}).get('error') or r or 'no server reply'}")
                break
            if pick and not zero_ui:
                img, cur = _select(bot, *pick["pos"])
                hit = ui.find_text(img, BTN_BOX, "Accept")
                if hit and cur["name"] in (pick["name"], ""):
                    t = time.time()
                    bot.g.click(*hit)
                    r = S.wait_for("SC_DailyTask_TaskRet", t, timeout=5)
                    if r and r.get("op") == 1 and r.get("current_id") in (pick.get("id"), None):
                        q = dict(pick, have=0)
                        log.append(f"accepted {pick['name']} x{pick['need']} ({pick['points']})"
                                   + (" [target]" if pick["name"] in targets else ""))
                    elif r and r.get("op") == 1:
                        log.append(f"accepted task {r.get('current_id')} ({r.get('task')}), not {pick['name']}")
                    else:
                        log.append(f"accept {pick['name']}: no server reply ({r})")
                else:
                    _trail(img, "accept-failed")
                    log.append(f"couldn't accept {pick['name']} (Accept {'found' if hit else 'not found'}, "
                               f"card read {cur['name']!r})")
                break
            if not (_direct_refresh() if zero_ui else _free_refresh(bot)):
                log.append("nothing doable and no free refresh")
                break
            log.append("free refresh")
    if not zero_ui:
        ui.to_town(bot)
    # 4. Work on it.
    if q and can_do(q["name"], max(1, (q.get("need") or 1) - (q.get("have") or 0))):
        _work(bot, q["name"], q["have"], q["need"], log)
    status = f"{done}/{total} done today" if done is not None else "count unread"
    ongoing = f"{q['name']} {q['have']}/{q['need']}" if q else "none"
    return "; ".join(log + [status, f"ongoing: {ongoing}"])


def _ladder_waiting():
    """True when a points-ladder chest (10 chests, one per 15 points) is claimable per the newest
    SC_DailyTask_InfoRet / RewardRet; None without them (docs/speed-polling.md). Points also rise
    on a hand-in without a new InfoRet, so a hand-in run always opens the window anyway."""
    import state
    import statehook as S
    info = S.latest("SC_DailyTask_InfoRet") or state.latest("SC_DailyTask_InfoRet", today=True)
    if not info or "point" not in info:
        return None
    rew = S.latest("SC_DailyTask_RewardRet", since=info["_t"])
    award = rew["is_award"] if rew and "is_award" in rew else info.get("is_award", 0)
    reach = (info["point"] - 15) // 15 if info["point"] >= 15 else -1
    return any(not (award >> i) & 1 for i in range(min(reach, 9) + 1))


def ready(bot):
    """No window opened just to look: only for a hand-in, a ladder chest, a card to accept, or work
    this bot does itself (fortify and arena tasks are done by their own modules, and the server
    pushes the count when they finish)."""
    import lv100
    import statehook as S
    srv = _server_state()
    if srv is None:
        return False if not S.live() else True
    q = srv["quest"]
    if _finish_hidden(q):
        return False
    if q and q["need"] and q["have"] >= q["need"]:
        return True
    if _ladder_waiting():
        return True
    if q is None:
        done = _done_today()
        if done is not None and done >= 10:
            return False
        doable = [d for d in srv["offers"] if d["pos"] and can_do(d["name"], d.get("need"))]
        if not doable and (srv.get("fresh_count") or 0) > 0 and lv100.count(REFRESH_CARD) < 1:
            return False
        return True
    left_q = max(1, (q.get("need") or 1) - (q.get("have") or 0))
    if DOABLE.get(q["name"]) in ("fortify", "arena"):
        return (not can_do(q["name"], left_q)) and _has_alternative(srv, q.get("id"))
    if not can_do(q["name"], left_q):
        return _has_alternative(srv, q.get("id"))
    return True


def _finish_hidden(q):
    fh = _progress().get("finish_hidden") or {}
    return bool(q and fh.get("id") == q["id"] and fh.get("have") == q["have"]
                and time.time() - fh.get("t", 0) < 3600)


def _hand_in_due(srv):
    q = srv["quest"]
    return bool(q and q["need"] and q["have"] >= q["need"] and not _finish_hidden(q))


def _done_today():
    """Tasks handed in today, from the server: the login InfoRet's count plus every hand-in since
    (TaskRet ops 3/4); None without them."""
    import state
    import statehook as S
    info = S.latest("SC_DailyTask_InfoRet") or state.latest("SC_DailyTask_InfoRet", today=True)
    if not info or "finish_count" not in info:
        return None
    rets = [d for _t, _n, d, _p in S.messages(info["_t"], {"SC_DailyTask_TaskRet"}) or [] if d]
    return info["finish_count"] + sum(d.get("op") in (3, 4) for d in rets)


def run(bot):
    srv = _server_state()
    if srv is not None:
        q = srv["quest"]
        outs = []
        if (q and not (q["need"] and q["have"] >= q["need"]) and _ladder_waiting() is False
                and can_do(q["name"], max(1, (q.get("need") or 1) - (q.get("have") or 0))) and not _stalled(q)):     # stuck: the full run gives it up
            log = []                      # work only: no window round trip
            _work(bot, q["name"], q["have"], q["need"], log)
            time.sleep(2)
            srv = _server_state()
            if srv is None or not _hand_in_due(srv):
                return "; ".join(log + [f"ongoing: {q['name']} {q['have']}/{q['need']}"])
            outs.append("; ".join(log))
        # One task per run left the one just done waiting EVERY (15 min) for its hand-in, so the
        # day's 10 ran from midnight to ~08:00 (12-05/06/10) with the Daily Task's Vitality reserve
        # held all that time: while the task just worked is finished, hand it in and take the next.
        for _ in range(10):
            before = (_done_today(), (srv["quest"] or {}).get("id"), (srv["quest"] or {}).get("have"))
            outs.append(_run_server(bot, srv))
            time.sleep(2)                          # the server's count for work just done
            srv = _server_state()
            if srv is None or not _hand_in_due(srv):
                break
            if (_done_today(), (srv["quest"] or {}).get("id"), (srv["quest"] or {}).get("have")) == before:
                break                              # nothing moved: no loop on a stuck window
        return " || ".join(outs)
    return _run_ocr(bot)


def _run_ocr(bot):
    """The same from OCR of the cards, when the state tap isn't live."""
    if not _open(bot):
        ui.to_town(bot)
        return "Daily Task not found"
    log = []
    cards = _scan(bot)
    # 1. Hand in a finished task ("Finish" exactly; never "Finish Now", which costs gold).
    #    Judged by the condition ("2/2"): an unfinished task also shows a greyed "Finish" next to
    #    "Finish Now" (2026-10-21), so the button alone says nothing. find_text matches the word
    #    group "Finish" exactly, never "Finish Now".
    for d in cards:
        if d["have"] is not None and d["need"] and d["have"] >= d["need"] and "finish" in d["buttons"]:
            img, cur = _select(bot, *d["pos"])
            hit = ui.find_text(img, BTN_BOX, "Finish")
            if hit and cur["name"] == d["name"]:
                bot.g.click(*hit)
                time.sleep(1.5)
                _trail(bot.shot(), "finished")
                log.append(f"handed in {d['name']}")
                cards = _scan(bot)
            break
    # 2. Ladder rewards.
    img = bot.shot()
    if ui.active(img, RECEIVE, min_sat=60):
        bot.g.click((RECEIVE[0] + RECEIVE[2]) / 2, (RECEIVE[1] + RECEIVE[3]) / 2)
        time.sleep(1.5)
        log.append("received points rewards")
    done, total = _numbers(ocr.read(bot.shot(), DONE_BOX))
    # 3. One task at a time. A stuck one (can't be finished today) is given up.
    ongoing = next((d for d in cards if _ongoing(d)), None)
    if ongoing and DOABLE.get(ongoing["name"]) in ("janken", "beast", "refine", "fights") and _stalled(ongoing):
        log.append(f"{ongoing['name']} stuck at {ongoing['have']}/{ongoing['need']} though the work is done: "
                   "giving it up for today")
    if ongoing and not can_do(ongoing["name"]) and not (ongoing.get("need") and ongoing.get("have", 0) >= ongoing["need"]) and _abandon(bot, ongoing, log):
        ongoing = None
        cards = _scan(bot)
    #    Keshav's order (2026-10-21): Double Reward, then a Target Task match (most points),
    #    then most points; nothing doable -> Refresh, only while it is free.
    if ongoing is None and (done is None or done < (total or 10)):
        targets = _target_matches(bot.shot(), cards)
        for _ in range(4):
            offers = [d for d in cards if not _ongoing(d) and can_do(d["name"])]
            pick = _choose(offers, targets)
            if pick:
                img, cur = _select(bot, *pick["pos"])
                hit = ui.find_text(img, BTN_BOX, "Accept")
                if hit and cur["name"] == pick["name"]:
                    bot.g.click(*hit)
                    time.sleep(1.2)
                    ongoing = pick
                    log.append(f"accepted {pick['name']} ({pick['points'].strip()})"
                               + (" [target]" if pick["name"] in targets else ""))
                else:
                    _trail(img, "accept-failed")
                    log.append(f"couldn't accept {pick['name']} (Accept {'found' if hit else 'not found'}, "
                               f"card read {cur['name']!r})")
                break
            if not _free_refresh(bot):
                log.append("nothing doable and no free refresh")
                break
            log.append("free refresh")
            cards = _scan(bot)
    ui.to_town(bot)
    # 4. Work on the ongoing task (fortify / arena tasks are done by their own modules).
    if ongoing and can_do(ongoing["name"]):     # not a task given up today (even if Abandon failed)
        _work(bot, ongoing["name"], ongoing["have"], ongoing["need"], log)
    status = f"{done}/{total} done today" if done is not None else "count unread"
    return "; ".join(log + [status, f"ongoing: {ongoing['name'] if ongoing else 'none'}"])
