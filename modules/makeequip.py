"""Make Equip (Keshav 10-25: "also automate make equip with trials for the gear drops"; "only make
the gear when it can replace the full set").

Trials (Warlord / God Hard) drop the Thunder Spirit materials and the Lv94-95 story stages Thunder
Jade; a Thunder Spirit piece (Lv90, golden) is 100 Thunder Jade + 20 of its slot's material + 8,000
silver. data/makeequip_plan.json lists the ninjas in order; each gets a FULL Thunder Spirit set:
the weapon of the type it wears (Kunai / Shuriken / Scroll), Headband, Armor, Coat, Boots, Belt
(6-pc: Power +1,500, Force/Chakra +750, +5% damage rate, above every set the formation wears).
Formation only.

The first ninja whose set isn't complete is the target. Its remaining pieces are made only when ALL
of them can be, together: every material in the MAIN bag in full for the whole lot, silver above the
cost, a free bag slot per piece, the ninja at least Lv90, and every worn piece's jades movable by
Inherit (same socket count) or none. Otherwise the materials wait for it (a later ninja doesn't take
them), unless the blocker isn't materials (jades in 4-socket pieces, level): then the next ninja is
looked at. Per piece, each confirmed by the server and followed by a gold/coupon check (any change
stops the module for good: data/makeequip_stopped):
1. make: statehook nwMakeEquip (CS_Equip_Make [u32 template]; no gold flag, the server fills a
   missing material with gold, which is why the materials are checked first);
2. Inherit the worn piece's fortify onto the new one (free; jades along when it has any);
3. mount the new piece (the old one goes back to the bag; sellstale sells it below the level tier).
Battle Points before and after a set are compared: a drop writes the stop file and notifies (the
headband is the doubtful piece: a fortified purple headband may out-stat a golden one). The Smithy UI
must be built for the replies: the Fortify window is opened once per run before the first send.
"""
import json
import os
import time

import statehook

NAME = "makeequip"
EVERY = 60 * 60
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(HERE, "data", "makeequip_plan.json")
STOP = os.path.join(HERE, "data", "makeequip_stopped")
BP_DIP = 2500
SLOT_OF = {"Kunai": 0, "Shuriken": 0, "Scroll": 0, "Headband": 1, "Armor": 2, "Coat": 3, "Boots": 4, "Belt": 5}


def _recipes():
    import direct
    return direct._recipes()


def _plan():
    import config
    with open(config.data_path("makeequip_plan.json"), encoding="utf-8") as f:
        return json.load(f)


def _expand_names(names, team_list):
    """Expand '$main' and '$team' placeholders into actual hero names."""
    if not names:
        return []
    main_h = next((h for h in team_list if h.get("row") == 0), None)
    main_name = main_h.get("name") if main_h else None
    out, seen = [], set()
    for entry in names:
        if entry == "$main":
            cands = [main_name] if main_name else []
        elif entry == "$team":
            cands = [h.get("name") for h in sorted(team_list, key=lambda x: x.get("row") or 0) if h.get("name")]
        else:
            cands = [entry]
        for nm in cands:
            if nm and nm not in seen:
                out.append(nm)
                seen.add(nm)
    return out


def _owned(template):
    """Units of `template` in the main bag (the client's Make Equip counts Character.Materials)."""
    return sum(it.get("quantity") or 0 for it in (statehook.bag() or {}).values()
               if it["template"] == template and not it.get("temporary"))


def _worn(hero_id, slot):
    gear = (statehook.equipment() or {}).get(hero_id) or {}
    return next((it for it in gear.get("items", []) if it["kind"] == "equipment" and it["slot"] == slot), None)


def _bag_piece(tpl):
    """Best main-bag (non-temporary) equipment piece matching `tpl` (including gemmed pieces!)."""
    matches = [it for it in (statehook.bag() or {}).values()
               if it.get("template") == tpl and not it.get("temporary")
               and it.get("category") == "equipment"]
    if not matches:
        return None
    return max(matches, key=lambda it: (it.get("level") or 0, it.get("enchant") or 0, len(it.get("gems") or [])))


