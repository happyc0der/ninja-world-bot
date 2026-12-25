"""Epic Equip / Transmigration Trial (act=34, TProcessorTransmigrationTrial): strict F2P.

Verified from SWF + CombinServer DB:
- 1RI camps: 10001 Normal (100001..100015, open 1001), 10002 Hard (110001..110015, open 1020),
  10003 Nightmare (120001..120015, open 1030). Score type = 32.
- Exchange priority (costs in scores[32]): Boots 100007 (100), Belt 100008 (100), Armor 100005 (100),
  Cloak 100006 (100), Headband 100004 (100), Kunai 100001 (120).
- NEVER calls 0x01815d04 ResetCampaign_Req. Combat pushes run only on main loop (not WORKER_DIRECT).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "epicequip"
EVERY = 2 * 3600
STATE = os.path.join(lv100.HERE, "data", "epicequip_state.json")
CAMPS = (
    (10001, 100001, 15, 1001),
    (10002, 110001, 15, 1020),
    (10003, 120001, 15, 1030),
)
EXCHANGE_ORDER = (
    (100007, 100, "1RI Boots mat"),
    (100008, 100, "1RI Belt mat"),
    (100005, 100, "1RI Armor mat"),
    (100006, 100, "1RI Cloak mat"),
    (100004, 100, "1RI Headband mat"),
    (100001, 120, "1RI Kunai mat"),
)
MAX_LOSSES = 2


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "losses": {}, "swept": []}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _load():
    import direct
    if not direct.available("__nwEpicInfo"):
        return None
    t = time.time()
    if direct.call("__nwEpicInfo") != 0:
        return None
    d = statehook.wait_for("SC_TransmigrationTrial_BaseInfo_Ret", t, timeout=6)
    return d if (d and not d.get("error")) else None


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwEpicInfo"):
        return False
    st = _state()
    return time.time() >= st.get("next", 0)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    lv = statehook.level() or 0
    if lv < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwEpicInfo"):
        return "epicequip hooks unavailable"
    st = _state()
    log = []
    d = _load()
    if not d:
        st["next"] = time.time() + 1800
        _save(st)
        return "epicequip load failed"
    camps = {c["camp_id"]: c for c in (d.get("camps") or [])}
    scores = dict(d.get("scores") or {})

    # 1. Daily zero-UI sweep (AutoFight) on unlocked cleared camps
    if direct.available("__nwEpicAutoFight"):
        for cid, _start, _cnt, req_lv in CAMPS:
            if lv < req_lv or cid in st.get("swept", []):
                continue
            c = camps.get(cid) or {}
            best, cur = c.get("best") or 0, c.get("cur") or 0
            if best > 0 and cur < best:
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwEpicAutoFight", cid)
                r = statehook.wait_for("SC_TransmigrationTrial_AutoFight_Ret", t, timeout=6) if rc == 0 else None
                if lv100.guard(NAME, before, f"epic sweep {cid}"):
                    log.append("STOP: gold/coupons fell on epic sweep")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    st.setdefault("swept", []).append(cid)
                    log.append(f"swept camp {cid} ({len(r.get('items') or [])} drops)")
                else:
                    log.append(f"sweep camp {cid}: {r}")

    # 2. Score 32 exchange (zero-UI)
    sc32 = scores.get(32, 0)
    if direct.available("__nwEpicExchange") and sc32 >= 100:
        exchanged = 0
        for ex_id, cost, label in EXCHANGE_ORDER:
            while sc32 >= cost and not lv100.stopped(NAME):
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwEpicExchange", ex_id)
                r = statehook.wait_for("SC_TransmigrationTrial_ChangeFragment_Ret", t, timeout=6) if rc == 0 else None
                if lv100.guard(NAME, before, f"epic exchange {ex_id}"):
                    log.append("STOP: gold/coupons fell on epic exchange")
                    _save(st)
                    return "; ".join(log)
                if not r or r.get("error"):
                    log.append(f"exchange {label}: {r}")
                    break
                sc32 = r.get("dst_val") if r.get("dst_id") == 32 else (sc32 - cost)
                exchanged += 1
            if exchanged:
                break
        if exchanged:
            log.append(f"exchanged {exchanged} mat(s) (score32 left {sc32})")

    # 3. Combat stage push (main loop ONLY — triggers FOnInitBattle)
    if not getattr(_st_mod, "WORKER_DIRECT", False) and direct.available("__nwEpicChallenge"):
        for cid, start, cnt, req_lv in CAMPS:
            if lv < req_lv:
                continue
            if st.get("losses", {}).get(str(cid), 0) >= MAX_LOSSES:
                continue
            c = camps.get(cid) or {}
            cur = c.get("cur") or 0
            last_stage = start + cnt - 1
            while cur < last_stage and st.get("losses", {}).get(str(cid), 0) < MAX_LOSSES and not lv100.stopped(NAME):
                nxt = start if cur == 0 else cur + 1
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwEpicChallenge", nxt)
                r = statehook.wait_for("SC_TransmigrationTrial_Challenge_Ret", t, timeout=6) if rc == 0 else None
                if lv100.guard(NAME, before, f"epic challenge {nxt}"):
                    log.append("STOP: gold/coupons fell on epic challenge")
                    _save(st)
                    return "; ".join(log)
                if not r or r.get("error"):
                    log.append(f"challenge {nxt}: refused ({r})")
                    st.setdefault("losses", {})[str(cid)] = MAX_LOSSES
                    break
                # Wait out battle scene & return to town
                lv100.fight(bot, NAME, lambda im: ui.in_town(im))
                ui.to_town(bot)
                d2 = _load()
                if d2:
                    c2 = {x["camp_id"]: x for x in (d2.get("camps") or [])}.get(cid) or {}
                    new_cur = c2.get("cur") or 0
                else:
                    new_cur = cur
                if new_cur > cur:
                    log.append(f"cleared epic stage {nxt}!")
                    cur = new_cur
                else:
                    losses = st.setdefault("losses", {}).get(str(cid), 0) + 1
                    st["losses"][str(cid)] = losses
                    log.append(f"lost epic stage {nxt} ({losses}/{MAX_LOSSES})")
                    break

    st["next"] = time.time() + 2 * 3600
    _save(st)
    return "; ".join(log or ["no epic equip actions ready"])
