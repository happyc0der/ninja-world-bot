"""Coupons into Max Long-Run BP: Zero-UI NewMall Tab 6 Sniper (Wave U.1).

Strictly F2P on Gold (GOLD NEVER SPENT — reserved 100% for Anniversary VIP3 Card!).
Uses the 2 FREE daily NewMall Tab 6 refreshes (verified: 60380133 = 2 free, 0 gold/0 coupons)
and snipes ONLY high-ROI verified currency=3 (coupon-first) rows:

  Priority 1 (floor: safety.coupon_shop_reserve, default 1000):
    - 11101199 Feather Crystal*20 (400 cps = 20/ea; 6x cheaper than Tab 1 120/ea!)
    - 11101198 Feather Crystal*10 (200 cps = 20/ea)
      Target: 50 crystals per non-1RI companion among F2P new-class 1RI heroes (Gossip Neji,
      Six Paths Pain, Illusion God Itachi) -> unlocks new-class 1RI + Blood Limit slots.

  Priority 2 (floor: safety.coupon_shop_reserve, default 1000):
    - 11101149 General Recruit Proof*20 (1400 cps = 70/ea; 2.57x cheaper than Tab 1 Epic 180/ea!)
    - 11101148 General Recruit Proof*10 (840 cps = 84/ea)
      Target: first unmet Epic/General proof goal in ninjagoals (Six Paths Pain 648/648).

  Priority 3 (ONLY once Priority 1 & 2 are verified 0; floor: max(RESERVE, 5000)):
    - 11101063 Hermit Guarding Stone (5000 cps, Tab 1, once-ever non-consumable 1RI enchant 100%)
    - 11101129 LV 6 Jade Box*1 (280 cps = 8.75/Lv.1; 42% cheaper than Tab 2)
    - 11101164 Top Stone*10*10 (750 cps = 100 Top Stones; stops at 800 total Top Stones)

Every buy verifies SC_NewMall_BuyGoods, gold UNCHANGED (never drops), coupon spend <= price,
and bag gain; every free refresh enforces monotonic server+local has_refreshed < 2, _pass < 2,
and verifies 0 gold and 0 coupons dropped. Any violation writes couponshop_stopped.
"""
import json
import os
import time

import config
import lv100
import statehook

NAME = "couponshop"
EVERY = 1800
STATE = os.path.join(lv100.HERE, "data", "couponshop_state.json")

FEATHER_ITEM = 14107121
GENERAL_PROOF_ITEM = 14107058
HERMIT_STONE_ITEM = 14112003
TOP_STONE_1 = 14107002
TOP_STONE_5 = 14101116
TOP_STONE_10 = 14101117
MAX_FREE_REFRESHES = 2

# Verified currency=3 rows from data/newmall.json: row_id -> (item_id, price, label, tab)
CATALOG = {
    11101199: (FEATHER_ITEM, 400, "Feather Crystal*20", 6),
    11101198: (FEATHER_ITEM, 200, "Feather Crystal*10", 6),
    11101149: (GENERAL_PROOF_ITEM, 1400, "General Recruit Proof*20", 6),
    11101148: (GENERAL_PROOF_ITEM, 840, "General Recruit Proof*10", 6),
    11101063: (HERMIT_STONE_ITEM, 5000, "Hermit Guarding Stone", 1),
    11101129: (14800006, 280, "LV 6 Jade Box", 6),
    11101164: (TOP_STONE_10, 750, "Top Stone*10*10", 6),
}

# Companion 1RI slots that jump to new-class at 1RI (50 Feather Crystals each)
RI1_COMPANION_GROUPS = (
    ("Gossip Neji",),
    ("Pain", "Six Paths Pain"),
    ("Uchiha Itachi", "Illusion God Itachi"),
)


def _reserve():
    return int(config.get("safety.coupon_shop_reserve", 1000))


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {
            "day": server_day(),
            "has_refreshed": 0,
            "sent_refreshes": 0,
            "hermit_stone_bought": st.get("hermit_stone_bought", False),
            "bought_today": [],
        }
    st.setdefault("has_refreshed", 0)
    st.setdefault("sent_refreshes", 0)
    st.setdefault("hermit_stone_bought", False)
    st.setdefault("bought_today", [])
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _stop(msg):
    open(lv100.stop_path(NAME), "w", encoding="utf-8").write(
        time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    )
    try:
        import notify
        notify.send("Ninja World bot", f"couponshop stopped: {msg}", key="couponshop-money", every=0)
    except Exception:
        pass
    return "STOP: " + msg