def _infer_weapon_tpl(plan, recipes, hero_id):
    """When slot 0 is empty (e.g. post-RI strip), pick the best matching weapon template in bag."""
    w_tpls = list((plan.get("weapon_of") or {}).values())
    if not w_tpls:
        return None
    best_tpl, best_key = None, None
    for wt in w_tpls:
        bp = _bag_piece(wt)
        if bp:
            k = (bp.get("level") or 0, bp.get("enchant") or 0, len(bp.get("gems") or []))
            if best_key is None or k > best_key:
                best_tpl, best_key = wt, k
    if best_tpl is not None:
        return best_tpl
    if hero_id and hero_id < 11200000:
        return next((wt for wt in w_tpls if wt in (14200241, 14200181, 14200151)), None)
    return None


def _higher_tier_bag_exists(slot, cur_lv, recipes, hero_lv=None):
    """True if bag already holds a non-temporary equipment piece for `slot` with level > `cur_lv`
    that `hero_lv` can actually equip."""
    for it in (statehook.bag() or {}).values():
        if it.get("temporary") or it.get("category") != "equipment":
            continue
        r = recipes.get(str(it.get("template")))
        if not r or SLOT_OF.get(r.get("slot")) != slot or (r.get("level") or 0) <= (cur_lv or 0):
            continue
        if hero_lv is None or statehook.level_meets(hero_lv, r.get("level") or 0):
            return True
    return False


def _wallet():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons"), w.get("silver")


