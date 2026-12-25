"""Use the bag's silver / coupon cards and EXP scrolls (Keshav 10-25: "use the exp on the lower level
characters and always use the silver or coupons in the bag").

- Silver cards (Lv.1-10, 14100006-14100015: "Obtain N silver") and the Coupon item (14100024):
  each main-bag stack is used whole through the bag's own Use (statehook nwUseItem).
- Ninja EXP scrolls (Small 1,000 ... Epic 500,000, Divine 500M EXP, "can't use it on the main char"): one at a
  time on the formation ninja with the lowest level, up to the main character's level (a ninja
  can't pass it), as the Team window uses them (statehook nwUseExp, the same bytes).
- EXP Books (Weak 100,000 ... Rare 2,000,000, Legendary 5,000,000; main character only: "Don't use
  it on the partners"): always on the main character (Keshav: "always use the book on the main
  character").
Each call is confirmed by SC_Backpack_UseAppliance (error 0) and followed by a gold/coupon check
(a fall stops the module for good: data/useitems_stopped; coupons may rise from a Coupon item).
Formation only; the bench is never fed.
"""
import os
import time

import statehook

NAME = "useitems"
EVERY = 15 * 60
USE_TEMPLATES = set(range(14100006, 14100016)) | {14100023, 14100024, 14101021, 14111283, 14101115,
                                                     14111342, 14111343, 14111344, 14111345, 14111346}
# Item minor 90 (CATEGORYSECOND_ExperienceReel): any ninja but the main character
NINJA_EXP = {14100001: 1_000, 14100002: 4_000, 14100003: 20_000, 14100004: 100_000, 14100005: 500_000,
             14107124: 2_000_000, 14111470: 500_000_000, 14126314: 500_000_000}
# minor 91 (MainHeroExperienceReel): the main character only (Keshav 10-25: "always use the book on
# the main character"); 14101235 is a Chinese-named test item and left out
MAIN_EXP = {14104001: 100_000, 14101108: 200_000, 14101109: 500_000, 14101110: 1_000_000,
            14101111: 2_000_000, 14101112: 5_000_000}
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = os.path.join(HERE, "data", "useitems_stopped")


def _stacks(templates):
    return [it for it in (statehook.bag() or {}).values()
            if it["template"] in templates and not it.get("temporary") and (it.get("quantity") or 0) > 0]


import config
PAIN_PROOF_THRESHOLD = int(config.get("plans.prep_proof_threshold", 550))
LV110_ORDER = tuple(config.get("plans.useitems_lv110_order") or ())
RI1_PRIORITY = tuple(config.get("plans.useitems_ri1_priority") or ())


def _bag_count(tpl):
    return sum(it.get("quantity") or 0 for it in (statehook.bag() or {}).values()
               if it["template"] == tpl and not it.get("temporary"))


def _team():
    """(main hero dict, [partner ninjas in BP-optimal leveling order])."""
    team = statehook.team() or []
    main = next((h for h in team if h.get("row") == 0), None)
    main_lv = (main.get("level") or 0) if main else 0
    active = [h for h in team if h is not main]
    pool = list(active)
    if _bag_count(14107062) + _bag_count(14107058) >= PAIN_PROOF_THRESHOLD:
        import formationplan
        seen = {h.get("hero") for h in pool}
        pool += [h for h in formationplan.prep() if h.get("hero") not in seen]
    main_logic = statehook.logic_level(main_lv) or 0
    lv110 = sorted(
        (h for h in active if (h.get("level") or 0) < 110 and (statehook.logic_level(h.get("level")) or 0) < main_logic),
        key=lambda h: (LV110_ORDER.index(h["name"]) if h["name"] in LV110_ORDER else 99,
                       h.get("level") or 0, h.get("row") or 0),
    )
    if lv110:
        return main, lv110
    cap_ri1 = min(120, main_logic)
    ri1 = []
    for name in RI1_PRIORITY:
        cand = next((h for h in pool if h.get("name") == name and (statehook.logic_level(h.get("level")) or 0) < cap_ri1), None)
        if cand:
            ri1.append(cand)
            break
    ri1_ids = {h.get("hero") for h in ri1}
    rest = sorted(
        (h for h in pool if h.get("hero") not in ri1_ids and (statehook.logic_level(h.get("level")) or 0) < main_logic),
        key=lambda h: (h.get("level") or 0, h.get("row") or 0),
    )
    return main, ri1 + rest


