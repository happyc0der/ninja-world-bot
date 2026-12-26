"""Enchant (Smithy tab 4; Keshav 10-25: "enchant with 654 colorful spar"; research docs/enchant.md).

Each press takes the next level's spar (Colorful Spar 14107010 or the piece's band spar: Ice Release
14107005 for Lv85-94) from the main bag; success falls from 95% at E1 to 50% at E10 (a failure keeps
the level); no silver. Value = level coefficient x piece coefficient x slot coefficient x (fortify
+ 0.5), lost when the piece is replaced (Inherit doesn't carry it), so only Thunder Spirit and Hunting Soul pieces
(the long-term sets, modules/makeequip.py) on formation ninjas are enchanted, in the research's
value order: MILESTONES, slot by slot. Weapons are skipped (attack doesn't move Battle Points); the
spar left after the milestones waits for the Thunder pieces still to come.

Each press is the client's own CS_SmithyEnchant [u32][u32] (statehook nwEnchant: no currency field,
formation pieces only), sent only when band spar + Colorful cover the next level, confirmed by
SC_SmithyEnchant (0 done, 1 failed), followed by a gold/coupon check (any change:
data/enchant_stopped + a toast). Never: the Guarding Stone buy lines, Buy Stone.
"""
import os
import time

import statehook

NAME = "enchant"
EVERY = 20 * 60
COLORFUL = 14107010
BAND_SPAR = {75: 14107004, 85: 14107005, 95: 14107006, 105: 14107007, 115: 14107008, 125: 14107009, 1001: 14112001}     # band start level -> its own spar
# spar per attempt (TEnchantValue.EnchantConsume) by the level being reached, per slot kind
COST = {"weapon": [2, 2, 2, 3, 3, 5, 5, 6, 6, 8, 9, 12, 14, 17, 21, 24, 30, 38, 45, 53],
        "headarmor": [1, 1, 2, 2, 2, 3, 3, 3, 3, 4, 5, 6, 7, 8, 10, 12, 14, 18, 21, 25],
        "coat": [1, 1, 3, 3, 3, 4, 4, 4, 4, 6, 7, 9, 10, 12, 15, 18, 21, 27, 31, 37],
        "beltboots": [2, 2, 2, 3, 3, 4, 4, 5, 5, 6, 8, 10, 12, 14, 17, 19, 24, 31, 36, 42]}
