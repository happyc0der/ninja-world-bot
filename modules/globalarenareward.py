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


def ready(bot):
    p = period()
    if p is None:
        return False
    st = _state()
    return not (st.get("period") == p and (st.get("done") or st.get("day") == server_day()))


def claim(bot, log):
    """Open the scene and press the chest. Returns the server's error code (0 = received),
    or None when the scene or the chest wasn't found / no reply came."""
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
    if d is None or not d.get("_raw"):
        log.append("no reply to the chest (tap down?)")
        return None
    return statehook.Buf(d["_raw"]).i32()


def run(bot, force=False):
    p = period()
    st = _state()
    if not force and (p is None or st.get("period") == p and (st.get("done") or st.get("day") == server_day())):
        return "not a claim day" if p is None else "done for this claim period" if st.get("done") else "tried today"
    log = []
    try:
        err = claim(bot, log)
        if p is not None:
            st.update(period=p, day=server_day(), done=err == 0)
        if err == 0:
            log.append("rank reward received")
        elif err is not None:
            log.append(f"refused: error {err} {statehook.error_text(err)}".strip())
    finally:
        _save(st)
        ui.to_town(bot)
    return "; ".join(log)
