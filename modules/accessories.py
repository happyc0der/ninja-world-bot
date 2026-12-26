"""Accessory enhance (Keshav 2026-10-22, via the main session): raise the fielded ninjas'
accessories with the Spar and gems in the bag, never gold.

Where (mapped live 2026-10-22): Team -> Accessories tab -> the green arrow on an accessory
(TProcessorWindowHeros.SlotsAdvancedEquipOnClick, TYPE_Additional_Accessory) opens a window
titled "Fortify" with the tabs Accessories Fortify / Accessories Forge / Transfer Materials:
the ninjas on the left (Pajeet ... Iruka, Bag), the selected ninja's 8 accessories in the middle
(6 shown, the list scrolls), the selected piece's level, Current / Upgrade Attribute, its
materials and one "Fortify" button. That button is the normal enhance (CS_Accessory_Intensity_Req
mode 2): no dialog, materials only. Gold exists only behind an "Adv" button that VIP0 doesn't
show (its dialog: "It costs %2 Gold to refill the remaining materials ... Do you want to spend
%4 Gold to enhance %5?"); any dialog that mentions gold is cancelled and the run stops.

What to press comes from accplan.py: each press costs Spar plus one gem of the piece's slot
series (the bag has only a few gem kinds). Character by character (Keshav 10-28: "upgrade them
character by character"): the formation in the game's list order (Pajeet, then quality and level),
each ninja's pieces taking every gem they can use before the next ninja's; among one ninja's pieces
the stat gained, weighted by the ninja's role (jadeplan), per gem decides. Only while the bag holds
every material (Lava, which can stand in for a gem, is never counted). Cap: the main character's
level and 100.
No level transfer exists between pieces (checked 10-29 in the client): the window's Accessories
Forge upgrades a piece in place to the next series of the same level, keeping its +N (Sand -> Flame
Lv.40, Mist -> Demon Lv.60, Violet -> Snow Lv.80, Shadow -> Frost Lv.100; TEquipUpgrade: Spar plus
40-140 of that series' gem), but it gives 6-10 main stat per gem against 17-29 for an enhance press
from the same gems (Crusade's ~15 a day), so the bot enhances; Transfer Materials only exchanges
materials (TOrnamentIngredientExchange).
Each press is confirmed on the tap: the server's reply (SC_Accessory_Intensity_Req, u32 0 = done),
the bag's Spar count dropping and that very piece's level rising by one (so a wrong row is
caught at its first press); gold and coupons are checked after every press.
Before enhancing, better pieces are worn (Keshav 10-28: "update the accessories that the
characters equip and automate it"): accplan.swaps() compares every bag accessory with the worn one
of its slot by main stat (base from TBaseEquip + its enhance bonus), weighted by each ninja's stat
weights, and mounts it through the client's own hero mount (statehook __nwMount, as S.Wpn swaps
do), each confirmed by SC_Heros_Mount; the replaced piece can move on to a weaker slot elsewhere.
A heavily enhanced lower-tier piece stays when it's still worth more.
Never: the Accessories Forge / Transfer Materials tabs, any "Adv" button.
"""
import os
import re
import struct
import time

import accplan
import ocr
import statehook
import ui
from modules import jades

NAME = "accessories"
EVERY = 60 * 60
MAX_PRESSES = 40              # per run, so the game is never held for long
DRY = False                   # True: open the window and select each planned piece, press nothing

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIL = os.path.join(HERE, "logs", "accessories")
TEAM_TITLE = (560, 50, 750, 90)
ACC_TAB, FIRST_ARROW = (512, 96), (428, 191)
TAB_LABEL = (380, 145, 690, 175)                   # "Accessories Fortify | Accessories Forge | Transfer Materials"
HERO_X, HERO_Y0, HERO_DY, HERO_ROWS = 320, 198, 32.2, 9
PIECE_X, PIECE_Y0, PIECE_DY, PIECE_ROWS = 500, 210, 58, 6
LIST_DOWN, LIST_UP = (580, 521), (580, 186)        # the middle list's scroll arrows
LEVEL_TEXTS = (430, 180, 570, 530)                 # the "Fortify Level: N" lines
FORTIFY_BTN = (800, 499)
DIALOG = (300, 180, 960, 470)
COSTS = ("gold", "coupon", "recharge", "top-up", "top up", "vip")
SPAR = accplan.SPAR


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


