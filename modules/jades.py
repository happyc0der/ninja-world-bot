"""Jades (Keshav 2026-10-22, via the main session): open jade boxes, then put every jade where it
helps most, one ninja at a time.

Where (mapped live 2026-10-22): Upgrade -> Ninja Training -> Become Stronger -> page 2 ->
"Inlay Jade" opens the "Jade" window (TProcessorJade): Inlay / Synth tabs, the ninjas on the left
(Pajeet, Reanimated Madara, Warm Hinata, Uzumaki Naruto, Hyuuga Neji, Hinata, Kiba, Iruka, Bag),
the selected ninja's worn gear in the middle, the selected piece's 8 sockets top right (open ones
empty or holding a jade, the rest locked) and the bag's jades below (12 a page, Level / Type
filters). The ninja's name and the game's "Recommended:" attributes sit above the sockets.
Clicking a bag jade inlays it into the selected piece at once (CS_JadeEquipMount, reply
SC_JadeEquipMount 0); clicking a socketed jade takes it out (CS_JadeEquipUnMount). Since 10-29
both go straight through the window's own senders when the game load has them (statehook
nwJadeOn / nwJadeOff, with the window open): no ninja/piece selection, paging or tooltip reading,
and the clicks below stay as the fallback. Neither costs anything nor shows a dialog, and the window has no gold button except in the King's Jade tabs,
which this module never opens (docs: side-session notes power-jades-treasures.md).

What goes where comes from jadeplan.py: the game's own recommendation per ninja plus the Discord
guide's must-haves, highest jades first, at most one jade per attribute per piece. Synth (2 x Lv.N
-> 1 x Lv.N+1) is not used: it never adds value (2 x Lv.6 Force = 21%, one Lv.7 = 13.5%) and the
fielded ninjas have far more sockets than jades; jades that don't fit are only logged.

Each run:
  1. Jade boxes / packs in the bag (seen on the tap) are opened through the bag (bag.use_item:
     gold dialogs and pick-one boxes are cancelled).
  2. The plan is computed from the tap (statehook.equipment() and the bag); nothing to do -> done.
  3. The layout before any change is saved to data/jades_layout.json (the restore point).
  4. Jades that move to another piece are taken out first, then the bag's jades are read by their
     tooltips, then each ninja gets his planned jades and is checked against the plan on the tap.
  Every click is preceded by a check that the window is still the Jade window; every inlay and
  removal is confirmed by the server's reply and by the worn gear on the tap. If anything fails,
  the ninjas are put back to the saved layout as far as the bag allows, and the module stops.
Never: the Synth tab's OneKey, King's Jade Evolve / Adv. Devour, Smithy socket drilling.
"""
import difflib
import json
import os
import re
import time

import numpy as np

import bagread
import jadeplan
import ocr
import statehook
import ui

NAME = "jades"
EVERY = 30 * 60
HEROES_PER_RUN = 2           # ninjas inlaid per run by clicks, so the game is never held for long
DRY = False                  # True: navigate and check every target by its tooltip, click nothing

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAYOUT = os.path.join(HERE, "data", "jades_layout.json")
TRAIL = os.path.join(HERE, "logs", "jades")

