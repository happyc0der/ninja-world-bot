"""Blood Limit (act=33, TProcessorWindowBloodFeteMainManageClass): strict F2P zero-UI automation.

Verified from SWF + CombinServer DB:
- Five masters idx 0..4: state == 0 means UNLOCKED/CLICKABLE, state == 1 means LOCKED.
- Silver costs (60600008..60600012): 600K, 1.2M, 2.4M, 3.2M, 4.8M.
- Junk Type 2 gray IDs (auto-sell): {11100001, 11100002, 11100003}.
- Equippable Type 1 bloodlines: id >= 11101001 (NEVER equip 11100004 Magnetism or 11100005 Cell).
- Role hole open levels (60600016): [1001, 1010, 1020, 1030, 2001, 2010].
- NEVER calls 0x01815910 CallHero_Req (gold). Every roll/pick/sell/equip guarded by lv100.guard().
"""
import json
import os
import time

import lv100
import statehook

NAME = "bloodlimit"
EVERY = 2 * 3600
STATE = os.path.join(lv100.HERE, "data", "bloodlimit_state.json")
GRAY_JUNK = {11100001, 11100002, 11100003}
EQUIP_MIN_ID = 11101001
SLOT_LEVELS = (1001, 1010, 1020, 1030, 2001, 2010)
SILVER_FLOOR = 100_000_000
MAX_SILVER_ROLLS_PER_DAY = 5


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "silver_rolls": 0}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _open_slots(hero_lv):
    return sum(1 for req in SLOT_LEVELS if hero_lv >= req)


def _load():
    import direct
    if not direct.available("__nwBloodLoad"):
        return None
    t = time.time()
    if direct.call("__nwBloodLoad") != 0:
        return None
    d = statehook.wait_for("FBB_S2C_LoadDB_Ret", t, timeout=6)
    return d if (d and not d.get("error")) else None


