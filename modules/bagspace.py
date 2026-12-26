"""Bag space (Keshav 10-25: "there is a lot of space being taken up in the bag fix it" / "either
sell or use them if possible").

On 10-25 the main bag held 196/211 stacks, 84 of them S.Wpns, and the Temp Vault (the temporary
bag: overflow while the bag is full) 49 more. Everything here works from the server's own bag
(statehook.bag()), one stack per call through the client's own methods (statehook nwSellItem /
nwDepotToBag), each confirmed by its reply:

1. **Sell dead weight** (silver only):
   - S.Wpns of tier 1-4 that no formation ninja will wear or feed: a template counts as needed
     while a formation ninja wears it below its max +N (its +0 copies are Enhance materials), and
     any piece swpnplan.plan() would mount is kept. Tier 5+ is never sold.
   - accessories: every bag copy of a template a formation ninja already wears (Keshav 10-25: "no
     need for all those dupes"), else everything beyond the first copy (10-20: "delete all the
     copies and keep only one"); never KEEP_DUPLICATES.
   - One of each template is otherwise kept (the highest +N), so a ninja moved into the formation
     later still has a piece, except a replaced piece (Keshav 10-28: "sell the leftover waste"):
     one worth no more (accplan.value: base + its enhance) than what every formation ninja wears
     in that slot, and low enough for them to wear (so it isn't a piece for later). The
     accessories module mounts anything better first, so what's left of those is waste.
2. **Move the Temp Vault in** while more than RESERVE slots are free, the stacks that are worth the
   most first: S.Wpns the formation needs, then materials and items, then the rest.
3. **Use the copies**: swpn's free enhance (+0 copies only, each step covered in full).
4. Sell again (dead weight that came in from the Temp Vault).

5. **Lower-tier crafting materials** (Keshav 10-28: "sell all the materials that are from lower
   tiers, current tier is level 100"): a material every Make Equip recipe that uses it is below
   KEEP_FROM_LEVEL, per the game's recipe table (data/equip_recipes.json), and the Wind Spirit ones
   (Lv.90 q4, below Thunder Spirit at the same level and cost). The Lv.90 Thunder materials and
   Thunder Jade stay while KEEP_FROM_LEVEL is 90: they still make Thunder sets for the ninjas below
   Lv.100, who can't wear the Lv.100 Hunting Soul set yet.

Gold and coupons are compared after every call: any change stops the module for good
(data/bagspace_stopped, a toast). Other materials, items, jades, gems and equipment are never sold.
"""
import os
import time

import statehook
import swpnplan

NAME = "bagspace"
EVERY = 30 * 60
RESERVE = 6                  # free main-bag slots always left for loot
KEEP_DUPLICATES = ("yaksa power", "branded agility")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = os.path.join(HERE, "data", "bagspace_stopped")


def _max_level(template):
    t = swpnplan.table().get(str(template))
    return max(int(k) for k in t["levels"]) if t and t["levels"] else 0


def _needed():
    """S.Wpn templates a formation ninja wears below max (their copies feed Enhance), and the
    uids swpnplan.plan() would mount. None without the tap."""
    team, gear = statehook.team(), statehook.equipment()
    if not team or not gear:
        return None
    need = set()
    for h in team:
        for it in (gear.get(h["hero"]) or {}).get("items", []):
            if it["kind"] == "treasure" and (it.get("level") or 0) < _max_level(it["template"]):
                need.add(it["template"])
    mount = {new["uid"] for _h, new, _o, _g in swpnplan.plan() or []}
    return need, mount


KEEP_FROM_LEVEL = 90                  # materials of recipes at this level and above stay, until...
SELL_THUNDER_AT = 100                 # ...every formation ninja reaches this level (Keshav 10-28: keep the
                                      # Thunder materials until Madara, Naruto and Neji reach Lv.100, then sell)
