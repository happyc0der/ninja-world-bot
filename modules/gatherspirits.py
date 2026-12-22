"""Gather Spirits (Functions -> Occult Techniques -> "Acquire Material"), Keshav 2026-10-21:
the free daily harvests, then spend the spirits on the technique cards.

Gather Spirits deals 8 orbs (an element, Lv.1-10). The centre button reads "Harvest" while
orbs are dealt (free, no dialog: each orb gives 5 x its level of that element's spirit) and
"Reset" once they're harvested (deals 8 new orbs). "Free Resets Today: N" (top right) counts
the free resets left; the first 3 a day are free, then they cost 20, 20, 40, ... gold or
coupons. The game only asks before a paid reset until "don't remind me" is ticked once, so a
dialog can't be the guard: Reset is pressed only on a fresh "Free Resets Today" read >= 1
(two OCR reads that agree; a "0" never OCRs, so an unread count means none left), the bot's
own resets stay <= 3 a day, the count must drop by one after each reset, and the top bar's
gold and coupon digits must not change (if they do, the module stops for good). Harvest vs
Reset is told by the label and the orbs together (orbs on the ring = Harvest).
Daily: Harvest, Reset, Harvest, ... until no free reset is left: up to 4 harvests a day.
The window reopens in the view it was closed in ("Acquire Material" / "Go to Practice" switch).
Tested live 2026-10-21: Harvest, Reset 2->1, Harvest, Reset 1->0, Harvest, then Activate
(Fire 155 -> 55); gold and coupons unchanged.

After a run that harvested, Occult Techniques' cards: Activate (100 of one spirit) or Practice
(1000). Hovering the button shows its cost ("Activation Cost: Fire Spirit*100"); the click
sends at once, no dialog, and spends only that spirit (game code: TProcessorMysticItem). The
bot presses a card only when that spirit's count covers it.
Server state (10-26): SC_NijiaMystic_InitRet (login) holds the orbs on the ring, FlushTimes (resets
today) and CollectTimes (harvests today); each SC_NijiaMystic_CollectResetRet (err 0) since is one
more reset. ready() skips the day once no free reset is left and the ring is empty (it opened every
2 h before), and a Reset also needs the server's count under 3 (on top of the OCR reads).
Never: Training (100,000 silver on the first click, no dialog), Fine Training (100 gold),
Epic Training (500 gold), a paid Reset; Training is never even hovered.
"""
import json
import os
import re
import time

import numpy as np
from PIL import Image

import ocr
import ui
from bot import server_day

NAME = "gatherspirits"
EVERY = 2 * 60 * 60

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "gatherspirits_state.json")
TRAIL = os.path.join(HERE, "logs", "gatherspirits")

OT_TITLE = (590, 100, 790, 140)          # "Occult Techniques"
ACQUIRE_BOX = (330, 525, 430, 560)       # "Acquire Material"
GS_TITLE = (540, 70, 720, 108)           # "Gather Spirits"
GOTO_BOX = (730, 505, 920, 540)          # "Go to Practice": back to Occult Techniques
CENTRE = (683, 310)
CENTRE_BOX = (600, 280, 770, 340)        # "Harvest" while orbs are dealt, else "Reset"
ORB_LABELS = [(657, 209), (766, 229), (566, 270), (823, 317), (546, 375), (811, 421), (605, 466), (717, 479)]
RESETS_BOX = (780, 132, 930, 155)        # "Free Resets Today  N"
GOLD_DIGITS = (176, 11, 240, 28)         # top bar
COUPON_DIGITS = (270, 11, 332, 28)
FREE_RESETS = 3                          # the reset cost list starts 0, 0, 0, 20, 20, 40, ...
NEUTRAL = (1230, 630)
NEVER = ("training", "spend", "gold", "coupon", "vip", "recharge", "buy")

