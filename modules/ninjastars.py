"""Top Kages Ninja Stars with Kazekage's Soul (Keshav 10-25: "a Ninja Stars module with Kazekage's
Soul"; docs/shops-plan.md section 2.11; mapped live 10-25: shots/sb-ninjastar.png,
sb-star-kaze*.png).

Each ninja has stars per Kage, bought with that Kage's Soul (Kazekage's: +10 a day from topkages'
free Practice); a star gives that ninja attack/defence/HP/Speed in every battle, refunded when the
ninja is dismissed or advanced. Only the Kazekage line is open (the other Kages aren't beaten).
Costs per star (TSevenHeroLittleStar): 30, 60, 120, 240, 450, 450 souls.
The server says it all: SC_NijiaStar_NijiaStarUpdate (per hero the 10 Kage slots' newest star id,
82300000 + n for Kazekage star n) and SC_NijiaStar_NijiaSoulUpdate (souls; [1] = Kazekage's), both
kept across reloads by state.py. The cheapest next star across the formation first.
Window: Top Kages map -> "NinjaStars"; the formation's cards along the bottom in row order; the
Kazekage node opens a ring with the stars activated so far plus
the next one, at fixed spots (STAR_POS); pressing the next one sends at once (no dialog), confirmed
by SC_NijiaStar_LevelUpRet error 0 and the soul count; gold/coupons checked (lv100.guard:
data/ninjastars_stopped); "Return" back to the map.
Never: "Obtain" (buys souls), "Star Exchange", another Kage's node, Mystical Shadow.
"""
import os
import time

import lv100
import ocr
import statehook
import ui

NAME = "ninjastars"
EVERY = 60 * 60
COST = [30, 60, 120, 240, 450, 450]
KAZE_BASE = 82300000
NINJASTARS_BTN = (70, 346)                  # on the Top Kages map
CARDS = [(439, 515), (531, 515), (623, 515), (715, 515), (807, 515)]
NAME_BOX = (190, 148, 400, 172)             # "Name: Reanimated Madara" after a card click
KAZE_NODE = (398, 312)
STAR_POS = [(357, 337), (357, 287), (399, 264), (440, 288), (440, 336), (399, 360)]   # stars 1-6
RETURN = (403, 388)
TITLE = (530, 10, 730, 42)                  # "Ninja Stars"


STARS = os.path.join(lv100.HERE, "data", "ninjastars_stars.json")


def _stars():
    """{hero: 10 Kage star ids}: the login's full list with every later one-hero update applied
    (after a star the server pushes only that ninja's row), kept in data/ninjastars_stars.json."""
    import json
    import state
    try:
        merged = {int(k): v for k, v in json.load(open(STARS, encoding="utf-8")).items()}
    except (OSError, ValueError):
        merged = {}
    msgs = [d for _t, _n, d, _p in statehook.messages(0, {"SC_NijiaStar_NijiaStarUpdate"}) or [] if d]
    if not msgs:
        d = state.latest("SC_NijiaStar_NijiaStarUpdate")
        msgs = [d] if d else []
    for d in msgs:
        merged.update(d.get("heroes") or {})
    if merged:
        json.dump(merged, open(STARS, "w", encoding="utf-8"))
    return merged or None


def _souls():
    """(kazekage_soul, colorful_soul) from the newest SC_NijiaStar_NijiaSoulUpdate."""
    import state
    d = statehook.latest("SC_NijiaStar_NijiaSoulUpdate") or state.latest("SC_NijiaStar_NijiaSoulUpdate") or {}
    souls = d.get("souls")
    if not souls or len(souls) < 2:
        return None, None
    return (souls[1] or 0), (souls[0] or 0)


