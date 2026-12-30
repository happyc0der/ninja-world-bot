"""Ninja Clash / Palace (TProcessorPalace / DragonHall): 5 free daily fights, 300s cooldown.

Verified from TApplication.swf + new.bin:
- Closes at 21:45 server time (Dragon_End_Time = [21, 45]); we stop after 21:40 ET.
- 5-minute cooldown between challenges (Dragon_Fight_Interval_time = 300s).
- STRICT F2P: NEVER calls CS_DragonHall_AddFightTimesReq (10g) or ClearCDReq (1g).
- Runs on main loop only (triggers FOnInitBattle).
"""
import datetime as dt
import json
import os
import time

import lv100
import statehook
import ui
from bot import SERVER_TZ, server_day

NAME = "palace"
EVERY = 6 * 60
STATE = os.path.join(lv100.HERE, "data", "palace_state.json")
COOLDOWN_S = 300


def _open_window():
    # TConfigValue 60310003 = [12, 00] (opens noon ET), 60310004 = [21, 45] (closes 21:45 ET)
    now = dt.datetime.now(SERVER_TZ)
    return (12, 0) <= (now.hour, now.minute) < (21, 40)


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "done": False, "losses": 0, "lost_ranks": [], "next": 0}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _pick_target(fighters, my_rank, losses, lost_ranks=()):
    me = (statehook.char_name() or "").lower()
    lost_set = set(lost_ranks or ())
    valid = [f for f in (fighters or [])
             if 1 <= (f.get("rank") or 0) <= 50
             and f["rank"] != my_rank
             and (f.get("name") or "").lower() != me
             and (f.get("hero") or 0) > 0]
    if not valid:
        return None
    unbeaten = [f for f in valid if f["rank"] not in lost_set] or valid
    # Climb within 5 ranks above us first unless we already took 2 losses trying to climb
    if my_rank > 1 and losses < 2:
        above = [f for f in unbeaten if max(1, my_rank - 5) <= f["rank"] < my_rank]
        if above:
            above.sort(key=lambda f: (f.get("level") or 9999, -f["rank"]))
            return above[0]
        higher = [f for f in unbeaten if f["rank"] < my_rank]
        if higher:
            higher.sort(key=lambda f: (f.get("level") or 9999, -f["rank"]))
            return higher[0]
    # Otherwise take the lowest-level opponent to spend remaining free tries for guaranteed win rewards
    unbeaten.sort(key=lambda f: (f.get("level") or 9999, -f["rank"]))
    return unbeaten[0]


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live() or not _open_window():
        return False
    if not (direct.available("__nwPalaceEnter") and direct.available("__nwPalaceRecord")
            and direct.available("__nwPalaceFighters") and direct.available("__nwPalaceFight")):
        return False
    st = _state()
    if st.get("done") or time.time() < st.get("next", 0):
        return False
    sn = statehook.latest("SC_DragonHall_StatusNotify", since=statehook.day_start())
    if sn and sn.get("status") == 2:
        return False
    return True


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if not _open_window():
        return "not Ninja Clash hours"
    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    if _direct_ctx:
        return "combat deferred to main loop"
    if not (direct.available("__nwPalaceEnter") and direct.available("__nwPalaceRecord")
            and direct.available("__nwPalaceFighters") and direct.available("__nwPalaceFight")):
        return "palace hooks unavailable"

    st = _state()
    if st.get("done"):
        return "done today"
    if time.time() < st.get("next", 0):
        return f"cooldown ({int(st['next'] - time.time())}s left)"

    t0 = time.time()
    if not direct.ok(direct.call("__nwPalaceEnter")):
        return "palace enter not sent"
    ent = statehook.wait_for("SC_DragonHall_EnterRet", t0, timeout=6)
    if ent and ent.get("error"):
        st["next"] = time.time() + 1800
        _save(st)
        return f"palace enter refused ({ent.get('error_text') or ent['error']})"
    if ent and ent.get("status") == 0:
        # TYPE_UnEnterPalace: closed or ineligible today (e.g. Elite Match season Day 1-2 or pre-noon)
        now_hm = (dt.datetime.now(SERVER_TZ).hour, dt.datetime.now(SERVER_TZ).minute)
        if now_hm >= (12, 5):
            st["done"] = True
        else:
            st["next"] = time.time() + 300
        _save(st)
        return "palace closed/ineligible today (status=0)"

    t1 = time.time()
    direct.call("__nwPalaceRecord")
    rec = statehook.wait_for("SC_DragonHall_UserRecordRet", t1, timeout=6)
    if not rec:
        st["next"] = time.time() + 900
        _save(st)
        return "palace record timeout"

    times = int(rec.get("times") or 0)
    last_t = int(rec.get("last_time") or 0)
    my_rank = int(rec.get("rank") or 0)
    if times <= 0:
        st["done"] = True
        _save(st)
        return f"done today (0 fights left, rank #{my_rank})"
    now = time.time()
    if last_t > 0 and now < last_t + COOLDOWN_S + 3:
        rem = int(last_t + COOLDOWN_S + 4 - now)
        st["next"] = now + rem
        _save(st)
        return f"cooldown ({rem}s left, {times} fights left, rank #{my_rank})"

    t2 = time.time()
    direct.call("__nwPalaceFighters")
    fl = statehook.wait_for("SC_DragonHall_AllFightersRet", t2, timeout=6)
    if not fl or not fl.get("fighters"):
        st["next"] = time.time() + 600
        _save(st)
        return "palace fighters list empty"
    if fl.get("my_rank"):
        my_rank = int(fl["my_rank"])

    target = _pick_target(fl["fighters"], my_rank, st.get("losses", 0), st.get("lost_ranks"))
    if not target:
        st["next"] = time.time() + 1800
        _save(st)
        return f"no valid target (rank #{my_rank})"

    before = lv100.money()
    tf = time.time()
    rc = direct.call("__nwPalaceFight", target["rank"])
    fr = statehook.wait_for("SC_DragonHall_FightRet", tf, timeout=6) if direct.ok(rc) else None
    if lv100.guard(NAME, before, f"palace fight rank {target['rank']}"):
        _save(st)
        return "STOP: gold/coupons fell on palace fight"
    if not fr or fr.get("error"):
        err_s = ((fr or {}).get("error_text") or (fr or {}).get("error")
                 or ("timeout" if direct.ok(rc) else f"rc={rc}"))
        if fr and fr.get("error") == 322:
            now_hm = (dt.datetime.now(SERVER_TZ).hour, dt.datetime.now(SERVER_TZ).minute)
            if now_hm >= (12, 5):
                st["done"] = True
            else:
                st["next"] = time.time() + 300
        else:
            st["next"] = time.time() + 600
        _save(st)
        return f"palace fight #{target['rank']} refused ({err_s})"

    time.sleep(0.3)
    seen_b = [direct.available("__nwBattleActive") and direct.call("__nwBattleActive") is True]
    def _settled(img):
        if ui.has_town_bar(img):
            return True
        if direct.available("__nwBattleActive"):
            act = direct.call("__nwBattleActive")
            if act is True:
                seen_b[0] = True
            elif act is False and seen_b[0]:
                return True
        return False

    try:
        lv100.fight(bot, NAME, _settled)
    finally:
        time.sleep(1.5)
        ui.to_town(bot)

    # True win/loss comes from SC_SingleBattleResult (SC_DragonHall_FightRet's 2nd u32 is not a bool)
    res_pkt = statehook.latest("SC_SingleBattleResult", since=tf)
    if res_pkt and not res_pkt.get("error") and "win" in res_pkt:
        won = bool(res_pkt["win"])
    else:
        t3 = time.time()
        direct.call("__nwPalaceRecord")
        rec2 = statehook.wait_for("SC_DragonHall_UserRecordRet", t3, timeout=4)
        new_rk = int((rec2 or {}).get("rank") or my_rank)
        won = new_rk < my_rank
    if not won:
        st["losses"] = st.get("losses", 0) + 1
        lost = list(st.get("lost_ranks") or [])
        if target["rank"] not in lost:
            lost.append(target["rank"])
        st["lost_ranks"] = lost
    if times <= 1:
        st["done"] = True
    else:
        st["next"] = time.time() + COOLDOWN_S + 5
    _save(st)
    return (f"{'won' if won else 'lost'} vs #{target['rank']} {target['name']} (Lv{target['level']}); "
            f"{times - 1} fights left (was rank #{my_rank})")
