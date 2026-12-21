"""Road to Hokage (Functions -> "Hokage Path"), Keshav 2026-10-21: claim its quests.

Growth Path lists the current stage's quests (Kage's Trial, Lv.40~50 now). Each row has a
small tag: "Receivable" (done, reward waiting) or "VIPAvailable" (the free reward is taken;
only the VIP4 extra is left). Receivable rows sort to the top. Selecting one shows its
rewards with "Receive" (free) and "For VIP4 to" (never). A claimed quest leaves the list
and the next one moves up; no popup.
Daily Course is only a to-do list ("Attack" jumps to the feature), so it's left alone.
Never: For VIP4, Become a VIP, the Best Deal items (gold), Go.
"""
import os
import time

import ocr
import ui

NAME = "hokage"
EVERY = 60 * 60

TITLE = (540, 50, 710, 85)
TAG_YS = [270 + 68 * k for k in range(5)]     # the tags of the 5 visible rows
TAG_X1, TAG_X2 = 412, 478
ROW_X = 380
RECEIVE_BOX = (520, 495, 610, 525)


def _open(bot):
    if not ui.open_function(bot, "Road to Hokage"):
        return False
    time.sleep(1)
    bot.g.move(1150, 470)
    time.sleep(0.5)
    return "hokage" in ocr.read(bot.shot(), TITLE).lower()


def _receivable(img):
    """y of the first row tagged "Receivable" (OCR reads it "ReceivaNt"), or None."""
    for y in TAG_YS:
        if ocr.read(img, (TAG_X1, y - 9, TAG_X2, y + 9), scale=4).lower().startswith("rece"):
            return y
    return None


LOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "hokage_look.json")
MAX_AGE = 6 * 3600       # without a completion push, still look this often


def ready(bot):
    """A task completed (the server's SC_NarutoRoad_NotifyCompleteTask push) after the last reward
    claimed (SC_NarutoRoad_GetRewardRet), both kept across reloads by state.py; else a look every
    MAX_AGE (10-21..25: 4 receives against 60 hourly "nothing receivable", docs/state-db-plan.md)."""
    import json
    import state
    n = state.latest("SC_NarutoRoad_NotifyCompleteTask")
    g = state.latest("SC_NarutoRoad_GetRewardRet")
    if n and (not g or n["_t"] > g["_t"]):
        return True
    # the login's SC_NarutoRoad_LoadTaskRet: a stage tab with a reward waiting (its glow); none, and
    # no completion since, is the server's word that nothing is receivable: no 6-hourly look
    login = state.latest("SC_NarutoRoad_LoadTaskRet")
    if login and "receivable" in login:
        return login["receivable"] or bool(n and n["_t"] > login["_t"])
    try:
        last = json.load(open(LOOK, encoding="utf-8")).get("t", 0)
    except (OSError, ValueError):
        last = 0
    return time.time() - last >= MAX_AGE


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _run_direct():
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not (direct.available("__nwHokageLoad") and direct.available("__nwHokageTasks") and direct.available("__nwHokageClaim")):
        return None
    t = time.time()
    if not _ok(direct.call("__nwHokageLoad")):
        return None
    load = statehook.wait_for("SC_NarutoRoad_LoadTaskRet", t, timeout=5)
    if not load or "stages" not in load:
        return "Hokage Path: no load reply (direct)"
    got = []
    for i, stage in enumerate(load["stages"]):
        if not stage.get("reward"):
            continue
        gid = 1001 + i
        if gid > 1020:
            break
        t1 = time.time()
        if not _ok(direct.call("__nwHokageTasks", gid)):
            continue
        tasks = statehook.wait_for("SC_NarutoRoad_TaskDataRet", t1, timeout=5)
        for tid in (tasks or {}).get("receivable") or []:
            before = lv100.money()
            t2 = time.time()
            rc = direct.call("__nwHokageClaim", tid)
            if not _ok(rc):
                got.append(f"#{tid}:refused({rc})")
                continue
            r = statehook.wait_for("SC_NarutoRoad_GetRewardRet", t2, timeout=5)
            if lv100.guard(NAME, before, f"hokage reward {tid}"):
                return f"STOP: gold/coupons fell on hokage reward {tid}"
            if r and not r.get("error"):
                got.append(f"#{tid}")
            else:
                got.append(f"#{tid}:err({(r or {}).get('error')})")
    return f"received {', '.join(got)} (direct)" if got else "nothing receivable (server, direct)"


def run(bot):
    import json
    t_open = time.time()
    json.dump({"t": time.time()}, open(LOOK, "w", encoding="utf-8"))
    direct_res = _run_direct()
    if direct_res is not None:
        return direct_res
    if not _open(bot):
        ui.to_town(bot)
        return "Hokage Path not found"
    import statehook
    tasks = statehook.wait_for("SC_NarutoRoad_TaskDataRet", t_open, timeout=5)
    todo = len(tasks["receivable"]) if tasks and "receivable" in tasks else None
    got = []
    for _ in range(10 if todo is None else todo):
        # receivable rows sort to the top (TNarutoRoadGroup.ValueSort): with the server's count the
        # first row is the one, else the OCR'd tag finds it
        y = TAG_YS[0] if todo is not None else _receivable(bot.shot())
        if y is None:
            break
        bot.g.click(ROW_X, y - 26)
        time.sleep(1.5)
        img = bot.shot()
        hit = ui.find_text(img, RECEIVE_BOX, "Receive")
        if not hit:
            break
        name = ocr.read(img, (530, 220, 760, 242)).strip()
        bot.g.click(*hit)
        time.sleep(2)
        got.append(name or "?")
    ui.to_town(bot)
    if todo == 0:
        return "nothing receivable (server)"
    return f"received {', '.join(got)}" if got else "nothing receivable"