COST_BY_BAND = {
    75: COST,
    85: COST,
    95: {"headarmor": [1, 1, 2, 2, 2, 3, 3, 3, 4, 5, 6, 7, 10, 12, 14, 17, 21, 26, 32, 39],
         "coat": [1, 1, 3, 3, 3, 4, 4, 4, 6, 7, 9, 10, 15, 18, 21, 25, 31, 39, 48, 58],
         "beltboots": [2, 2, 3, 3, 3, 4, 5, 5, 6, 9, 10, 12, 16, 20, 23, 29, 35, 44, 54, 66]},
    105: {"headarmor": [2, 2, 3, 3, 3, 4, 5, 5, 7, 7, 9, 11, 13, 15, 19, 22, 26, 31, 38, 45],
          "coat": [3, 3, 4, 4, 4, 6, 7, 7, 10, 10, 13, 16, 19, 22, 28, 33, 39, 46, 57, 67],
          "beltboots": [3, 3, 4, 4, 5, 6, 8, 9, 11, 12, 15, 18, 22, 26, 32, 38, 45, 53, 64, 77]},
    115: {"headarmor": [2, 2, 3, 3, 3, 4, 5, 6, 7, 9, 10, 12, 15, 18, 22, 26, 32, 39, 47, 57],
          "coat": [3, 3, 4, 4, 4, 6, 7, 9, 10, 13, 15, 18, 22, 27, 33, 39, 48, 58, 70, 85],
          "beltboots": [3, 3, 4, 5, 5, 6, 8, 10, 11, 15, 17, 21, 26, 30, 38, 45, 54, 66, 81, 98]},
    125: {"weapon": [3, 3, 5, 6, 8, 9, 11, 14, 15, 20, 24, 29, 36, 44, 54, 68, 83, 102, 125, 153],
          "headarmor": [2, 2, 3, 3, 4, 5, 5, 7, 7, 10, 12, 14, 17, 21, 26, 32, 39, 48, 59, 72],
          "coat": [3, 3, 4, 4, 6, 7, 7, 10, 10, 15, 18, 21, 25, 31, 39, 48, 58, 72, 88, 108],
          "beltboots": [3, 3, 4, 5, 6, 8, 9, 11, 12, 16, 20, 23, 29, 35, 44, 55, 67, 82, 100, 123]},
    1001: {"weapon": [4, 4, 7, 8, 11, 13, 15, 20, 21, 28, 34, 41, 50, 62, 76, 95, 116, 143, 175, 214,
                      223, 289, 358, 430, 505, 583, 664, 748, 835, 925, 1018, 1114, 1213, 1315, 1420, 1528, 1639, 1753, 1870, 1990],
           "headarmor": [3, 3, 4, 4, 6, 7, 7, 10, 10, 14, 17, 20, 24, 29, 36, 45, 55, 67, 83, 101,
                         122, 144, 167, 191, 216, 242, 269, 297, 326, 356, 387, 419, 452, 486, 521, 557, 594, 632, 671, 711],
           "coat": [4, 4, 6, 6, 8, 10, 10, 14, 14, 21, 25, 29, 35, 43, 55, 67, 81, 101, 123, 151,
                    193, 237, 50, 98, 57, 109, 65, 121, 73, 133, 84, 148, 98, 166, 119, 191, 151, 227, 193, 273],
           "beltboots": [4, 4, 6, 7, 8, 11, 13, 15, 17, 22, 28, 32, 41, 49, 62, 77, 94, 115, 140, 172,
                         222, 274, 329, 386, 446, 508, 572, 639, 708, 780, 854, 930, 1009, 1090, 1174, 1260, 1348, 1439, 1532, 1628]},
}
KIND = {0: "weapon", 1: "headarmor", 2: "headarmor", 3: "coat", 4: "beltboots", 5: "beltboots"}
SLOT = {"Headband": 1, "Armor": 2, "Coat": 3, "Boots": 4, "Belt": 5}
# (slot, enchant level) in order: each step takes every formation piece of that slot there
MILESTONES = [("Belt", 4), ("Armor", 1), ("Coat", 1), ("Belt", 8), ("Boots", 4), ("Armor", 4), ("Coat", 2),
              ("Belt", 10), ("Boots", 10), ("Headband", 4), ("Belt", 14), ("Boots", 13),
              ("Belt", 15), ("Boots", 14), ("Armor", 6), ("Headband", 6), ("Coat", 4),
              ("Belt", 16), ("Boots", 15), ("Armor", 8), ("Headband", 8), ("Coat", 6),
              ("Belt", 17), ("Boots", 16)]
SETS = ("Thunder Spirit", "Hunting Soul", "Purple Flame", "Demonic", "Hermit", "RI Hermit", "S Forge RI Hermit")     # long-term sets (1RI Hermit included)
SPARE_FROM = 10                               # past this level only with spar above RESERVE
# for the Hunting Soul Belts + Boots still to come (about 132 a ninja): 600 held 4 ninjas' worth; since
# Madara's and Pajeet's are made (11-08) only Naruto's and Neji's remain, and 600 had stalled every
# press past E10 for 3 days (Spar sat at 585-589)
RESERVE = 0
MAX_PRESSES = 40
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = os.path.join(HERE, "data", "enchant_stopped")


def _count(template):
    return sum(it.get("quantity") or 0 for it in (statehook.bag() or {}).values()
               if it["template"] == template and not it.get("temporary"))


def _piece_level(piece):
    return (statehook.items().get(piece.get("template")) or {}).get("level") or 90


def _band(level):
    return next((b for b in sorted(BAND_SPAR, reverse=True) if level >= b), None)