class Stop(Exception):
    pass


def ready(bot):
    if not statehook.live():
        return False
    if swap_plan():
        return True
    ps, lv = pieces()
    if not ps or not lv:
        return False
    have = jades.bag_templates() or {}
    return bool(accplan.plan(ps, have, lv))


def pieces():
    """(worn accessories of the fielded ninjas with their role weights, main level), from the tap."""
    st = jades.state()                            # the fielded ninjas only, with their weights
    eq = statehook.equipment()
    info = statehook.latest("SC_Account_CharInfoNtf")
    if not st or not eq or not info:
        return None, None
    heroes = st[0]
    out = []
    for hid, h in eq.items():
        if hid not in heroes:
            continue
        w = heroes[hid]["weights"]
        # only pieces the Fortify list shows: those in the enhance table. A worn Crimson piece
        # (quality 7, not in it) put a 0 into Pajeet's level list, so no row matched (11-05..11-08)
        acc = [it for it in h["items"] if it["kind"] == "accessory" and it["template"] in accplan.table()]
        for row, it in enumerate(acc):
            out.append({"hero": hid, "ninja": h["name"], "uid": tuple(it["uid"]), "template": it["template"],
                        "name": it["name"], "level": it["level"], "row": row, "weights": w})
    return out, info.get("level")


def _currency():
    """(gold, coupons) now: the login's numbers with every later change applied."""
    info = statehook.latest("SC_Account_CharInfoNtf") or {}
    gold, coupons = info.get("gold"), info.get("coupons")
    for _t, _n, d, _p in statehook.messages(info.get("_t", 0), {"SC_Account_CharBaseInfoUpdate"}) or []:
        if d and d.get("gold") is not None:
            gold = d["gold"]
        if d and d.get("coupons") is not None:
            coupons = d["coupons"]
    return gold, coupons


def _window_up(bot):
    t = ocr.read(bot.shot(), TAB_LABEL).lower()
    return sum(w in t for w in ("accessor", "forge", "transfer", "material")) >= 2


def _need_window(bot):
    if not _window_up(bot):
        _trail(bot.shot(), "window-gone")
        raise Stop("the Accessory window is gone")


def open_window(bot):
    """Team -> Accessories tab -> the arrow on the main character's first accessory."""
    if not ui.to_town(bot) or not ui.find_icon(bot.shot(), "functions"):
        return False                              # not the real town (an event scene)
    if not ui.open_icon(bot, "team"):
        return False
    time.sleep(2)
    for xy in (ACC_TAB, FIRST_ARROW):
        if "team" not in ocr.read(bot.shot(), TEAM_TITLE).lower():
            return False
        bot.g.click(*xy)
        time.sleep(2)
    for _ in range(5):
        if _window_up(bot):
            return True
        time.sleep(1)
    return False


def _levels(bot):
    """{visible row: level} from the "Fortify Level: N" lines (row = position in the list; a
    highlighted row's line sometimes isn't read, so rows can be missing)."""
    out = {}
    for t, (x1, y1, x2, y2) in ocr.groups(bot.shot(), LEVEL_TEXTS):
        m = re.search(r"level\W*([0-9oOlIi]{1,3})", t, re.I)       # "Fortify Level: O" = 0
        if m and m.group(1).translate(jades.DIGITS).isdigit():
            row = round(((y1 + y2) / 2 - (PIECE_Y0 + 12)) / PIECE_DY)
            if 0 <= row < PIECE_ROWS:
                out[row] = int(m.group(1).translate(jades.DIGITS))
    return out


def _levels_are(bot, want, tries=3):
    """True once the visible rows agree with `want` (levels top to bottom): every row read
    matches, and at least 4 of 6 (or all, for a shorter list) were read."""
    need = min(4, len(want))
    for _ in range(tries):
        got = _levels(bot)
        if len(got) >= need and all(r < len(want) and want[r] == lv for r, lv in got.items()):
            return True
        time.sleep(0.6)
    return False


def _scroll(bot, down):
    for _ in range(4):
        bot.g.click(*(LIST_DOWN if down else LIST_UP))
        time.sleep(0.35)


