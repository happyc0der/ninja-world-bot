"""Potency Advance (bottom bar, right-most icon): feed potency pills to the formation (Keshav
2026-10-22: "automate potency pill usage"; "only upgrade characters on the team itself"; "if the
ocr is struggling too much use the server info").

Everything is decided from the server (statehook, docs/potency.md):
- the formation and its list rows: statehook.team() / roster();
- each ninja's potency, EXP and cap (= min(ninja level, 100)): statehook.potency();
- the consumables grid, page/slot/template per stack: statehook.potency_grid(). The grid holds
  every item that converts to potency EXP (jades, spars, Samsara Stones, Feather Crystals,
  accessories...): only cells the server marks as pills (templates 14107017-22) are clicked.
Order: the formation ninja with the lowest potency first (0->1 gives ~35x the stats per EXP of
92->93), each up to its cap; a stack whose EXP would pass the cap is left for later (overflow is
lost). Use sends CS_NinJaPractice_AddExp_Rep with no
dialog; SC_NinJaPractice_ExpRet_Ret (error 0, our hero) confirms it.
Never: Inherit (silver/gold), the Reincarnation tab, Use with anything but pills in the slots.
"""
import re
import time

import numpy as np

import ocr
import statehook
import ui

NAME = "potency"
EVERY = 2 * 3600
DIGITS = str.maketrans({"o": "0", "O": "0", "l": "1", "I": "1", "i": "1", "s": "5", "S": "5"})

ICON = (1112, 588)                        # bottom bar, right-most ("Potency Advance")
TITLE_BOX = (430, 45, 620, 85)
ROW_X, ROW_Y0, ROW_DY = 255, 150, 35      # the ninja list on the left
BEFORE_LV = (470, 130, 760, 185)          # "Before Lv.N | After Lv.M": the narrow box read '' for 36 and 17
ROWS = 8
CELLS_X = (362, 420, 479, 538, 598)
CELLS_Y = (392, 450)
PREV_PAGE, NEXT_PAGE = (408, 504), (575, 504)
PAGE_BOX = (470, 495, 520, 515)           # "1/6"
CLEAR, USE = (701, 543), (796, 543)
QTY_CONFIRM_BOX = (500, 365, 620, 397)    # the quantity dialog's "confirm"
MAX_USES = 15


def _selected(img, row, potency):
    """True when list row `row` is the highlighted one and the "Before Lv.N" header shows the
    server's potency for it. The portrait name read '' for Uzumaki Naruto (10-22 22:46); the row
    highlight is ~85-106 bright against 48-61 for the others (experiments/potency_select.py). The
    header is read from the whole "Before Lv.N | After Lv.M" line: the narrow "Before" box came
    back empty for Lv.36 and Lv.17 on 10-25, which stopped the run before its first pill. The
    first "Lv.N" on that line is the Before value; OCR mangles the label ("*B?fore") so only the
    "lv" is matched."""
    a = np.asarray(img.convert("L")).astype(float)
    bright = [a[ROW_Y0 + ROW_DY * r - 8:ROW_Y0 + ROW_DY * r + 8, 200:300].mean() for r in range(ROWS)]
    others = [b for r, b in enumerate(bright) if r != row]
    if bright[row] < max(others) + 20:
        return False
    text = ocr.read(img, BEFORE_LV).lower()
    m = re.search(r"lv\W{0,2}\s*([0-9oOlIi]{1,3})", text)
    if not m:
        return False
    return int(m.group(1).translate(DIGITS)) == potency


def _bag_count(template):
    return sum(it.get("quantity") or 0 for it in (statehook.bag() or {}).values()
               if it.get("template") == template and not it.get("temporary"))