def _cost(level, slot, e):
    tbl = COST_BY_BAND.get(_band(level), COST)
    return tbl.get(KIND[slot], COST[KIND[slot]])[e]


def _band_spar(level):
    band = _band(level)
    return _count(BAND_SPAR[band]) if band else 0


def _spar(level):
    """Spar usable on a piece of item level `level`: Colorful + its band's own."""
    return _count(COLORFUL) + _band_spar(level)


def next_press():
    """(hero, piece, cost) for the next press by MILESTONES, or None."""
    team = statehook.team() or []
    gear = statehook.equipment() or {}
    for slot_name, target in MILESTONES:
        for h in sorted(team, key=lambda h: h.get("row") or 0):
            for it in (gear.get(h["hero"]) or {}).get("items", []):
                if it["kind"] != "equipment" or it["slot"] != SLOT[slot_name]:
                    continue
                if not (it.get("name") or "").startswith(SETS):
                    continue
                e = it.get("enchant") or 0
                if e < target:
                    lvl = _piece_level(it)
                    cost = _cost(lvl, it["slot"], e)
                    if e >= SPARE_FROM:
                        need_colorful = max(0, cost - _band_spar(lvl))
                        if _count(COLORFUL) - need_colorful < RESERVE:
                            continue
                    return h, it, cost
    return None


LOTUS = 14107004          # band spar of item levels 75-84 (Pajeet's Fire-Forged Headband/Armor/Coat)
LOTUS_SLOTS = (1, 2, 3)   # Headband, Armor, Coat (no weapons: attack doesn't move Battle Points)


def lotus_press():
    """(hero, piece, cost) for a press paid by Lotus Spar alone, or None (11-23: 35 Lotus held with no
    other use; docs/enchant.md phase 1b). Formation pieces of item level 75-84, lowest enchant first;
    the enchant is lost if the piece is replaced, but the spar has nothing else to buy."""
    items = statehook.items() or {}
    best = None
    for h in statehook.team() or []:
        for it in (statehook.equipment() or {}).get(h["hero"], {}).get("items", []):
            lvl = (items.get(it.get("template")) or {}).get("level") or 0
            if it["kind"] != "equipment" or it["slot"] not in LOTUS_SLOTS or not 75 <= lvl < 85:
                continue
            e = it.get("enchant") or 0
            if e >= len(COST[KIND[it["slot"]]]):
                continue
            cost = COST[KIND[it["slot"]]][e]
            if _count(LOTUS) >= cost and (best is None or e < best[3]):
                best = (h, it, cost, e)
    return best[:3] if best else None


def band_only_press():
    """(hero, piece, cost) for a formation piece in SETS (slots 1..5) paid 100% by its dedicated
    band spar (0 Colorful Spar spent), lowest enchant first."""
    best = None
    for h in sorted(statehook.team() or [], key=lambda h: h.get("row") or 0):
        for it in (statehook.equipment() or {}).get(h["hero"], {}).get("items", []):
            if it["kind"] != "equipment" or it["slot"] not in (1, 2, 3, 4, 5):
                continue
            if not (it.get("name") or "").startswith(SETS):
                continue
            lvl = _piece_level(it)
            e = it.get("enchant") or 0
            tbl = COST_BY_BAND.get(_band(lvl), COST)
            costs = tbl.get(KIND[it["slot"]], COST[KIND[it["slot"]]])
            if e >= len(costs):
                continue
            cost = costs[e]
            if _band_spar(lvl) >= cost and (best is None or (e, h.get("row") or 0) < (best[3], best[4])):
                best = (h, it, cost, e, h.get("row") or 0)
    return best[:3] if best else None


def ready(bot):
    if os.path.exists(STOP):
        return False
    n = next_press()
    return (bool(n) and _spar(_piece_level(n[1])) >= n[2]) or bool(band_only_press()) or bool(lotus_press())


