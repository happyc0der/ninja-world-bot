"""Which accessory to enhance next: the planner behind modules/accessories.py (no game access).

Accessory Enhance (data/accessory_enhance.json, table TOrnamentBuildConsume): each press raises a
piece one level for Spar plus one gem of the slot's series (Mist / Demon pieces: Demon Agate for
Headwear, White Jade for the Pendant, Jade / Ore for the two Bracelets, Bast for Gloves, Fang for
the Necklace, Gold for the Amulet, Diamond for the Ring). The bonus goes to the piece's main stat:
Headwear / Necklace Force, Bracelets AGI, Pendant / Amulet Chakra, Gloves / Ring Power (numbers
5x). Level cap: the main character's level, and 100. Only full materials count: Lava (which can
stand in for a gem) is never relied on.

Gems are the bottleneck (each slot has its own and the bag holds a handful), Spar is plentiful,
so presses are ranked by stat gained x the ninja's weight for that stat (jadeplan: the game's
recommendation per ninja, main character 1.2x) per gem, cheapest Spar first on ties.
"""
import json
import os

import jadeplan

HERE = os.path.dirname(os.path.abspath(__file__))
SPAR = 14860001
STAT_TYPE = {"Force": "Force", "Agility": "AGI", "Chakra": "Chakra", "Power": "Power"}
_table = {}


def table():
    if not _table:
        with open(os.path.join(HERE, "data", "accessory_enhance.json"), encoding="utf-8") as f:
            _table.update({int(k): v for k, v in json.load(f)["accessories"].items()})
    return _table


def press_cost(template, level):
    """{item: count} to go from `level` to level+1, or None at the table's end."""
    t = table().get(template)
    if not t or level >= len(t["cost"]):
        return None
    return {i: n for i, n in t["cost"][level]}


def gain(template, level):
    """Main-stat points the next press adds (Power counted /5 so all stats compare)."""
    t = table()[template]
    g = t["add"][level] - (t["add"][level - 1] if level else 0)
    return g / 5 if t["stat"] == "Power" else g


def plan(pieces, bag, cap, limit=60, order=None):
    """Presses to make, best first: [(piece, level before)], spending only what `bag` holds.

    pieces: [{"hero", "uid", "template", "level", "weights": {type: w}}] (worn, fielded ninjas);
    bag: {item: count}; cap: highest level allowed (main level, at most 100). order: hero ids,
    character by character (Keshav 10-28: "upgrade them character by character"): a ninja's
    pieces take every material they can use before the next ninja's; the ranking above only
    decides among one ninja's pieces. Without it, the whole formation is ranked together."""
    bag = dict(bag)
    lv = {p["uid"]: p["level"] for p in pieces}
    out = []
    while len(out) < limit:
        best = None
        for p in pieces:
            t = table().get(p["template"])
            level = lv[p["uid"]]
            if not t or level >= min(cap, 100):
                continue
            cost = press_cost(p["template"], level)
            if not cost or any(bag.get(i, 0) < n for i, n in cost.items()):
                continue
            gems = sum(n for i, n in cost.items() if i != SPAR) or 1
            w = p["weights"].get(STAT_TYPE.get(t["stat"]), 0.1)
            first = -order.index(p["hero"]) if order and p["hero"] in order else -len(order or ())
            score = (first, gain(p["template"], level) * w / gems, -cost.get(SPAR, 0))
            if not best or score > best[0]:
                best = (score, p, level, cost)
        if not best:
            break
        _s, p, level, cost = best
        for i, n in cost.items():
            bag[i] -= n
        lv[p["uid"]] = level + 1
        out.append((p, level))
    return out


# ---- which accessory to wear (Keshav 10-28: "update the accessories that the characters equip and
# automate it"). A piece's main stat = its base (TBaseEquip MainValue, data/accessory_base.json) plus
# the enhance bonus of its level (accessory_enhance.json add[level - 1]); pieces only compare within
# their slot (minor type), weighted by the wearer's stat weights (jadeplan), Power /4 like gain().
_base = {}


def base():
    if not _base:
        with open(os.path.join(HERE, "data", "accessory_base.json"), encoding="utf-8") as f:
            _base.update({int(k): v for k, v in json.load(f)["accessories"].items()})
    return _base


def value(template, level):
    """Main-stat points of a piece at an enhance level (Power /4), or None for an unknown piece."""
    b = base().get(template)
    if not b:
        return None
    t = table().get(template)
    add = t["add"][level - 1] if t and level > 0 and level - 1 < len(t["add"]) else 0
    v = b["base"] + add
    return v / 4 if b["stat"] == "Power" else v


def swaps(worn, spare, heroes):
    """Mounts that raise the formation's weighted stats, best first: [(hero, spare piece, worn piece)].

    worn: {(hero, minor): {"uid", "template", "level"}}; spare: [{"uid", "template", "level"}] (bag
    accessories); heroes: {hero: {"level", "weights": {stat: w}}}. A replaced piece goes back to the
    spare list, so it can move on to another ninja's weaker one."""
    import statehook
    spare, worn, out = list(spare), dict(worn), []
    for _ in range(64):
        best = None
        for i, s in enumerate(spare):
            b = base().get(s["template"])
            vs = value(s["template"], s["level"])
            if not b or vs is None:
                continue
            for hero, h in heroes.items():
                if not statehook.level_meets(h.get("level") or 0, b.get("level") or 0):
                    continue                              # can't wear it yet
                cur = worn.get((hero, b["minor"]))
                vc = value(cur["template"], cur["level"]) if cur else 0
                if vc is None:
                    continue
                gain = (vs - vc) * h["weights"].get(STAT_TYPE.get(b["stat"], b["stat"]), 0.1)
                if gain > 0 and (not best or gain > best[0]):
                    best = (gain, i, hero, cur)
        if not best:
            break
        _g, i, hero, cur = best
        s = spare.pop(i)
        out.append((hero, s, cur))
        worn[(hero, base()[s["template"]]["minor"])] = s
        if cur:
            spare.append(cur)
    return out
