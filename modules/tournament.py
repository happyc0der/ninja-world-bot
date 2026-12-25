"""Tournament (12:30-12:59 and 20:30-20:59 US Eastern, 20 attempts a day).

Learned from Keshav's run (2026-10-20): Functions -> Tournament -> Create Team ->
"No.1 Room": tick Auto Start, press Match -> "Matching...", then fights run and the
room re-queues by itself while Auto Start is ticked. Only one room at a time (leave
any Crusade room first).

The bot stays with it for the whole window: presses Match when the room is idle,
confirms results, and presses SKIP while it's lit unless SKIP turned out to cost
something here (same rule as Crusade: a dialog after SKIP = it costs; recorded in
data/skip_policy.json). Unknown screens are saved to logs/tournament/ for mapping.
"""
import datetime as dt
import json
import os
import time

import safety
import ui
import vision
from bot import SERVER_TZ

NAME = "tournament"
EVERY = 60
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = os.path.join(HERE, "data", "skip_policy.json")
WINDOWS = [("12:30", "12:59"), ("20:30", "20:59")]
TRAIL = os.path.join(HERE, "logs", "tournament")
POLL = 0.5
# Keshav 10-22: "waiting for nothing to happen are wasted frames". 12:40-12:59 sat 18 min in
# "Matching..." with no opponent while fortify and the rest waited: give up the queue after
# MATCH_WAIT, let the other modules run, queue again REQUEUE_AFTER later in the window.
MATCH_WAIT = 5 * 60
REQUEUE_AFTER = 10 * 60
_retry_at = 0.0
_window_retries = {}   # (server_day, window_idx) -> retries used (capped at 1)


def _window_idx(now=None):
    now = (now or dt.datetime.now(SERVER_TZ)).time()
    for i, (a, b) in enumerate(WINDOWS):
        if dt.time.fromisoformat(a) <= now <= dt.time.fromisoformat(b):
            return i
    return None


def _tt_open():
    """Tournament live state: True/False if known, else None. Checks act[28] (set directly by
    PerformPacket_SC_Sys_Open_Ret when status==2 and RestPlayCount>0) before FTopTeamData.FunctionIsOpen,
    which stays 0 zero-UI on unpatched SWF loads when PerformPacket_SC_Sys_Open_Ret hits null windows."""
    import state, statehook
    r = statehook.rings()
    if r is None:
        return None
    tt = r.get("tt")
    if tt is not None and tt.get("rest") == 0:
        return False
    act28 = statehook.ring_act(28)
    if act28 is True:
        return True
    if act28 is False:
        return False
    d = state.latest("SC_TopTeam_Sys_Open_Ret", since=statehook.day_start())
    if d and "status" in d:
        return d["status"] in (1, 2)
    if tt is not None and tt.get("status") in (3, 4):
        return False
    return True


def in_window(now=None):
    now = (now or dt.datetime.now(SERVER_TZ)).time()
    return any(dt.time.fromisoformat(a) <= now <= dt.time.fromisoformat(b) for a, b in WINDOWS)


def _left():
    """Tournament battles left today (SC_TopTeam_Left_Btl_Cnt_Ret: in every login snapshot, and
    pushed 0 after the 20th battle); None = unknown, so play (docs/speed-polling.md)."""
    import statehook
    c = statehook.latest("SC_TopTeam_Left_Btl_Cnt_Ret", since=statehook.day_start())
    return None if not c or c.get("error") or "rest" not in c else c["rest"]


def _can_retry():
    from bot import server_day
    idx = _window_idx()
    if idx is None:
        return False
    if _window_retries.get((server_day(), idx), 0) >= 2:
        return False
    return time.time() >= _retry_at


def urgent():
    """In a tournament window: bot.py runs this module before any other (not while waiting
    to queue again after an empty queue, nor with no battles left: urgent modules skip ready())."""
    return in_window() and _can_retry() and _left() != 0 and _tt_open() is not False


def ready(bot):
    return in_window() and _can_retry() and _left() != 0 and _tt_open() is not False


def skip_free():
    return ui.skip_free("tournament")


def state(img):
    if vision.find(img, "tour_countdown_label", 0.85, region=(1050, 50, 1150, 90)):
        if vision.find(img, "tour_match", 0.85, region=(1060, 425, 1160, 470)):
            return "room"
        return "matching"
    if vision.find(img, "title_tournament", 0.85, region=(390, 90, 560, 140)):
        return "lobby"
    if vision.find(img, "victory", 0.85) or vision.find(img, "crusade_victory", 0.85) or ui.result_confirm(img):
        return "result"                     # a FAILURE panel keeps SKIP showing under it (10-25)
    for name in ("crusade_skip", "skip"):
        hit = vision.find(img, name, 0.85)
        if hit:
            return "battle"
    if ui.in_town(img):
        return "town"
    return "other"


def trail(img, label):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{label}.jpg"), quality=75)


def _leave_room(bot):
    """Out of a matching room by its own buttons: Cancel stops matching, then Quit leaves the room
    (10-29 12:36 / 12:57 / 13:19: ui.to_town didn't know the room, gave up and restarted the Flash
    plugin each time an empty queue was left)."""
    for word in ("Cancel", "Quit"):
        for _ in range(3):
            hit = ui.find_text(bot.shot(), (1060, 425, 1259, 470), word)
            if not hit:
                break
            bot.g.click(hit[0], hit[1])
            time.sleep(1.5)
    time.sleep(1)


