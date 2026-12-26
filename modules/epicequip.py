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
                    camps[cid] = {**c, "cur": best}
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

    # 2b. Zero-UI craft 1RI Hermit Epic Equip (14300198 x150 + 14300199 x50 + part x15 + 500K silver, 0 gold)
    CRAFT_ORDER = (
        (14230007, 14300206, "RI Hermit Boots"),
        (14230008, 14300207, "RI Hermit Belt"),
        (14230005, 14300204, "RI Hermit Armor"),
        (14230006, 14300205, "RI Hermit Coat"),
        (14230004, 14300203, "RI Hermit Headband"),
        (14230001, 14300200, "RI Hermit Kunai"),
    )
    if direct.available("__nwEpicMake"):
        for tpl, part_id, label in CRAFT_ORDER:
            silver = (statehook.wallet() or {}).get("silver") or 0
            if silver < 5_000_000:
                break
            if lv100.count(14300198) < 150 or lv100.count(14300199) < 50 or lv100.count(part_id) < 15:
                continue
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwEpicMake", tpl)
            r = statehook.wait_for("SC_TransmigrationTrial_MakeEquip_Ret", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, f"epic make {tpl}"):
                log.append("STOP: gold/coupons fell on epic make")
                _save(st)
                return "; ".join(log)
            if r and not r.get("error"):
                log.append(f"crafted {label}!")
            else:
                log.append(f"craft {label}: {r}")
                break

    # 2c. Zero-UI GodCast / S-Forge (14300198 x450 + 14300199 x150 + part x45, 0 gold, 0 silver)
    if direct.available("__nwEpicGodCast"):
        part_by_tpl = {14230000 + i: 14300199 + i for i in range(1, 9)}
        owned_epic = [it for it in (statehook.bag() or {}).values() if it["template"] in part_by_tpl and not it.get("temporary")]
        for eq in (statehook.equipment() or {}).values():
            owned_epic.extend(it for it in (eq.get("items") or []) if it.get("template") in part_by_tpl)
        for it in owned_epic:
            part_id = part_by_tpl[it["template"]]
            if lv100.count(14300198) < 450 or lv100.count(14300199) < 150 or lv100.count(part_id) < 45:
                continue
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwEpicGodCast", it["uid"][0], it["uid"][1])
            r = statehook.wait_for("SC_TransmigrationTrial_EquipGodCast_Ret", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, f"epic godcast {it['template']}"):
                log.append("STOP: gold/coupons fell on epic godcast")
                _save(st)
                return "; ".join(log)
            if r and not r.get("error"):
                log.append(f"S-Forged {it['template']}!")
            else:
                log.append(f"godcast {it['template']}: {r}")
                break

    # 3. Combat stage push (main loop ONLY — triggers FOnInitBattle)
    fought = False
    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    if not _direct_ctx and direct.available("__nwEpicChallenge"):
        try:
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
                    fought = True
                    lv100.fight(bot, NAME, ui.has_town_bar)
                    res_pkt = statehook.latest("SC_SingleBattleResult", since=t)
                    if res_pkt and not res_pkt.get("error"):
                        if res_pkt.get("win"):
                            log.append(f"cleared epic stage {nxt}!")
                            cur = nxt
                            continue
                        losses = st.setdefault("losses", {}).get(str(cid), 0) + 1
                        st["losses"][str(cid)] = losses
                        log.append(f"lost epic stage {nxt} ({losses}/{MAX_LOSSES})")
                        break
                    d2 = _load()
                    new_cur = ({x["camp_id"]: x for x in ((d2 or {}).get("camps") or [])}.get(cid) or {}).get("cur") or cur
                    if new_cur > cur:
                        log.append(f"cleared epic stage {nxt}!")
                        cur = new_cur
                    else:
                        losses = st.setdefault("losses", {}).get(str(cid), 0) + 1
                        st["losses"][str(cid)] = losses
                        log.append(f"lost epic stage {nxt} ({losses}/{MAX_LOSSES})")
                        break
        finally:
            if fought:
                time.sleep(1.5)
                ui.to_town(bot)

    st["next"] = time.time() + 2 * 3600
    _save(st)
    return "; ".join(log or ["no epic equip actions ready"])
