"""Where every jade should go: the planner behind modules/jades.py (pure, no game access).

A jade (items 14500TLL: T = type, LL = level) adds a percentage to one attribute of the ninja
wearing it; values are the item descriptions (data/jades.json, from TArticle): Force / AGI /
Chakra / Hit / S Attack / Counter 1.5-45%, Power / Dodge / Crit / Block 1-30%, Fury +2 per
level. Rules (TJadeMosaic.VerificationMosaic): one jade per attribute per equipment piece, as
many jades as the piece has open sockets (6 on purple gear, 4 on blue; 8 shown, the rest
locked). Two Lv.N make one Lv.N+1 (Synth), but that never adds value (2 x Lv.6 Force = 21%,
one Lv.7 = 13.5%), so the planner only reports jades that don't fit anywhere.

Who gets what (Discord #jades-and-stats-guide, docs/discord-intel.md "Jades & accessories"):
- Concentrate, don't spread: Force / Chakra jades go to the 2 carries of that type.
- The main character takes survival: Power first.
- Must-haves for everyone: Power (HP), Hit (cap ~470%), S Attack (90%), Fury (122). Worth it:
  Crit, Counter. AGI only on the fastest DPS ninja. Dodge and Block aren't worth it.
A ninja's type (Force / Chakra / Power = tank) is the first attribute of the game's own
recommendation (TRecommendStone, shown in the Jade window as "Recommended: Force Crit Hit";
ninjas without a row use their stand position). The carries, the main character and the
fastest ninja are set in data/jade_plan.json (Keshav can change them); a jade goes to the
fielded ninja where pct x weight is highest and a piece has a free socket without that
attribute; ties go to the earlier ninja in that file.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TYPES = ["Force", "AGI", "Chakra", "Power", "Hit", "DOD", "Crit", "Block", "S Attack", "Counter", "Fury"]
BIG = [1.5, 3, 4.5, 6, 7.5, 10.5, 13.5, 18, 24, 30, 37.5, 45]          # Force, AGI, Chakra, Hit, S Attack, Counter
SMALL = [1, 2, 3, 4, 5, 7, 9, 12, 16, 20, 25, 30]                      # Power, DOD, Crit, Block
PCT = {t: (SMALL if t in ("Power", "DOD", "Crit", "Block") else BIG) for t in TYPES}
PCT["Fury"] = [2 * n for n in range(1, 13)]

# TRecommendStone codes -> jade types (TStarPointDesc 17500000 + code)
REC_CODE = {1: "Force", 2: "AGI", 3: "Chakra", 101: "Power", 901: "Hit", 902: "DOD", 903: "Crit", 904: "Block"}
REC_BY_POSITION = {1: [101, 904, 902], 2: [1, 903, 901], 3: [3, 2, 901]}   # rows 60000001-3
POSITION_OF = {1: 2, 4: 2, 2: 1, 3: 3}   # profession Agility/Strength -> middle, Defending -> front, Intellect -> back
# weights by role; "own" = the ninja's type (Force or Chakra), "off" = the other one (its defence)
CARRY = {"own": 1.0, "Hit": 0.8, "S Attack": 0.8, "Crit": 0.7, "Fury": 0.7, "Power": 0.5,
         "Counter": 0.35, "off": 0.15, "AGI": 0.1, "DOD": 0.02, "Block": 0.02}
SURVIVAL = {"Power": 1.0, "Fury": 0.6, "Counter": 0.4, "Hit": 0.3, "S Attack": 0.3, "Crit": 0.25,
            "own": 0.25, "off": 0.15, "AGI": 0.1, "DOD": 0.02, "Block": 0.02}
OTHER = {"Power": 0.6, "Fury": 0.5, "Counter": 0.3, "Hit": 0.25, "S Attack": 0.25, "Crit": 0.2,
         "own": 0.2, "off": 0.1, "AGI": 0.05, "DOD": 0.02, "Block": 0.02}
FASTEST_AGI = 0.75
# Rate stats (and Power) are wanted by every fighter and the rates have caps, so each extra jade
# of such a type on the same ninja counts a little less; a carry's own Force / Chakra doesn't.
DECAY = 0.85


def jade(template):
    """(type, level) of a jade item id, or None for anything else (King's Jades included)."""
    if not 14500001 <= template <= 14501112:
        return None
    t, lv = (template - 14500000) // 100, template % 100
    if t >= len(TYPES) or not 1 <= lv <= 12:
        return None
    return TYPES[t], lv


def template(t, lv):
    return 14500000 + 100 * TYPES.index(t) + lv


def pct(t, lv):
    return PCT[t][lv - 1]


def _recommend():
    try:
        with open(os.path.join(HERE, "data", "jade_recommend.json"), encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f)["heroes"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def plan_roles():
    """data/jade_plan.local.json (or jade_plan.json): {"main": id, "carries": [ids], "fastest": id}, or {}."""
    import config
    try:
        with open(config.data_path("jade_plan.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def kind(hero, profession, main=False):
    """The ninja's type: "Force", "Chakra" or "Power" (a tank)."""
    codes = _recommend().get(hero) or REC_BY_POSITION[2 if main else POSITION_OF.get(profession, 2)]
    return REC_CODE.get(codes[0], "Force") if codes[0] in (1, 3, 101) else "Force"


def carries(fielded):
    """The carries among the fielded ninjas [(hero, profession, main, level)]: those named in
    data/jade_plan.json that are fielded, topped up to 2 with the highest-level fielded Force /
    Chakra ninjas (the team changes; Keshav 10-22). Returns (carries, fastest)."""
    roles = plan_roles()
    ids = {h for h, _p, _m, _l in fielded}
    out = [c for c in (roles.get("carries") or []) if c in ids]
    for h, prof, main, _lv in sorted(fielded, key=lambda f: -f[3]):
        if len(out) >= 2:
            break
        if not main and h not in out and kind(h, prof) in ("Force", "Chakra"):
            out.append(h)
    fastest = roles.get("fastest") if roles.get("fastest") in ids else (out[0] if out else None)
    return out, fastest


def weights(hero, profession, main=False, carry_ids=(), fastest=None):
    """{type: weight} for one ninja, by its role: a carry (carry_ids), the main character, or
    anyone else."""
    own = kind(hero, profession, main)
    if hero in carry_ids and own in ("Force", "Chakra"):
        table = CARRY
    elif main:
        table = SURVIVAL
    else:
        table = OTHER
    off = {"Force": "Chakra", "Chakra": "Force"}.get(own)
    w = {t: v for t, v in table.items() if t not in ("own", "off")}
    w.setdefault("Force", 0.0)
    w.setdefault("Chakra", 0.0)
    if own in ("Force", "Chakra"):
        w[own] = table["own"]
        w[off] = table["off"]
    else:                                   # a tank: both attack stats count only as defence
        w["Force"] = w["Chakra"] = table["off"]
    if hero == fastest:
        w["AGI"] = FASTEST_AGI
    return w


def value(layout, heroes):
    """Weighted jade value of a layout {(hero, piece uid): [template...]}."""
    total = 0.0
    for (h, _uid), gems in layout.items():
        w = heroes[h]["weights"]
        for g in gems:
            j = jade(g)
            if j:
                total += pct(*j) * w.get(j[0], 0)
    return total


def plan(heroes, pieces, jades):
    """Best layout for `jades` (a list of templates: every loose and worn jade).

    heroes: {hero: {"weights": {type: w}, "order": n}}, the fielded ninjas;
    pieces: [{"hero", "uid", "slot", "sockets", "gems": [template...] (current)}].
    Returns ({(hero, uid): [template...]}, [templates that didn't fit]). Jades that stay where
    they are keep their piece, so the number of moves stays small."""
    free = {(p["hero"], p["uid"]): p["sockets"] for p in pieces}
    have = {(p["hero"], p["uid"]): set() for p in pieces}
    out = {(p["hero"], p["uid"]): [] for p in pieces}
    where = {}                                   # template -> [(hero, uid)] where it sits now
    for p in pieces:
        for g in p["gems"]:
            where.setdefault(g, []).append((p["hero"], p["uid"]))
    left = []
    count = {h: {} for h in heroes}             # jades of each type planned per ninja so far

    def eff(h, t):
        w = heroes[h]["weights"].get(t, 0)
        if w >= 1.0 and t in ("Force", "Chakra"):
            return w                            # a carry's own type: concentrate
        return w * DECAY ** count[h].get(t, 0)

    for g in sorted((g for g in jades if jade(g)), key=lambda g: -pct(*jade(g))):
        t, lv = jade(g)
        best = None
        for h, info in sorted(heroes.items(), key=lambda kv: (-eff(kv[0], t), kv[1]["order"])):
            if info["weights"].get(t, 0) <= 0:
                continue
            spots = [k for k in out if k[0] == h and free[k] > 0 and t not in have[k]]
            if not spots:
                continue
            here = [k for k in where.get(g, []) if k in spots]
            best = here[0] if here else max(spots, key=lambda k: (free[k], -[p["slot"] for p in pieces
                                                                            if (p["hero"], p["uid"]) == k][0]))
            break
        if best is None:
            left.append(g)
            continue
        out[best].append(g)
        have[best].add(t)
        free[best] -= 1
        count[best[0]][t] = count[best[0]].get(t, 0) + 1
        if best in where.get(g, []):
            where[g].remove(best)
    return out, left


def combines(left):
    """Pairs of same-level jades among those that didn't fit: [(template, count)] to Synth."""
    from collections import Counter
    c = Counter(left)
    return [(g, n // 2) for g, n in sorted(c.items()) if n >= 2 and jade(g) and jade(g)[1] < 12]