def target(tier=None):
    """(hero, [(template, recipe, worn piece)] still to make, why-not or None) for the first ninja of
    the plan whose set of this tier isn't complete and isn't blocked by anything but materials; None
    when there is none. Without a tier, checks demonic -> purple_flame -> hunting -> thunder in order."""
    if tier is None:                   # the tiers use different materials: one waiting doesn't block the other
        ts = [t for t in (target("demonic"), target("demonic_4pc"), target("demonic_6pc"), target("purple_flame"),
                          target("hunting"), target("hunting_4pc"), target("hunting_armor_solo"), target("thunder")) if t]
        return next((t for t in ts if t[2] is None), ts[0] if ts else None)
    raw_plan, recipes = _plan(), _recipes()
    hunt = raw_plan.get("hunting") or {}
    demonic = raw_plan.get("demonic") or {}
    if tier == "hunting":
        plan = dict(raw_plan, sets=raw_plan.get("sets_hunting", raw_plan["sets"]),
                    weapon_of=hunt.get("weapon_of", {}), armor=hunt.get("armor", []))
        min_lv, label, min_spars = hunt.get("min_level", 999), "Hunting Soul", 0
    elif tier in ("demonic", "demonic_4pc", "demonic_6pc", "purple_flame", "hunting_4pc", "hunting_armor_solo"):
        cfg = raw_plan.get(tier) or {}
        if not cfg:
            return None
        plan = dict(raw_plan, sets=cfg.get("sets", []), weapon_of=cfg.get("weapon_of", {}),
                    armor=cfg.get("armor", []))
        min_lv, label, min_spars = cfg.get("min_level", 999), cfg.get("label", tier), cfg.get("min_spars_per_piece", 0)
    else:
        plan = raw_plan
        min_lv, label, min_spars = 0, "Thunder Spirit", 0
    items = statehook.items()
    team_list = statehook.team() or []
    team = {h["name"]: h for h in team_list}
    held = statehook.bag_held()
    cap = (statehook.latest("SC_Account_CharInfoNtf") or {}).get("bag_capacity")
    silver = _wallet()[2]
    blocked = None
    sets_hunting_expanded = _expand_names(raw_plan.get("sets_hunting", []), team_list)
    demonic_sets_expanded = _expand_names(demonic.get("sets", []), team_list)
    for name in _expand_names(plan["sets"], team_list):
        h = team.get(name)
        if not h:
            continue                                   # not fielded: never touched
        hlv = h.get("level") or 0
        if tier == "hunting" and hlv < min_lv:
            continue                                   # the other tier's ninja
        if tier == "thunder" and hlv >= hunt.get("min_level", 999):
            continue                                   # higher tier ninja
        if tier == "thunder" and name in sets_hunting_expanded:
            continue                                   # Hunting Soul comes for this ninja at Lv.100: no Thunder set first
        if tier == "purple_flame" and (hlv < min_lv or (name in demonic_sets_expanded and hlv >= demonic.get("min_level", 999))):
            continue                                   # wait for Lv110 or go straight to Demonic at Lv120+
        if tier in ("demonic", "demonic_4pc", "demonic_6pc", "hunting_4pc", "hunting_armor_solo") and hlv < min_lv:
            continue
        weapon = _worn(h["hero"], 0)
        wtpl = (plan["weapon_of"].get(str(weapon["template"] % 10)) if weapon
                else _infer_weapon_tpl(plan, recipes, h["hero"]))
        todo = []
        for tpl in ([wtpl] if wtpl else []) + plan["armor"]:
            r = recipes.get(str(tpl))
            if not r:
                continue
            slot_i = SLOT_OF[r["slot"]]
            old = _worn(h["hero"], slot_i)
            old_lv = (items.get(old["template"], {}).get("level") or 0) if old else 0
            if old and (old["template"] == tpl or old_lv >= (r["level"] or 0)):
                continue
            if _higher_tier_bag_exists(slot_i, r.get("level") or 0, recipes, hlv):
                continue
            todo.append((tpl, r, old))
        if not todo:
            continue                                   # this set is complete (or already surpassed)
        lv = max(r["level"] or 0 for _t, r, _o in todo)
        import direct
        bag_reused = {tpl: _bag_piece(tpl) for tpl, _r, _o in todo}
        craft_items = [(tpl, r, o) for tpl, r, o in todo if bag_reused[tpl] is None]
        mismatch_gems = sum(len(o.get("gems") or []) for _t, r, o in todo
                            if o and o.get("gems") and (o.get("extra_holes") or 0) != r["holes"])
        bad = ([o["name"] for _t, r, o in todo if o and o.get("gems") and (o.get("extra_holes") or 0) != r["holes"]]
               if mismatch_gems and not direct.available("__nwJadeOff") else [])
        if hlv < lv and not statehook.level_meets(hlv, lv) or bad:
            blocked = blocked or (h, todo, f"{name} is Lv{h.get('level')} (needs {lv})" if not bad else
                                  f"jades in {', '.join(bad)} can't move to 6 sockets by Inherit (take them out first)")
            continue                                   # not a materials question: the next ninja
        need = {}
        for _t, r, _o in craft_items:
            for m, n in r["materials"]:
                need[m] = need.get(m, 0) + n
        short = [f"{n - _owned(m)} more of {m}" for m, n in need.items() if _owned(m) < n]
        import state
        state.clear_need(NAME, prefix=f"{tier}:")
        for m, n in need.items():
            state.need(NAME, f"{tier}:{m}", f"{items.get(m, {}).get('name', m)} for {name}'s {label} set", _owned(m), n)
        if short:
            return h, todo, f"the whole set ({len(todo)} pieces) needs " + ", ".join(short)
        spars_needed = [tpl for tpl, _r, o in todo
                        if o and (o.get("enchant") or 0) >= 8
                        and not (bag_reused[tpl] and (bag_reused[tpl].get("enchant") or 0) >= 8)]
        if min_spars and spars_needed:
            from modules import enchant
            need_sp = len(spars_needed) * min_spars
            band_id = enchant.BAND_SPAR.get(enchant._band(lv))
            have_band = _owned(band_id) if band_id else 0
            spendable_col = max(0, _owned(enchant.COLORFUL) - enchant.RESERVE)
            if have_band + spendable_col < need_sp:
                return h, todo, f"waiting for enchant spars ({have_band}+{spendable_col} < {need_sp})"
        silver_need = sum(r["silver"] for _t, r, _o in craft_items)
        if silver_need and (silver is None or silver <= silver_need):
            return h, todo, "silver"
        slots_need = (len(craft_items) + 1 + mismatch_gems) if (craft_items or mismatch_gems) else 0
        if slots_need and (held is None or not cap or cap - held < slots_need):
            return h, todo, f"the bag needs {slots_need} free slots ({held}/{cap})"
        return h, todo, None
    return blocked


