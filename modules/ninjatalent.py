"""Ninja Talent (Lv.90+; Talent Enchant Stones 14111424 + Talent Refine Stones 14111425 — strict F2P).

Uses direct client senders exposed by statehook.py:
- __nwOpenNinjaTalent(null, null): opens the Talent window once per Flash load when rc == 4.
- __nwTalentInfo(): refreshes SC_NinjaTalent_Info_Ret (cur_id, cur_exp, cur_hero, slots, pending).
- __nwTalentUpgrade(count): feeds Talent Enchant Stones (14111424, AS3 checks bag >= count!).
- __nwTalentRefresh(refreshId, pos, op): op 1 = roll (AS3 checks bag 14111425 >= slot cost!),
  op 2 = keep/replace, op 3 = ignore. Slots with tid == 0 are LOCKED (never rolled).
- __nwTalentSet(identity, pos): equips the highest-scoring unlocked talent.

Never spends gold, coupons, or silver (lv100.guard enforces silver_max=0 on every action).
"""
import json
import os
import time

import direct
import lv100
import statehook
import ui

NAME = "ninjatalent"
EVERY = 60 * 60
STONE_ID = 14111425
ENCHANT_STONE_ID = 14111424
MAX_ROLLS = 30
TALENTS_PATH = os.path.join(lv100.HERE, "data", "ninja_talents.json")

_TIER_SCORE = {"C": 100, "B": 300, "A": 1000, "S": 2000, "SR": 3000, "SSR": 4000, "UR": 5000}
_STAT_WEIGHTS = {
    11: 450,   # Speed
    28: 400,   # DMG rate
    29: 400,   # Avoid-Injury rate
    36: 320,   # DEF ignore
    1: 260,    # Force %
    2: 260,    # AGI %
    3: 260,    # Chakra %
    26: 180,   # Punch rate
    25: 150,   # Block rate
    17: 150,   # Defense %
}
_IMMUNE_BONUS = 40.0
_CACHE = {"db": None, "retry_at": 0.0, "unlock_check_at": 0.0}


def _talents():
    if _CACHE["db"] is None:
        with open(TALENTS_PATH, encoding="utf-8") as f:
            _CACHE["db"] = json.load(f).get("talents") or {}
    return _CACHE["db"]


def is_known(tid):
    return bool(tid) and str(tid) in _talents()


def score(tid):
    """Higher is strictly better: tier dominates, then combat stat weights."""
    if not tid:
        return -1.0
    row = _talents().get(str(tid))
    if not row:
        return 0.0
    total = float(_TIER_SCORE.get(row.get("assess", ""), 0))
    eff = (row.get("effect") or {}).get("talentEffect") or []
    for item in eff:
        if not isinstance(item, dict):
            continue
        t = item.get("tType")
        v = float(item.get("tValue") or 0.0)
        if t in _STAT_WEIGHTS:
            total += _STAT_WEIGHTS[t] * v
        elif t in (105, 109) and v > 0:
            total += _IMMUNE_BONUS
    return round(total, 2)


def label(tid):
    if not tid:
        return "empty"
    row = _talents().get(str(tid))
    if not row:
        return str(tid)
    return f"{row.get('assess', '?')} {row.get('name', tid)} ({tid}, {score(tid):.0f})"


def _stones():
    return sum(int(it.get("quantity") or 0) for it in (statehook.bag() or {}).values()
               if it.get("template") == STONE_ID and not it.get("temporary"))


def _enchant_stones():
    return sum(int(it.get("quantity") or 0) for it in (statehook.bag() or {}).values()
               if it.get("template") == ENCHANT_STONE_ID and not it.get("temporary"))


def _unlocked(slots):
    """Indices of unlocked talent slots. In SC_NinjaTalent_Info_Ret, tid == 0 means LOCKED."""
    return [i for i, tid in enumerate(slots or []) if int(tid or 0) > 0]


def _best_slot(slots):
    best = (0, 0, -1.0)
    for idx, tid in enumerate(slots or []):
        if tid and int(tid) > 0:
            sc = score(tid)
            if sc > best[2]:
                best = (tid, idx + 1, sc)
    return best