UPGRADE, STRONGER_TAB, CARDS_RIGHT, INLAY_CARD = (40, 200), (356, 214), (947, 357), (553, 350)
TRAINING_TITLE = (530, 140, 730, 190)
UNKNOWN_CARDS = (645, 300, 920, 415)              # the two "?" cards on the carousel's page 2
JADE_TITLE = (590, 75, 750, 110)
HERO_LABEL = (630, 176, 724, 198)                 # the selected ninja's name ("Recommended:" follows at 728)
HERO_X, HERO_Y0, HERO_DY, HERO_ROWS = 352, 184, 32, 9
EQUIP_X, EQUIP_Y0, EQUIP_DY = 530, 185, 58
SOCKETS = [(797 + 59 * (i % 4), 233 + 60 * (i // 4)) for i in range(8)]
GRID = [(676 + 60 * c, 392 + 60 * r) for r in range(2) for c in range(6)]
PAGE_PREV, PAGE_NEXT, PAGE_TEXT = (760, 505), (886, 505), (790, 494, 860, 518)
MAX_PAGES = 6
CONTAINERS = ("jade box", "jade pack", "jade bag", "jade gift bag")
PICK_ONE = {14120769, 14120780, 14121015, 14121033}   # choose-one packs: left for the user


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


class Stop(Exception):
    pass


# ---- the tap: who wears what, and what the bag holds -------------------------------------

def _send_things(payload):
    """SC_Backpack_SendThings (TProcessorBackpack.PerformPacket_SC_SendThings: new stacks):
    [u8][u16 n] x the bag item layout."""
    b = statehook.Buf(payload)
    b.u8()
    return [statehook._item(b) for _ in range(b.u16())]


def _reduce_things(payload):
    """SC_Backpack_ReduceThings (PerformPacket_SC_ReduceThings: stacks deleted by uid):
    [u8][u16 n] x [u32 uid0][u32 uid1]."""
    b = statehook.Buf(payload)
    b.u8()
    return [(b.u32(), b.u32()) for _ in range(b.u16())]


def bag_templates():
    """{template: quantity} in the main bag now: the login's bag with every later change applied
    in order, as the client does: new stacks (SC_Backpack_SendThings), changed stacks
    (SC_Backpack_InventoryNtf, matched by uid; worn gear isn't in the bag) and deleted stacks
    (SC_Backpack_ReduceThings). The temporary bag is left out: the Jade and Accessory windows
    count the main bag only, so a gem or material that sits there cannot be spent (10-25: the
    accessory plan counted 6 Demon Gold from the temporary bag and the Fortify button was dead at
    0/1). None without the tap."""
    if hasattr(statehook, "bag"):                # the same bookkeeping, now in statehook
        b = statehook.bag()
        if b is None:
            return None
        out = {}
        for it in b.values():
            if it.get("temporary"):
                continue
            out[it["template"]] = out.get(it["template"], 0) + it["quantity"]
        return out
    login = statehook.latest("SC_Backpack_LoadBagResult")
    if not login or "items" not in login:
        return None
    by_uid = {it["uid"]: it for it in login["items"]}
    names = {"SC_Backpack_SendThings", "SC_Backpack_InventoryNtf", "SC_Backpack_ReduceThings"}
    for _t, name, d, p in statehook.messages(login["_t"] - 1, names) or []:
        try:
            if name == "SC_Backpack_ReduceThings":
                for uid in _reduce_things(p):
                    by_uid.pop(uid, None)
            elif name == "SC_Backpack_SendThings":
                for it in _send_things(p):
                    by_uid[it["uid"]] = it
            else:
                for it in (d or {}).get("items", []):
                    if it["uid"] in by_uid:
                        by_uid[it["uid"]] = it
        except Exception:
            continue
    out = {}
    for it in by_uid.values():
        out[it["template"]] = out.get(it["template"], 0) + it["quantity"]
    return out


# Messages after which the login's worn gear can't be trusted (equipment() applies jade / fortify
# changes, not whole pieces swapped), and, without statehook.team(), the formation either.
# equip / unequip (SC_Heros_Mount / Dismount) are applied by statehook since 007fba7 (merged 10-25), so
# only a one-key swap or a deleted hero leaves the tap's gear stale until the next login (10-25: every
# makeequip / swpn mount made jades refuse until a reload, with new 6-socket Thunder pieces empty)
GEAR_STALE = {"SC_Heros_OneKeySwap", "SC_Heros_DeleteHero"}
STALE = GEAR_STALE | {"SC_TacticalDeploymentChangePositonRet", "SC_TacticalDeployment_AutoChangeForm"}


def fielded_heroes():
    """{hero id: formation position} of the ninjas in the CURRENT formation (Keshav 10-22: only
    the team gets upgrades, and the team changes), or None when that can't be confirmed: from
    statehook.team() once it exists, else from the login's hero records, refused when a
    formation or gear change has arrived since the login."""
    info = statehook.latest("SC_Account_CharInfoNtf")
    if not info or "hero_list" not in info:
        return None
    team = getattr(statehook, "team", None)
    if team:
        if statehook.messages(info["_t"], GEAR_STALE):
            return None
        t = team()
        return {h["hero"]: h["position"] for h in t} if t else None
    if statehook.messages(info["_t"], STALE):
        return None
    return {h["hero"]: h["position"] for h in info["hero_list"] if h["position"]}


def roster_row(name):
    """The ninja's row in the game's hero lists (statehook.roster(): main, formation, quality,
    level), tried first when looking for its row; None without it."""
    roster = getattr(statehook, "roster", None)
    want = _norm(name)
    for h in (roster() or []) if roster else []:
        if _norm(h.get("name")) == want:
            return h["row"]
    return None


def state():
    """(heroes, pieces) of the fielded ninjas from the tap, for jadeplan; None without it or
    when the formation can't be confirmed."""
    info = statehook.latest("SC_Account_CharInfoNtf")
    eq = statehook.equipment()
    team = fielded_heroes()
    if not info or not eq or not team:
        return None
    prof = {h["hero"]: h["profession"] for h in info.get("hero_list", [])}
    main_id = info.get("hero")
    fielded = [(hid, prof.get(hid), hid == main_id, h["level"]) for hid, h in eq.items() if hid in team]
    carry_ids, fastest = jadeplan.carries(fielded)
    heroes, pieces = {}, []
    for order, (hid, h) in enumerate(eq.items()):
        if hid not in team:
            continue
        heroes[hid] = {"name": h["name"], "order": order,
                       "weights": jadeplan.weights(hid, prof.get(hid), main=(hid == main_id),
                                                   carry_ids=carry_ids, fastest=fastest)}
        gear = [it for it in h["items"] if it["kind"] == "equipment"]
        for row, it in enumerate(gear):
            pieces.append({"hero": hid, "uid": tuple(it["uid"]), "slot": it["slot"], "row": row,
                           "template": it["template"], "name": it["name"], "gems": list(it["gems"]),
                           # the socket count the window shows: the item's drilled-hole field
                           # (6 on the Fire-Forged gear, 4 on blue); statehook's "holes" adds
                           # the base count twice (12 shown as 6 open + 2 locked, 10-22)
                           "sockets": min(8, it.get("extra_holes") or 0)})
    return heroes, pieces


def worn(pieces):
    return {(p["hero"], p["uid"]): list(p["gems"]) for p in pieces}


# ---- the window --------------------------------------------------------------------------

def _jade_up(bot):
    return "jade" in ocr.read(bot.shot(), JADE_TITLE).lower()


def _need_window(bot):
    if not _jade_up(bot):
        _trail(bot.shot(), "window-gone")
        raise Stop("the Jade window is gone")


def open_window(bot):
    """Upgrade -> Ninja Training -> Become Stronger -> page 2 -> Inlay Jade."""
    if not ui.to_town(bot):
        return False
    # ui.to_town also accepts event scenes with the bottom bar (Konoha Conquest, 10-22 20:12):
    # click Upgrade only in the real town, which has the Functions icon in its top bar
    if not ui.find_icon(bot.shot(), "functions"):
        return False
    for _ in range(2):                           # the first click right after a load can miss
        bot.g.click(*UPGRADE)
        for _ in range(5):
            time.sleep(1)
            if "training" in ocr.read(bot.shot(), TRAINING_TITLE).lower():
                break
        else:
            continue
        break
    for step in (STRONGER_TAB, CARDS_RIGHT):
        if "training" not in ocr.read(bot.shot(), TRAINING_TITLE).lower():
            return False
        bot.g.click(*step)
        time.sleep(1.5)
    # page 2 (S-Ninja Recruitment, Inlay Jade, ?, ?) shows two dark "?" cards where page 1 has
    # Summon Upgrade and Bar Recruitment (mean brightness ~23 vs ~72): the same spot on page 1
    # is S.Wpn Upgrade, which can freeze the client, so this is checked by pixels, not by OCR
    img = bot.shot()
    if ("training" not in ocr.read(img, TRAINING_TITLE).lower()
            or np.asarray(img.convert("L").crop(UNKNOWN_CARDS)).mean() > 45):
        return False
    t = time.time()
    bot.g.click(*INLAY_CARD)
    # opening the Jade window makes the client ask for the King's Jade list: its reply on the
    # tap confirms the window without OCR
    if statehook.wait_for("S2C_MASTER_STONE_Get_Info", t, timeout=6) is None and not _jade_up(bot):
        return False
    time.sleep(1.0)
    return True


def _norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def _same(got, want):
    """A name label read by OCR ("Reanimated Mad": long names are cut) against the full name."""
    if not got:
        return False
    n = min(len(got), len(want), 8)
    if n >= 5 and got[:n] == want[:n]:
        return True
    if difflib.SequenceMatcher(None, got, want[:len(got)]).ratio() > 0.8:
        return True
    # OCR keeps the first letters and turns the tail into noise: "Hyuuga Neji" came back as
    # "hyuubtinfjl" in the Fortify window (10-24 02:55), which failed both checks above and made
    # accessories stop every run with "no row lists levels [0, 0, 0, 0, 0, 0]". One wrong letter
    # in the first five is still the name; no other roster name is that close to it.
    head = min(len(got), len(want), 5)
    return head >= 4 and sum(a != b for a, b in zip(got[:head], want[:head])) <= 1


def select_hero(bot, name, rows):
    """Click the ninja's row and check the name label above the sockets. `rows` remembers what
    each clicked row showed ({label read: row}), so a ninja seen once is found at once."""
    want = _norm(name)
    known = [i for got, i in rows.items() if _same(got, want)]
    guess = roster_row(name)
    first = known or ([guess] if guess is not None and guess < HERO_ROWS else [])
    for i in first + [i for i in range(HERO_ROWS) if i not in rows.values() and i not in first]:
        _need_window(bot)
        bot.g.click(HERO_X, HERO_Y0 + HERO_DY * i)
        time.sleep(1.0)
        got = _norm(ocr.read(bot.shot(), HERO_LABEL))
        if got:
            rows[got] = i
        if _same(got, want):
            return
    raise Stop(f"{name}: row not found in the Jade window")


def select_piece(bot, piece):
    _need_window(bot)
    bot.g.click(EQUIP_X, EQUIP_Y0 + EQUIP_DY * piece["row"])
    time.sleep(1.0)


TYPE_WORDS = [("sattack", "S Attack"), ("counter", "Counter"), ("chakra", "Chakra"), ("force", "Force"),
              ("power", "Power"), ("block", "Block"), ("crit", "Crit"), ("agi", "AGI"), ("hit", "Hit"),
              ("dod", "DOD")]
# the shortest unique start of each type, for a name cut at the tooltip's edge ("Lv.8 Fo")
TYPE_PREFIX = [("co", "Counter"), ("ch", "Chakra"), ("cr", "Crit"), ("s", "S Attack"), ("f", "Force"),
               ("p", "Power"), ("b", "Block"), ("a", "AGI"), ("h", "Hit"), ("d", "DOD")]
FURY_WORDS = ["basic", "low", "mid", "high", "mega", "special", "epic", "holy"]     # Fury Lv.4-11
DIGITS = str.maketrans({"o": "0", "O": "0", "l": "1", "I": "1", "i": "1", "B": "8", "S": "5", "s": "5"})


def identify(lines):
    """Jade template from a tooltip's lines (name, "Use Level: N", "Description: ...", ...), or
    None for anything else. The level comes from "Use Level" (the name can be cut off at the
    window's edge: "Lv.7 Crit. Ja"), the type from the start of the name ("L v. 4 Force Jade",
    "Mega Fury Jade"); every level of a type differs by one character, so nothing is fuzzy."""
    if not lines:
        return None
    name = re.sub(r"[^a-z]", "", lines[0].lower())
    lv = None
    for line in lines[1:4]:
        m = re.search(r"use\W*level\W*([0-9oOlIiBSs]{1,2})", line, re.I)
        if m and m.group(1).translate(DIGITS).isdigit():
            lv = int(m.group(1).translate(DIGITS))
            break
    if "fury" in name or name.startswith("souled"):
        return jadeplan.template("Fury", lv) if lv and 1 <= lv <= 12 else None
    if not name.startswith("lv"):
        return None
    if lv is None:
        m = re.search(r"l\s*v\W*([0-9oOlIiBSs]{1,2})", lines[0], re.I)
        lv = int(m.group(1).translate(DIGITS)) if m and m.group(1).translate(DIGITS).isdigit() else None
    m = re.match(r"\s*l\s*v\W*[0-9oOlIiBSs]{1,2}\W*(.*)", lines[0], re.I)
    rest = re.sub(r"[^a-z]", "", m.group(1).lower()) if m else ""
    kind = (next((v for k, v in TYPE_WORDS if rest.startswith(k)), None)
            or next((v for k, v in TYPE_PREFIX if rest.startswith(k)), None))
    if not kind or not lv or not 1 <= lv <= 12:
        return None
    return jadeplan.template(kind, lv)


def _tip_box(before, after, x, y):
    """bagread.tooltip_box, but over the full width: a slot right of x 900 opens its tooltip to
    the right, past bagread's 1050 limit (names were cut to "Lv.8 Fo", 10-22)."""
    a = np.asarray(before.convert("L")).astype(int)
    b = np.asarray(after.convert("L")).astype(int)
    d = np.abs(a - b) > 40
    d[max(0, y - 32):y + 32, max(0, x - 32):x + 32] = False
    keep = np.zeros_like(d)
    keep[max(100, y - 240):y + 240, max(250, x - 380):1259] = True
    d &= keep
    ys, xs = np.nonzero(d)
    if len(xs) < 400:
        return None
    return (int(np.percentile(xs, 1)), int(np.percentile(ys, 1)),
            min(1259, int(np.percentile(xs, 99)) + 4), int(np.percentile(ys, 99)) + 4)


def tooltip(bot, x, y, tries=3):
    """The lines of the tooltip of the slot at (x, y), or None (empty slot / no tooltip). Read
    up to `tries` times: a toast ("Jade split!") or a slow redraw can spoil one read (10-22)."""
    for _ in range(tries):
        bot.g.move(900, 610)
        time.sleep(0.5)
        before = bot.shot()
        bagread.hover(bot, x, y)
        after = bot.shot()
        box = _tip_box(before, after, x, y)
        lines = [t for t, _ in ocr.lines(after, box)] if box else None
        if lines and (identify(lines) or "use level" in " ".join(lines).lower()):
            return lines
        time.sleep(0.8)
    return lines


def jade_at(bot, x, y):
    return identify(tooltip(bot, x, y))


def _page(bot):
    bot.g.move(900, 610)                         # a tooltip left open covers the counter
    time.sleep(0.4)
    m = re.search(r"(\d+)\s*/\s*(\d+)", ocr.read(bot.shot(), PAGE_TEXT))
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def _goto_page(bot, want):
    """Show grid page `want` without reading the page counter (its OCR misses, 10-22): Prev
    as many times as there are pages (Prev on page 1 does nothing), then Next want-1 times.
    The page count comes from the tap's bag."""
    pages = max(1, -(-len(grid()) // len(GRID)))
    if not 1 <= want <= pages:
        return False
    for xy, times in ((PAGE_PREV, pages - 1), (PAGE_NEXT, want - 1)):
        for _ in range(times):
            _need_window(bot)
            bot.g.click(*xy)
            time.sleep(0.5)
    return True


def grid():
    """The bag jades in the window's grid order, from the tap (no OCR): one slot per stack,
    sorted by item id, i.e. by type (Force, AGI, Chakra, Power, Hit, DOD, Crit, Block, S Attack,
    Counter, Fury) then level, as TJadeCommon lists them (checked 10-22: 40 stacks, 4 pages)."""
    have = bag_templates() or {}
    return sorted(t for t, n in have.items() if n > 0 and 14500001 <= t < 14510000)


def _wait_gem(piece, template, present, timeout=8):
    """Once the tap shows `template` in (or out of) the piece: update piece["gems"] from the tap
    and return True; False on timeout."""
    end = time.time() + timeout
    while time.time() < end:
        st = state()
        p = next((q for q in st[1] if q["uid"] == piece["uid"]), None) if st else None
        if p and (template in p["gems"]) == present:
            piece["gems"] = p["gems"]
            return True
        time.sleep(0.4)
    return False


def _direct():
    import direct
    return direct.available("__nwJadeOn") and direct.available("__nwJadeOff")


def _send(name, args, reply, piece, template, present, what):
    """A direct inlay / removal (statehook nwJadeOn / nwJadeOff, the window's own clicks), confirmed
    by the reply (0) and the tap's worn gear."""
    import direct
    t = time.time()
    rc = direct.call(name, *args)
    r = statehook.wait_for(reply, t, timeout=5) if rc == 0 else None
    if rc != 0 or not r or r.get("result") != 0 or not _wait_gem(piece, template, present):
        w = statehook.wallet() or {}
        raise Stop(f"{what} of {statehook.items()[template]['name']} {'into' if present else 'from'} "
                   f"{piece['name']} not confirmed ({name} {rc}, {r}; bag {statehook.bag_held()}/{w.get('bag_capacity')})")
    time.sleep(0.6)


def inlay(bot, piece, template):
    """Put the bag jade `template` into the piece: directly when this game load has the sender (a
    stack of it from the server's bag; no paging or tooltips), else by clicking its grid slot, which
    comes from the tap (grid()); the slot's tooltip must not name another jade (an unreadable one
    is accepted: the server's reply and the worn gear on the tap confirm what went in)."""
    if not DRY and _direct():
        stack = next((it for it in (statehook.bag() or {}).values()
                      if it["template"] == template and not it.get("temporary")), None)
        if stack is None:
            raise Stop(f"{statehook.items()[template]['name']} is not in the bag")
        _send("__nwJadeOn", (piece["hero"], *stack["uid"], *piece["uid"]), "SC_JadeEquipMount",
              piece, template, True, "inlay")
        return
    g = grid()
    if template not in g:
        raise Stop(f"{statehook.items()[template]['name']} is not in the bag")
    i = g.index(template)
    if not _goto_page(bot, i // len(GRID) + 1):
        raise Stop("grid page not reached")
    x, y = GRID[i % len(GRID)]
    seen = jade_at(bot, x, y)
    if seen not in (None, template):
        raise Stop(f"grid slot {i} shows {statehook.items()[seen]['name']}, expected "
                   f"{statehook.items()[template]['name']}")
    if DRY:
        return
    _need_window(bot)
    t = time.time()
    bot.g.click(x, y)
    r = statehook.wait_for("SC_JadeEquipMount", t, timeout=5)
    if not r or r.get("result") != 0 or not _wait_gem(piece, template, True):
        _trail(bot.shot(), "inlay-failed")
        raise Stop(f"inlay of {template} into {piece['name']} not confirmed ({r})")
    time.sleep(1.5)                              # let the "Jade inlaid!" toast pass


def remove(bot, piece, template):
    """Take `template` out of the selected piece by clicking its socket (sockets show the
    piece's jades in the tap's order); the socket is checked by its tooltip first."""
    idx = piece["gems"].index(template)          # sockets show the piece's jades in the tap's order
    if not DRY and _direct():
        _send("__nwJadeOff", (piece["hero"], *piece["uid"], idx), "SC_JadeEquipUnMount",
              piece, template, False, "removal")
        return
    x, y = SOCKETS[idx]
    seen = jade_at(bot, x, y)
    if seen not in (None, template):
        raise Stop(f"socket {idx} of {piece['name']} shows {statehook.items()[seen]['name']}, "
                   f"expected {statehook.items()[template]['name']}")
    if DRY:
        return
    _need_window(bot)
    t = time.time()
    bot.g.click(x, y)
    r = statehook.wait_for("SC_JadeEquipUnMount", t, timeout=5)
    if not r or r.get("result") != 0 or not _wait_gem(piece, template, False):
        _trail(bot.shot(), "remove-failed")
        w = statehook.wallet() or {}
        raise Stop(f"removal of {template} from {piece['name']} not confirmed ({r}; "
                   f"bag {statehook.bag_held()}/{w.get('bag_capacity')})")
    time.sleep(1.5)                              # let the "Jade split!" toast pass


# ---- the run -----------------------------------------------------------------------------

def ready(bot):
    """Only with work (11-24: 28 runs a day of ~26 s each found nothing): a jade box to open, a
    placement worth more than today's, or a Synth the bag itself can pay for. From server data."""
    import lv100
    if not statehook.live():
        return False
    have = bag_templates()
    st = state()
    if have is None or not st:
        return False
    names = statehook.items()
    # only boxes open_boxes would actually try: not refused today, a plain Use (11-28: a Lv.4 Jade
    # Pack refused at 01:36 kept this True all day and 37 runs of ~29 s opened nothing)
    from modules import bag as bagmod
    refused = bagmod._refused()
    lv = (statehook.wallet() or {}).get("level")
    for it in (statehook.bag() or {}).values():
        n = (it.get("name") or "").lower()
        if (it["template"] in PICK_ONE or it.get("temporary") or str(it["template"]) in refused
                or n.startswith("jade pack 2025") or not any(c in n for c in CONTAINERS)):
            continue
        if bagmod._plain_use(it, lv):
            return True
    heroes, pieces = st
    loose = [t for t, n in have.items() for _ in range(n) if jadeplan.jade(t)]
    now = worn(pieces)
    target, left = jadeplan.plan(heroes, pieces, loose + [g for gems in now.values() for g in gems])
    if jadeplan.value(target, heroes) > jadeplan.value(now, heroes) + 0.5:
        return True
    import direct
    if lv100.stopped("jades"):
        return False
    silver = (statehook.wallet() or {}).get("silver") or 0
    if direct.available("__nwPunchHole") and _drill_candidates(heroes, pieces, have.get(SOCKET_JADE, 0), silver, bool(loose)):
        return True
    if not direct.available("__nwJadeCombine"):
        return False
    return bool(_surplus_combines(heroes, pieces, have, target, left))


def _surplus_combines(heroes, pieces, have, target, left):
    """Combine pairs of loose jades in the bag: (1) planner leftovers (`left`), plus (2) when the
    worn layout already ties/beats `target`, any loose pair in the bag whose type cannot fill an
    empty socket on a fielded piece (prevents Lv.5 pairs sitting uncombined in the bag)."""
    now = worn(pieces)
    pairs = {}
    for tpl, n in jadeplan.combines(left):
        k = min(n, have.get(tpl, 0) // 2)
        if k >= 1:
            pairs[tpl] = max(pairs.get(tpl, 0), k)
    if jadeplan.value(target, heroes) <= jadeplan.value(now, heroes) + 0.5:
        open_types = set()
        for p in pieces:
            if len(p["gems"]) < p["sockets"]:
                worn_types = {jadeplan.jade(g)[0] for g in p["gems"] if jadeplan.jade(g)}
                open_types.update(t for t in jadeplan.TYPES if t not in worn_types)
        loose = [t for t, n in have.items() for _ in range(n) if jadeplan.jade(t)]
        for tpl, n in jadeplan.combines(loose):
            j = jadeplan.jade(tpl)
            if not j or j[0] in open_types:
                continue
            k = min(n, have.get(tpl, 0) // 2)
            if k >= 1:
                pairs[tpl] = max(pairs.get(tpl, 0), k)
    return sorted(pairs.items())


def open_boxes(bot, log):
    """Open jade boxes / packs (not the pick-one ones) through the bag window."""
    have = bag_templates() or {}
    names = statehook.items()
    boxes = [t for t, n in have.items() if n > 0 and t not in PICK_ONE
             and any(c in (names.get(t, {}).get("name") or "").lower() for c in CONTAINERS)]
    if not boxes:
        return
    from modules import bag as bagmod
    import direct
    if direct.available("__nwUseItem"):
        # the server's bag list names every stack and its uid: open each box through the bag's own
        # Use (no hovering slot by slot; Keshav 11-16: "checking each item individually instead of
        # using server data"), confirmed by SC_Backpack_UseAppliance and the gold/coupon check
        from modules import useitems
        lv = (statehook.wallet() or {}).get("level")
        refused, state = bagmod._refused(), {}
        opened_any = False
        for it in (statehook.bag() or {}).values():
            if it["template"] not in boxes or it.get("temporary") or str(it["template"]) in refused:
                continue
            if (it.get("name") or "").lower().startswith("jade pack 2025") or not bagmod._plain_use(it, lv):
                continue
            q = min(it["quantity"], 999)
            try:
                r, info = useitems._call(bot, state, "__nwUseItem", (it["uid"][0], it["uid"][1], q))
            except useitems.Stop as e:
                log.append(str(e))
                return
            if not r:
                bagmod._refuse(it["template"], info)
            else:
                opened_any = True
            log.append(f"{it.get('name')} x{q}: {'opened' if r else info}")
        if opened_any:
            time.sleep(1.0)
        if state.get("opened"):
            ui.to_town(bot)
        return
    if not ui.open_icon(bot, "bag"):
        log.append("bag didn't open for the jade boxes")
        return
    time.sleep(1.5)
    for page in (1, 2):
        if page == 2:
            bot.g.click(*bagread.PAGE_NEXT)
            time.sleep(1.2)
        i = 0
        while i < len(bagread.SLOTS):
            x, y = bagread.SLOTS[i]
            name = bagread.item_name(bot, x, y)
            if name is None:
                break
            n = name.lower()
            if any(c in n for c in CONTAINERS) and not n.startswith("jade pack 2025"):
                log.append(f"{name}: {bagmod.use_item(bot, x, y, name)}")
                continue                             # items shift: read this slot again
            i += 1
    ui.to_town(bot)


SOCKET_JADE = 14107001
DIG_COST = {
    50: ([2, 4], [115_000, 230_000]),
    70: ([4, 8], [225_000, 450_000]),
    90: ([6, 12], [627_500, 1_255_000]),
    100: ([8, 16], [872_500, 1_745_000]),
    110: ([10, 20], [1_275_000, 2_550_000]),
    120: ([12, 24], [1_750_000, 3_500_000]),
    1001: ([15, 50, 50, 50, 50, 50], [8_000_000] * 6),
}
_DRILL_REFUSED = {}    # (tuple(uid), cur_sockets) -> timestamp (backoff 1 h on refusal)


def _scheduled_replacements():
    """{(hero_name, slot, target_level)} scheduled to be replaced in makeequip_plan.json."""
    out = set()
    try:
        import config
        plan = json.load(open(config.data_path("makeequip_plan.json"), encoding="utf-8"))
        recipes = json.load(open(os.path.join(HERE, "data", "equip_recipes.json"), encoding="utf-8"))
        if "recipes" in recipes:
            recipes = recipes["recipes"]
    except (OSError, ValueError):
        return out
    from modules import makeequip
    team_list = statehook.team() or []
    for tier in ("hunting", "purple_flame", "demonic", "demonic_4pc", "hunting_4pc"):
        cfg = plan.get(tier) or {}
        raw_names = plan.get("sets_hunting", plan.get("sets", [])) if tier == "hunting" else (cfg.get("sets") or [])
        names = makeequip._expand_names(raw_names, team_list)
        for tpl in cfg.get("armor") or []:
            r = recipes.get(str(tpl)) or {}
            sl = makeequip.SLOT_OF.get(r.get("slot"))
            if sl is None:
                continue
            for nm in names:
                out.add((nm, sl, r.get("level") or 0))
    return out


def _drill_candidates(heroes, pieces, have_jades, silver, has_loose):
    """[(need_stones, need_silver, piece)] safe to drill now (permanent slots, TDigHoleCost covered)."""
    if not has_loose or have_jades < 1:
        return []
    try:
        with open(os.path.join(HERE, "data", "equip_holes.json"), encoding="utf-8") as _ef:
            eh = json.load(_ef)
            base_holes = eh.get("holes") or {}
            dig_map = eh.get("dig") or {}
    except (OSError, ValueError):
        return []
    items = statehook.items() or {}
    scheduled = _scheduled_replacements()
    team_by_id = {h["hero"]: h for h in (statehook.team() or [])}
    fielded = [(h, (team_by_id.get(h) or {}).get("profession"),
                (team_by_id.get(h) or {}).get("row") == 0,
                (team_by_id.get(h) or {}).get("level") or 0) for h in heroes]
    carries, _fastest = jadeplan.carries(fielded)
    now = time.time()
    out = []
    for p in pieces:
        tpl = p.get("template") or 0
        if not (14200000 <= tpl < 14300000):
            continue
        dig = dig_map.get(str(tpl), 0)
        if dig <= 0:
            continue
        ilv = (items.get(tpl) or {}).get("level") or 0
        if ilv < 100 or ilv not in DIG_COST:
            continue
        hname = (heroes.get(p["hero"]) or {}).get("name")
        sl = p.get("slot")
        if any(nm == hname and rsl == sl and rlv > ilv for nm, rsl, rlv in scheduled):
            continue
        bh = base_holes.get(str(tpl), 6)
        cur = p.get("sockets") or 0
        if now - _DRILL_REFUSED.get((tuple(p["uid"]), cur), 0) < 3600:
            continue
        expanded = max(0, cur - bh)
        if expanded >= dig or cur >= 8:
            continue
        need_st, need_sv = DIG_COST[ilv][0][expanded], DIG_COST[ilv][1][expanded]
        if have_jades < need_st or silver < need_sv + 10_000_000:
            continue
        is_main = (team_by_id.get(p["hero"]) or {}).get("row") == 0
        is_carry = 0 if (p["hero"] in carries or is_main) else 1
        out.append(((is_carry, expanded, -ilv, cur), need_st, need_sv, p))
    out.sort(key=lambda row: row[0])
    return [(need_st, need_sv, p) for _k, need_st, need_sv, p in out]


def _drill_sockets(bot, log):
    """Drill extra sockets on permanent formation gear using 14107001 Socket Jade + silver (zero gold)."""
    import direct
    import lv100
    if lv100.stopped(NAME) or not direct.available("__nwPunchHole"):
        return
    st = state()
    if not st:
        return
    heroes, pieces = st
    have_bag = bag_templates() or {}
    loose = [t for t, n in have_bag.items() for _ in range(n) if jadeplan.jade(t)]
    silver = (statehook.wallet() or {}).get("silver") or 0
    candidates = _drill_candidates(heroes, pieces, have_bag.get(SOCKET_JADE, 0), silver, bool(loose))
    if not candidates:
        return
    for need_st, _need_sv, p in candidates:
        have = (bag_templates() or {}).get(SOCKET_JADE, 0)
        if have < need_st:
            break
        before_sock = p.get("sockets") or 0
        before = lv100.money()
        t0 = time.time()
        rc = direct.call("__nwPunchHole", p["uid"][0], p["uid"][1])
        r = statehook.wait_for("SC_SmithyPunchHole", t0, timeout=6) if rc is not None else None
        if lv100.guard(NAME, before, f"drilling socket on {p['name']}"):
            log.append("STOP: gold/coupons moved on socket drill")
            return
        if not r or r.get("error"):
            _DRILL_REFUSED[(tuple(p["uid"]), before_sock)] = time.time()
            log.append(f"drill {p['name']}: refused ({(r or {}).get('error_text') or r or 'no reply'})")
            continue
        after_jade = have
        for _w in range(8):
            time.sleep(0.5)
            after_jade = (bag_templates() or {}).get(SOCKET_JADE, 0)
            st2 = state()
            if st2:
                p2 = next((x for x in st2[1] if x["uid"] == p["uid"]), None)
                if p2 and (p2.get("sockets") or 0) > before_sock and after_jade < have:
                    break
        if after_jade >= have:
            _DRILL_REFUSED[(tuple(p["uid"]), before_sock)] = time.time()
            log.append(f"drill {p['name']}: reply ok but Socket Jade stayed {have}->{after_jade}")
            break
        log.append(f"drilled socket on {heroes.get(p['hero'], {}).get('name', p['hero'])} {p['name']} ({before_sock}->{before_sock+1}h, jades {have}->{after_jade})")


def run(bot):
    log = []
    if not statehook.live():
        return "tap not live"
    open_boxes(bot, log)
    _drill_sockets(bot, log)
    st = state()
    if not st:
        return "; ".join(log + ["formation not confirmed (no login data, or it changed since): nothing done"])
    heroes, pieces = st
    have = bag_templates() or {}
    loose = [t for t, n in have.items() for _ in range(n) if jadeplan.jade(t)]
    now = worn(pieces)
    target, left = jadeplan.plan(heroes, pieces, loose + [g for gems in now.values() for g in gems])
    if left:
        log.append(f"{len(left)} jades don't fit anywhere (no free socket of their kind)")
    moves = sum(len(set(target[k]) ^ set(now[k])) for k in now)
    if not moves or jadeplan.value(target, heroes) <= jadeplan.value(now, heroes) + 0.5:
        # a reshuffle worth nothing is skipped (11-19/20: "Warm Hinata: 36 jades; jade value 479 ->
        # 479" 19 runs in a day, ~30 s each: equal jades swapped between her pieces every run)
        log.append("jades already where they belong" + ("" if not moves else " (a reshuffle would gain nothing)"))
        if _surplus_combines(heroes, pieces, have, target, left):
            import direct as _direct_mod
            need_win = not _direct_mod.available("__nwJadeCombine")
            if not need_win or open_window(bot):
                try:
                    combine_left(bot, log)
                except Stop as e:
                    log.append(f"stopped: {e}")
            if need_win:
                ui.to_town(bot)
        return "; ".join(log)
    # A jade taken out of a piece needs a bag slot of its own unless the bag already holds that
    # template (stacks merge). On 10-24 the bag was 207/211, the four removals filled it and the
    # fifth was refused with result 3, so the whole run rolled back. Check the room first and
    # touch nothing when it isn't there (sellstale and the bag clock free slots).
    outs = {g for k, gems in now.items() for g in gems if gems.count(g) > target[k].count(g)}
    new_stacks = [g for g in outs if not have.get(g)]
    w = statehook.wallet() or {}
    cap, held = w.get("bag_capacity"), statehook.bag_held()
    if cap and held is not None and len(new_stacks) > cap - held:
        return "; ".join(log + [f"stopped before touching anything: {len(new_stacks)} jades would "
                                f"need new bag stacks and the bag is {held}/{cap}"])
    before = jadeplan.value(now, heroes)
    json.dump({"saved": time.strftime("%Y-%m-%d %H:%M:%S"),
               "layout": [{"hero": p["hero"], "ninja": heroes[p["hero"]]["name"], "piece": p["name"],
                           "uid": list(p["uid"]), "jades": [statehook.items()[g]["name"] for g in p["gems"]],
                           "templates": p["gems"]} for p in pieces]},
              open(LAYOUT, "w", encoding="utf-8"), indent=1)
    fast = not DRY and _direct()                 # direct sends need no ninja/piece selected or UI open
    if not fast and not open_window(bot):
        _trail(bot.shot(), "no-window")
        ui.to_town(bot)
        return "; ".join(log + ["the Jade window didn't open"])
    rows = {}
    by_key = {(p["hero"], p["uid"]): p for p in pieces}
    try:
        # 1. take out every jade that moves to another piece (it goes to the bag); this is
        #    what lets a jade change ninja, so it runs for everyone before anyone is inlaid
        for k, p in by_key.items():
            out = [g for g in p["gems"] if p["gems"].count(g) > target[k].count(g)]
            if not out:
                continue
            if not fast:
                select_hero(bot, heroes[k[0]]["name"], rows)
                select_piece(bot, p)
            for g in out:
                remove(bot, p, g)
        # 2. each ninja gets his planned jades, then is checked on the tap
        done = 0
        for h in sorted(heroes, key=lambda h: heroes[h]["order"]):
            todo = [(by_key[k], g) for k in by_key if k[0] == h
                    for g in target[k] if target[k].count(g) > by_key[k]["gems"].count(g)]
            if not todo:
                continue
            if done >= HEROES_PER_RUN and not fast:
                log.append("more next run")
                break
            done += 1
            if not fast:
                select_hero(bot, heroes[h]["name"], rows)
            last = None
            for p, g in todo:
                if p is not last and not fast:
                    select_piece(bot, p)
                    last = p
                inlay(bot, p, g)
            if DRY:
                log.append(f"{heroes[h]['name']}: {len(todo)} jades found in the bag (dry run)")
                continue
            got = state()
            mine = {k: v for k, v in worn(got[1]).items() if k[0] == h} if got else {}
            if any(sorted(v) != sorted(target[k]) for k, v in mine.items()):
                raise Stop(f"{heroes[h]['name']}: jades don't match the plan after inlaying")
            log.append(f"{heroes[h]['name']}: {sum(len(target[k]) for k in mine)} jades")
    except Stop as e:
        log.append(f"stopped: {e}")
        if not fast:
            log.append(restore(bot, rows))
            ui.to_town(bot)
        return "; ".join(log)
    try:
        combine_left(bot, log)
    except Stop as e:
        log.append(f"stopped: {e}")
    if not fast:
        ui.to_town(bot)
    after = jadeplan.value(worn(state()[1]), heroes)
    return "; ".join(log + [f"jade value {before:.0f} -> {after:.0f}"])


def restore(bot, rows):
    """Put back the saved layout's jades that are in the bag now (best effort)."""
    try:
        saved = json.load(open(LAYOUT, encoding="utf-8"))["layout"]
        st = state()
        if not st:
            return "restore: no tap"
        heroes, pieces = st
        by_uid = {p["uid"]: p for p in pieces}
        if not _jade_up(bot) and not open_window(bot):
            return "restore: the Jade window didn't open"
        done = 0
        for s in saved:
            p = by_uid.get(tuple(s["uid"]))
            if not p:
                continue
            missing = [g for g in s["templates"] if p["gems"].count(g) < s["templates"].count(g)]
            if not missing:
                continue
            select_hero(bot, s["ninja"], rows)
            select_piece(bot, p)
            for g in missing:
                if g in grid() and len(p["gems"]) < p["sockets"]:
                    inlay(bot, p, g)
                    done += 1
        return f"restore: {done} jades put back"
    except Stop as e:
        return f"restore stopped: {e}"

def combine_left(bot, log, rounds=6):
    """Synth the jades that fit no socket (Keshav 11-21 "use all the resources ... in the optimal
    way"): two of a template make one of the next level (Lv.12 the top), so jades worth nothing in the
    bag become ones that can beat a weaker inlaid jade on the next run. The client's own one-stack
    combine (TProcessorJade.PacketPerform_CS_JadeCombine(0, uid0, uid1, count, 0); no silver, gold or
    coupon path in TJadeCombin), each confirmed by SC_JadeCombine result 0, the template down by
    2 x count and the next level up by count, gold/coupons unchanged; anything else stops for good.
    The Jade window must be open in this game load (the reply handler writes to it)."""
    import direct
    import lv100
    if lv100.stopped("jades") or not direct.available("__nwJadeCombine"):
        return
    made = []
    for _ in range(rounds):
        st = state()
        if not st:
            return
        heroes, pieces = st
        have = bag_templates() or {}
        loose = [t for t, n in have.items() for _ in range(n) if jadeplan.jade(t)]
        target, left = jadeplan.plan(heroes, pieces, loose + [g for gems in worn(pieces).values() for g in gems])
        pairs = _surplus_combines(heroes, pieces, have, target, left)
        if not pairs:
            break
        for tpl, n in pairs:
            # Refresh bag counts before every combine so consecutive-level pairs (e.g. Lv.4 + Lv.5
            # of the same type) never compare against stale a0 and false-stop jades.
            have = bag_templates() or {}
            # the planner's leftovers can include a jade still inlaid (11-21 21:31: 4 Synths of
            # Lv.3 Chakra asked with 7 in the bag: result 21, nothing spent): the bag's count decides
            n = min(n, have.get(tpl, 0) // 2)
            if n < 1:
                continue
            t, lv = jadeplan.jade(tpl)
            up = jadeplan.template(t, lv + 1)
            stack = next((it for it in (statehook.bag() or {}).values()
                          if it["template"] == tpl and not it.get("temporary")), None)
            if not stack:
                continue
            a0, b0, money = have.get(tpl, 0), have.get(up, 0), lv100.money()
            t0 = time.time()
            rc_c = direct.call("__nwJadeCombine", 0, stack["uid"][0], stack["uid"][1], n, 0)
            if not direct.ok(rc_c):
                log.append(f"Synth {statehook.items()[tpl]['name']}: not sent ({rc_c})")
                return
            r = statehook.wait_for("SC_JadeCombine", t0, timeout=6)
            # the bag updates trail the reply (11-22 11:35: 2 -> 1 read 1 s after a good Synth)
            want = (a0 - 2 * n, b0 + n)
            for _w in range(12):
                time.sleep(0.5)
                now = bag_templates() or {}
                if now.get(up, 0) == want[1]:
                    break
            if lv100.guard("jades", money, "a jade Synth"):
                raise Stop("gold/coupons fell on a jade Synth")
            if r is None:
                log.append(f"Synth {statehook.items()[tpl]['name']}: no reply (Jade window not loaded?)")
                return
            if r.get("result") == 21 and now.get(up, 0) == b0:       # too few to combine: nothing spent
                log.append(f"Synth {statehook.items()[tpl]['name']} x{n}: too few in the bag (refused, nothing spent)")
                return
            # the result and the new jade are what count: the source's second removal is a
            # SC_Backpack_ReduceThings the bag tracker doesn't decode (11-22: "000000d6"), so the
            # source can read one too high until the next login; never more than before, though
            if r.get("result") != 0 or now.get(up, 0) != want[1] or now.get(tpl, 0) > a0 - n:
                with open(lv100.stop_path("jades"), "w", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") +
                            f"Synth {tpl} x{n}: result {r.get('result')}, {a0}->{now.get(tpl, 0)} / {b0}->{now.get(up, 0)}")
                raise Stop(f"Synth {tpl} x{n} not as expected (result {r.get('result')})")
            made.append(f"{n} {t} Lv.{lv + 1}")
    if made:
        log.append("Synth: " + ", ".join(made))