WIND = set(range(14300080, 14300088))        # Wind Spirit (Lv.90 q4)
SPIRITHUNT_Q4 = set(range(14300097, 14300105))  # Lv.100 q4, dominated by Hunting Soul q5
WATERFOG_Q4 = set(range(14300114, 14300122))    # Lv.110 q4, dominated by Purple Flame q5
VIOLET_Q4 = set(range(14300131, 14300139))      # Lv.120 q4, dominated by Demonic q5
DEAD_Q4 = WIND | SPIRITHUNT_Q4 | WATERFOG_Q4 | VIOLET_Q4
EXPIRED_NORMAL = {14121006}                     # June Collections: 0 active shop rows in 01000000.bin
PROTECTED_RI_MATS = set(range(14300198, 14300208)) | {14300218} | set(range(99001001, 99001009)) | {99002009}


def _protected_item(it):
    """Never sell ANY enhanced, enchanted, or gemmed equip/accessory/medal/treasure."""
    return (it.get("level") or 0) > 0 or (it.get("enchant") or 0) > 0 or bool(it.get("gems"))


def _planned_equip_templates():
    try:
        from modules import sellstale
        return set(sellstale._planned_templates() or ())
    except Exception:
        return set()


def _dead_materials():
    """{material template: its highest recipe level} for crafting materials only used below
    KEEP_FROM_LEVEL (plus dominated q4 tiers), from the recipe table."""
    import json
    try:
        recipes = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                              "data", "equip_recipes.json"), encoding="utf-8"))["recipes"]
    except (OSError, ValueError, KeyError):
        return {}
    top = {}
    for r in recipes.values():
        for m, _n in r["materials"]:
            top[m] = max(top.get(m, 0), r["level"])
    team = statehook.team() or []
    keep = SELL_THUNDER_AT if team and all((h.get("level") or 0) >= SELL_THUNDER_AT for h in team) else KEEP_FROM_LEVEL
    return {m: lv for m, lv in top.items() if lv < keep or m in DEAD_Q4}


def sell_plan():
    """[(stack, why)] of main-bag stacks to sell, or None without the tap."""
    bag, needed = statehook.bag(), _needed()
    if bag is None or needed is None:
        return None
    need, mount = needed
    # accessory templates the formation already wears: a bag copy of one is a dupe (Keshav 10-25:
    # "there are many accessories in the bag can you clean it up? i don't think there is a need for
    # all those dupes"; the formation's 40 accessory slots were all filled)
    gear = statehook.equipment() or {}
    team_list = statehook.team() or []
    worn_acc = {it["template"] for h in team_list for it in (gear.get(h["hero"]) or {}).get("items", [])
                if it["kind"] == "accessory"}
    any_missing_acc = any(
        sum(1 for it in (gear.get(h["hero"]) or {}).get("items", []) if it["kind"] == "accessory") < 8
        for h in team_list
    )
    any_missing_eq = any(
        sum(1 for it in (gear.get(h["hero"]) or {}).get("items", []) if it["kind"] == "equipment") < 6
        for h in team_list
    )
    acc_swap_uids = set()
    try:
        from modules import accessories
        acc_swap_uids = {tuple(s["uid"]) for _h, _hid, s, _c in (accessories.swap_plan() or []) if s and s.get("uid")}
    except Exception:
        pass
    planned_eq = _planned_equip_templates()
    worn_tr_tiers = [swpnplan.table().get(str(it["template"]), {}).get("tier", 0)
                     for h in team_list for it in (gear.get(h["hero"]) or {}).get("items", [])
                     if it["kind"] == "treasure"]
    all_tier2_plus = bool(team_list and worn_tr_tiers and min(worn_tr_tiers) >= 2)
    groups, out, dead = {}, [], _dead_materials()
    replaced = _replaced_accessories(bag, gear)
    for it in bag.values():
        if it.get("temporary"):
            continue
        cat, tpl = it.get("category"), it["template"]
        if tpl in PROTECTED_RI_MATS or cat == "medal":
            continue
        if cat in ("treasure", "accessory", "equipment") and _protected_item(it):
            continue
        if cat == "equipment":
            continue
        if cat == "treasure":
            t = swpnplan.table().get(str(tpl))
            if not t or t["tier"] >= 5 or tpl in need or tuple(it["uid"]) in mount:
                continue
        elif cat == "accessory":
            if any_missing_acc or tuple(it["uid"]) in acc_swap_uids:
                continue
            if any(k in (it.get("name") or "").lower() for k in KEEP_DUPLICATES):
                continue
        elif cat == "material" and tpl in dead:
            out.append((it, f"Lv.{dead[tpl]} crafting material (dead/dominated tier)"))
            continue
        elif cat == "normal" and tpl in EXPIRED_NORMAL:
            out.append((it, "expired event currency (0 shop rows)"))
            continue
        else:
            continue
        groups.setdefault((cat, tpl), []).append(it)
    for (cat, tpl), its in groups.items():
        its.sort(key=lambda it: -(it.get("level") or 0))
        if cat == "accessory" and tpl in worn_acc:
            out += [(it, "accessory the formation already wears") for it in its]
            continue
        if cat == "accessory":
            out += [(it, replaced[tuple(it["uid"])]) for it in its[:1] if tuple(it["uid"]) in replaced]
        if cat == "treasure":
            tier = swpnplan.table().get(str(tpl), {}).get("tier", 99)
            if all_tier2_plus and tier <= 3:
                out += [(it, f"dead Tier-{tier} S.Wpn (nobody wears or feeds)") for it in its]
                continue
        why = "S.Wpn nobody in the formation wears or feeds" if cat == "treasure" else "spare accessory"
        out += [(it, why) for it in its[1:]]          # the best copy of each template stays
    return out