def _fetch_info(bot, log, used_ui=None):
    t = time.time()
    rc = direct.call("__nwTalentInfo")
    if rc == 4:
        if not ui.to_town(bot):
            return None
        if used_ui is not None:
            used_ui[0] = True
        direct.call("__nwOpenNinjaTalent", None, None)
        for _ in range(5):
            time.sleep(1.5)
            t = time.time()
            rc = direct.call("__nwTalentInfo")
            if rc != 4:
                break
    if rc != 0:
        log.append(f"talent info call returned {rc}")
        return None
    return statehook.wait_for("SC_NinjaTalent_Info_Ret", t, timeout=6)


def ready(bot):
    if lv100.stopped(NAME) or not statehook.live() or time.time() < _CACHE["retry_at"]:
        return False
    lv = (statehook.wallet() or {}).get("level") or 0
    if lv < 90 or not direct.available("__nwTalentRefresh"):
        return False
    if _enchant_stones() >= 1 and direct.available("__nwTalentUpgrade"):
        return True
    import state
    info = state.latest("SC_NinjaTalent_Info_Ret")
    if not info:
        return bool(direct.available("__nwTalentInfo"))
    slots = list(info.get("slots") or [])
    unlocked = _unlocked(slots)
    if not unlocked:
        eg = state.latest("S2C_Eight_Inner_Gates_Mission") or {}
        if (int(eg.get("last_opened") or 0) >= 10000025
                and time.time() >= _CACHE["unlock_check_at"]
                and direct.available("__nwTalentInfo")):
            return True
        return False
    if _stones() >= 1 and any(is_known(slots[i]) for i in unlocked):
        return True
    pending = list(info.get("pending") or [])
    for i in unlocked:
        if i < len(pending) and pending[i] > 0 and pending[i] != slots[i]:
            return True
    best_id, _best_pos, _best_sc = _best_slot(slots)
    return bool(best_id and info.get("cur_hero") != best_id)