def select(bot, piece, mine, others, rows):
    """Select the piece's ninja and then the piece. A ninja row counts when the accessory
    levels it lists are that ninja's on the tap. Names OCR badly here ("Pajeet" read as
    "!..jeev,", purple ones not at all), so a name only decides between fielded ninjas whose
    levels look the same (`others`: their level lists). `rows` caches {ninja: row}. Rows 7-8
    need the list scrolled; the first press is checked on the tap anyway (that piece's level)."""
    want = jades._norm(piece["ninja"])
    levels = [p["level"] for p in mine]
    twin = any(o[:PIECE_ROWS] == levels[:PIECE_ROWS] for o in others)
    taken = {r for n, r in rows.items() if n not in (want, "_selected")}
    guess = jades.roster_row(piece["ninja"])
    first = [rows[want]] if want in rows else ([guess] if guess is not None and guess < HERO_ROWS else [])
    order = first + [i for i in range(HERO_ROWS) if i not in first and i not in taken]
    for i in order:
        _need_window(bot)
        y = round(HERO_Y0 + HERO_DY * i)
        if i != rows.get("_selected"):
            bot.g.click(HERO_X, y)
            time.sleep(1.0)
        _scroll(bot, down=False)
        img = bot.shot()
        if not _levels_are(bot, levels[:PIECE_ROWS]):
            continue
        got = jades._norm(ocr.read(img, (HERO_X - 55, y - 13, HERO_X + 55, y + 13)))
        # The roster row is the server's own answer (THeros.SortOnField: main hero, formation,
        # quality, level, id - the same order this list shows), so it settles a tie between
        # ninjas whose levels look the same without asking OCR: on 10-24 Neji's label read
        # "hyuubtinfjl" and every row was rejected, so the run enhanced nothing.
        if twin and i != guess and not jades._same(got, want):
            continue
        rows[want] = rows["_selected"] = i
        break
    else:
        _trail(bot.shot(), "no-ninja")
        raise Stop(f"{piece['ninja']}: no row lists levels {levels[:PIECE_ROWS]}")
    first = 0 if piece["row"] < PIECE_ROWS else len(levels) - PIECE_ROWS
    if first:
        _scroll(bot, down=True)
        if not _levels_are(bot, levels[first:first + PIECE_ROWS]):
            _trail(bot.shot(), "scroll")
            raise Stop(f"{piece['ninja']}: scrolled rows show {sorted(_levels(bot).items())}, expected {levels[first:]}")
    _need_window(bot)
    bot.g.click(PIECE_X, PIECE_Y0 + PIECE_DY * (piece["row"] - first))
    time.sleep(1.0)


def _level_now(piece):
    """The piece's level on the tap now (equipment() applies SC_Backpack_InventoryNtf by uid)."""
    eq = statehook.equipment() or {}
    for it in eq.get(piece["hero"], {}).get("items", []):
        if tuple(it["uid"]) == piece["uid"]:
            return it["level"]
    return None


def _cost_dialog(bot):
    img = bot.shot()
    text = ocr.read(img, DIALOG).lower()
    if not any(w in text for w in COSTS):
        return False
    _trail(img, "cost-dialog")
    c = ui.find_text(img, DIALOG, "Cancel") or ui.find_text(img, DIALOG, "cancel")
    if c:
        bot.g.click(*c)
        time.sleep(1)
    return True


def press(bot, piece, cost):
    """One Fortify press on the selected piece, confirmed by the reply and the Spar count."""
    if DRY:
        return
    spar0 = (jades.bag_templates() or {}).get(SPAR, 0)
    _need_window(bot)
    t = time.time()
    bot.g.click(*FORTIFY_BTN)
    r = statehook.wait_for("SC_Accessory_Intensity_Req", t, timeout=5)
    if _cost_dialog(bot):
        raise Stop("a dialog asked for gold / coupons: cancelled")
    code = 0 if (r and r.get("done") is True) else (
        struct.unpack(">I", r["_raw"][:4])[0] if r and len(r.get("_raw", b"")) >= 4 else (r.get("error") if r else None))
    if r is None:
        # No packet at all: the button was dead. The window lists each material as n/needed and
        # greys the button at 0 (10-25: Demon Gold 0/1 - it was in the temporary bag, which the
        # window does not count). bag_templates() now reads the main bag, so the plan should not
        # pick such a press again; this keeps the log honest if the bag changed in between.
        _trail(bot.shot(), "no-reply")
        raise Stop(f"{piece['ninja']} {piece['name']} Lv.{piece['level']}: no reply to Fortify "
                   f"(the button was disabled - a material is missing from the main bag)")
    if code != 0:
        _trail(bot.shot(), f"result-{code}")
        raise Stop(f"{piece['ninja']} {piece['name']} Lv.{piece['level']}: server answered {code}")
    for _ in range(15):
        if ((jades.bag_templates() or {}).get(SPAR, 0) == spar0 - cost.get(SPAR, 0)
                and _level_now(piece) == piece["level"] + 1):
            break
        time.sleep(0.3)
    else:
        _trail(bot.shot(), "not-confirmed")
        raise Stop(f"{piece['ninja']} {piece['name']}: the tap doesn't show Lv.{piece['level'] + 1} "
                   f"(now {_level_now(piece)}) with the Spar spent")
    piece["level"] += 1


