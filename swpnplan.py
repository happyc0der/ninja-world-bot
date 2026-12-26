"""S.Wpn swap planner (docs/swpn.md; Keshav 10-25: "continue to improve it"). Read-only.

A piece's main stat = base[template] + add[template][+N] (data/swpn.json, from the game database).
Each formation ninja wears one piece per type: Blade = Force, Mirror = Chakra, Fan = Agility,
Gourd = Power. A piece can't be of higher quality than the ninja (the client refuses: "golden S
Weapon cannot be equipped on purple ninja"); the main character takes quality 5.

Role-weighted assignment across formation ninjas (carries & main prioritized), breaking cycles
cleanly using an unassigned low +0 bag dummy of the same slot. Formation only (statehook.team());
the bench is never touched.
"""
import json
import os

import statehook

HERE = os.path.dirname(os.path.abspath(__file__))
SLOT_OF_MINOR = {7: "Force", 8: "Chakra", 9: "Agility", 10: "Power"}
MAIN_QUALITY = 5
_table = None


def table():
    global _table
    if _table is None:
        with open(os.path.join(HERE, "data", "swpn.json"), encoding="utf-8") as f:
            _table = json.load(f)["templates"]
    return _table


def value(template, level):
    t = table().get(str(template))
    if not t:
        return None
    add = t["levels"].get(str(level), [0, 0, 0])[1] if level else 0
    return t["base"] + add


def slot(template):
    t = table().get(str(template))
    return SLOT_OF_MINOR.get(t["minor"]) if t else None


def quality(template):
    t = table().get(str(template))
    return t["quality"] if t else 99


def _hero_quality(h):
    q = h.get("quality") or 0
    return MAIN_QUALITY if h.get("row") == 0 or q == 0 else q


def _hero_weights(heroes):
    """({hero_id: {slot: weight}}, set(carry_ids)) using jadeplan carries/fastest/kind."""
    import jadeplan
    fielded = [(hid, h.get("profession"), h.get("row") == 0, h.get("level") or 0) for hid, h in heroes.items()]
    carries, fastest = jadeplan.carries(fielded)
    out = {}
    for hid, h in heroes.items():
        if h.get("row") == 0:
            out[hid] = {"Power": 1.60, "Agility": 1.50, "Force": 1.00, "Chakra": 0.30}
        elif hid in carries:
            k = jadeplan.kind(hid, h.get("profession"))
            if k == "Chakra":
                out[hid] = {"Chakra": 1.50, "Agility": 1.40 if hid == fastest else 1.00, "Power": 1.00, "Force": 0.25}
            else:
                out[hid] = {"Force": 1.50, "Power": 1.00, "Agility": 0.90, "Chakra": 0.25}
        elif jadeplan.kind(hid, h.get("profession")) == "Power":
            out[hid] = {"Power": 1.30, "Agility": 0.80, "Force": 0.20, "Chakra": 0.20}
        else:
            out[hid] = {"Force": 0.90, "Power": 0.85, "Agility": 0.85, "Chakra": 0.25}
    return out, set(carries)


def _piece_tier(template):
    return (table().get(str(template)) or {}).get("tier") or 0


def _score_piece(p, hid, slot_name, weights, carries):
    val = p["value"]
    w = weights[hid][slot_name]
    bonus = 0.0
    if hid in carries and _piece_tier(p["template"]) >= 5 and slot_name in ("Chakra", "Force") and w >= 1.4:
        bonus = 500.0
    return (val + bonus) * w


def _free_merge_value(template, extra_dupes):
    """Effective main-stat value of a +0 piece after enhancing strictly with `extra_dupes` +0 copies."""
    t = table().get(str(template))
    if not t:
        return 0
    lv, left = 0, max(0, int(extra_dupes))
    while str(lv + 1) in (t.get("levels") or {}):
        need = t["levels"][str(lv + 1)][0]
        if left < need:
            break
        left -= need
        lv += 1
    return value(template, lv) or t["base"]