def _plan():
    """[(cost, hero, star now)] for the formation, cheapest first, and usable soul total
    (Kazekage's Soul + Colorful Soul wildcard)."""
    stars = _stars()
    kaze, colorful = _souls()
    team = statehook.team() or []
    if not stars or kaze is None or not team:
        return None, None
    out = []
    for h in team:
        kz = (stars.get(h["hero"]) or [-1])[0]
        if kz < 0:
            continue                                     # Kazekage line locked for this ninja
        n = kz - KAZE_BASE if kz else 0
        if 0 <= n < len(COST):
            out.append((COST[n], h, n))
    return sorted(out, key=lambda c: (c[0], c[1].get("row") or 0)), kaze + (colorful or 0)


LOOK = os.path.join(lv100.HERE, "data", "ninjastars_look.json")


def _look():
    import json
    try:
        return json.load(open(LOOK, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _looked_today():
    from bot import server_day
    return _look().get("day") == server_day()


def ready(bot):
    """Souls (Kazekage + Colorful wildcard) cover the cheapest next star; or no look yet today:
    the soul count arrives only when the star window opens. Backs off for the day if a click
    attempt using Colorful Souls was refused at the current total."""
    from bot import server_day
    if lv100.stopped(NAME):
        return False
    plan, total = _plan()
    if not plan:
        return False
    kaze, _colorful = _souls()
    cost = plan[0][0]
    if kaze is not None and kaze >= cost:
        return True
    if total is not None and total >= cost:
        lk = _look()
        if lk.get("day") == server_day() and lk.get("refused_total") is not None and total <= lk["refused_total"]:
            return False
        return True
    return not _looked_today()


def _open(bot):
    from modules import topkages
    if not topkages._open(bot):
        return False
    bot.g.click(*NINJASTARS_BTN)
    time.sleep(3)
    return lv100.title(bot.shot(), TITLE, "star")


def _select(bot, hero):
    """Select this ninja's card: the cards run in formation-row order (10-25: Pajeet, Reanimated
    Madara, Warm Hinata, Uzumaki Naruto, Hyuuga Neji = team() rows 0-4). The name label under the
    card is checked when OCR can read it (it often can't); a contradiction stops. The "Name:" panel
    can't be used: it shows only for the first card clicked after the window opens."""
    import difflib
    row = hero.get("row")
    if row is None or not 0 <= row < len(CARDS):
        return False
    x, y = CARDS[row]
    label = "".join(ch for ch in ocr.read(bot.shot(), (x - 46, 536, x + 46, 553), scale=3).lower() if ch.isalpha())
    want = "".join(ch for ch in hero["name"].lower() if ch.isalpha())
    if len(label) >= 5 and not any(difflib.SequenceMatcher(None, want[i:i + len(label)], label).ratio() >= 0.6
                                   for i in range(max(1, len(want) - len(label) + 1))):
        return False
    bot.g.click(x, y)
    time.sleep(1.2)
    return True


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _run_direct():
    import json, direct
    from bot import server_day
    if lv100.stopped(NAME) or not (direct.available("__nwNinjaStarSouls") and direct.available("__nwNinjaStarList") and direct.available("__nwNinjaStarUp")):
        return None
    t0 = time.time()
    if _ok(direct.call("__nwNinjaStarSouls")):
        statehook.wait_for("SC_NijiaStar_NijiaSoulUpdate", t0, timeout=4)
    t1 = time.time()
    if _ok(direct.call("__nwNinjaStarList")):
        statehook.wait_for("SC_NijiaStar_NijiaStarUpdate", t1, timeout=4)
    plan, souls = _plan()
    if not plan:
        return "no star data from the server (direct)"
    json.dump({"day": server_day()}, open(LOOK, "w", encoding="utf-8"))
    done, log = [], []
    for _ in range(12):
        plan_now, souls = _plan()
        if not plan_now:
            break
        cost, hero, n = plan_now[0]
        if souls is None or souls < cost:
            import state
            state.need(NAME, "kazekage_soul", f"Kazekage's Soul for {hero['name']} star {n + 1}", souls, cost)
            log.append(f"{souls} Kazekage's Soul: the next star ({hero['name']} {n + 1}) needs {cost}")
            break
        next_star = KAZE_BASE + n + 1
        before, t = lv100.money(), time.time()
        rc = direct.call("__nwNinjaStarUp", hero["hero"], next_star)
        if not _ok(rc):
            log.append(f"{hero['name']} star {n + 1}: not sent ({rc})")
            break
        r = statehook.wait_for("SC_NijiaStar_LevelUpRet", t, timeout=5)
        if lv100.guard(NAME, before, "a Ninja Star"):
            log.append("STOP: money moved on a Ninja Star")
            break
        if not r or r.get("error"):
            kaze_now, _col_now = _souls()
            if kaze_now is not None and kaze_now < cost <= souls:
                json.dump({"day": server_day(), "refused_total": souls}, open(LOOK, "w", encoding="utf-8"))
            log.append(f"{hero['name']} Kazekage star {n + 1}: {(r or {}).get('error_text') or r or 'no reply'}")
            break
        done.append(f"{hero['name']} Kazekage star {n + 1} ({cost} souls)")
        t_ref = time.time()
        if _ok(direct.call("__nwNinjaStarSouls")):
            statehook.wait_for("SC_NijiaStar_NijiaSoulUpdate", t_ref, timeout=3)
        if _ok(direct.call("__nwNinjaStarList")):
            statehook.wait_for("SC_NijiaStar_NijiaStarUpdate", t_ref, timeout=3)
    _p, total = _plan()
    kaze_left, col_left = _souls()
    return (", ".join(done) or "no star bought") + f" (direct); souls left {total} (Kazekage {kaze_left}, Colorful {col_left})" + \
        ("; " + "; ".join(log) if log else "")


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/ninjastars_stopped; delete it to resume)"
    res = _run_direct()
    if res is not None:
        return res
    plan, souls = _plan()
    if not plan:
        return "no star data from the server"
    import json
    from bot import server_day
    json.dump({"day": server_day()}, open(LOOK, "w", encoding="utf-8"))
    if not _open(bot):
        ui.to_town(bot)
        return "the Ninja Stars window didn't open"
    time.sleep(1)
    log, done = [], []
    for cost, hero, n in _plan()[0] or plan:            # souls as the window just sent them
        plan_now, souls = _plan()
        if souls is None or souls < cost:
            import state
            state.need(NAME, "kazekage_soul", f"Kazekage's Soul for {hero['name']} star {n + 1}", souls, cost)
            log.append(f"{souls} Kazekage's Soul: the next star ({hero['name']} {n + 1}) needs {cost}")
            break
        if not _select(bot, hero):
            log.append(f"{hero['name']}: card not found")
            continue
        bot.g.move(1150, 620)                            # the name panel covers the node while hovered
        time.sleep(0.6)
        bot.g.click(*KAZE_NODE)
        time.sleep(2)
        before, t = lv100.money(), time.time()
        bot.g.click(*STAR_POS[n])
        r = statehook.wait_for("SC_NijiaStar_LevelUpRet", t, timeout=6)
        time.sleep(1)
        if lv100.guard(NAME, before, "a Ninja Star"):
            log.append("STOP: money moved on a Ninja Star")
            break
        if not r or r.get("error"):
            kaze_now, _col_now = _souls()
            if kaze_now is not None and kaze_now < cost <= souls:
                json.dump({"day": server_day(), "refused_total": souls}, open(LOOK, "w", encoding="utf-8"))
            log.append(f"{hero['name']} Kazekage star {n + 1}: {(r or {}).get('error_text') or r or 'no reply'}")
            bot.g.click(*RETURN)
            time.sleep(1.5)
            break
        done.append(f"{hero['name']} Kazekage star {n + 1} ({cost} souls)")
        bot.g.click(*RETURN)
        time.sleep(1.5)
    ui.to_town(bot)
    _p, total = _plan()
    kaze_left, col_left = _souls()
    return (", ".join(done) or "no star bought") + f"; souls left {total} (Kazekage {kaze_left}, Colorful {col_left})" + \
        ("; " + "; ".join(log) if log else "")