SPIRITS = ["Universe", "Fire", "Wind", "Water", "Metal", "Shadow", "Earth", "Thunder", "Wood"]
# TOccultEffect ConsumeOccultPoint cost curve (docs/occult.md:58-87, identical across all 8 techniques)
COST_BY_LV = {
    0: 100, 1: 1000, 2: 1000, 3: 2000, 4: 4000,
    **{lv: (lv - 2) * 2000 for lv in range(5, 20)},
    **{lv: 36000 for lv in range(20, 30)},
}
OT_ROWS = [199, 237, 272, 309, 345, 381, 418, 453, 490]   # the spirit list in Occult Techniques
CARD_XS = [771, 848, 923, 999]
CARD_YS = [436, 552]                     # Activate / Practice buttons; the cost sits 21 px above
TIP_BOX = (440, 60, 1259, 650)          # the cost tip shows near the cursor, or where it last was


def load():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "harvests": 0, "resets": 0, "done": False, "paid_stopped": st.get("paid_stopped")}
    return st


def save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


def _changed(a, b, box):
    x = np.asarray(a.convert("L").crop(box)).astype(int)
    y = np.asarray(b.convert("L").crop(box)).astype(int)
    return int((np.abs(x - y) > 35).sum())


def _spent(before, after, before_w=None):
    import statehook
    after_w = statehook.wallet()
    if before_w and after_w and before_w.get("gold") is not None and after_w.get("gold") is not None:
        if after_w["gold"] < before_w["gold"]:
            return True
        if before_w.get("coupons") is not None and after_w.get("coupons") is not None:
            return after_w["coupons"] < before_w["coupons"]
        return False
    return _changed(before, after, GOLD_DIGITS) > 6 or _changed(before, after, COUPON_DIGITS) > 6


def _view(bot):
    """Which view of the Occult Techniques window shows: "ot", "gather" or None."""
    bot.g.move(*NEUTRAL)
    time.sleep(0.5)
    img = bot.shot()
    if "occult" in ocr.read(img, OT_TITLE).lower():
        return "ot"
    if "gather" in ocr.read(img, GS_TITLE).lower():
        return "gather"
    return None


def _open(bot, view):
    """The Occult Techniques window in `view` ("ot" / "gather"). It reopens in the view it was
    closed in; "Acquire Material" and "Go to Practice" switch views (navigation only)."""
    if not ui.open_function(bot, "Occult Techniques"):
        return False
    time.sleep(1.5)
    now = _view(bot)
    if now and now != view:
        box, word = (ACQUIRE_BOX, "Acquire Material") if view == "gather" else (GOTO_BOX, "Go to Practice")
        hit = ui.find_text(bot.shot(), box, word)
        if not hit:
            return False
        bot.g.click(*hit)
        time.sleep(2.5)
        now = _view(bot)
    return now == view


def orbs(img):
    """How many of the 8 orb slots hold an orb (they're hidden once harvested). An orb is bright
    (142-1117 px of value > 200 above its label on 2026-10-21 shots); the bare ring has none.
    Their "Lv.N" labels OCR only 3-6 times in 8."""
    v = np.asarray(img.convert("HSV"))[..., 2]
    return sum(int((v[y - 45:y - 10, x - 18:x + 18] > 200).sum()) > 80 for x, y in ORB_LABELS)


def centre(img):
    """("harvest" | "reset", position) of the centre button. Its purple label reads badly
    ("Hayvest", "Ha*vest"), so it's read at four scales, and the orbs must agree: Harvest
    shows with orbs on the ring, Reset with none. Anything else: (None, None)."""
    reads = ["".join(c for c in ocr.read(img, CENTRE_BOX, scale=s).lower() if c.isalpha()) for s in (2, 3, 4, 5)]
    harvest = sum(("vest" in t or "harv" in t) for t in reads)
    reset = sum(("eset" in t or "rese" in t) for t in reads)
    n = orbs(img)
    if harvest and not reset and n >= 6:
        return "harvest", CENTRE
    if reset and not harvest and n == 0:
        return "reset", CENTRE
    return None, None