def plan():
    """[(hero dict, new piece, old piece or None, gain)] in the order to mount; None without the
    tap. Role-weighted assignment across formation ninjas (carries & main prioritized), breaking
    cycles cleanly using an unassigned low +0 bag dummy of the same slot."""
    import collections
    import direct
    import itertools
    team, gear, bag = statehook.team(), statehook.equipment(), statehook.bag()
    if not team or not gear or bag is None:
        return None

    can_enhance_now = (direct.available("__nwSWpnEnhance")
                       and not os.path.exists(os.path.join(HERE, "data", "swpn_enhance_stopped")))
    dup_counts = collections.Counter(it["template"] for it in bag.values()
                                     if it.get("category") == "treasure" and not it.get("temporary")
                                     and not (it.get("level") or 0))
    talisman_cnt = sum(it.get("quantity") or 1 for it in bag.values()
                       if it.get("template") == TALISMAN and not it.get("temporary"))

    def piece(it, owner=None):
        lv = it.get("level") or 0
        tpl = it["template"]
        raw_val = value(tpl, lv)
        eff_val = raw_val
        if (can_enhance_now and owner is None and lv == 0 and raw_val
                and _piece_tier(tpl) >= FALLBACK_MIN_TIER):
            extra = dup_counts[tpl] - 1 + (talisman_cnt if slot(tpl) in PRIMARY_TALISMAN_SLOTS else 0)
            eff_val = max(raw_val, _free_merge_value(tpl, extra))
        return dict(uid=tuple(it["uid"]), template=tpl, level=lv, owner=owner,
                    name=it.get("name") or str(tpl), value=raw_val, eff_value=eff_val)

    def _eff_ok(p, cur):
        return (can_enhance_now and p["owner"] is None and p["eff_value"] > p["value"] and cur is not None
                and _piece_tier(cur["template"]) < _piece_tier(p["template"])
                and (slot(p["template"]) not in PRIMARY_TALISMAN_SLOTS
                     or str((cur["level"] or 0) + 1) not in ((table().get(str(cur["template"])) or {}).get("levels") or {})))

    def score_for(p, hid, sl, cur):
        if _eff_ok(p, cur):
            return _score_piece(dict(p, value=p["eff_value"]), hid, sl, weights, carries)
        return _score_piece(p, hid, sl, weights, carries)

    heroes = {h["hero"]: h for h in team}
    weights, carries = _hero_weights(heroes)
    pool = [piece(it) for it in bag.values()
            if it.get("category") == "treasure" and not it.get("temporary") and value(it["template"], it.get("level") or 0)]
    worn = {}
    for hid in heroes:
        for it in (gear.get(hid) or {}).get("items", []):
            if it["kind"] == "treasure" and slot(it["template"]) and value(it["template"], it.get("level") or 0):
                worn[(hid, slot(it["template"]))] = piece(it, hid)
    out = []
    for s in ("Force", "Chakra", "Agility", "Power"):
        slot_pool = [p for p in pool if slot(p["template"]) == s]
        items = slot_pool + [p for (h, sl), p in worn.items() if sl == s]
        hids = list(heroes)
        cands = {}
        for hid in hids:
            h = heroes[hid]
            cur = worn.get((hid, s))
            ok = sorted((p for p in items if quality(p["template"]) <= _hero_quality(h)),
                        key=lambda p: (-score_for(p, hid, s, cur), -p["eff_value"], -p["value"]))
            base = [cur] if cur else [None]
            extra = [p for p in ok[:6] if not cur or p["uid"] != cur["uid"]]
            cands[hid] = base + extra
        cur_combo = tuple(worn.get((hid, s)) for hid in hids)
        cur_score = round(sum(_score_piece(p, hid, s, weights, carries) for hid, p in zip(hids, cur_combo) if p), 2)
        cur_raw = sum(p["value"] for p in cur_combo if p)
        best, best_key = cur_combo, (cur_score, cur_raw, len(hids))
        for combo in itertools.product(*(cands[h] for h in hids)):
            uids = [p["uid"] for p in combo if p]
            if len(uids) != len(set(uids)):
                continue
            if any(p is None and worn.get((hid, s)) is not None for hid, p in zip(hids, combo)):
                continue                                 # never strip an occupied slot
            # Prevent two heroes from double-counting the same +0 bag copy pool
            eff_tpls = [p["template"] for hid, p in zip(hids, combo) if p and _eff_ok(p, worn.get((hid, s)))]
            if len(eff_tpls) != len(set(eff_tpls)):
                continue
            kept = sum(1 for hid, p in zip(hids, combo) if p and worn.get((hid, s)) and p["uid"] == worn[(hid, s)]["uid"])
            score = round(sum(score_for(p, hid, s, worn.get((hid, s))) for hid, p in zip(hids, combo) if p), 2)
            raw = sum(p["eff_value"] if _eff_ok(p, worn.get((hid, s))) else p["value"]
                      for hid, p in zip(hids, combo) if p)
            key = (score, raw, kept)
            if key > best_key:
                best, best_key = combo, key
        if best_key[0] <= cur_score + 1e-6 and best_key[1] <= cur_raw:
            continue
        moves = []
        used_uids = {p["uid"] for p in best if p}
        for hid, p in zip(hids, best):
            cur = worn.get((hid, s))
            if p and (not cur or p["uid"] != cur["uid"]):
                moves.append((hid, p, cur))
        # Order moves cleanly; break cycles with an unassigned bag dummy if one exists
        pending, freed = list(moves), set()
        while pending:
            progress = False
            for m in list(pending):
                hid, p, cur = m
                if p["owner"] is None or p["uid"] in freed:
                    out.append((heroes[hid], p, cur, p["value"] - (cur["value"] if cur else 0)))
                    if cur:
                        freed.add(cur["uid"])
                    pending.remove(m)
                    progress = True
            if not progress:
                hid0, p0, cur0 = pending[0]
                dummies = [d for d in slot_pool if d["uid"] not in used_uids and d["uid"] not in freed
                           and quality(d["template"]) <= _hero_quality(heroes[hid0])]
                if not dummies or not cur0:
                    break
                dummy = min(dummies, key=lambda d: (d["level"], d["value"]))
                used_uids.add(dummy["uid"])
                out.append((heroes[hid0], dummy, cur0, dummy["value"] - cur0["value"]))
                freed.add(cur0["uid"])
                pending[0] = (hid0, p0, dummy)
    return out