def _clear_tray(d, log):
    import direct
    bag_len = len(d.get("bag") or [])
    bag_cap = d.get("bag_cap") or 35
    sold = picked = 0
    for it in list(d.get("numen") or []):
        bid, hi, lo = it.get("id", 0), it.get("hi", 0), it.get("lo", 0)
        before = lv100.money()
        t = time.time()
        if bid in GRAY_JUNK and direct.available("__nwBloodSell"):
            if direct.call("__nwBloodSell", hi, lo) == 0:
                r = statehook.wait_for("FBB_S2C_SaleOut_Ret", t, timeout=5)
                if lv100.guard(NAME, before, "blood sell"):
                    log.append("STOP: gold/coupons fell on blood sell")
                    return False
                if r and not r.get("error"):
                    sold += 1
        elif bag_len < bag_cap and direct.available("__nwBloodPick"):
            if direct.call("__nwBloodPick", hi, lo) == 0:
                r = statehook.wait_for("FBB_S2C_PickUp_Ret", t, timeout=5)
                if lv100.guard(NAME, before, "blood pick"):
                    log.append("STOP: gold/coupons fell on blood pick")
                    return False
                if r and not r.get("error"):
                    picked += 1
                    bag_len += 1
    if sold:
        log.append(f"sold {sold} gray junk")
    if picked:
        log.append(f"picked {picked} bloodline(s)")
    return True


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwBloodLoad"):
        return False
    st = _state()
    if time.time() < st.get("next", 0):
        return False
    return True


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwBloodLoad"):
        return "bloodlimit hooks unavailable"
    st = _state()
    log = []
    d = _load()
    if not d:
        st["next"] = time.time() + 1800
        _save(st)
        return "bloodlimit load failed"

    # 1. Clear any existing numen tray items
    if not _clear_tray(d, log):
        return "; ".join(log)

    # 2. Free daily roll + budgeted silver rolls (state == 0 means UNLOCKED!)
    free_left = d.get("free_blood") or 0
    unlocked = [f["idx"] for f in (d.get("fives") or []) if f.get("state") == 0 and 0 <= f.get("idx", -1) <= 4]
    master_idx = max(unlocked) if unlocked else 0
    rolled = 0
    if direct.available("__nwBloodRoll") and direct.available("__nwBloodPick") and direct.available("__nwBloodSell"):
        while not lv100.stopped(NAME):
            silver = (statehook.wallet() or {}).get("silver") or 0
            is_free = free_left > 0
            can_silver = (silver >= SILVER_FLOOR and st.get("silver_rolls", 0) < MAX_SILVER_ROLLS_PER_DAY)
            if not (is_free or can_silver):
                break
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwBloodRoll", 0 if is_free else master_idx)
            if rc != 0:
                log.append(f"roll refused ({rc})")
                break
            r = statehook.wait_for("FBB_S2C_OnekeySync_Ret", t, timeout=6)
            if lv100.guard(NAME, before, "blood roll"):
                log.append("STOP: gold/coupons fell on blood roll")
                _save(st)
                return "; ".join(log)
            if not r or r.get("error"):
                log.append(f"roll err ({r})")
                break
            rolled += 1
            free_left = r.get("free_blood") or 0
            nxt_idx = r.get("next_idx")
            if isinstance(nxt_idx, int) and 0 <= nxt_idx <= 4:
                master_idx = nxt_idx
            if not is_free:
                st["silver_rolls"] = st.get("silver_rolls", 0) + 1
            bid, hi, lo = r.get("id") or 0, r.get("hi") or 0, r.get("lo") or 0
            if bid:
                b2 = lv100.money()
                t2 = time.time()
                if bid in GRAY_JUNK:
                    if direct.ok(direct.call("__nwBloodSell", hi, lo)):
                        statehook.wait_for("FBB_S2C_SaleOut_Ret", t2, timeout=5)
                    if lv100.guard(NAME, b2, "blood sell"):
                        log.append("STOP: gold/coupons fell on blood sell")
                        _save(st)
                        return "; ".join(log)
                else:
                    rc_p = direct.call("__nwBloodPick", hi, lo)
                    if rc_p == 3:
                        log.append("blood bag full: stopping rolls")
                        break
                    if direct.ok(rc_p):
                        statehook.wait_for("FBB_S2C_PickUp_Ret", t2, timeout=5)
                    if lv100.guard(NAME, b2, "blood pick"):
                        log.append("STOP: gold/coupons fell on blood pick")
                        _save(st)
                        return "; ".join(log)
            time.sleep(0.3)
    if rolled:
        log.append(f"rolled {rolled} bloodline(s) (silver today {st.get('silver_rolls', 0)}/{MAX_SILVER_ROLLS_PER_DAY})")

    # 3. Reload and equip best Type 1 bloodlines into open slots on RI1+ heroes
    d2 = _load() if rolled or (d.get("numen")) else d
    if d2 and direct.available("__nwBloodEquip"):
        equippable = sorted(
            [it for it in (d2.get("bag") or []) if (it.get("id") or 0) >= EQUIP_MIN_ID],
            key=lambda it: (it.get("qual", 0), it.get("lv", 0), it.get("exp", 0), it.get("id", 0)),
            reverse=True,
        )
        mounted_by = {}
        for m in (d2.get("mounted") or []):
            mounted_by.setdefault(m["hero"], {})[m["pos"]] = m
        heroes = sorted(
            [h for h in (statehook.team() or []) if (h.get("level") or 0) >= 1001],
            key=lambda h: (0 if h.get("row") == 0 else 1, h.get("row", 9)),
        )
        def _bkey(it):
            return (it.get("qual", 0), it.get("lv", 0), it.get("exp", 0), it.get("id", 0))

        used_uids = set()
        equipped = 0
        for h in heroes:
            hid, hlv = h["hero"], h.get("level") or 0
            slots = _open_slots(hlv)
            cur = mounted_by.get(hid, {})
            for pos in range(slots):
                existing = cur.get(pos)
                pick = next((it for it in equippable if (it["hi"], it["lo"]) not in used_uids
                             and (existing is None or _bkey(it) > _bkey(existing))), None)
                if not pick:
                    continue
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwBloodEquip", hid, pos, pick["hi"], pick["lo"])
                r = statehook.wait_for("FBB_S2C_EquipOn_Ret", t, timeout=5) if direct.ok(rc) else None
                if lv100.guard(NAME, before, "blood equip"):
                    log.append("STOP: gold/coupons fell on blood equip")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    used_uids.add((pick["hi"], pick["lo"]))
                    equipped += 1
                    cur[pos] = pick
                    log.append(f"equipped bloodline {pick['id']} (Q{pick.get('qual')}) on {h.get('name', hid)} slot {pos}")
                else:
                    log.append(f"equip {pick['id']} slot {pos}: refused ({r})")
        if not equipped and not equippable and not rolled:
            log.append("no equippable bloodlines yet")

    # 4. Exchange Bloodline Cells (11100005) for unowned Q5 bloodlines (120 cells each, 0 gold)
    EXCHANGE_PRIORITY = (
        (11116001, 120, "Rinnegan"),
        (11121001, 120, "Wood Release"),
        (11118001, 120, "Sharingan"),
        (11120001, 120, "Transparent Escape"),
        (11117001, 120, "Red Eye"),
        (11119001, 120, "Dead Bone Pulse"),
    )
    if d2 and direct.available("__nwBloodExchange"):
        debris = d2.get("debris_num") or 0
        owned_ids = {it.get("id") for it in (d2.get("bag") or []) + (d2.get("mounted") or [])}
        if debris >= 120:
            for ex_id, cost, label in EXCHANGE_PRIORITY:
                if debris < cost or ex_id in owned_ids or lv100.stopped(NAME):
                    continue
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwBloodExchange", ex_id)
                r = statehook.wait_for("FBB_S2C_Exchange_Ret", t, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, f"blood exchange {ex_id}"):
                    log.append("STOP: gold/coupons fell on blood exchange")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    debris = r.get("debris_num") if r.get("debris_num") is not None else (debris - cost)
                    owned_ids.add(ex_id)
                    log.append(f"exchanged {label} (cells left {debris})")
                    d2 = _load() or d2
                else:
                    log.append(f"exchange {label}: {r}")
                    break

    # 5. Devour Magnetism (11100004/11126013) + spare low-Q bloodlines into main hero's best bloodline (0 gold)
    MAGNETISM_IDS = {11100004, 11126013}
    if d2 and direct.available("__nwBloodDevour"):
        main_h = next((h for h in (statehook.team() or []) if h.get("row") == 0 and (h.get("level") or 0) >= 1001), None)
        if main_h:
            eaters = sorted(
                [m for m in (d2.get("mounted") or []) if m.get("hero") == main_h["hero"] and (m.get("lv") or 0) < 15],
                key=lambda it: (it.get("qual", 0), it.get("lv", 0), it.get("exp", 0)),
                reverse=True,
            )
            eater = eaters[0] if eaters else None
            if eater:
                bag_items = list(d2.get("bag") or [])
                all_ri_open_full = all(
                    sum(1 for m in (d2.get("mounted") or []) if m.get("hero") == h["hero"]) >= _open_slots(h.get("level") or 0)
                    for h in (statehook.team() or []) if (h.get("level") or 0) >= 1001
                )
                fed = 0
                for food in bag_items:
                    fid = food.get("id") or 0
                    is_mag = fid in MAGNETISM_IDS
                    is_spare_junk = (all_ri_open_full and fid >= EQUIP_MIN_ID
                                     and (food.get("qual") or 0) <= 3
                                     and (food.get("qual") or 0) < (eater.get("qual") or 0))
                    if not (is_mag or is_spare_junk):
                        continue
                    if (food["hi"], food["lo"]) == (eater["hi"], eater["lo"]):
                        continue
                    before = lv100.money()
                    t = time.time()
                    rc = direct.call("__nwBloodDevour", main_h["hero"], eater["hi"], eater["lo"], food["hi"], food["lo"])
                    r = statehook.wait_for("FBB_S2C_Devour_Ret", t, timeout=5) if rc == 0 else None
                    if lv100.guard(NAME, before, f"blood devour {fid}"):
                        log.append("STOP: gold/coupons fell on blood devour")
                        _save(st)
                        return "; ".join(log)
                    if r and not r.get("error"):
                        fed += 1
                    else:
                        break
                if fed:
                    log.append(f"fed {fed} bloodline/magnetism item(s) into {eater['id']}!")

    st["next"] = time.time() + (3600 if rolled else 2 * 3600)
    _save(st)
    return "; ".join(log or ["nothing to do"])