def _mine_others(ps, p):
    """(this ninja's pieces, other fielded ninjas' level lists) for select()."""
    mine = [q for q in ps if q["hero"] == p["hero"]]
    others = {}
    for q in ps:
        if q["hero"] != p["hero"]:
            others.setdefault(q["hero"], []).append(q["level"])
    return mine, list(others.values())


def swap_plan():
    """accplan.swaps() for the fielded ninjas from the server's gear and bag, or None without them."""
    st, eq, team = jades.state(), statehook.equipment(), {h["hero"]: h for h in statehook.team() or []}
    bag, items = statehook.bag(), statehook.items()
    if not st or not eq or not team or bag is None:
        return None
    heroes = {hid: {"level": team[hid]["level"], "weights": v["weights"], "name": team[hid]["name"]}
              for hid, v in st[0].items() if hid in team}
    worn = {}
    for hid in heroes:
        for it in (eq.get(hid) or {}).get("items", []):
            if it["kind"] == "accessory" and it["template"] in items:
                worn[(hid, items[it["template"]]["minor"])] = {"uid": tuple(it["uid"]), "template": it["template"],
                                                                "level": it["level"], "name": it["name"]}
    spare = [{"uid": tuple(it["uid"]), "template": it["template"], "level": it.get("level") or 0,
              "name": it.get("name")} for it in bag.values()
             if it.get("category") == "accessory" and not it.get("temporary")]
    return [(heroes[h], h, s, c) for h, s, c in accplan.swaps(worn, spare, heroes)]


def _swap(log):
    """Mount the planned pieces (client's own hero mount), each confirmed; True if any moved."""
    import direct
    if not direct.available("__nwMount"):
        return False
    moved = False
    for h, hero, new, old in swap_plan() or []:
        it = (statehook.bag() or {}).get(new["uid"])
        if not it or it.get("category") != "accessory" or it.get("temporary"):
            break                                          # the plan is stale: next run
        gold0, t = _currency(), time.time()
        direct.call("__nwMount", None, hero, new["uid"][0], new["uid"][1])
        r = statehook.wait_for("SC_Heros_Mount", t, timeout=5)
        time.sleep(0.6)
        cur_m = _currency()
        if any(b is not None and a is not None and a < b for b, a in zip(gold0, cur_m)):
            raise Stop("gold/coupons dropped on an accessory mount")
        if not r or r.get("error") or r.get("hero") != hero or tuple(r.get("uid", ())) != new["uid"]:
            log.append(f"{h['name']}: {new['name']} not confirmed ({r}): stopped")
            break
        moved = True
        log.append(f"{h['name']}: {old['name'] + ' +' + str(old['level']) if old else 'empty'} -> "
                   f"{new['name']} +{new['level']}")
        time.sleep(1)
    return moved


STOPPED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "accessories_stopped")