def free_resets(img):
    """"Free Resets Today: N" as an int, only when reads at two scales agree on 0-3; else None
    (never reset on a doubtful read). The digit alone doesn't OCR at all, and a "0" doesn't
    OCR even in its line (2026-10-21), so 0 comes back as None."""
    vals = set()
    for s in (2, 5):
        m = re.search(r"today\W*([0-9OoD])\s*$", ocr.read(img, RESETS_BOX, scale=s), re.I)
        vals.add(int(m.group(1).translate(str.maketrans("OoD", "000"))) if m else None)
    v = vals.pop() if len(vals) == 1 else None
    return v if v is not None and 0 <= v <= FREE_RESETS else None


def _press(bot, word):
    """Click the centre button only if it reads `word` right now, with no forbidden word
    around it."""
    img = bot.shot()
    kind, pos = centre(img)
    if kind != word.lower():
        return False
    near = ocr.read(img, (pos[0] - 140, pos[1] - 60, pos[0] + 140, pos[1] + 60)).lower()
    if any(w in near for w in NEVER):
        return False
    bot.g.click(*pos)
    return True


def _wait(bot, want, resets=None, timeout=10):
    """Wait until the centre button reads `want` (and, if given, the free resets read `resets`;
    an unreadable count passes for 0)."""
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1)
        bot.g.move(*NEUTRAL)
        img = bot.shot()
        if centre(img)[0] != want:
            continue
        r = free_resets(img)
        if resets is None or r == resets or (resets == 0 and r is None):
            return img
    return None


def gather(bot, st, log):
    """Harvest / free Reset until no free reset is left. True when today's routine is finished."""
    for _ in range(2 * FREE_RESETS + 3):
        img = bot.shot()
        kind, _pos = centre(img)
        if kind == "harvest":
            if not _press(bot, "Harvest"):
                log.append("Harvest not confirmed on screen")
                return False
            if not _wait(bot, "reset"):
                _trail(bot.shot(), "harvest-unconfirmed")
                log.append("no Reset after Harvest")
                return False
            st["harvests"] += 1
            save(st)
            continue
        if kind != "reset":
            _trail(img, "centre-unread")
            log.append("centre button unread")
            return False
        n = None
        for _ in range(3):
            n = free_resets(img)
            if n is not None:
                break
            time.sleep(1)
            img = bot.shot()
        if n is None:                    # "0" (it never OCRs), or a bad read: no reset either way
            log.append("no free reset left")
            return True
        srv = server_counts()
        if n < 1 or st["resets"] >= FREE_RESETS or (srv and srv[0] >= FREE_RESETS):
            log.append("no free reset left")
            return True
        import statehook
        before, before_w = img, statehook.wallet()
        if not _press(bot, "Reset"):
            log.append("Reset not confirmed on screen")
            return False
        after = _wait(bot, "harvest", resets=n - 1)
        now = after or bot.shot()
        if _spent(before, now, before_w=before_w):
            st["paid_stopped"] = f"gold/coupon digits changed after a reset ({time.strftime('%m-%d %H:%M')})"
            save(st)
            _trail(now, "reset-spent")
            log.append("STOP: gold/coupons changed after Reset")
            return False
        if not after:
            _trail(now, "reset-unconfirmed")
            log.append("Reset didn't deal a new round")
            return False
        st["resets"] += 1
        save(st)
    return False


def _bw(img, box, scale=3, light=150):
    """OCR of light text made black on white (the list's white digits over brown art)."""
    crop = img.crop(box).convert("L")
    big = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    bw = big.point(lambda v: 0 if v >= light else 255).convert("RGB")
    pad = Image.new("RGB", (bw.width + 40, bw.height + 40), "white")
    pad.paste(bw, (20, 20))
    return ocr.read(pad, scale=1)


