"""Alien Invasion / Plane (act=46, TProcessorAlien): strict F2P zero-gold automation.

- Daily 1-packet AllClean sweep on cleared stages (zero-UI, runs on WORKER_DIRECT).
- Combat push for uncleared stages runs on main loop only (triggers FOnInitBattle).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "alien"
EVERY = 2 * 3600
STATE = os.path.join(lv100.HERE, "data", "alien_state.json")
MAX_LOSSES = 2


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "losses": 0, "swept": False}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _load():
    import direct
    if not direct.available("__nwPlaneLoad"):
        return None
    t = time.time()
    if direct.call("__nwPlaneLoad") != 0:
        return None
    return statehook.wait_for("SC_Plane_LoadRet", t, timeout=6)


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwPlaneLoad"):
        return False
    return time.time() >= _state().get("next", 0)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwPlaneLoad"):
        return "alien hooks unavailable"
    st = _state()
    log = []
    d = _load()
    if not d:
        st["next"] = time.time() + 1800
        _save(st)
        return "alien load failed"
    stages = list(d.get("stages") or [])

    # 1. Daily zero-UI sweep of cleared stages
    if (direct.available("__nwPlaneAllClean") and not st.get("swept")
            and any(s.get("status") == 1 for s in stages)):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwPlaneAllClean")
        r = statehook.wait_for("SC_Plane_AllCleanRet", t, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, "alien all clean"):
            log.append("STOP: gold/coupons fell on alien sweep")
            _save(st)
            return "; ".join(log)
        if r and not r.get("error"):
            st["swept"] = True
            log.append(f"swept {len(r.get('stages') or [])} Alien stage(s)")
        else:
            log.append(f"alien sweep: {r}")

    # 2. Combat push for uncleared stages (main loop ONLY — triggers FOnInitBattle)
    if (not getattr(_st_mod, "WORKER_DIRECT", False) and direct.available("__nwPlaneFight")
            and st.get("losses", 0) < MAX_LOSSES):
        uncleared = [s for s in stages if s.get("status") == 0]
        for s in uncleared:
            if st.get("losses", 0) >= MAX_LOSSES or lv100.stopped(NAME):
                break
            sid = s["id"]
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwPlaneFight", sid)
            r = statehook.wait_for("SC_Plane_FightRet", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, f"alien fight {sid}"):
                log.append("STOP: gold/coupons fell on alien fight")
                _save(st)
                return "; ".join(log)
            if not r or r.get("error"):
                log.append(f"alien fight {sid}: refused ({r})")
                st["losses"] = MAX_LOSSES
                break
            lv100.fight(bot, NAME, lambda im: ui.in_town(im))
            ui.to_town(bot)
            d2 = _load()
            new_s = next((x for x in ((d2 or {}).get("stages") or []) if x["id"] == sid), {})
            if new_s.get("status") == 1:
                log.append(f"cleared Alien stage {sid}!")
            else:
                st["losses"] = st.get("losses", 0) + 1
                log.append(f"lost Alien stage {sid} ({st['losses']}/{MAX_LOSSES})")
                break

    st["next"] = time.time() + 2 * 3600
    _save(st)
    return "; ".join(log or [f"{len(stages)} Alien stage(s) checked"])