def _press_direct(piece, cost):
    """Zero-UI accessory enhance via __nwAccessoryEnhance (mode=2 gem/spar hardcoded in AS3)."""
    import direct
    spar0 = (jades.bag_templates() or {}).get(SPAR, 0)
    t = time.time()
    rc = direct.call("__nwAccessoryEnhance", piece["uid"][0], piece["uid"][1])
    if rc != 0:
        raise Stop(f"{piece['ninja']} {piece['name']} Lv.{piece['level']}: direct send failed ({rc})")
    r = statehook.wait_for("SC_Accessory_Intensity_Req", t, timeout=5)
    if r is None:
        raise Stop(f"{piece['ninja']} {piece['name']} Lv.{piece['level']}: no reply to direct enhance")
    code = 0 if (r and r.get("done") is True) else (
        struct.unpack(">I", r["_raw"][:4])[0] if r and len(r.get("_raw", b"")) >= 4 else (r.get("error") if r else None))
    if code != 0:
        raise Stop(f"{piece['ninja']} {piece['name']} Lv.{piece['level']}: server answered {code}")
    for _ in range(15):
        if ((jades.bag_templates() or {}).get(SPAR, 0) == spar0 - cost.get(SPAR, 0)
                and _level_now(piece) == piece["level"] + 1):
            break
        time.sleep(0.2)
    else:
        raise Stop(f"{piece['ninja']} {piece['name']}: the tap doesn't show Lv.{piece['level'] + 1} "
                   f"(now {_level_now(piece)}) with the Spar spent")
    piece["level"] += 1


def run(bot):
    import direct
    if not statehook.live():
        return "tap not live"
    if os.path.exists(STOPPED):
        return "stopped (data/accessories_stopped: gold/coupons moved on a mount; delete it to resume)"
    swaps = []
    try:
        _swap(swaps)
    except Stop as e:
        with open(STOPPED, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(e))
        import notify
        notify.send("Ninja World bot", f"accessories stopped: {e}", key="accessories-stop", every=0)
        return f"STOP: {e}"
    ps, main_level = pieces()
    if not ps:
        return "formation not confirmed (no login data, or it changed since): nothing done"
    bag = jades.bag_templates() or {}
    order = [h["hero"] for h in statehook.team() or []]     # the game's list order: Pajeet first
    todo = accplan.plan(ps, bag, min(main_level or 0, 100), limit=MAX_PRESSES, order=order)
    if not todo:
        return "; ".join(swaps + ["nothing affordable to enhance (gems / Spar)"])
    gold0 = _currency()
    if not DRY and direct.available("__nwAccessoryEnhance"):
        import lv100
        done, log = {}, []
        money0 = lv100.money()
        try:
            for p, level in todo:
                if p["level"] != level:
                    raise Stop(f"{p['name']}: level {p['level']}, planned from {level}")
                _press_direct(p, accplan.press_cost(p["template"], level))
                done[(p["ninja"], p["name"], p["row"])] = done.get((p["ninja"], p["name"], p["row"]), 0) + 1
                prob = lv100.guard(NAME, money0, f"direct accessory enhance {p['name']}")
                if prob:
                    raise Stop(prob)
        except Stop as e:
            log.append(f"stopped: {e}")
        head = ", ".join(f"{n} {a} +{k}" for (n, a, _r), k in done.items()) or "no press"
        return "; ".join(swaps + [f"enhanced {head} (direct)"] + log)
    if not open_window(bot):
        _trail(bot.shot(), "no-window")
        ui.to_town(bot)
        return "the Accessory window didn't open"
    done, rows, log = {}, {}, []
    try:
        current = None
        for p, level in todo:
            if p["level"] != level and not DRY:
                raise Stop(f"{p['name']}: level {p['level']}, planned from {level}")
            if current is not p and not DRY:
                select(bot, p, *_mine_others(ps, p), rows=rows)
                current = p
            if DRY:                               # navigation only: each planned piece once
                if (p["ninja"], p["name"], p["row"]) not in done:
                    select(bot, p, *_mine_others(ps, p), rows=rows)
                done[(p["ninja"], p["name"], p["row"])] = 0
                continue
            press(bot, p, accplan.press_cost(p["template"], level))
            done[(p["ninja"], p["name"], p["row"])] = done.get((p["ninja"], p["name"], p["row"]), 0) + 1
            cur_m = _currency()
            if any(b is not None and a is not None and a < b for b, a in zip(gold0, cur_m)):
                raise Stop(f"gold / coupons dropped {gold0} -> {cur_m}: stopped")
    except Stop as e:
        log.append(f"stopped: {e}")
    ui.to_town(bot)
    head = ", ".join(f"{n} {a} +{k}" for (n, a, _r), k in done.items()) or "no press"
    return "; ".join(swaps + [f"enhanced {head}"] + log)