TALISMAN = 14100019                  # S Weapon Enhance Talisman: stands in for a copy
PRIMARY_TALISMAN_SLOTS = ("Agility", "Power")
FALLBACK_TALISMAN_SLOTS = ("Chakra", "Force")
FALLBACK_MIN_TIER = 5
TALISMAN_SLOTS = PRIMARY_TALISMAN_SLOTS   # kept for compatibility; see talisman_allowed()


def talisman_allowed(worn_list, template):
    """True if Enhance Talismans may be spent on `template`. Always allows Agility/Power; allows
    Tier>=5 Chakra/Force only when no worn Agility/Power piece still has a next enhance level."""
    sl = slot(template)
    if sl in PRIMARY_TALISMAN_SLOTS:
        return True
    if sl not in FALLBACK_TALISMAN_SLOTS or _piece_tier(template) < FALLBACK_MIN_TIER:
        return False
    for it in worn_list:
        tpl = it.get("template")
        if slot(tpl) in PRIMARY_TALISMAN_SLOTS:
            t = table().get(str(tpl)) or {}
            lv = it.get("level") or 0
            if str(lv + 1) in (t.get("levels") or {}):
                return False
    return True


def enhance_plan():
    """[(hero dict, worn piece, steps)]: formation S.Wpns whose next steps the bag pays for in full:
    same-template +0 copies first, then Enhance Talismans (Agility/Power first, then Tier>=5
    Chakra/Force when all Fans/Gourds are maxed)."""
    import collections
    team, gear, bag = statehook.team(), statehook.equipment(), statehook.bag()
    if not team or not gear or bag is None:
        return None
    heroes = {h["hero"]: h for h in team}
    weights, _carries = _hero_weights(heroes)
    copies = collections.Counter(it["template"] for it in bag.values()
                                 if it.get("category") == "treasure" and not it.get("temporary")
                                 and not (it.get("level") or 0))
    talismans = sum(it["quantity"] for it in bag.values() if it["template"] == TALISMAN and not it.get("temporary"))
    worn = []
    for h in sorted(team, key=lambda h: h["row"]):
        for it in (gear.get(h["hero"]) or {}).get("items", []):
            t = table().get(str(it["template"]))
            if it["kind"] == "treasure" and t:
                worn.append(dict(h=h, it=it, t=t, lv=it.get("level") or 0, steps=0))
    worn_blocked = []
    while True:
        open_ = [w for w in worn if str(w["lv"] + 1) in w["t"]["levels"] and w not in worn_blocked]
        if not open_:
            break
        cur_items = [dict(template=w["it"]["template"], level=w["lv"]) for w in worn]
        w = min(open_, key=lambda w: (
            0 if slot(w["it"]["template"]) in PRIMARY_TALISMAN_SLOTS else 1,
            -weights[w["h"]["hero"]][slot(w["it"]["template"])],
            max(0, w["t"]["levels"][str(w["lv"] + 1)][0] - copies[w["it"]["template"]]),
            w["t"]["levels"][str(w["lv"] + 1)][0],
            w["h"]["row"],
        ))
        need = w["t"]["levels"][str(w["lv"] + 1)][0]
        own = copies[w["it"]["template"]]
        usable = talismans if talisman_allowed(cur_items, w["it"]["template"]) else 0
        if own + usable < need:
            worn_blocked.append(w)
            continue
        copies[w["it"]["template"]] = max(0, own - need)
        talismans -= max(0, need - own)
        w["lv"] += 1
        w["steps"] += 1
    return [(w["h"], dict(uid=tuple(w["it"]["uid"]), template=w["it"]["template"], level=w["it"].get("level") or 0,
                          name=w["it"].get("name") or w["t"]["name"]), w["steps"]) for w in worn if w["steps"]]


if __name__ == "__main__":
    for h, new, old, gain in plan() or []:
        print(f"{h['name']:18s} {slot(new['template']):8s} {old['name'] + ' +' + str(old['level']) if old else '(empty)':22s}"
              f" -> {new['name']} +{new['level']}  ({old['value'] if old else 0} -> {new['value']}, {gain:+d})")
    for h, p, steps in enhance_plan() or []:
        print(f"{h['name']:18s} enhance {p['name']} +{p['level']} -> +{p['level'] + steps} "
              f"({value(p['template'], p['level'])} -> {value(p['template'], p['level'] + steps)})")