def run(bot):
    global _retry_at
    if not in_window():
        return "not tournament time"
    if time.time() < _retry_at:
        return f"queue was empty: queueing again at {time.strftime('%H:%M', time.localtime(_retry_at))}"
    log, matches, last, since = [], 0, None, time.time()
    try:
        return _run_loop(bot, log, matches, last, since)
    finally:
        try:
            if state(bot.shot()) in ("matching", "room"):
                _leave_room(bot)
            ui.to_town(bot)
        except Exception:
            pass


def _run_loop(bot, log, matches, last, since):
    global _retry_at
    start_left = _left()
    while in_window():
        if _left() == 0:                    # the server pushed 0 after the 20th battle
            log.append("no battles left today (server)")
            break
        img = bot.shot()
        s = state(img)
        if s != last:
            trail(img, s)
            last, since = s, time.time()
        if s == "town":
            if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_tournament"):
                log.append("Tournament not found")
                break
            ui.wait_tpl(bot, "title_tournament", 8)
        elif s == "lobby":
            hit = vision.find(img, "tour_create_team", 0.85)
            if hit:
                bot.g.click(hit[0], hit[1])
                time.sleep(2)
        elif s == "room":
            # tick Auto Start if it isn't (white tick in the box)
            box = img.crop((1206, 396, 1224, 414)).convert("L")
            if sum(1 for p in box.get_flattened_data() if p > 200) < 6:
                bot.g.click(1215, 405)
                time.sleep(0.5)
            hit = vision.find(bot.shot(), "tour_match", 0.85, region=(1060, 425, 1160, 470))
            if hit:
                bot.g.click(hit[0], hit[1])
                time.sleep(2)
        elif s == "matching":
            if time.time() - since > MATCH_WAIT:
                from bot import server_day
                trail(img, "queue-empty")
                _leave_room(bot)
                ui.to_town(bot)
                idx = _window_idx()
                key = (server_day(), idx)
                _window_retries[key] = _window_retries.get(key, 0) + 1
                _retry_at = time.time() + REQUEUE_AFTER
                if _window_retries[key] >= 2:
                    log.append(f"no opponent in {MATCH_WAIT // 60} min: max 1 retry used for this window")
                else:
                    log.append(f"no opponent in {MATCH_WAIT // 60} min: left the queue, back at "
                               f"{time.strftime('%H:%M', time.localtime(_retry_at))}")
                break
            import direct
            idle_fps = False
            try:
                if direct.available("__nwSetFps"):
                    direct.call("__nwSetFps", 10)
                    idle_fps = True
                time.sleep(2.0)
            finally:
                if idle_fps:
                    try:
                        direct.call("__nwSetFps", 15)
                    except Exception:
                        pass
        elif s == "battle":
            for name in ("crusade_skip", "skip"):
                hit = vision.find(img, name, 0.85)
                if hit:
                    break
            box = (int(hit[0]) - 55, int(hit[1]) - 15, int(hit[0]) + 55, int(hit[1]) + 15)
            a = img.crop(box).convert("L")
            lit = sum(a.get_flattened_data()) / (a.width * a.height) > 55
            if lit and skip_free():
                with safety.allowing("skip"):
                    bot.g.click(hit[0], hit[1])
                time.sleep(0.6)
                after = bot.shot()
                outs = [o for o in ui.ways_out(after) if not (o[0] > 1200 and o[1] < 50)]
                if outs and state(after) == "other":
                    trail(after, "skip-dialog")
                    bot.g.click(outs[0][0], outs[0][1])
                    try:
                        with open(ui.SKIP_POLICY_LOCAL, encoding="utf-8-sig") as f:
                            d = json.load(f)
                    except (OSError, ValueError):
                        d = {}
                    d["tournament"] = "costs"
                    with open(ui.SKIP_POLICY_LOCAL, "w", encoding="utf-8") as f:
                        json.dump(d, f, indent=1)
                    log.append("SKIP opened a dialog: no more skipping in Tournament")
            else:
                time.sleep(POLL)
        elif s == "result":
            hit = ui.result_confirm(img) or vision.find(img, "victory_confirm", 0.85) \
                or vision.find(img, "crusade_confirm", 0.85) or vision.find(img, "confirm_text", 0.85)
            if hit:
                bot.g.click(hit[0], hit[1])
                matches += 1
                log.append("result confirmed")
                time.sleep(1.5)
        else:
            if vision.find(img, "play_btn", 0.8) or vision.find(img, "disconnected", 0.85):
                ui.to_town(bot)  # reloaded / disconnected: get back in
                continue
            if time.time() - since > 120:
                trail(img, "stuck")
                log.append("stuck on an unknown screen")
                break
            time.sleep(POLL)
    end_left = _left()
    played = max(matches, start_left - end_left) if (start_left is not None and end_left is not None and start_left >= end_left) else matches
    return f"{played} matches played; " + "; ".join(log[-6:])
