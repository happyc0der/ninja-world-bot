"""S.Ability points (bottom bar "S.Ability" -> "S.Ability Scroll"), main session 10-22: light the
next point whenever the soul (S.Ability) balance covers it.

From docs/sability.md (game code + the tap): lighting needs only soul (and awakened soul from the
Earth map on); the click sends CS_GeneralStar_PointReq with no payload and no dialog, and
SC_GeneralStar_PointRet [error][new star_map] answers (105 = not enough). The next point is the
id after the current star_map in data/sability_points.json. A lit point also raises the Chakra
Practice level cap (its "chakra_cap"), so chakra can then level its stars further.

Mapped 2026-10-22: the window shows the current scroll ("Kou Scroll"); lit points are blue, the
one that can be lit glows white-cyan (290 glow pixels against 110 on a lit point), unlit ones
are grey swirls. The module reads soul / star_map from the tap, opens the window only when the
next point is affordable, clicks the brightest glow and waits for the reply; any dialog that
mentions gold or coupons is cancelled and the module stops for the day.
"""
import json
import os
import time

import numpy as np

import ocr
import statehook
import ui
from bot import server_day

NAME = "sability"
EVERY = 30 * 60

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POINTS = os.path.join(HERE, "data", "sability_points.json")
STATE = os.path.join(HERE, "data", "sability_state.json")
TRAIL = os.path.join(HERE, "logs", "sability")
TITLE_BOX = (500, 72, 680, 106)           # "S.Ability Scroll"
SCROLL = (250, 170, 925, 395)             # the points
DIALOG = (300, 180, 960, 470)
COSTS = ("gold", "coupon", "recharge", "top-up", "top up", "vip")


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


def _points():
    d = json.load(open(POINTS, encoding="utf-8"))
    return d["order"], {int(k): v for k, v in d["points"].items()}


def balance():
    """(soul, awakened soul, star_map) from the tap: the login message, with any later soul
    change and lit point on top. None when the tap isn't live or has no login message."""
    info = statehook.latest("SC_Account_CharInfoNtf")
    if not info:
        return None
    soul, star = info.get("soul"), info.get("star_map")
    awakened = info.get("awakened_soul", 0) or 0
    for t, name, d, _p in statehook.messages(info["_t"], {"SC_Account_CharBaseInfoUpdate",
                                                          "SC_GeneralStar_PointRet"}) or []:
        if not d:
            continue
        if name == "SC_GeneralStar_PointRet" and d.get("star_map"):
            star = d["star_map"]
        if d.get("soul") is not None:
            soul = d["soul"]
    return soul, awakened, star