def _server_spirits(since=None):
    """{spirit: count} from the newest Mystic packet (zero OCR), or None if absent/stale."""
    import state
    import statehook
    cands = []
    for name in ("SC_NijiaMystic_InitRet", "SC_NijiaMystic_EffectRecordRet",
                 "SC_NijiaMystic_CollectRet", "SC_NijiaMystic_UpgradeRet"):
        d = statehook.latest(name, since=since) or (None if since is not None else state.latest(name))
        if d and len(d.get("spirits") or []) == len(SPIRITS):
            cands.append(d)
    if not cands:
        return None
    best = max(cands, key=lambda d: d.get("_t", 0))
    return dict(zip(SPIRITS, best["spirits"]))


def spirits(img):
    """{spirit: count} from Occult Techniques' list ("Fire / Spirit 55"). Any one OCR read
    misses some rows ("Pirt 75", "Thunder", "Y;orK80"), so each row's count is the most common
    number over six reads (the smaller on a tie); rows with no number are left out."""
    out = {}
    for name, y in zip(SPIRITS, OT_ROWS):
        box = (360, y - 9, 416, y + 10)
        reads = [ocr.read(img, (355, y - 9, 416, y + 10), scale=s) for s in (3, 4, 5)]
        reads += [ocr.read(img, (335, y - 18, 416, y + 10), scale=4), _bw(img, box, 3), _bw(img, box, 4)]
        nums = [int(m.group(1).replace("O", "0").replace("o", "0"))
                for t in reads for m in [re.search(r"(\b[Oo]|\d[\dOo]*)\D*$", t)] if m]
        if nums:
            out[name] = min(set(nums), key=lambda v: (-nums.count(v), v))
    return out


def card_tip(bot, x, y):
    """(spirit, cost) from a card button's hover tip "Activation Cost: Fire Spirit*100"."""
    bot.g.move(*NEUTRAL)
    time.sleep(0.6)
    bot.g.move(x, y)
    time.sleep(1.5)
    t = ocr.read(bot.shot(), TIP_BOX)
    m = re.search(r"cost\W*([A-Za-z]+)\s*Spirit\s*[*xX]\s*([0-9Oo]+)", t, re.I)
    if not m or any(w in t[max(0, m.start() - 40):m.end() + 20].lower() for w in ("gold", "coupon", "silver")):
        return None
    name = {"mental": "Metal"}.get(m.group(1).lower(), m.group(1).capitalize())
    return name, int(m.group(2).replace("O", "0").replace("o", "0"))


def practice(bot, log, limit=8):
    """Press Activate / Practice on cards whose spirit is covered. Occult Techniques must be open."""
    done = 0
    for _ in range(limit):
        bot.g.move(*NEUTRAL)
        time.sleep(0.5)
        img = bot.shot()
        have = _server_spirits() or spirits(img)
        if not have:
            _trail(img, "spirits-unread")
            log.append("spirit counts unreadable")
            return done
        pressed = False
        for y in CARD_YS:
            for x in CARD_XS:
                label = "".join(c for c in ocr.read(img, (x - 38, y - 12, x + 38, y + 12)).lower() if c.isalpha())
                label = "activate" if label.startswith("activ") else "practice" if label.startswith("practi") else None
                if not label:
                    continue
                uni = have.get("Universe", 0)
                cost = re.search(r"\d+", ocr.read(img, (x - 8, y - 32, x + 40, y - 11), scale=4))
                max_avail = max((v + (0 if k == "Universe" else uni) for k, v in have.items()), default=0)
                if not cost or int(cost.group()) > max_avail:
                    continue                    # nothing could cover it (incl. Universe): no need to hover
                tip = card_tip(bot, x, y)
                if not tip or tip[0] not in have:
                    continue
                avail = have[tip[0]] + (0 if tip[0] == "Universe" else uni)
                if avail < tip[1]:
                    continue
                before = have[tip[0]]
                t_click = time.time()
                bot.g.click(x, y)
                import statehook
                statehook.wait_for("SC_NijiaMystic_UpgradeRet", t_click, timeout=4)
                time.sleep(0.5)
                bot.g.move(*NEUTRAL)
                time.sleep(0.5)
                after_map = _server_spirits(since=t_click) or spirits(bot.shot())
                after = after_map.get(tip[0])
                after_uni = after_map.get("Universe", 0)
                spent = (before - after) + ((uni - after_uni) if tip[0] != "Universe" else 0) if after is not None else None
                _trail(bot.shot(), f"{label}-{tip[0]}")
                log.append(f"{label} ({tip[0]} {before} -> {after}" + (f", Uni {uni} -> {after_uni}" if after_uni != uni else "") + ")")
                if spent is None or spent != tip[1]:
                    log.append("spirits didn't drop by the cost: stopping")
                    return done + 1
                done += 1
                pressed = True
                break
            if pressed:
                break
        if not pressed:
            return done
    return done


