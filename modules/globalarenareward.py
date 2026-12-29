"""Global Arena rank reward: the chest in the middle of the Global Arena scene ("Receive" under
it), claimable twice a month.

Rules from the game (TProcessorWorldMatch, 10-22): fights run 2nd-11th and 17th-26th; the
reward for the rank reached is claimed on the 12th-13th and 27th-28th ("Rewards Claim Time"
list top left; IfDuringAwardPeriod checks the day of the month). The chest's art shows the
reward tier for the current rank (TGlobalArena by SelfRank) and glows while claimable.
Clicking it sends CS_WorldMatch_Reward (no payload, no dialog, no cost); the server answers
SC_WorldMatch_Reward [i32 error] (0 = received). `globalarena` uses the fights; this module
only takes the reward.

Outside the claim days it opens nothing. On a claim day it opens the scene once a day until
the server says received (or refuses: then it tries again the next claim day).
Never: Add (buys challenges with gold), Mall, View Team, the opponents.
"""
import datetime as dt
import json
import os
import time

import ocr
import statehook
import ui
from bot import SERVER_TZ, server_day

NAME = "globalarenareward"
EVERY = 2 * 3600

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "globalarenareward_state.json")
CLAIM_DAYS = (12, 13, 27, 28)
CHEST = (632, 470)                       # the chest above its "Receive" label
RECEIVE_BOX = (580, 500, 690, 530)
TITLE_BOX = (540, 8, 720, 45)            # "Global Arena"


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def period():
    """'YYYY-MM-a' / 'YYYY-MM-b' on a claim day (server clock), else None."""
    now = dt.datetime.now(SERVER_TZ)
    if now.day not in CLAIM_DAYS:
        return None
    return f"{now:%Y-%m}-{'a' if now.day < 20 else 'b'}"


def _streak_claimable():
    """Return list of normal-track streak gift IDs with reward == 0 (claimable)."""
    import state
    info = state.latest("SC_WorldMatchStreak_Info")
    if not info or not info.get("rows"):
        return []
    return [int(r["id"]) for r in info["rows"] if r.get("reward") == 0 and (r.get("id") or 0) > 0]


def _claim_streaks(log, st):
    import direct, lv100
    if not (direct.available("__nwStreakInfo") and direct.available("__nwStreakClaim")):
        return 0
    t = time.time()
    if direct.ok(direct.call("__nwStreakInfo")):
        info = statehook.wait_for("SC_WorldMatchStreak_Info", t, timeout=5)
    else:
        info = None
    if not info or not info.get("rows"):
        return 0
    claimed = 0
    refused = False
    for row in info["rows"]:
        if row.get("reward") != 0 or not row.get("id"):
            continue
        sid = int(row["id"])
        before = lv100.money()
        tc = time.time()
        rc = direct.call("__nwStreakClaim", sid)
        r = statehook.wait_for("SC_WorldMatchStreak_Reward", tc, timeout=5) if direct.ok(rc) else None
        if lv100.guard(NAME, before, f"global arena streak {sid}"):
            log.append("STOP: gold/coupons fell on streak claim")
            return claimed
        if r and not r.get("error"):
            claimed += 1
            log.append(f"streak reward {sid} claimed")
        else:
            refused = True
            log.append(f"streak reward {sid} refused ({r})")
    if claimed:
        # SC_WorldMatchStreak_Reward does not resend Info; refresh so ready() sees updated state
        tr = time.time()
        if direct.ok(direct.call("__nwStreakInfo")):
            statehook.wait_for("SC_WorldMatchStreak_Info", tr, timeout=4)
    if refused:
        st["streak_next"] = time.time() + 2 * 3600
    return claimed


def ready(bot):
    import direct, lv100
    if lv100.stopped(NAME):
        return False
    st = _state()
    if direct.available("__nwStreakInfo") and direct.available("__nwStreakClaim"):
        if time.time() >= st.get("streak_next", 0) and (_streak_claimable() or st.get("streak_day") != server_day()):
            return True
    p = period()
    if p is None:
        return False
    return not (st.get("period") == p and (st.get("done") or st.get("day") == server_day()))


def _reward_err(d):
    """Extract error code (0 = claimed) from decoded or raw SC_WorldMatch_Reward."""
    if d is None:
        return None
    if d.get("claimed"):
        return 0
    if "error" in d and d["error"] is not None:
        return d["error"]
    raw = d.get("_raw") or b""
    return statehook.Buf(raw).i32() if len(raw) >= 4 else None


def claim(bot, log, used_ui=None):
    """Claim rank reward directly via __nwWorldMatchReward, falling back to UI."""
    import direct, lv100
    if direct.available("__nwWorldMatchReward"):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwWorldMatchReward")
        if rc == 0:
            d = statehook.wait_for("SC_WorldMatch_Reward", t, timeout=6)
            prob = lv100.guard(NAME, before, "global arena rank reward")
            if prob:
                log.append("STOP: " + prob)
                return None
            err = _reward_err(d)
            if err is not None:
                log.append("(direct)")
                return err
    if used_ui is not None:
        used_ui[0] = True
    t = time.time()
    if not ui.open_function(bot, "Global Arena"):
        log.append("Global Arena not found")
        return None
    # the scene loads over a cross-server hop (~10 s on 10-22): wait for its own message
    statehook.wait_for("SC_WorldMatch_UserInfo", t, timeout=20)
    time.sleep(2)
    img = bot.shot()
    if "arena" not in ocr.read(img, TITLE_BOX).lower():
        log.append("Global Arena scene not found")
        return None
    hit = ui.find_text(img, RECEIVE_BOX, "Receive")
    xy = (hit[0], hit[1] - 35) if hit else CHEST
    t = time.time()
    bot.g.click(*xy)
    d = statehook.wait_for("SC_WorldMatch_Reward", t, timeout=6)
    time.sleep(1.5)
    err = _reward_err(d)
    if err is None:
        log.append("no reply to the chest (tap down?)")
        return None
    return err


def run(bot, force=False):
    import direct, lv100
    if lv100.stopped(NAME):
        return "stopped (data/globalarenareward_stopped; delete it to resume)"
    p = period()
    st = _state()
    log = []
    need_rank = force or (p is not None and not (st.get("period") == p and (st.get("done") or st.get("day") == server_day())))
    need_streak = direct.available("__nwStreakInfo") and direct.available("__nwStreakClaim") and (
        force or (time.time() >= st.get("streak_next", 0) and (_streak_claimable() or st.get("streak_day") != server_day())))
    if not need_rank and not need_streak:
        return "not a claim day" if p is None else "done for this claim period" if st.get("done") else "tried today"
    used_ui = [False]
    try:
        if need_streak:
            _claim_streaks(log, st)
            st["streak_day"] = server_day()
        if need_rank:
            err = claim(bot, log, used_ui=used_ui)
            if p is not None:
                st.update(period=p, day=server_day(), done=err == 0)
            if err == 0:
                log.append("rank reward received")
            elif err is not None:
                log.append(f"refused: error {err} {statehook.error_text(err)}".strip())
    finally:
        _save(st)
        if used_ui[0]:
            ui.to_town(bot)
    return "; ".join(log or ["no streak rewards claimable"])