def _held(item_id):
    bag = statehook.bag()
    if bag is None:
        return None
    return sum(it.get("quantity") or 0 for it in bag.values()
               if it.get("template") == item_id and not it.get("temporary"))


def _top_stones_held():
    c1, c5, c10 = _held(TOP_STONE_1), _held(TOP_STONE_5), _held(TOP_STONE_10)
    if None in (c1, c5, c10):
        return None
    return c1 + 5 * c5 + 10 * c10


def _feather_shortfall():
    """Feather Crystals still needed for our 3 F2P new-class 1RI companions (50 each), or None if state missing."""
    roster = statehook.roster()
    held = _held(FEATHER_ITEM)
    if roster is None or held is None:
        return None
    by_name = {h.get("name"): h for h in roster}
    need_heroes = 0
    for grp in RI1_COMPANION_GROUPS:
        if not any((by_name.get(nm) or {}).get("level", 0) >= 1001 for nm in grp):
            need_heroes += 1
    return max(0, need_heroes * 50 - held)


def _proof_shortfall():
    """Epic/General recruit proofs still short for the first unmet Six Paths Pain / Epic goal, or None on error."""
    try:
        import ninjagoals
        status = ninjagoals.status()
        if status is None:
            return None
        for goal, parts, ok in status:
            if ok:
                continue
            if not goal.get("general"):
                continue
            for kind in ("epic", "advanced", "primary"):
                n, need = parts.get(kind, (0, 0))
                if need > n:
                    return need - n
        return 0
    except Exception:
        return None


def _desired_tab6_rows():
    """Ordered list of (row_id, floor) we currently want to snipe from Tab 6 (empty if state missing)."""
    res = _reserve()
    endgame_res = max(res, 5000)
    f_short = _feather_shortfall()
    p_short = _proof_shortfall()
    if f_short is None or p_short is None:
        return []
    out = []
    if f_short > 0:
        # Prefer *10 when <=10 short to avoid overbuying; otherwise *20 then *10 (both 20 cps/ea)
        if f_short <= 10:
            out.extend([(11101198, res), (11101199, res)])
        else:
            out.extend([(11101199, res), (11101198, res)])
    if p_short > 0:
        # Prefer *10 when <=10 short (840 vs 1400); otherwise *20 (70/ea) then *10 (84/ea)
        if p_short <= 10:
            out.extend([(11101148, res), (11101149, res)])
        else:
            out.extend([(11101149, res), (11101148, res)])
    if f_short == 0 and p_short == 0:
        out.append((11101129, endgame_res))
        ts = _top_stones_held()
        if ts is not None and ts < 800:
            out.append((11101164, endgame_res))
    return out


def _min_afford_coupons(desired):
    if not desired:
        return None
    return min(CATALOG[rid][1] + fl for rid, fl in desired)


def _load_info():
    import direct
    t = time.time()
    rc = direct.call("__nwMallInfo")
    if not direct.ok(rc):
        return None
    return statehook.wait_for("SC_NewMall_Get_Info", t, timeout=6)


def _buy_one(bot, row_id, floor, opened_flag, direct_ctx):
    """Buy qty=1 of verified currency=3 `row_id`. Returns (ok, msg_or_stop, stopped)."""
    import direct
    item_id, price, label, _tab = CATALOG[row_id]
    gold, coupons, _s = lv100.money()
    held0 = _held(item_id)
    if gold is None or coupons is None or held0 is None:
        return False, "wallet/bag unavailable", False
    if coupons - price < floor:
        return False, f"reserve {floor} reached", False
    t = time.time()
    rc = direct.call("__nwMallBuy", row_id, 1)
    if rc == 4:
        if direct_ctx or opened_flag[0]:
            return False, "bag UI not built (waiting for town)", False
        import ui
        opened_flag[0] = True
        if ui.open_icon(bot, "bag"):
            time.sleep(2)
        ui.to_town(bot)
        # Re-read wallet & bag after UI detour before sending buy
        gold, coupons, _s = lv100.money()
        held0 = _held(item_id)
        if gold is None or coupons is None or held0 is None or coupons - price < floor:
            return False, "wallet/bag changed after bag open", False
        t = time.time()
        rc = direct.call("__nwMallBuy", row_id, 1)
    if not direct.ok(rc):
        return False, f"buy {label} not sent ({rc})", False
    reply = statehook.wait_for("SC_NewMall_BuyGoods", t, timeout=6)
    if reply and reply.get("error"):
        return False, f"buy {label} refused ({reply.get('error_text') or reply.get('error')})", False
    g1, c1 = gold, coupons
    for _ in range(12):
        time.sleep(0.5)
        g1, c1, _s1 = lv100.money()
        if c1 != coupons or g1 != gold:
            time.sleep(0.5)
            g1, c1, _s1 = lv100.money()
            break
    # Fail closed on ANY gold drop or greater-than-expected coupon drop (tolerate concurrent positive gains)
    if g1 is None or c1 is None or g1 < gold or c1 < coupons - price:
        return False, _stop(
            f"gold/coupons {gold}/{coupons} -> {g1}/{c1} buying {label} (max drop 0/{price})"
        ), True
    held1 = _held(item_id)
    if held1 is None or held1 <= held0:
        return False, f"bag didn't show {label} ({held0} -> {held1})", False
    return True, f"bought {label} ({price} cps)", False