def ready(bot):
    if os.path.exists(STOP):
        return False
    try:
        t = target()
        return bool(t) and t[2] is None
    except Exception:
        return False


class Stop(Exception):
    pass


def _send(bot, state, name, args, reply):
    """One direct call (opens Smithy UI only if rc == 4), its reply, then the gold/coupon check."""
    import direct
    import ui
    g0, c0, _s = _wallet()
    t = time.time()
    rc = direct.call(name, *args)
    if rc == 4 and not state.get("smithy"):
        state["smithy"] = True
        state["opened_ui"] = True
        if ui.open_icon(bot, "fortify", "title_fortify"):
            time.sleep(1.5)
        ui.to_town(bot)
        t = time.time()
        rc = direct.call(name, *args)
    if rc != 0:
        return None, f"{name} not sent ({rc})"
    r = statehook.wait_for(reply, t, timeout=8)
    time.sleep(1.0)
    g1, c1, _s = _wallet()
    if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
        import notify
        msg = f"gold/coupons dropped during {name} ({g0}/{c0} -> {g1}/{c1})"
        open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
        notify.send("Ninja World bot", msg + ": Make Equip stopped.", key="makeequip-gold", every=0)
        raise Stop("STOP: " + msg)
    return r, None


def _mount(bot, state, hero, piece_uid, log, label):
    import direct
    t = time.time()
    direct.call("__nwMount", None, hero["hero"], piece_uid[0], piece_uid[1])
    r = statehook.wait_for("SC_Heros_Mount", t, timeout=6)
    ok = bool(r) and not r.get("error") and r.get("hero") == hero["hero"] and tuple(r.get("uid", ())) == tuple(piece_uid)
    log.append(f"{label} on {hero['name']}: " + ("mounted" if ok else f"NOT confirmed ({r})"))
    return ok


def _unmount_all_jades(bot, h, old, log):
    """Unmount every jade from `old` (index 0 repeatedly) before a mismatched-hole Inherit."""
    import direct
    import ui
    from modules import jades as jmod
    if not jmod.open_window(bot):
        log.append(f"Jade window didn't open to unmount {old['name']}")
        return False
    try:
        n_gems = len(old.get("gems") or [])
        for _ in range(n_gems):
            t = time.time()
            rc = direct.call("__nwJadeOff", h["hero"], old["uid"][0], old["uid"][1], 0)
            if rc != 0:
                log.append(f"unmount jade on {old['name']} not sent ({rc})")
                return False
            r = statehook.wait_for("SC_JadeEquipUnMount", t, timeout=6)
            if not r or r.get("result") != 0:
                log.append(f"unmount jade on {old['name']} refused ({r})")
                return False
            time.sleep(0.4)
        for _w in range(8):
            cur = _worn(h["hero"], old["slot"])
            if not cur or not cur.get("gems"):
                log.append(f"unmounted {n_gems} jade(s) from {old['name']}")
                return True
            time.sleep(0.4)
        log.append(f"jades still reported on {old['name']} after unmount")
        return False
    finally:
        ui.to_town(bot)


