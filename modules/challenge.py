"""Ultimate Challenge (TProcessorChallenge): 3 free daily fights + daily Silver/Evil Shard rewards.

Verified from TApplication.swf + new.bin:
- REQ_TYPE_FIGHT = 2 (free while cur_count > 0), REQ_TYPE_GER_DAILY_REWARD = 4 (daily boxes 40000001..13).
- STRICT F2P: NEVER calls REQ_TYPE_BUY_FIGHT_COUNT = 1 (gold/coupons); blocked in AS3 bytecode.
- Daily reward claims are zero-UI safe (Yggdrasil direct); fights run on main loop only (FOnInitBattle).
"""
import json
import os
import time

import lv100
import statehook
import ui
from bot import server_day

NAME = "challenge"
EVERY = 600
STATE = os.path.join(lv100.HERE, "data", "challenge_state.json")
MAX_FIGHTS_PER_RUN = 5
STATUS_CANGET = 1


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "done": False, "next": 0}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _load():
    import direct
    if not direct.available("__nwChallengeInfo"):
        return None
    t = time.time()
    if not direct.ok(direct.call("__nwChallengeInfo")):
        return None
    return statehook.wait_for("SC_Challenge_LoadInfoRet", t, timeout=6)


def _claim_daily(info, log):
    import direct
    if not info or not direct.available("__nwChallengeDaily"):
        return 0, False
    claimed = 0
    for row in info.get("daily") or []:
        if row.get("status") != STATUS_CANGET:
            continue
        rid = int(row.get("id") or 0)
        if not (40000001 <= rid <= 40000020):
            continue
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwChallengeDaily", rid)
        r = statehook.wait_for("SC_Challenge_CommonRet", t, timeout=5) if direct.ok(rc) else None
        if lv100.guard(NAME, before, f"challenge daily reward {rid}"):
            log.append("STOP: gold/coupons fell on daily reward")
            return claimed, True
        if r and not r.get("error"):
            claimed += 1
            log.append(f"claimed daily box {rid}")
    return claimed, False


def ready(bot):
    import datetime as dt
    import direct
    from bot import SERVER_TZ
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if not direct.available("__nwChallengeInfo"):
        return False
    st = _state()
    if st.get("done") or time.time() < st.get("next", 0):
        return False
    # Ultimate Challenge window opens at 06:00 ET (avoid 3 wasted pre-window runs 00:00-04:00)
    if dt.datetime.now(SERVER_TZ).hour < 6:
        return False
    return True


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if not direct.available("__nwChallengeInfo"):
        return "challenge hooks unavailable"
    st = _state()
    if st.get("done"):
        return "done today"

    info = _load()
    if not info or info.get("error"):
        err = (info or {}).get("error_text") or (info or {}).get("error") or "timeout"
        st["next"] = time.time() + 2 * 3600
        _save(st)
        return f"challenge unavailable ({err})"

    log = []
    _c1, stopped = _claim_daily(info, log)
    if stopped:
        _save(st)
        return "; ".join(log)

    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    cur_count = int(info.get("cur_count") or 0)
    now = time.time()
    in_window = ((not info.get("begin") or now >= info["begin"])
                 and (not info.get("end") or now <= info["end"]))
    if _direct_ctx:
        if in_window and cur_count > 0:
            raise ui.NeedsUI("Ultimate Challenge fights need main loop")
        if cur_count == 0 or not in_window:
            if info.get("begin") and now < info["begin"]:
                st["next"] = info["begin"] + 10
            else:
                st["next"] = now + 2 * 3600
            if cur_count == 0:
                st["done"] = True
            _save(st)
        return "; ".join(log or [f"fights={cur_count} (no free fights now)"])

    fought = 0
    try:
        if in_window and cur_count > 0 and direct.available("__nwChallengeFight"):
            for _ in range(min(cur_count, MAX_FIGHTS_PER_RUN)):
                if lv100.stopped(NAME):
                    break
                before = lv100.money()
                tf = time.time()
                rc = direct.call("__nwChallengeFight")
                fr = statehook.wait_for("SC_Challenge_CommonRet", tf, timeout=6) if direct.ok(rc) else None
                if lv100.guard(NAME, before, "ultimate challenge fight"):
                    log.append("STOP: gold/coupons fell on challenge fight")
                    _save(st)
                    return "; ".join(log)
                if not fr or fr.get("error"):
                    err = (fr or {}).get("error_text") or (fr or {}).get("error") or rc
                    log.append(f"fight refused ({err})")
                    st["next"] = time.time() + 4 * 3600
                    break
                if fr.get("dead"):
                    log.append(f"formation has {len(fr['dead'])} dead/unavailable ninja(s): waiting")
                    st["done"] = True
                    break
                fought += 1
                time.sleep(0.3)
                seen_b = [direct.available("__nwBattleActive") and direct.call("__nwBattleActive") is True]
                def _settled(img, _sb=seen_b):
                    if ui.has_town_bar(img):
                        return True
                    if direct.available("__nwBattleActive"):
                        act = direct.call("__nwBattleActive")
                        if act is True:
                            _sb[0] = True
                        elif act is False and _sb[0]:
                            return True
                    return False
                lv100.fight(bot, NAME, _settled)
                time.sleep(1.0)
                info = _load() or info
                cur_count = int(info.get("cur_count") or 0)
                if cur_count <= 0:
                    break
    finally:
        if fought:
            time.sleep(1.5)
            ui.to_town(bot)

    if fought:
        log.append(f"fought {fought} Ultimate Challenge battle(s) ({cur_count} left, rank #{info.get('rank')}, pts {info.get('point')})")
        _claim_daily(info, log)

    if cur_count <= 0 and not any(r.get("status") == STATUS_CANGET for r in (info.get("daily") or [])):
        st["done"] = True
    elif not st.get("next") or st["next"] <= time.time():
        st["next"] = time.time() + 2 * 3600
    _save(st)
    return "; ".join(log or [f"no free fights/rewards (count={cur_count}, pts={info.get('point')})"])