def _plan():
    """[(hero, exp_to_cap)] for active formation ninjas with room; and the pill cells.
    BP-maximizing policy: feed lowest potency on fielded ninjas first (~2x BP/EXP vs Pajeet
    94->100), include benched Pain only once Epic+General proofs >= 550/648, and auto-rush
    Pajeet 94->100 once Feather Crystals (14107121) reach 30/50 for RI1."""
    import config
    import formationplan
    team, pot, grid = statehook.team(), statehook.potency(), statehook.potency_grid()
    if not (team and pot and grid is not None):
        return None
    if (_bag_count(14107062) + _bag_count(14107058)) >= int(config.get("plans.prep_proof_threshold", 550)):
        team = team + formationplan.prep()
    pills = [c for c in grid if c.get("pill") and c.get("quantity")]
    fc = _bag_count(14107121)
    rush_main = fc >= 30
    targets = []
    for h in team:
        p = pot.get(h["hero"]) or pot.get(str(h["hero"]))
        if not (p and p.get("exp_to_cap", 0) > 0):
            continue
        hlv = h.get("level") or 0
        is_main = h.get("row") == 0
        rush_this = (
            (is_main and hlv < 1000 and rush_main and p["potency"] < 100)
            or (is_main and 1045 <= hlv < 2000 and fc >= 70 and p["potency"] < 150)
            or (not is_main and 118 <= hlv < 1000 and fc >= 35 and p["potency"] < 100)
        )
        pri = 0 if rush_this else 1
        targets.append((pri, p["potency"], h["row"], h, p["exp_to_cap"]))
    return [(h, room) for _, _, _, h, room in sorted(targets, key=lambda t: t[:3])], pills


def ready(bot):
    plan = _plan()
    if plan is None:
        return False                      # no server data: never guess what's a pill
    targets, pills = plan
    if not targets or not pills:
        return False
    hero, room = targets[0]
    rush_main = _bag_count(14107121) >= 30
    valid_pills = [c for c in pills if c.get("template") in range(14107017, 14107023) and (c.get("exp") or 0) > 0]
    return any(c["exp"] <= room for c in valid_pills) or (rush_main and hero.get("row") == 0 and room > 0 and bool(valid_pills))


def _page(bot, want):
    for _ in range(7):                    # back to page 1
        bot.g.click(*PREV_PAGE)
        time.sleep(0.3)
    for _ in range(want):
        bot.g.click(*NEXT_PAGE)
        time.sleep(0.4)
    return ocr.read(bot.shot(), PAGE_BOX).replace(" ", "").startswith(f"{want + 1}/")


def _run_direct():
    """Feed pill stacks directly via __nwPotencyAddExp (hard AS3 allowlist 14107017..14107022)."""
    import direct, lv100
    if lv100.stopped(NAME) or not direct.available("__nwPotencyAddExp"):
        return None
    log, uses = [], 0
    while uses < MAX_USES:
        plan = _plan()
        if not plan or not plan[0]:
            break
        hero, room = plan[0][0]
        rush_main = _bag_count(14107121) >= 30
        valid_pills = [c for c in plan[1] if c.get("template") in range(14107017, 14107023)
                       and (c.get("quantity") or 0) > 0 and (c.get("exp") or 0) > 0]
        cells = sorted((c for c in valid_pills if c["exp"] <= room), key=lambda c: -c["exp"])
        finish_cap = False
        if not cells:
            if rush_main and hero.get("row") == 0 and room > 0 and valid_pills:
                cells = [min(valid_pills, key=lambda c: c["exp"])]
                finish_cap = True
            else:
                break
        c = cells[0]
        bag = statehook.bag() or {}
        item = next((it for it in bag.values() if not it.get("temporary")
                     and it.get("template") == c["template"] and it.get("quantity") == c["quantity"]), None)
        if not item:
            item = next((it for it in bag.values() if not it.get("temporary")
                         and it.get("template") == c["template"] and (it.get("quantity") or 0) > 0), None)
        if not item:
            break
        if finish_cap:
            qty = 1
        else:
            qty = min(int(item["quantity"]), int(c["quantity"]), room // int(c["exp"]), 999)
        if qty < 1 or (not finish_cap and c["exp"] * qty > room):
            break
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwPotencyAddExp", int(hero["hero"]), int(item["uid"][0]), int(item["uid"][1]),
                         qty, int(c["template"]))
        r = statehook.wait_for("SC_NinJaPractice_ExpRet_Ret", t, timeout=5) if rc == 0 else None
        time.sleep(0.3)
        prob = lv100.guard(NAME, before, f"potency pill {c['template']}", silver_max=0)
        if prob:
            log.append("STOP: " + prob)
            break
        if rc != 0 or not r or r.get("error") or r.get("hero") not in (hero["hero"], None):
            log.append(f"{hero['name']}: direct Use refused ({rc}, {r})")
            break
        uses += 1
        log.append(f"{hero['name']}: {qty} {c['name']} used directly (potency {r.get('potency')}, {r.get('exp')} EXP)")
    return "; ".join(log) or "nothing used"


