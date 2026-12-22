"""Ninja Treasure / Lottery (More Events special SC_Lottery_OpenActiveRet, id 0 in eventwatch):
claim the free cooldown-timer draw (TYPE_OUTSIDE = 1) and any earned free Secret Treasure Draw
(TYPE_INSIDE = 2 when FreeExp >= CostProgress).

Direct hook nwLotteryFree uses PACKETID_CS_Lottery_FreeLotteryReq (completely separate from
CS_Lottery_GoldLotteryReq) and enforces NextTime <= STimingCore.GetServerTick() (outside) or
CostProgress > 0 && FreeExp >= CostProgress (inside) inside AS3 bytecode. Zero gold path.
"""
import json
import os
import time

import direct
import lv100
import statehook

NAME = "ninjatreasure"
EVERY = 15 * 60
STATE = os.path.join(lv100.HERE, "data", "ninjatreasure_state.json")
INFO_MAX_AGE = 30 * 60


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _open_info():
    import state
    d = statehook.latest("SC_Lottery_OpenActiveRet") or state.latest("SC_Lottery_OpenActiveRet")
    if not d or not d.get("open"):
        return None
    if d.get("end", 0) > 0 and d["end"] <= time.time():
        return None
    return d


def ready(bot):
    if lv100.stopped(NAME) or not (direct.available("__nwLotteryInfo") and direct.available("__nwLotteryFree")):
        return False
    if not _open_info():
        return False
    info = statehook.latest("SC_Lottery_LoadInfoRet")
    st = _state()
    if not info or time.time() - max(info.get("_t", 0), st.get("checked_at", 0)) >= INFO_MAX_AGE:
        return True
    if info.get("next_time", 0) <= time.time() + 5:
        return True
    return (info.get("cost_progress") or 0) > 0 and (info.get("free_exp") or 0) >= info["cost_progress"]


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/ninjatreasure_stopped; delete it to resume)"
    if not (direct.available("__nwLotteryInfo") and direct.available("__nwLotteryFree")):
        return "direct hooks unavailable"
    if not _open_info():
        return "Ninja Treasure not open"
    st = _state()
    t0 = time.time()
    if not _ok(direct.call("__nwLotteryInfo")):
        return "Lottery info not sent"
    info = statehook.wait_for("SC_Lottery_LoadInfoRet", t0, timeout=5)
    st["checked_at"] = time.time()
    if not info:
        _save(st)
        return "Ninja Treasure: no info reply"
    done = []
    if info.get("next_time", 0) <= int(time.time()) + 15:
        wait = info.get("next_time", 0) - time.time()
        if 0 < wait <= 15:
            time.sleep(wait + 1.0)
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwLotteryFree", 1)
        if rc == 3:
            time.sleep(2.0)
            t = time.time()
            rc = direct.call("__nwLotteryFree", 1)
        if _ok(rc):
            r = statehook.wait_for("SC_Lottery_FreeLotteryRet", t, timeout=5)
            if lv100.guard(NAME, before, "Ninja Treasure free draw"):
                _save(st)
                return "STOP: gold/coupons fell on Ninja Treasure free draw"
            if r and not r.get("error"):
                done.append(f"free draw #{r.get('item_id')}")
                t_r = time.time()
                if _ok(direct.call("__nwLotteryInfo")):
                    info = statehook.wait_for("SC_Lottery_LoadInfoRet", t_r, timeout=4) or info
            else:
                done.append(f"free draw err({(r or {}).get('error')})")
        elif rc != 3:
            done.append(f"free draw refused({rc})")
    for _ in range(5):
        cp = info.get("cost_progress") or 0
        if cp <= 0 or (info.get("free_exp") or 0) < cp:
            break
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwLotteryFree", 2)
        if not _ok(rc):
            break
        r = statehook.wait_for("SC_Lottery_FreeLotteryRet", t, timeout=5)
        if lv100.guard(NAME, before, "Ninja Treasure secret draw"):
            _save(st)
            return "STOP: gold/coupons fell on Ninja Treasure secret draw"
        if r and not r.get("error"):
            done.append(f"secret draw #{r.get('item_id')}")
            t_r = time.time()
            if _ok(direct.call("__nwLotteryInfo")):
                info = statehook.wait_for("SC_Lottery_LoadInfoRet", t_r, timeout=4) or info
        else:
            done.append(f"secret draw err({(r or {}).get('error')})")
            break
    st["free_exp"] = info.get("free_exp", 0)
    st["next_time"] = info.get("next_time", 0)
    _save(st)
    if done:
        return f"{', '.join(done)} (exp {info.get('free_exp')}/{info.get('cost_progress')}, direct)"
    wait_s = max(0, int(info.get("next_time", 0) - time.time()))
    return f"on cooldown ({wait_s}s left, exp {info.get('free_exp')}/{info.get('cost_progress')}, direct)"