def _replaced_accessories(bag, gear):
    """{uid: why} of bag accessories worth no more than every formation ninja's piece in their slot
    (accplan.value, which counts the enhance), with every formation ninja at or above their level."""
    import accplan
    team = statehook.team() or []
    if not team:
        return {}
    worn = {}                                   # minor -> [value of each fielded ninja's piece]
    for h in team:
        for it in (gear.get(h["hero"]) or {}).get("items", []):
            b = accplan.base().get(it["template"])
            if it["kind"] == "accessory" and b:
                worn.setdefault(b["minor"], []).append(accplan.value(it["template"], it["level"]) or 0)
    low = min(h["level"] for h in team)
    out = {}
    for it in bag.values():
        b = accplan.base().get(it["template"])
        if it.get("category") != "accessory" or it.get("temporary") or not b or b["level"] > low:
            continue
        v, vals = accplan.value(it["template"], it.get("level") or 0), worn.get(b["minor"], [])
        if v is not None and len(vals) == len(team) and v <= min(vals):
            out[tuple(it["uid"])] = f"replaced accessory (worth {v:.0f}, every formation ninja wears {min(vals):.0f}+)"
    return out


def move_plan():
    """Temp Vault stacks in the order to move them, or None without the tap."""
    bag, needed = statehook.bag(), _needed()
    if bag is None or needed is None:
        return None
    need, _mount = needed

    def rank(it):
        t = swpnplan.table().get(str(it["template"])) if it.get("category") == "treasure" else None
        if t and (it["template"] in need or t["tier"] >= 5):
            return 0
        if it.get("category") in ("material", "normal", "gem"):
            return 1
        return 2
    return sorted((it for it in bag.values() if it.get("temporary")), key=rank)


def ready(bot):
    if os.path.exists(STOP) or not statehook.live():
        return False
    s, m = sell_plan(), move_plan()
    return bool(s) or (bool(m) and _free() > RESERVE)


def _free():
    held = statehook.bag_held()
    cap = (statehook.latest("SC_Account_CharInfoNtf") or {}).get("bag_capacity")
    return (cap - held) if held is not None and cap else 0