def run(bot):
    import lv100
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped; delete it to resume)"
    plan = _plan()
    if plan is None:
        return "no server data (state tap): nothing used"
    targets, pills = plan
    if not targets or not pills:
        return "no pills, or the formation is at its potency caps"
    res = _run_direct()
    if res is not None:
        return res
    if not ui.to_town(bot):
        return "town not found"
    bot.g.click(*ICON)
    time.sleep(2.5)
    if "potency" not in ocr.read(bot.shot(), TITLE_BOX).lower():
        ui.to_town(bot)
        return "Potency Advance not found"
    log, uses, current = [], 0, None
    while uses < MAX_USES:
        # re-planned after every Use: the stack goes to whoever is lowest NOW (10-23 01:08 the first
        # run fed all 41 pills to Naruto 0 -> 13 while Neji stayed at 0)
        plan = _plan()
        if not plan or not plan[0]:
            break
        hero, room = plan[0][0]
        cells = [c for c in plan[1] if c["exp"] * c["quantity"] <= room]
        if not cells:
            break
        if current != hero["hero"]:
            pot = statehook.potency() or {}
            p = pot.get(hero["hero"]) or pot.get(str(hero["hero"])) or {}
            bot.g.click(ROW_X, ROW_Y0 + ROW_DY * hero["row"])
            time.sleep(1.0)
            if not _selected(bot.shot(), hero["row"], p.get("potency", -1)):
                log.append(f"{hero['name']}: row {hero['row']} not selected (highlight / Before Lv.): stopped")
                break
            current = hero["hero"]
        c = cells[0]
        bot.g.click(*CLEAR)               # free: the conversion slots start empty
        time.sleep(0.6)
        if not _page(bot, c["page"]):
            log.append("couldn't reach the pill's page: stopped")
            break
        bot.g.click(CELLS_X[c["slot"] % 5], CELLS_Y[c["slot"] // 5])
        time.sleep(0.8)
        # a stack opens "Quantity [n] MAX / confirm / cancel" (the whole stack by default;
        # 10-23 01:07): without confirm the slots stay empty and Use sends nothing
        hit = ui.find_text(bot.shot(), QTY_CONFIRM_BOX, "confirm")
        if not hit:
            log.append(f"{c['name']}: no quantity dialog: stopped")
            break
        bot.g.click(*hit)
        time.sleep(0.6)
        t = time.time()
        bot.g.click(*USE)
        r = statehook.wait_for("SC_NinJaPractice_ExpRet_Ret", t, timeout=5)
        if not r or r.get("error") or r.get("hero") not in (hero["hero"], None):
            log.append(f"{hero['name']}: Use not confirmed ({r}): stopped")
            break
        uses += 1
        log.append(f"{hero['name']}: {c['quantity']} {c['name']} used (potency {r.get('potency')}, "
                   f"{r.get('exp')} EXP)")
        time.sleep(1.0)
    ui.to_town(bot)
    return "; ".join(log) or "nothing used"
