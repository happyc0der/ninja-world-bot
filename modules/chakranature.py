"""Chakra Nature / Five Elements (act=50, TProcessorWuxing): strict F2P zero-UI module.

Verified from SWF + 01000000.bin:
- Practice mats: 1=Wind(14111348), 2=Thunder(14111349), 3=Earth(14111350),
  4=Water(14111351), 5=Fire(14111352) — zero gold.
- Skill point card: 14111354 (Chakra Skill Point) — usable ONLY on heroes with TBaseHero.Maxpoint > 0!
- NEVER passes elementId == 0 (that is the 400-GOLD reset!). Hard-blocked in AS3, direct.ALLOWED, and here.
"""
import json
import os
import time

import lv100
import statehook

NAME = "chakranature"
EVERY = 4 * 3600
STATE = os.path.join(lv100.HERE, "data", "chakranature_state.json")
SKILL_CARD = 14111354
ELEMENT_MATS = {
    1: (14111348, "Wind"),
    2: (14111349, "Thunder"),
    3: (14111350, "Earth"),
    4: (14111351, "Water"),
    5: (14111352, "Fire"),
}


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 90 or not direct.available("__nwWuxingInfo"):
        return False
    if time.time() < _state().get("next", 0):
        return False
    return True


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 90:
        return "locked (requires Lv.90)"
    if not direct.available("__nwWuxingInfo"):
        return "chakranature hooks unavailable"
    st = _state()
    log = []
    t = time.time()
    info = statehook.wait_for("SC_Elements_Info_Ret", t, timeout=6) if direct.ok(direct.call("__nwWuxingInfo")) else None
    if not info:
        st["next"] = time.time() + 3600
        _save(st)
        return "chakranature info failed"

    # 1. Spend any account-wide element practice items (14111348..14111352, 0 gold)
    if direct.available("__nwWuxingLevelup"):
        for eid, (mid, nm) in ELEMENT_MATS.items():
            cnt = min(lv100.count(mid), 100)
            if cnt < 1:
                continue
            before = lv100.money()
            tl = time.time()
            rc = direct.call("__nwWuxingLevelup", eid, cnt)
            r = statehook.wait_for("SC_Elements_LevelUp_Ret", tl, timeout=5) if rc == 0 else None
            if lv100.guard(NAME, before, f"wuxing levelup {nm}"):
                log.append("STOP: gold/coupons fell on wuxing levelup")
                _save(st)
                return "; ".join(log)
            if r and not r.get("error"):
                log.append(f"upgraded {nm} x{cnt} (exp {r.get('exp')})")

    # 2. If any hero already has an unspent element point, activate Fire(5)/Wind(1)/Thunder(2) (NEVER 0!)
    if direct.available("__nwWuxingActive"):
        for h in (info.get("heroes") or []):
            if (h.get("point") or 0) > 0 and (h.get("bit") or 0) == 0:
                hid = h["hero"]
                before = lv100.money()
                ta = time.time()
                rc = direct.call("__nwWuxingActive", hid, 5)
                r = statehook.wait_for("SC_Elements_Active_Ret", ta, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, f"wuxing active {hid}"):
                    log.append("STOP: gold/coupons fell on wuxing active")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    log.append(f"activated Fire Chakra Nature on {hid}")

    st["next"] = time.time() + 4 * 3600
    _save(st)
    cards = lv100.count(SKILL_CARD)
    return "; ".join(log or [f"checked {len(info.get('heroes') or [])} heroes, {len(info.get('elements') or [])} elements ({cards} Chakra Skill Points held; waiting for Maxpoint>0 hero)"])