def run(bot):
    import direct
    if os.path.exists(STOP):
        return "stopped (data/enchant_stopped; delete it to resume)"
    if not direct.available("__nwEnchant"):
        return "the Enchant sender isn't in this game load (next reload): nothing done"
    log, done, ok, failed = [], 0, 0, 0
    opened = False
    used_band = False
    used_lotus = False
    while done < MAX_PRESSES:
        band_only = False
        lotus = False
        n = next_press()
        if n and _spar(_piece_level(n[1])) < n[2]:
            bp = band_only_press()
            if bp:
                n, band_only = bp, True
            else:
                lp = lotus_press()
                if lp:
                    n, lotus = lp, True
        elif not n:
            bp = band_only_press()
            if bp:
                n, band_only = bp, True
            else:
                lp = lotus_press()
                if lp:
                    n, lotus = lp, True
                else:
                    notes = []
                    if used_band:
                        notes.append("band spar spent")
                    if used_lotus:
                        notes.append("Lotus spent")
                    log.append("every Thunder piece is at its milestone" + ("; " + ", ".join(notes) if notes else ""))
                    break
        h, piece, cost = n
        colorful0 = _count(COLORFUL)
        have = _count(LOTUS) if lotus else (_band_spar(_piece_level(piece)) if band_only else _spar(_piece_level(piece)))
        if have < cost:
            import state
            state.need(NAME, "item:14107010", f"Colorful Spar for {piece['name']} E{(piece.get('enchant') or 0) + 1}",
                       have, cost)
            log.append(f"{piece['name']} E{(piece.get('enchant') or 0) + 1} needs {cost} spar, {have} left")
            break
        w = statehook.wallet() or {}
        g0, c0 = w.get("gold"), w.get("coupons")
        t = time.time()
        rc = direct.call("__nwEnchant", piece["uid"][0], piece["uid"][1])
        if rc == 4 and not opened:
            # the Smithy UI isn't built in this game load yet. Fortify used to open it once per
            # load, but at its level caps it no longer does (11-14/15: 11 runs of 0 presses), so
            # open it here the same way (Fortify icon), then go direct
            import ui
            opened = True
            if ui.open_icon(bot, "fortify", "title_fortify"):
                time.sleep(1.5)
                ui.to_town(bot)
                continue
        if rc == 4:
            log.append("the Smithy window didn't build (Fortify icon not opened): later")
            break
        if rc != 0:
            log.append(f"{piece['name']}: not sent ({rc})")
            break
        r = statehook.wait_for("SC_SmithyEnchant", t, timeout=5)
        time.sleep(0.6)
        w = statehook.wallet() or {}
        g1, c1 = w.get("gold"), w.get("coupons")
        if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
            import notify
            msg = f"gold/coupons dropped during an enchant ({g0}/{c0} -> {g1}/{c1})"
            open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
            notify.send("Ninja World bot", msg + ": enchant stopped.", key="enchant-gold", every=0)
            log.append("STOP: " + msg)
            break
        if not r:
            log.append("no reply: stopped")
            break
        if r.get("result") not in (0, 1):
            log.append(f"{piece['name']}: refused ({statehook.error_text(r['result'])})")
            break
        if (lotus or band_only) and _count(COLORFUL) != colorful0:
            label = "Lotus" if lotus else "band-only"
            open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") +
                                  f"a {label} press took Colorful Spar ({colorful0} -> {_count(COLORFUL)})")
            log.append(f"STOP: a {label} press took Colorful Spar")
            break
        if band_only:
            used_band = True
        if lotus:
            used_lotus = True
        done += 1
        if r["result"] == 0:
            ok += 1
        else:
            failed += 1
        time.sleep(0.4)
    levels = "; ".join(f"{h['name']} {it['name']} E{it.get('enchant') or 0}"
                       for h in statehook.team() or []
                       for it in (statehook.equipment() or {}).get(h["hero"], {}).get("items", [])
                       if (it.get("name") or "").startswith(SETS) and it.get("enchant"))
    return (f"{done} presses ({ok} up, {failed} failed), spar left {_count(COLORFUL)} Colorful + "
            f"{_count(BAND_SPAR[85])} Ice Release + {_count(LOTUS)} Lotus" + (f"; {levels}" if levels else "")
            + ("; " + "; ".join(log) if log else ""))