def _wallet():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons"), w.get("silver")


class Stop(Exception):
    pass


def _call(bot, state, name, uid, *extra, reply):
    """One direct call, the bag UI built first if needed; gold/coupons checked after it. The
    server's reply dict, or None."""
    import direct
    import ui
    g0, c0, _s = _wallet()
    t = time.time()
    rc = direct.call(name, uid[0], uid[1], *extra)
    if rc == 4 and not state.get("opened"):           # the bag UI isn't built in this load
        state["opened"] = True
        if ui.open_icon(bot, "bag"):
            time.sleep(2)
        ui.to_town(bot)
        t = time.time()
        rc = direct.call(name, uid[0], uid[1], *extra)
    if rc != 0:
        state["error"] = f"{name} not sent ({rc})"
        return None
    r = statehook.wait_for(reply, t, timeout=5)
    time.sleep(0.6)
    g1, c1, _s = _wallet()
    if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
        import notify
        msg = f"gold/coupons dropped during {name} ({g0}/{c0} -> {g1}/{c1})"
        open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
        notify.send("Ninja World bot", msg + ": bag cleaning stopped.", key="bagspace-gold", every=0)
        raise Stop("STOP: " + msg)
    return r


def _sell(bot, state, log):
    sold = {}
    for it, _why in sell_plan() or []:
        uid = tuple(it["uid"])
        now = (statehook.bag() or {}).get(uid)
        if not now or now.get("temporary") or now["template"] != it["template"]:
            continue                                  # gone or moved since the plan
        r = _call(bot, state, "__nwSellItem", uid, now.get("quantity") or 1, reply="SC_Backpack_SellItem")
        if r is None or r.get("error"):
            log.append(f"{it.get('name')}: sale refused ({state.pop('error', None) or r})")
            break
        sold[it.get("name") or it["template"]] = sold.get(it.get("name") or it["template"], 0) + 1
    if sold:
        log.append("sold " + ", ".join(f"{n} x{c}" for n, c in sold.items()))
    return sum(sold.values())


def _move(bot, state, log):
    moved = 0
    for it in move_plan() or []:
        if _free() <= RESERVE:
            break
        uid = tuple(it["uid"])
        if not (statehook.bag() or {}).get(uid, {}).get("temporary"):
            continue
        r = _call(bot, state, "__nwDepotToBag", uid, reply="SC_Backpack_DepotToBag")
        if r is None or r.get("error"):
            log.append(f"{it.get('name')}: move refused ({state.pop('error', None) or r})")
            break
        moved += 1
    if moved:
        log.append(f"moved {moved} stacks in from the Temp Vault")
    return moved


def run(bot):
    if os.path.exists(STOP):
        return "stopped (data/bagspace_stopped: a gold/coupon change; delete it to resume)"
    if sell_plan() is None:
        return "no server data (state tap): nothing done"
    import direct
    if not direct.available("__nwSellItem"):
        return "the sell sender isn't in this game load (next reload): nothing done"
    held0, temp0 = statehook.bag_held(), sum(1 for it in (statehook.bag() or {}).values() if it.get("temporary"))
    silver0 = _wallet()[2]
    state, log = {}, []
    try:
        _sell(bot, state, log)
        if _move(bot, state, log):
            from modules import swpn
            try:
                swpn._enhance(bot, log)
            except StopIteration:
                pass
            _sell(bot, state, log)
    except Stop as e:
        log.append(str(e))
    held1, temp1 = statehook.bag_held(), sum(1 for it in (statehook.bag() or {}).values() if it.get("temporary"))
    silver1 = _wallet()[2]
    gain = f", silver +{silver1 - silver0:,}" if silver0 is not None and silver1 is not None else ""
    return "; ".join(log or ["nothing to sell or move"]) + f"; bag {held0} -> {held1}, Temp Vault {temp0} -> {temp1}{gain}"
