"""Online Pack: the chest at the top of town fills over time online; claim it whenever
its label says "Can claim" (5 tiers a day, about an hour apart).

ready() reads the server's S2C_OnLineLiBao_InforMation (statehook; sent at login and after every
claim): the tier waiting and the seconds online, against the tier's NeedTime from the game data
(data/online_reward.json: 600 / 1800 / 3600 / 7200 / 14400 s). Tier 0 = all five taken today. On
10-26 the module looked at the town icon 80 times for nothing ("not ready"), all five tiers having
been claimed by midday. Without the message it looks every 30 min; with a timer, past an hour
since the last look it looks anyway, so a misread timer delays a claim by at most an hour."""
import json
import os
import time

import ui
import vision

NAME = "online"
EVERY = 600
TIERS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "online_reward.json")
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "online_state.json")
MICRO_NEEDS = {20000001: 600, 20000002: 1800, 20000003: 3600, 20000004: 7200, 20000005: 14400}
_looked = [0.0]


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _micro_need(tier):
    try:
        return json.load(open(TIERS, encoding="utf-8"))["tiers"][str(tier)]["need"]
    except (OSError, ValueError, KeyError):
        return MICRO_NEEDS.get(tier)


def micro_claim_at(st):
    import state, statehook
    from bot import server_day
    if st.get("micro_disabled_day") == server_day():
        return "done"
    d = state.latest("S2C_OnLineMicroLogin_Info")
    if not d or "tier" not in d or d["_t"] < statehook.day_start():
        return None
    if d["tier"] == 0:
        return "done"
    need = _micro_need(d["tier"])
    if need is None:
        return None
    return d["_t"] + need - d["online"]


def _micro_claim_direct(st):
    import direct, lv100, statehook
    from bot import server_day
    if st.get("micro_disabled_day") == server_day() or lv100.stopped("online") or not direct.available("__nwMicroOnlineClaim"):
        return None
    at = micro_claim_at(st)
    if at is None and direct.available("__nwMicroOnlineInfo") and st.get("micro_info_day") != server_day():
        t0 = time.time()
        st["micro_info_day"] = server_day()
        _save(st)
        direct.call("__nwMicroOnlineInfo")
        statehook.wait_for("S2C_OnLineMicroLogin_Info", t0, timeout=4)
        at = micro_claim_at(st)
    if at in (None, "done"):
        return None
    wait_left = at - time.time()
    if wait_left > 5:
        return None
    if wait_left > 0:
        time.sleep(wait_left + 0.2)
    before = lv100.money()
    t = time.time()
    direct.call("__nwMicroOnlineClaim")
    r = statehook.wait_for("S2C_OnLineMicroLogin_Get_Award", t, timeout=5)
    if lv100.guard("online", before, "micro online pack"):
        return "STOP: gold/coupons fell on micro online pack"
    if r and r.get("claimed"):
        return "micro online pack claimed (server)"
    if r and r.get("error"):
        st["micro_disabled_day"] = server_day()
        st["micro_error"] = r.get("error_text") or r["error"]
        _save(st)
        return f"micro online pack disabled today ({st['micro_error']})"
    return "micro online pack: no server reply"


def claim_at():
    """When the waiting tier can be claimed (Unix s), "done" when every tier is taken today, or
    None when the server hasn't said (no message since today's reset, or an unknown tier)."""
    import state
    import statehook
    d = state.latest("S2C_OnLineLiBao_InforMation")
    if not d or "tier" not in d or d["_t"] < statehook.day_start():
        return None
    if d["tier"] == 0:
        return "done"
    try:
        need = json.load(open(TIERS, encoding="utf-8"))["tiers"][str(d["tier"])]["need"]
    except (OSError, ValueError, KeyError):
        return None
    return d["_t"] + need - d["online"]


def ready(bot):
    import direct, lv100, statehook
    from bot import server_day
    st = _state()
    if not lv100.stopped("online") and direct.available("__nwMicroOnlineClaim"):
        mat = micro_claim_at(st)
        if mat is None and direct.available("__nwMicroOnlineInfo") and st.get("micro_info_day") != server_day():
            return True
        if mat not in (None, "done") and time.time() >= mat - 5:
            return True
    at = claim_at()
    if at == "done":
        return False                     # the server's own word: nothing left today
    if at is None:
        if statehook.live():
            return False                 # wait for S2C_OnLineLiBao_InforMation instead of opening blind
        return time.time() - _looked[0] > 1800
    if time.time() >= at - 5:
        return True
    return False if statehook.live() else (time.time() - _looked[0] > 3 * 3600)


def _claim_direct():
    """The chest button's own claim (statehook GetReward_Req: the empty C2S_OnLineLiBao_Get_Award),
    only when the server's timer says the tier is ready; confirmed by S2C_OnLineLiBao_Get_Award.
    10-27 05:02-05:39 the town icon or window wasn't found three runs running while a tier waited."""
    import direct
    import statehook
    at = claim_at()
    if not direct.available("__nwOnlineClaim") or at in (None, "done"):
        return None
    rem = at - time.time()
    if 0 < rem <= 6.0:
        time.sleep(rem + 0.25)
    if time.time() < at:
        return None
    t = time.time()
    direct.call("__nwOnlineClaim")
    r = statehook.wait_for("S2C_OnLineLiBao_Get_Award", t, timeout=5)
    if r and r.get("claimed"):
        return "online pack claimed (server)"
    return f"online pack claim: {(r or {}).get('error_text') or 'no server reply'}"


def run(bot):
    _looked[0] = time.time()
    st = _state()
    extra = _micro_claim_direct(st)
    if extra and "STOP" in extra:
        return extra
    out = _claim_direct()
    if out and out.endswith("(server)"):
        return "; ".join(x for x in (out, extra) if x)
    import statehook as _sh
    at = claim_at()
    if extra and (at in (None, "done") or time.time() < at - 5):
        return extra
    if _sh.live() and (at in (None, "done") or time.time() < at - 5):
        return extra or "not ready"
    if not ui.to_town(bot):
        return "; ".join(x for x in (extra, "not in town") if x)
    if not vision.find(bot.shot(), "online_can_claim", 0.85):
        return "; ".join(x for x in (extra, "not ready") if x)
    if not ui.open_icon(bot, "icon_online_chest", "title_online_reward"):
        return "; ".join(x for x in (extra, "window not found") if x)
    log = [extra] if extra else []
    ui.click_if_active(bot, (628, 454, 738, 484), "online pack claim", log, wait=2.5)
    ui.to_town(bot)
    return "; ".join(log)