def ready(bot):
    if os.path.exists(STOP):
        return False
    main, others = _team()
    return bool(_stacks(USE_TEMPLATES)
                or (_stacks(NINJA_EXP) and others and main and (statehook.logic_level(others[0].get("level")) or 0) < (statehook.logic_level(main.get("level")) or 0))
                or (_stacks(MAIN_EXP) and main))


class Stop(Exception):
    pass


def _wallet():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons"), w.get("silver")


def _call(bot, state, name, args):
    import direct
    import ui
    g0, c0, s0 = _wallet()
    t = time.time()
    rc = direct.call(name, *args)
    if rc == 4 and not state.get("opened"):            # the bag UI isn't built in this load
        state["opened"] = True
        if ui.open_icon(bot, "bag"):
            time.sleep(2)
        ui.to_town(bot)
        t = time.time()
        rc = direct.call(name, *args)
    if rc != 0:
        return None, f"{name} not sent ({rc})"
    r = statehook.wait_for("SC_Backpack_UseAppliance", t, timeout=6)
    time.sleep(0.4)
    g1, c1, s1 = _wallet()
    if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
        import notify
        msg = f"gold/coupons changed during {name} ({g0}/{c0} -> {g1}/{c1})"
        open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
        notify.send("Ninja World bot", msg + ": item use stopped.", key="useitems-gold", every=0)
        raise Stop("STOP: " + msg)
    if not r or r.get("error"):
        return None, f"refused ({r})"
    return r, (s0, s1)


def run(bot):
    if os.path.exists(STOP):
        return "stopped (data/useitems_stopped: a gold/coupon change; delete it to resume)"
    import direct
    if not direct.available("__nwUseItem"):
        return "the Use sender isn't in this game load (next reload): nothing used"
    state, log = {}, []
    try:
        # silver / coupon cards, a whole stack per use
        for it in _stacks(USE_TEMPLATES):
            q = min(it["quantity"], 999)
            r, info = _call(bot, state, "__nwUseItem", (it["uid"][0], it["uid"][1], q))
            if not r:
                log.append(f"{it.get('name')}: {info}")
                break
            s0, s1 = info
            silver_note = (f" (silver +{s1 - s0:,})" if it["template"] in range(14100006, 14100016) and s0 is not None and s1 is not None and s1 != s0 else "")
            log.append(f"{it.get('name')} x{q} used" + silver_note)
        # ninja EXP: the lowest-level formation ninja, one scroll at a time, never past the main level
        main, _o = _team()
        fed = {}
        for _ in range(400):
            main, others = _team()
            stacks = sorted(_stacks(NINJA_EXP), key=lambda it: NINJA_EXP[it["template"]])   # small first
            if not stacks or not others or not main:
                break
            h = others[0]
            if (h.get("level") or 0) >= (main.get("level") or 0):
                break
            it = stacks[0]
            r, info = _call(bot, state, "__nwUseExp", (it["template"], 1, h["hero"]))
            if not r:
                log.append(f"{it.get('name')} on {h['name']}: {info}")
                break
            fed[(h["name"], it.get("name"))] = fed.get((h["name"], it.get("name")), 0) + 1
        for (who, what), n in fed.items():
            log.append(f"{what} x{n} on {who}")
        # the main character's EXP books
        for it in _stacks(MAIN_EXP) if main else []:
            q = min(it["quantity"], 99)
            lv0 = main.get("level")
            r, info = _call(bot, state, "__nwUseExp", (it["template"], q, main["hero"]))
            if not r:
                log.append(f"{it.get('name')} on {main['name']}: {info}")
                break
            log.append(f"{it.get('name')} x{q} on {main['name']} (Lv{lv0} -> Lv{statehook.level() or '?'})")
    except Stop as e:
        log.append(str(e))
    after = {h["name"]: h.get("level") for h in statehook.team() or []}
    return "; ".join(log or ["nothing to use"]) + f"; levels now {after}"