def next_point(star):
    """Next S.Ability point across all 3 starter professions (1711xxxx / 1712xxxx / 1713xxxx)."""
    order, pts = _points()
    if not order:
        return None, None
    if not star:
        return order[0], pts.get(order[0])
    if 17110000 <= star < 17140000:
        prof = (star // 10000) * 10000
        norm = 17110000 + (star % 10000)
        if norm not in order or order.index(norm) + 1 >= len(order):
            return None, None
        nxt_norm = order[order.index(norm) + 1]
        nxt = prof + (nxt_norm % 10000)
        return nxt, pts.get(nxt_norm)
    if star not in order or order.index(star) + 1 >= len(order):
        return None, None
    nxt = order[order.index(star) + 1]
    return nxt, pts.get(nxt)


def glow(img):
    """Centre of the densest white-cyan glow in the scroll (the point that can be lit), or None."""
    a = np.asarray(img.crop(SCROLL)).astype(int)
    m = ((a[..., 2] > 200) & (a[..., 1] > 200) & (a[..., 2] - a[..., 0] > 15)).astype(int)
    if m.sum() < 120:
        return None
    best, at = 0, None
    for y in range(0, m.shape[0] - 28, 4):
        for x in range(0, m.shape[1] - 28, 4):
            n = int(m[y:y + 28, x:x + 28].sum())
            if n > best:
                best, at = n, (x + 14 + SCROLL[0], y + 14 + SCROLL[1])
    return at if best >= 150 else None


def _cost_dialog(bot, log):
    """Cancel any dialog that talks about gold / coupons (none is expected here)."""
    img = bot.shot()
    text = ocr.read(img, DIALOG).lower()
    if not any(w in text for w in COSTS):
        return False
    _trail(img, "cost-dialog")
    c = ui.find_text(img, DIALOG, "Cancel") or ui.find_text(img, DIALOG, "cancel")
    if c:
        bot.g.click(*c)
        time.sleep(1)
    log.append(f"a cost dialog showed ({text[:60]!r}): cancelled, stopping for today")
    return True


def ready(bot):
    if not statehook.live():
        return False
    bal = balance()
    if not bal:
        return False
    soul, awakened, star = bal
    nxt, p = next_point(star)
    if not nxt or not p:
        return False
    return (soul or 0) >= p.get("soul", 0) and (awakened or 0) >= p.get("awakened_soul", 0)


def _run_direct(soul, awakened, nxt, p):
    """Light points through the client's own point click (statehook nwStarPoint: the empty
    CS_GeneralStar_PointReq; the server lights the next point in order), each confirmed by
    SC_GeneralStar_PointRet naming the expected point, gold/coupons checked after each."""
    import direct
    import lv100
    lit, cap, log = [], None, []
    while nxt and soul >= p["soul"] and awakened >= p.get("awakened_soul", 0):
        before, t = lv100.money(), time.time()
        direct.call("__nwStarPoint")
        r = statehook.wait_for("SC_GeneralStar_PointRet", t, timeout=6)
        if lv100.guard(NAME, before, "an S.Ability point"):
            log.append("STOP: gold/coupons moved")
            break
        if not r or r.get("error") or r.get("star_map") != nxt:
            log.append(f"{p.get('name', nxt)}: {(r or {}).get('error_text') or r or 'no reply'}")
            break
        lit.append(p.get("name", str(nxt)))
        cap, soul = p.get("chakra_cap"), soul - p["soul"]
        nxt, p = next_point(nxt)
    if nxt and p:
        import state
        state.need(NAME, "soul", f"Soul for {p.get('name', nxt)}", soul, p["soul"])
    head = f"lit {', '.join(lit)} (chakra cap now {cap})" if lit else "nothing lit"
    return "; ".join([head] + log)


def run(bot):
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        st = {}
    if st.get("stopped_day") == server_day():
        return "stopped today (a cost dialog showed)"
    b = balance()
    if not b:
        return "tap not live: soul unknown"
    soul, awakened, star = b
    nxt, p = next_point(star)
    if not nxt:
        return f"no next point after {star}"
    if soul < p["soul"] or awakened < p.get("awakened_soul", 0):
        import state
        state.need(NAME, "soul", f"Soul for {p.get('name', nxt)}", soul, p["soul"])
        return f"next {p.get('name', nxt)} needs {p['soul']:,} soul (have {soul:,})"
    import state
    state.clear_need(NAME, "soul")
    import direct
    if direct.available("__nwStarPoint"):
        return _run_direct(soul, awakened, nxt, p)
    if not ui.open_icon(bot, "sability"):
        ui.to_town(bot)
        return "S.Ability not found"
    time.sleep(2)
    log, lit, cap = [], [], None
    for _ in range(5):
        bot.g.move(1250, 645)
        time.sleep(0.5)
        img = bot.shot()
        if "ability" not in ocr.read(img, TITLE_BOX).lower():
            _trail(img, "no-window")
            log.append("S.Ability Scroll didn't open")
            break
        at = glow(img)
        if not at:
            _trail(img, "no-glow")
            log.append(f"no glowing point on this scroll for {p.get('name', nxt)}")
            break
        t = time.time()
        bot.g.click(*at)
        r = statehook.wait_for("SC_GeneralStar_PointRet", t, timeout=6)
        if _cost_dialog(bot, log):
            json.dump({**st, "stopped_day": server_day()}, open(STATE, "w", encoding="utf-8"))
            break
        if not r or r.get("star_map") != nxt:
            _trail(bot.shot(), "not-lit")
            log.append(f"{p.get('name', nxt)}: no confirmation ({r})")
            break
        lit.append(p.get("name", str(nxt)))
        cap = p.get("chakra_cap")
        soul -= p["soul"]
        time.sleep(1.5)
        nxt, p = next_point(nxt)
        if not nxt or soul < p["soul"] or awakened < p.get("awakened_soul", 0):
            break
    ui.to_town(bot)
    head = f"lit {', '.join(lit)} (chakra cap now {cap})" if lit else "nothing lit"
    return "; ".join([head] + log)