def _refresh_op(ref_id, pos, op, why):
    before = lv100.money()
    t = time.time()
    rc = direct.call("__nwTalentRefresh", int(ref_id), int(pos), int(op))
    if rc != 0:
        return rc, None, None
    r = statehook.wait_for("SC_NinjaTalent_Refresh_Ret", t, timeout=6)
    time.sleep(0.3)
    prob = lv100.guard(NAME, before, why, silver_max=0)
    return rc, r, prob


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/ninjatalent_stopped; delete it to resume)"
    if not statehook.live():
        return "state tap offline"
    lv = (statehook.wallet() or {}).get("level") or 0
    if lv < 90:
        return f"locked until Lv.90 (now Lv.{lv})"
    if not (direct.available("__nwTalentInfo") and direct.available("__nwTalentRefresh")
            and direct.available("__nwTalentSet")):
        return "callbacks missing in this game load"
    log = []
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    pvp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pvp")
    used_ui = [False]
    try:
        info = _fetch_info(bot, log, used_ui=used_ui)
        if not info:
            _CACHE["retry_at"] = time.time() + 1800
            return "; ".join(log) or "no SC_NinjaTalent_Info_Ret"
        slots = list(info.get("slots") or [])
        pending = list(info.get("pending") or [])
        cur_hero = int(info.get("cur_hero") or 0)
        # 0. Feed Talent Enchant Stones (14111424, 100 EXP each) to level up the Talent system
        enc = _enchant_stones()
        if enc >= 1 and direct.available("__nwTalentUpgrade"):
            qty = min(enc, 999)
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwTalentUpgrade", qty)
            r = statehook.wait_for("SC_NinjaTalent_Upgrade_Ret", t, timeout=6) if rc == 0 else None
            time.sleep(0.4)
            prob = lv100.guard(NAME, before, f"talent upgrade x{qty}", silver_max=0)
            if prob:
                return f"STOP: {prob}"
            if rc == 0 and r and not r.get("error"):
                log.append(f"upgraded talent with {qty} Enchant Stone(s) (id={r.get('cur_id')}, exp={r.get('cur_exp')})")
            else:
                log.append(f"talent upgrade refused ({rc}, {r})")
                _CACHE["retry_at"] = time.time() + 1800
        unlocked = _unlocked(slots)
        if not unlocked:
            _CACHE["unlock_check_at"] = time.time() + 12 * 3600
            msg = (f"all {len(slots) or 6} talent slots locked (slot 1 unlocks at Collection Lv.2 + "
                   f"Gate of Healing 1-1); held {_stones()} Refine Stone(s), {_enchant_stones()} Enchant Stone(s)")
            log.append(msg)
            return "; ".join(log)
        # 1. Resolve any pre-existing pending roll on unlocked slots (0 stone cost)
        for i in unlocked:
            if i < len(pending) and pending[i] > 0 and pending[i] != slots[i]:
                if not is_known(slots[i]):
                    log.append(f"pending slot {i + 1} skipped: current {slots[i]} unknown to table")
                    continue
                keep = is_known(pending[i]) and score(pending[i]) > score(slots[i])
                op = 2 if keep else 3
                rc, r, prob = _refresh_op(pending[i], i + 1, op, "resolving pending talent")
                if prob:
                    return f"STOP: {prob}"
                if rc != 0 or not r or r.get("error"):
                    log.append(f"pending slot {i + 1} op={op} refused ({rc}, {r})")
                    _CACHE["retry_at"] = time.time() + 1800
                    return "; ".join(log)
                if keep:
                    log.append(f"kept pending slot {i + 1}: {label(pending[i])} (was {label(slots[i])})")
                    slots[i] = pending[i]
                else:
                    log.append(f"ignored pending slot {i + 1}: {label(pending[i])} <= {label(slots[i])}")
                pending[i] = slots[i]
        # 2. Roll Refine Stones (14111425) on weakest known unlocked slot (tid == 0 is LOCKED)
        rolls = kept = 0
        while rolls < MAX_ROLLS and _stones() >= 1:
            cands = [i for i in unlocked if is_known(slots[i])]
            if not cands:
                log.append("all unlocked talents unknown to table: refusing to overwrite")
                break
            idx = min(cands, key=lambda i: (score(slots[i]), i))
            pos = idx + 1
            cur_id = slots[idx]
            ref_id = pending[idx] if idx < len(pending) and pending[idx] else cur_id
            t_roll = time.time()
            rc, r, prob = _refresh_op(ref_id, pos, 1, f"talent roll slot {pos}")
            if prob:
                return f"STOP: {prob}"
            if rc == 5:
                log.append("out of Talent Refine Stones (AS3 guard)")
                break
            if rc != 0 or not r or r.get("error"):
                log.append(f"roll slot {pos} refused ({rc}, {r})")
                _CACHE["retry_at"] = time.time() + 1800
                break
            statehook.wait_for("SC_Backpack_InventoryNtf", t_roll, timeout=2.0)
            new_id = int(r.get("id") or 0)
            rolls += 1
            pending[idx] = new_id
            do_keep = bool(new_id and is_known(new_id) and score(new_id) > score(cur_id))
            op = 2 if do_keep else 3
            rc2, r2, prob2 = _refresh_op(new_id, pos, op, f"talent {'keep' if do_keep else 'ignore'} slot {pos}")
            if prob2:
                return f"STOP: {prob2}"
            if rc2 != 0 or not r2 or r2.get("error"):
                log.append(f"talent op={op} slot {pos} refused ({rc2}, {r2})")
                _CACHE["retry_at"] = time.time() + 1800
                break
            if do_keep:
                log.append(f"slot {pos}: {label(cur_id)} -> {label(new_id)}")
                slots[idx] = new_id
                pending[idx] = new_id
                kept += 1
            else:
                pending[idx] = cur_id
        # 3. Equip highest-scoring unlocked talent
        best_id, best_pos, _best_sc = _best_slot(slots)
        if best_id and cur_hero != best_id:
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwTalentSet", int(best_id), int(best_pos))
            r = statehook.wait_for("SC_NinjaTalent_Set_Ret", t, timeout=6) if rc == 0 else None
            time.sleep(0.5)
            prob = lv100.guard(NAME, before, "equipping best talent", silver_max=0)
            if prob:
                return f"STOP: {prob}"
            if rc == 0 and r and not r.get("error"):
                log.append(f"equipped slot {best_pos}: {label(best_id)} (was {label(cur_hero)})")
            else:
                log.append(f"equip slot {best_pos} refused ({rc}, {r})")
        if rolls or kept:
            log.insert(0, f"rolled {rolls} stone(s), kept {kept}, stones left {_stones()}")
        bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
        pvp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pvp")
        if bp0 and bp1 and bp1 != bp0:
            log.append(f"PvE BP {bp0:,} -> {bp1:,} ({bp1 - bp0:+,})")
        if pvp0 and pvp1 and pvp1 != pvp0:
            log.append(f"PvP BP {pvp0:,} -> {pvp1:,} ({pvp1 - pvp0:+,})")
        return "; ".join(log) or f"best equipped: {label(best_id or cur_hero)} (stones {_stones()})"
    finally:
        if used_ui[0]:
            ui.to_town(bot)
