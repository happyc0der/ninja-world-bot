"""Seek Truth / Truth-Seeker Ball (Lv.90; TSpecialJade): Pajeet-only permanent stats (PvE + PvP).

- Fragment upgrade (`idx=2`): consumes 1 x Seek Truth Fragment (14111314) BEFORE gold/coupons.
  STRICTLY gated on `count(14111314) > 0`, sent 1-by-1, verifying exact decrement by 1 and
  zero gold/coupon change. NEVER called at 0 fragments.
- Daily silver upgrade (`idx=0`): 600,000 silver -> +10 EXP (up to 100x/day), stopping at
  SILVER_FLOOR so fortify/chakra/wings never run dry.
- NEVER calls idx=1 or idx=3 (hard-blocked in direct.ALLOWED).
- Activates completed ranks via `__nwJadeActive` (free).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "seektruth"
EVERY = 6 * 3600
FRAG = 14111314
MAX_SILVER_DAILY = 25
SILVER_PER_PRESS = 600_000
SILVER_FLOOR = 450_000_000
STATE = os.path.join(lv100.HERE, "data", "seektruth_state.json")


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "silver_done": False, "cur_use_count": 0}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    import notify
    notify.send("Ninja World bot", f"seektruth stopped: {msg}", key="seektruth-stop", every=0)
    return "STOP: " + msg


def ready(bot):
    import direct
    if lv100.stopped(NAME):
        return False
    w = statehook.wallet() or {}
    if (w.get("level") or 0) < 90:
        return False
    st = _state()
    silver = w.get("silver") or 0
    if lv100.count(FRAG) <= 0 and (st.get("silver_done") or silver <= SILVER_FLOOR + SILVER_PER_PRESS):
        return False
    return direct.available("__nwOpenSpecialJade")


def _try_activate(log):
    import direct
    t = time.time()
    rc = direct.call("__nwJadeActive")
    r = statehook.wait_for("Jade_SC_Active_Ret", t, timeout=5) if rc is not None else None
    if r and not r.get("error"):
        log.append(f"activated rank lv={r.get('cur_level')} exp={r.get('cur_exp')}")
        return r
    return None


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/seektruth_stopped; delete it to resume)"
    if not (direct.available("__nwOpenSpecialJade") and direct.available("__nwJadeLevelUp")):
        return "Seek Truth senders not in this game load"
    st = _state()
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    log = []
    frags_used = 0
    silver_used = 0
    cur_level = st.get("cur_level")
    cur_exp = st.get("cur_exp")
    cur_use = st.get("cur_use_count", 0)
    try:
        ui.to_town(bot)
        t_open = time.time()
        direct.call("__nwOpenSpecialJade", None, None)
        time.sleep(2.5)
        info = statehook.wait_for("Jade_SC_Load_User_Ret", t_open, timeout=4)
        if not info and direct.available("__nwJadeLoad"):
            t_open = time.time()
            direct.call("__nwJadeLoad")
            info = statehook.wait_for("Jade_SC_Load_User_Ret", t_open, timeout=5)
        if info:
            cur_exp = info.get("cur_exp")
            cur_level = info.get("cur_level")
            cur_use = info.get("cur_use_count", 0)

        # 1. Free fragment upgrades (idx=2), strictly 1-by-1 with exact decrement check
        for _ in range(250):
            f0 = lv100.count(FRAG)
            if f0 < 1:
                break
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwJadeLevelUp", 2)
            r = statehook.wait_for("Jade_SC_Level_Up_Ret", t, timeout=6) if rc is not None else None
            time.sleep(0.35)
            problem = lv100.guard(NAME, before, "Seek Truth fragment")
            if problem:
                log.append("STOP: " + problem)
                return "; ".join(log)
            f1 = lv100.count(FRAG)
            if not r or r.get("error"):
                if rc is not None:
                    act = _try_activate(log)
                    if act:
                        cur_level, cur_exp = act.get("cur_level"), act.get("cur_exp")
                        continue
                log.append(f"frag stopped ({(r or {}).get('error_text') or r or rc})")
                break
            if f1 != f0 - 1:
                log.append(_stop(f"Seek Truth frags {f0} -> {f1} on 1 press (expected {f0 - 1})"))
                return "; ".join(log)
            frags_used += 1
            cur_exp = r.get("cur_exp", cur_exp)
            cur_use = r.get("cur_use_count", cur_use)
            act_pkt = statehook.latest("Jade_SC_Active_Ret", since=t)
            if act_pkt and not act_pkt.get("error") and act_pkt.get("cur_level"):
                cur_level = act_pkt["cur_level"]

        # Try activating in case fragments filled the current rank
        if frags_used:
            act = _try_activate(log)
            if act:
                cur_level, cur_exp = act.get("cur_level"), act.get("cur_exp")

        # 2. Daily silver upgrades (idx=0: 600k silver, up to 100/day, above SILVER_FLOOR)
        for _ in range(MAX_SILVER_DAILY):
            if cur_use >= MAX_SILVER_DAILY:
                st["silver_done"] = True
                break
            before = lv100.money()
            if (before[2] or 0) <= SILVER_FLOOR + SILVER_PER_PRESS:
                log.append(f"silver floor {SILVER_FLOOR:,} reached")
                break
            t = time.time()
            rc = direct.call("__nwJadeLevelUp", 0)
            r = statehook.wait_for("Jade_SC_Level_Up_Ret", t, timeout=6) if rc is not None else None
            time.sleep(0.15)
            problem = lv100.guard(NAME, before, "Seek Truth silver")
            if problem:
                log.append("STOP: " + problem)
                return "; ".join(log)
            if not r or r.get("error"):
                if rc is None or r is None:
                    log.append(f"silver timeout/refused ({rc}, {r}): retrying next cycle")
                    break
                act = _try_activate(log)
                if act:
                    cur_level, cur_exp = act.get("cur_level"), act.get("cur_exp")
                    continue
                st["silver_done"] = True
                log.append(f"silver stopped ({r.get('error_text') or r.get('error')})")
                break
            silver_used += 1
            cur_exp = r.get("cur_exp", cur_exp)
            cur_use = r.get("cur_use_count", cur_use + 1)
            act_pkt = statehook.latest("Jade_SC_Active_Ret", since=t)
            if act_pkt and not act_pkt.get("error") and act_pkt.get("cur_level"):
                cur_level = act_pkt["cur_level"]
            if cur_use >= MAX_SILVER_DAILY:
                st["silver_done"] = True
    finally:
        st.update(cur_level=cur_level, cur_exp=cur_exp, cur_use_count=cur_use)
        _save(st)
        ui.to_town(bot)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    parts = [f"{frags_used} frags + {silver_used} silver ({lv100.count(FRAG)} frags left, today {cur_use}/{MAX_SILVER_DAILY}, lv={cur_level} exp={cur_exp})"]
    if bp0 and bp1 and bp1 != bp0:
        parts.append(f"BP {bp0:,} -> {bp1:,}")
    parts.extend(log)
    return "; ".join(parts)
