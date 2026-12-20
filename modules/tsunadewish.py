"""Tsunade's Wish (event type 83, 11-09 to 11-18; client TProcessorNewSpringFestival): its "Lucky
Tasks" tab turns daily tasks the bot does anyway (stages, arena, a trial, fortify) into points, and
3 and 5 points each open a free chest once a day. The other two tabs, Tsunade Luckybag (opened by
top-ups) and Mysterious Lantern (a gold shop), are never touched, nor is the "Cumulative
Consumption" task (gold spent).

Found by the 11-09 daily review (Keshav 11-08: "check if there is any new menu to automate every
daily update"; "use server state info wherever it makes it easier instead of ocr"). The server's
state decides everything; the screen only gets clicked:
1. the town icon (found by its picture: its label overlaps the next icon) opens the window, which
   the server answers with SC_NewSpring2018_LoadInfoRet, per TUnstreamizerNewSpring2018:
   [u32 event 83][u32 error][u32 begin][u32 end][u32 taskPoint][u16 n]
   [n x (u32 taskId, u32 smallTaskId, u32 resetTimes, u32 progress, u32 status)][u32 boxFlag1][u32 boxFlag2] ...
2. a finished task gives its point only when its card is clicked (TNewSpringTaskInfoItem.
   onCompleteTaskHandler: progress enough and status not -1 -> Packet_CS_AllReq(COMPLETE_TASK,
   [taskId])); a card is clicked only when the server's progress reaches the card's own goal;
3. a chest is clicked only when taskPoint covers it and its flag is 0 (onGetRewardsHandler ->
   Packet_CS_AllReq(GET_BOX, [chest]));
4. every step is confirmed by reopening the window and reading the server's state again, and gold
   and coupons are read before and after; a change stops the module for good.
"""
import json
import os
import struct
import time

import lv100
import statehook
import ui

NAME = "tsunadewish"
EVERY = 2 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "tsunadewish_state.json")
EVENT = 83
LOAD = "SC_NewSpring2018_LoadInfoRet"
# Lucky Tasks cards in the server's order, read on 11-09: taskId -> (goal shown on the card, centre)
CARDS = {1: (5, (345, 300)),     # Attack Stage x/5
         2: (5, (632, 300)),     # Arena Battle x/5
         3: (1, (345, 410)),     # Attack the trial instance x/1
         6: (10, (345, 518))}    # Fortify Equipment x/10   (5 = Cumulative Consumption: gold, never)
CHESTS = [(3, (957, 370)), (5, (957, 530))]  # (points needed, chest centre)
CLOSE = (1108, 83)
DONE = 0xFFFFFFFF                            # a collected task's status (-1)


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ready(bot):
    from bot import server_day
    from modules import freebies
    if lv100.stopped(NAME):
        return False
    running = freebies.running()
    if not running or EVENT not in running:
        return False
    st = _state()
    return st.get("done") != server_day() and time.time() >= st.get("next", 0)


def decode(p):
    """{'points', 'flags': [box1, box2], 'tasks': {taskId: (progress, status)}} from the load
    reply, or None. The begin/end pair (two timestamps) anchors the layout."""
    if not p or len(p) < 24:
        return None
    for off in range(0, 16, 4):
        b, e = struct.unpack_from(">II", p, off)
        if 1.7e9 < b < e < 2.1e9:
            pts = struct.unpack_from(">I", p, off + 8)[0]
            n = struct.unpack_from(">H", p, off + 12)[0]
            at = off + 14 + n * 20
            if n > 50 or at + 8 > len(p):
                return None
            tasks = {}
            for i in range(n):
                tid, _small, _reset, prog, status = struct.unpack_from(">5I", p, off + 14 + 20 * i)
                tasks[tid] = (prog, status)
            f1, f2 = struct.unpack_from(">II", p, at)
            return {"points": pts, "flags": [f1, f2], "tasks": tasks}
    return None


def _load(t):
    for _ in range(12):
        got = statehook.messages(t, [LOAD]) or []
        if got:
            return decode(got[-1][3])
        time.sleep(0.8)
    return None


def _open(bot):
    import vision
    if not ui.to_town(bot):
        return None
    hit = None
    for _ in range(4):
        hit = vision.find(bot.shot(), "ev_tsunade_wish", 0.8, region=(300, 60, 1259, 300))
        if hit:
            break
        time.sleep(0.8)
    if not hit:
        return None
    t = time.time()
    bot.g.click(hit[0], hit[1])
    info = _load(t)
    time.sleep(1.5)
    return info


def _close(bot):
    bot.g.click(*CLOSE)
    time.sleep(1)
    ui.to_town(bot)


def _step(bot, xy):
    """Click, then reopen the window for the server's fresh state; None on a money change."""
    before = lv100.money()
    bot.g.click(*xy)
    time.sleep(2)
    if lv100.guard(NAME, before, "a Tsunade's Wish click"):
        return None
    _close(bot)
    return _open(bot)


def run(bot):
    from bot import server_day
    info = _open(bot)
    if not info:
        ui.to_town(bot)
        return "Tsunade's Wish didn't open (no load reply from the server)"
    log = []
    for tid, (goal, xy) in CARDS.items():
        prog, status = info["tasks"].get(tid, (0, DONE))
        if status == DONE or prog < goal:
            continue
        pts = info["points"]
        new = _step(bot, xy)
        if new is None:
            return "STOP: gold/coupons changed on a task card"
        if new["tasks"].get(tid, (0, 0))[1] == DONE or new["points"] > pts:
            log.append(f"task {tid} collected")
            info = new
        else:
            log.append(f"task {tid} not confirmed")
            info = new or info
    for i, (need, xy) in enumerate(CHESTS):
        if info["flags"][i] or info["points"] < need:
            continue
        new = _step(bot, xy)
        if new is None:
            return "STOP: gold/coupons changed on a chest"
        log.append(f"chest {i + 1} ({need} points) " + ("claimed" if new["flags"][i] else "not confirmed"))
        info = new
    st = _state()
    if all(info["flags"]):
        st["done"] = server_day()
    else:
        st["next"] = time.time() + EVERY              # more tasks finish later in the day
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    _close(bot)
    left = [t for t, (g, _xy) in CARDS.items() if info["tasks"].get(t, (0, DONE))[1] != DONE]
    return "; ".join(log + [f"{info['points']} points, chests {info['flags']}, tasks still open {left}"])