def server_counts():
    """(resets today, orbs on the ring?) from the server, or None without today's InitRet/CollectRecordRet."""
    import state
    import statehook
    since = statehook.day_start()
    init = state.latest("SC_NijiaMystic_InitRet", since=since)
    rec = state.latest("SC_NijiaMystic_CollectRecordRet", since=since)
    base = max([x for x in (init, rec) if x and "resets_today" in x],
               key=lambda x: x.get("_t", 0), default=None)
    if not base:
        return None
    resets = base["resets_today"] + sum(
        1 for _t, _n, d, _p in statehook.messages(base["_t"], {"SC_NijiaMystic_CollectResetRet"}) or []
        if d and not d.get("error"))
    orbs = any(base.get("orbs") or [])
    harvest = state.latest("SC_NijiaMystic_CollectRet", since=base["_t"])
    reset = state.latest("SC_NijiaMystic_CollectResetRet", since=base["_t"])
    if harvest and not harvest.get("error") and (not reset or harvest["_t"] > reset["_t"]):
        orbs = False
    elif reset and not reset.get("error"):
        orbs = any(reset.get("orbs") or [])
    return resets, orbs


def _mystic_state():
    """Return (spirits[0..8], ids[0..7]) reconstructed from newest Init/EffectRecord + UpgradeRet."""
    import state
    import statehook
    init = state.latest("SC_NijiaMystic_InitRet")
    rec = state.latest("SC_NijiaMystic_EffectRecordRet")
    base = max([x for x in (init, rec) if x and x.get("spirits") and x.get("ids")],
               key=lambda x: x.get("_t", 0), default=None)
    if not base:
        return None, None
    spirits = list(base["spirits"])
    ids = list(base["ids"])
    t0 = base.get("_t", 0)
    for _t, _n, d, _p in (statehook.messages(t0, {"SC_NijiaMystic_UpgradeRet"}) or []):
        if not d or d.get("error"):
            continue
        mid = d.get("mystic_id")
        if mid and 1_000_000 <= mid <= 8_999_999:
            idx = mid // 1_000_000 - 1
            if 0 <= idx < len(ids):
                ids[idx] = mid
        if d.get("spirits") and len(d["spirits"]) >= 9:
            spirits = list(d["spirits"])
    if len(spirits) < 9 or len(ids) < 8:
        return None, None
    return spirits, ids


def _affordable_upgrade(spirits, ids, capped_keys=()):
    """Best affordable Occult upgrade (key, cur_id, lv, cost), or None.
    Prefers cards needing 0 Universe Spirit first, then lowest level."""
    if not spirits or not ids or len(spirits) < 9 or len(ids) < 8:
        return None
    uni = spirits[0] or 0
    capped = set(capped_keys or ())
    cands = []
    for k in range(8):
        if k in capped:
            continue
        cur_id = ids[k]
        if not cur_id or cur_id < 1_000_000 or cur_id > 8_999_999:
            continue
        lv = cur_id % 100
        if not (0 <= lv < 20):
            continue
        cost = COST_BY_LV.get(lv)
        if not cost:
            continue
        elem = spirits[k + 1] or 0
        if elem + uni >= cost:
            uni_used = max(0, cost - elem)
            cands.append((uni_used > 0, lv, k, cur_id, cost))
    if not cands:
        return None
    cands.sort()
    _, lv, k, cur_id, cost = cands[0]
    return k, cur_id, lv, cost


