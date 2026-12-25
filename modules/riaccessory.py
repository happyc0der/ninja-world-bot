"""Transmigration Accessory / Ryuchi Cave (act=37, TProcessorTransmigrationAccessory): strict F2P.

Verified from SWF + CombinServer DB:
- 1RI camp: 10001 Ryuchi Cave (stages 100001..100008, open Lv.1001).
- Craft 1RI Hermit Accessories 99000001..99000008: 500K silver + 99002009 x135 + 9900100{i} x45.
- NEVER calls 0x01816102 ResetCampaign_Req. Combat pushes run only on main loop (not WORKER_DIRECT).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "riaccessory"
EVERY = 2 * 3600
STATE = os.path.join(lv100.HERE, "data", "riaccessory_state.json")
CAMP_ID, START_STAGE, STAGE_COUNT = 10001, 100001, 8
MAT_CORE = 99002009
CORE_COST, PART_COST, SILVER_FLOOR = 135, 45, 5_000_000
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
    if not direct.available("__nwRIAccInfo"):
        return None
    t = time.time()
    if direct.call("__nwRIAccInfo") != 0:
        return None
    d = statehook.wait_for("SC_TransmigrationAccessory_BaseInfo_Ret", t, timeout=6)
    return d if (d and not d.get("error")) else None


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwRIAccInfo"):
        return False
    return time.time() >= _state().get("next", 0)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwRIAccInfo"):
        return "riaccessory hooks unavailable"
    st = _state()
    log = []
    d = _load()
    if not d:
        st["next"] = time.time() + 1800
        _save(st)
        return "riaccessory load failed"
    c = next((x for x in (d.get("camps") or []) if x["camp_id"] == CAMP_ID), {})
    cur, best = c.get("cur") or 0, c.get("best") or 0

    # 1. Daily zero-UI sweep (AutoFight)
    if direct.available("__nwRIAccAutoFight") and not st.get("swept") and best > 0 and cur < best:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwRIAccAutoFight", CAMP_ID)
        r = statehook.wait_for("SC_TransmigrationAccessory_AutoFight_Ret", t, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, "riacc sweep"):
            log.append("STOP: gold/coupons fell on riacc sweep")
            _save(st)
            return "; ".join(log)
        if r and not r.get("error"):
            st["swept"] = True
            log.append(f"swept Ryuchi Cave ({len(r.get('items') or [])} drops)")
        else:
            log.append(f"sweep Ryuchi Cave: {r}")

    # 2. Craft any 1RI Hermit Accessory fully covered by bag mats + silver floor
    if direct.available("__nwRIAccMake"):
        for idx in range(1, 9):
            silver = (statehook.wallet() or {}).get("silver") or 0
            if silver < SILVER_FLOOR:
                break
            if lv100.count(MAT_CORE) < CORE_COST or lv100.count(99001000 + idx) < PART_COST:
                continue
            tpl = 99000000 + idx
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwRIAccMake", tpl)
            r = statehook.wait_for("SC_TransmigrationAccessory_MakeAccessory_Ret", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, f"riacc make {tpl}"):
                log.append("STOP: gold/coupons fell on riacc make")
                _save(st)
                return "; ".join(log)
            if r and not r.get("error"):
                log.append(f"crafted RI1 accessory {tpl}!")
            else:
                log.append(f"craft {tpl}: {r}")
                break

    # 3. Combat push (main loop ONLY — triggers FOnInitBattle)
    if (not getattr(_st_mod, "WORKER_DIRECT", False) and direct.available("__nwRIAccChallenge")
            and st.get("losses", 0) < MAX_LOSSES):
        last_stage = START_STAGE + STAGE_COUNT - 1
        while cur < last_stage and st.get("losses", 0) < MAX_LOSSES and not lv100.stopped(NAME):
            nxt = START_STAGE if cur == 0 else cur + 1
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwRIAccChallenge", nxt)
            r = statehook.wait_for("SC_TransmigrationAccessory_Challenge_Ret", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, f"riacc challenge {nxt}"):
                log.append("STOP: gold/coupons fell on riacc challenge")
                _save(st)
                return "; ".join(log)
            if not r or r.get("error"):
                log.append(f"challenge {nxt}: refused ({r})")
                st["losses"] = MAX_LOSSES
                break
            lv100.fight(bot, NAME, lambda im: ui.in_town(im))
            ui.to_town(bot)
            d2 = _load()
            c2 = next((x for x in ((d2 or {}).get("camps") or []) if x["camp_id"] == CAMP_ID), {})
            new_cur = c2.get("cur") or 0
            if new_cur > cur:
                log.append(f"cleared Ryuchi Cave stage {nxt}!")
                cur = new_cur
            else:
                st["losses"] = st.get("losses", 0) + 1
                log.append(f"lost Ryuchi Cave stage {nxt} ({st['losses']}/{MAX_LOSSES})")
                break

    st["next"] = time.time() + 2 * 3600
    _save(st)
    return "; ".join(log or ["no riaccessory actions ready"])