def _do(bot, state, h, tpl, r, log):
    slot = SLOT_OF[r["slot"]]
    old = _worn(h["hero"], slot)
    existing = _bag_piece(tpl)
    if existing:
        new = existing
        log.append(f"{r['name']} (from bag, E{new.get('enchant') or 0})")
    else:
        before = {t: _owned(t) for t, _n in r["materials"]}
        have = {u for u, it in (statehook.bag() or {}).items() if it["template"] == tpl}
        res, err = _send(bot, state, "__nwMakeEquip", (tpl,), "SC_Equip_Make")
        if err or not res or res.get("result"):
            log.append(f"{r['name']}: make {'refused (' + str(res) + ')' if res else err or 'no reply'}")
            return False
        time.sleep(0.5)
        new = next((it for u, it in (statehook.bag() or {}).items()
                    if it["template"] == tpl and u not in have and not it.get("temporary")), None)
        used = {t: before[t] - _owned(t) for t, _n in r["materials"]}
        if not new:
            log.append(f"{r['name']}: made, but the piece isn't in the main bag (temporary bag?): stopped")
            return False
        log.append(f"{r['name']} made")
        if any(used[t] != n for t, n in r["materials"]):
            log.append(f"materials used {used} differ from the recipe {r['materials']}: stopped")
            return False
    if old and (old.get("level") or 0) > 0:
        new_has_gems = bool(new.get("gems"))
        new_better_lv = (new.get("level") or 0) >= (old.get("level") or 0)
        if new_has_gems or new_better_lv:
            # Bag piece already has gems or higher/equal fortify (e.g. post-RI1 remount): never overwrite with __nwInherit.
            if old.get("gems"):
                if not _unmount_all_jades(bot, h, old, log):
                    return False
                state["unmounted_jades"] = True
            log.append(f"skip Inherit ({new.get('name', r['name'])} +{new.get('level') or 0} gems={len(new.get('gems') or [])} >= old +{old.get('level') or 0})")
        else:
            jades = 1 if old.get("gems") else 0
            if jades and (old.get("extra_holes") or 0) != r["holes"]:
                if not _unmount_all_jades(bot, h, old, log):
                    return False
                state["unmounted_jades"] = True
                jades = 0
            res, err = _send(bot, state, "__nwInherit", (old["uid"][0], old["uid"][1], new["uid"][0], new["uid"][1], jades),
                             "SC_SmithyInheritResponse")
            now = (statehook.bag() or {}).get(tuple(new["uid"])) or {}
            if err or not res or res.get("result"):
                log.append(f"Inherit {old['name']} +{old.get('level')}: refused ({err or res}), mounted at +{now.get('level', 0)}")
            else:
                log.append(f"Inherit {old['name']} +{old.get('level')} -> +{now.get('level')}" + (" (jades moved)" if jades else ""))
    return _mount(bot, state, h, tuple(new["uid"]), log, r["name"])


def run(bot):
    if os.path.exists(STOP):
        return "stopped (data/makeequip_stopped; delete it to resume)"
    import direct
    if not direct.available("__nwMakeEquip"):
        return "the Make Equip sender isn't in this game load (next reload): nothing made"
    t = target()
    if t is None:
        return "every fielded ninja wears its tier's full set (Hunting Soul at Lv.100+, else Thunder Spirit)"
    h, todo, why = t
    if why:
        return f"waiting for {h['name']}'s set: {why}"
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    had_enchant = any(o and (o.get("enchant") or 0) >= 5 for _t, _r, o in todo)
    state, log, done = {}, [], 0
    try:
        for tpl, r, _old in todo:
            if not _do(bot, state, h, tpl, r, log):
                break
            done += 1
    except Stop as e:
        log.append(str(e))
    if state.get("opened_ui"):
        import ui
        ui.to_town(bot)
    if state.get("unmounted_jades"):
        try:
            from modules import jades as jmod
            log.append("auto-jades: " + jmod.run(bot))
        except Exception as e:
            log.append(f"auto-jades failed: {e}")
    if done and had_enchant:
        try:
            from modules import enchant
            log.append("auto-enchant: " + enchant.run(bot))
        except Exception as e:
            log.append(f"auto-enchant failed: {e}")
    time.sleep(2)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    # new gear gains most once enchanted, so a small dip before that is expected (docs/bp-plan.md)
    if bp0 and bp1 and bp1 < bp0 - BP_DIP and done:
        import notify
        msg = f"Battle Points fell {bp0:,} -> {bp1:,} after {h['name']}'s new pieces"
        open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
        notify.send("Ninja World bot", msg + ": Make Equip stopped, please check.", key="makeequip-bp", every=0)
        log.append("STOP: " + msg)
    bp = f"; Battle Points {bp0:,} -> {bp1:,}" if bp0 and bp1 else ""
    return f"{h['name']}: {done} of {len(todo)} set pieces made and mounted: " + "; ".join(log) + bp