def _practice_direct(st, log):
    """100% zero-UI Occult card upgrades via __nwMysticUpgrade (handles Universe Spirit top-up)."""
    import direct, statehook
    done = 0
    capped = set(st.get("capped_keys") or [])
    for _ in range(12):
        spirits, ids = _mystic_state()
        pick = _affordable_upgrade(spirits, ids, capped)
        if not pick:
            break
        k, cur_id, lv, cost = pick
        label = SPIRITS[k + 1]
        elem0, uni0 = spirits[k + 1] or 0, spirits[0] or 0
        bw = statehook.wallet()
        g0 = bw.get("gold") if bw else None
        c0 = bw.get("coupons") if bw else None
        t = time.time()
        rc = direct.call("__nwMysticUpgrade", cur_id)
        if rc != 0:
            log.append(f"{label} Lv.{lv}->{lv + 1}: direct rc={rc}")
            break
        r = statehook.wait_for("SC_NijiaMystic_UpgradeRet", t, timeout=5)
        time.sleep(0.35)
        aw = statehook.wallet()
        g1 = aw.get("gold") if aw else None
        c1 = aw.get("coupons") if aw else None
        if ((g0 is not None and g1 is not None and g1 < g0)
                or (c0 is not None and c1 is not None and c1 < c0)):
            st["paid_stopped"] = f"gold/coupons changed after direct mystic upgrade ({g0}/{c0} -> {g1}/{c1}, {time.strftime('%m-%d %H:%M')})"
            save(st)
            log.append("STOP: gold/coupons changed after mystic upgrade (direct)")
            break
        if not r:
            log.append(f"{label} Lv.{lv}->{lv + 1}: no reply")
            break
        if r.get("error"):
            err = r["error"]
            log.append(f"{label} Lv.{lv}->{lv + 1}: refused ({r.get('error_text') or err})")
            if err in (800, 802):
                capped.add(k)
                st["capped_keys"] = sorted(capped)
                save(st)
                continue
            break
        sp1 = r.get("spirits") or []
        if len(sp1) >= 9:
            elem1, uni1 = sp1[k + 1] or 0, sp1[0] or 0
            spent = (elem0 - elem1) + (uni0 - uni1)
            log.append(f"{label} Lv.{lv}->{lv + 1} (direct, {label} {elem0}->{elem1}"
                       + (f", Uni {uni0}->{uni1}" if uni1 != uni0 else "") + ")")
            if spent != cost:
                st["paid_stopped"] = f"mystic spend {spent} != expected {cost} ({label} Lv.{lv}->{lv + 1}, {time.strftime('%m-%d %H:%M')})"
                save(st)
                log.append(f"STOP: mystic spend {spent} != expected {cost}")
                break
        else:
            log.append(f"{label} Lv.{lv}->{lv + 1} (direct)")
        done += 1
    return done


def ready(bot):
    import direct, statehook
    st = load()
    if st.get("paid_stopped"):
        return False
    if direct.available("__nwMysticUpgrade"):
        spirits, ids = _mystic_state()
        if _affordable_upgrade(spirits, ids, st.get("capped_keys")) is not None:
            return True
    if st["done"]:
        return False
    srv = server_counts()
    if srv is None:
        return statehook.ring_act(27) is not False
    return srv[0] < FREE_RESETS or srv[1]