def ready(bot):
    import direct
    if not config.get("safety.coupon_shop_enabled", False):
        return False
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if statehook.bag() is None or statehook.roster() is None:
        return False
    if not (direct.available("__nwMallInfo") and direct.available("__nwMallFreeRefresh")
            and direct.available("__nwMallBuy")):
        return False
    st = _state()
    if time.time() < st.get("next", 0):
        return False
    coupons = (lv100.money() or (None, None))[1]
    if coupons is None:
        return False
    desired = _desired_tab6_rows()
    need_c = _min_afford_coupons(desired)
    # Also check once-ever Hermit Guarding Stone when Priority 1 & 2 are complete
    if (_feather_shortfall() == 0 and _proof_shortfall() == 0
            and not st.get("hermit_stone_bought") and _held(HERMIT_STONE_ITEM) == 0):
        h_need = 5000 + max(_reserve(), 5000)
        need_c = h_need if need_c is None else min(need_c, h_need)
    return bool(need_c is not None and coupons >= need_c)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if not config.get("safety.coupon_shop_enabled", False):
        return "disabled in config"
    if statehook.bag() is None or statehook.roster() is None:
        return "bag/roster not loaded yet"
    if not (direct.available("__nwMallInfo") and direct.available("__nwMallFreeRefresh")
            and direct.available("__nwMallBuy")):
        return "NewMall Tab 6 hooks come with the next game load"

    direct_ctx = bool(getattr(_st_mod, "WORKER_DIRECT", False)
                      or getattr(_st_mod, "DIRECT", None)
                      or getattr(bot, "direct_only", False))
    st = _state()
    log = []
    opened = [False]
    bought_n = 0

    info = _load_info()
    if not info or info.get("error"):
        st["next"] = time.time() + 1800
        _save(st)
        return f"NewMall info failed ({info})"

    last_raw_ref = None
    for _pass in range(MAX_FREE_REFRESHES + 1):  # initial board + AT MOST 2 FREE daily refreshes
        raw_ref = info.get("has_refreshed")
        if not isinstance(raw_ref, int) or isinstance(raw_ref, bool) or raw_ref < 0:
            # Fail closed: never risk a paid refresh when server refresh count is missing/invalid
            has_ref = MAX_FREE_REFRESHES
        else:
            # Only latch refreshes WE actually sent today (sent_refreshes), NOT yesterday's
            # pre-reset raw_ref==2 seen between 00:00 and Tab 6's ~02:00 ET reset!
            last_raw_ref = raw_ref
            has_ref = max(raw_ref, int(st.get("sent_refreshes") or 0))
        st["has_refreshed"] = has_ref
        _save(st)

        offers = {r["id"]: r["bought"] for r in (info.get("rows") or [])}
        desired = _desired_tab6_rows()

        # Snipe every unbought high-ROI offer currently on Tab 6 (re-checking each group dynamically)
        for row_id, floor in desired:
            if offers.get(row_id) != 0:
                continue
            if row_id in (11101198, 11101199) and (_feather_shortfall() or 0) <= 0:
                continue
            if row_id in (11101148, 11101149) and (_proof_shortfall() or 0) <= 0:
                continue
            if row_id == 11101164:
                ts = _top_stones_held()
                if ts is None or ts >= 800:
                    continue
            _item_id, price, _lbl, _tab = CATALOG[row_id]
            coupons = (lv100.money() or (None, None))[1] or 0
            if coupons - price < floor:
                continue
            ok, msg, stopped = _buy_one(bot, row_id, floor, opened, direct_ctx)
            log.append(msg)
            if stopped:
                _save(st)
                return "; ".join(log)
            if ok:
                bought_n += 1
                offers[row_id] = 1
                st["bought_today"].append(row_id)
                _save(st)

        # Free daily refresh ONLY if _pass < 2, monotonic server+local has_ref < 2, and we can afford a desired row
        desired_after = _desired_tab6_rows()
        min_c = _min_afford_coupons(desired_after)
        g0, c0, _s0 = lv100.money()
        if (_pass >= MAX_FREE_REFRESHES or has_ref >= MAX_FREE_REFRESHES
                or min_c is None or g0 is None or c0 is None or c0 < min_c):
            break

        # Persist incremented sent_refreshes BEFORE sending packet so a crash/stale reply can never fire a 3rd refresh
        st["sent_refreshes"] = max(int(st.get("sent_refreshes") or 0), has_ref + 1)
        st["has_refreshed"] = max(int(st.get("has_refreshed") or 0), has_ref + 1)
        _save(st)

        tr = time.time()
        rc_r = direct.call("__nwMallFreeRefresh", has_ref)
        if not direct.ok(rc_r):
            log.append(f"free refresh refused ({rc_r})")
            break
        rr = statehook.wait_for("SC_NewMallRefrese_Ret", tr, timeout=6)
        time.sleep(0.6)
        g1, c1, _s1 = lv100.money()
        if g1 is None or c1 is None or g1 < g0 or c1 < c0:
            _save(st)
            return _stop(f"free refresh spent currency! gold/coupons {g0}/{c0} -> {g1}/{c1}")
        if not rr or rr.get("error"):
            log.append(f"free refresh err ({rr})")
            break
        log.append(f"free Tab 6 refresh {has_ref + 1}/{MAX_FREE_REFRESHES}")
        # Catch auto-pushed SC_NewMall_Get_Info if server sends one, else query explicitly
        info = statehook.wait_for("SC_NewMall_Get_Info", tr, timeout=1.5) or _load_info()
        if not info or info.get("error"):
            break
        new_ref = info.get("has_refreshed")
        if not isinstance(new_ref, int) or isinstance(new_ref, bool) or new_ref <= has_ref:
            # Fail closed: server did not confirm refresh counter advanced — do NOT send another refresh
            st["sent_refreshes"] = MAX_FREE_REFRESHES
            st["has_refreshed"] = MAX_FREE_REFRESHES
            _save(st)
            break

    # Priority 3 once-ever Tab 1 Hermit Guarding Stone (5,000 cps; ONLY after Feathers & Pain verified 0!)
    if (_feather_shortfall() == 0 and _proof_shortfall() == 0
            and not st.get("hermit_stone_bought") and _held(HERMIT_STONE_ITEM) == 0):
        endgame_floor = max(_reserve(), 5000)
        coupons = (lv100.money() or (None, None))[1] or 0
        if coupons - 5000 >= endgame_floor:
            ok, msg, stopped = _buy_one(bot, 11101063, endgame_floor, opened, direct_ctx)
            log.append(msg)
            if stopped:
                _save(st)
                return "; ".join(log)
            if ok:
                bought_n += 1
                st["hermit_stone_bought"] = True

    # If Tab 6 hadn't reset yet (raw_ref>=2 before 03:00 ET with 0 refreshes sent today),
    # re-check right after the ~02:00 ET server reset instead of waiting 3 hours.
    import datetime as _dt
    from bot import SERVER_TZ
    _now_et = _dt.datetime.now(SERVER_TZ)
    if (last_raw_ref is not None and last_raw_ref >= MAX_FREE_REFRESHES
            and not st.get("sent_refreshes") and _now_et.hour < 3):
        reset_at = _now_et.replace(hour=2, minute=5, second=0, microsecond=0).timestamp()
        st["next"] = max(time.time() + 1800, reset_at) if time.time() < reset_at else time.time() + 1800
    else:
        st["next"] = time.time() + (3 * 3600)
    _save(st)
    c_left = (lv100.money() or (None, None))[1]
    f_rem, p_rem = _feather_shortfall(), _proof_shortfall()
    summary = f"Tab 6 checked (refreshes {st['has_refreshed']}/{MAX_FREE_REFRESHES}, need feathers={f_rem} proofs={p_rem}, coupons={c_left})"
    return "; ".join(log) + (f"; {summary}" if log else summary)
