"""Be Quick (More Events id 36, TProcessorActivityB): claim free milestone boxes earned from
spending gold or coupons (1 gold or 1 coupon = 1 point).

Verified in TApplication.swf & shots/map/ev_be_quick/0-main.png: tiers at 500, 1000, 2000, 6000,
8000+ pts have CurPrice == 0 ("Free to claim"). Direct SWF hook nwActivityBClaimBox enforces
CurPrice == 0 && Status == 1 (STATUS_CANGET) && BuyCount > 0 in AS3 bytecode — paid boxes are
structurally impossible to claim. Refreshing info after claiming updates the More Events ring.
"""
import json
import os
import time

import direct
import lv100
import statehook

NAME = "bequick"
EVERY = 30 * 60
EVENT_ID = 36
STATE = os.path.join(lv100.HERE, "data", "bequick_state.json")
INFO_MAX_AGE = 2 * 3600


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


def _is_open():
    from modules import freebies
    r = freebies.running()
    return bool(r and EVENT_ID in r)


def _change_lit_since(since):
    for _t, _n, _d, p in statehook.messages(since, {"SC_BaseActivity_ChangeStatusRet"}) or []:
        if p and len(p) >= 4 and statehook.Buf(p).u32() == EVENT_ID:
            return True
    return False


def _free_boxes(info):
    return [b for b in (info or {}).get("boxes") or []
            if b.get("cur_price") == 0 and b.get("status") == 1 and (b.get("buy_count") or 0) > 0]


def ready(bot):
    if lv100.stopped(NAME) or not (direct.available("__nwActivityBInfo") and direct.available("__nwActivityBClaim")) or not _is_open():
        return False
    st = _state()
    last = st.get("checked_at", 0)
    if _change_lit_since(last):
        return True
    info = statehook.latest("SC_ActivityB_LoadInfoRet")
    if info and _free_boxes(info):
        return True
    return time.time() - last >= INFO_MAX_AGE


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/bequick_stopped; delete it to resume)"
    if not (direct.available("__nwActivityBInfo") and direct.available("__nwActivityBClaim")):
        return "direct hooks unavailable"
    if not _is_open():
        return "Be Quick not open"
    st = _state()
    t0 = time.time()
    if not _ok(direct.call("__nwActivityBInfo")):
        return "Be Quick info not sent"
    info = statehook.wait_for("SC_ActivityB_LoadInfoRet", t0, timeout=5)
    st["checked_at"] = time.time()
    if not info or info.get("error"):
        _save(st)
        return f"Be Quick: no info reply ({info})"
    free = _free_boxes(info)
    claimed = []
    for b in free:
        idx = b["idx"]
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwActivityBClaim", idx)
        if not _ok(rc):
            claimed.append(f"box#{idx}:refused({rc})")
            continue
        r = statehook.wait_for("SC_AllActivity_Ret", t, timeout=5)
        if lv100.guard(NAME, before, f"Be Quick free box #{idx}"):
            _save(st)
            return f"STOP: gold/coupons fell on Be Quick box #{idx}"
        if r and not r.get("error"):
            claimed.append(f"box#{idx} ({b.get('price')}pt)")
        else:
            claimed.append(f"box#{idx}:err({(r or {}).get('error')})")
    if claimed:
        t_ref = time.time()
        if _ok(direct.call("__nwActivityBInfo")):
            statehook.wait_for("SC_ActivityB_LoadInfoRet", t_ref, timeout=4)
    st["last_pts"] = info.get("total_money", 0)
    st["claimed_total"] = st.get("claimed_total", 0) + sum(1 for c in claimed if ":" not in c)
    _save(st)
    pts = info.get("total_money", 0)
    return f"claimed {', '.join(claimed)} (pts={pts}, direct)" if claimed else f"no free box ready (pts={pts}, direct)"