def _gather_direct(st, log):
    """Zero-UI Gather Spirits harvest & free-reset loop via __nwMysticCollect / __nwMysticReset."""
    import direct, statehook
    finished = False
    if server_counts() is None and direct.available("__nwMysticRecord"):
        tr = time.time()
        if direct.call("__nwMysticRecord") == 0:
            statehook.wait_for("SC_NijiaMystic_CollectRecordRet", tr, timeout=5)
    for _ in range(2 * FREE_RESETS + 3):
        srv = server_counts()
        if srv is not None and srv[1]:
            t = time.time()
            rc = direct.call("__nwMysticCollect")
            if rc == 0:
                r = statehook.wait_for("SC_NijiaMystic_CollectRet", t, timeout=5)
                if r and not r.get("error"):
                    statehook.wait_for("SC_NijiaMystic_EffectRecordRet", t, timeout=1.5)
                    try:
                        import state
                        state.sync()
                    except Exception:
                        pass
                    st["harvests"] += 1
                    save(st)
                    time.sleep(0.25)
                    continue
                log.append(f"direct harvest refused ({r})")
                return False
            if rc != 3:
                log.append(f"direct harvest rc={rc}")
                return False
        if srv is not None and srv[0] >= FREE_RESETS:
            log.append("no free reset left (direct)")
            finished = True
            break
        if st["resets"] >= FREE_RESETS:
            log.append("no free reset left")
            finished = True
            break
        before_w = statehook.wallet()
        g0 = before_w.get("gold") if before_w else None
        c0 = before_w.get("coupons") if before_w else None
        t = time.time()
        rc = direct.call("__nwMysticReset")
        if rc == 5:
            log.append("no free reset left (AS3 guard)")
            finished = True
            break
        if rc == 3:
            # Orbs are present on the ring: harvest them on next pass.
            t_c = time.time()
            if direct.call("__nwMysticCollect") == 0:
                r_c = statehook.wait_for("SC_NijiaMystic_CollectRet", t_c, timeout=5)
                if r_c and not r_c.get("error"):
                    st["harvests"] += 1
                    save(st)
                    continue
            return False
        if rc != 0:
            log.append(f"direct reset rc={rc}")
            return False
        r = statehook.wait_for("SC_NijiaMystic_CollectResetRet", t, timeout=5)
        time.sleep(0.6)
        after_w = statehook.wallet()
        g1 = after_w.get("gold") if after_w else None
        c1 = after_w.get("coupons") if after_w else None
        if ((g0 is not None and g1 is not None and g1 < g0)
                or (c0 is not None and c1 is not None and c1 < c0)):
            st["paid_stopped"] = f"gold/coupons changed after direct reset ({g0}/{c0} -> {g1}/{c1}, {time.strftime('%m-%d %H:%M')})"
            save(st)
            log.append("STOP: gold/coupons changed after Reset (direct)")
            return False
        if not r or r.get("error"):
            log.append(f"direct reset refused ({r})")
            return False
        st["resets"] += 1
        save(st)
    return finished


def run(bot):
    import direct
    st = load()
    if st.get("paid_stopped"):
        return f"stopped: {st['paid_stopped']}"
    h0, r0 = st["harvests"], st["resets"]
    log = []
    if not st["done"]:
        if direct.available("__nwMysticCollect") and direct.available("__nwMysticReset"):
            finished = _gather_direct(st, log)
        else:
            if not _open(bot, "gather"):
                ui.to_town(bot)
                return "Gather Spirits not found"
            finished = gather(bot, st, log)
            ui.to_town(bot)
        if finished and (st["harvests"] > h0 or st["resets"] > r0):
            st["done"] = True
            save(st)
        log.insert(0, f"{st['harvests'] - h0} harvests, {st['resets'] - r0} resets")
    if not st.get("paid_stopped"):
        if direct.available("__nwMysticUpgrade"):
            n_up = _practice_direct(st, log)
            if not n_up and st["done"] and h0 == st["harvests"] and r0 == st["resets"]:
                return "; ".join(log) if log else f"done today ({st['harvests']} harvests, {st['resets']} resets)"
        elif st["harvests"] > h0:
            if _open(bot, "ot") and not practice(bot, log):
                log.append("no card affordable")
            ui.to_town(bot)
    return "; ".join(log) or f"done today ({st['harvests']} harvests, {st['resets']} resets)"
