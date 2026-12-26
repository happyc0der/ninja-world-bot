"""Ninja Training (Functions -> Ninja Training): one attempt a day on the first stage not yet
cleared (Keshav 2026-10-22, via the main session: keep trying what the account can't win yet).

Window (game code ChallengeCamp, mapped live 2026-10-21): Stage 1-10 tabs on the left (a
locked stage's tab is greyed out, a cleared one is marked complete), the stage detail with
"Challenge", "Challenge Attempts: N [+]" (shared, resets weekly on Sunday at 24:00; the "+"
buys more at 50 gold each: never) and the Special / Victory reward boxes. A cleared stage
shows "Get" (its reward, free) instead of Challenge. Challenge starts the fight at once
(CS_ChallengeCamp_Fight_Req); stage 1 was lost in combat round 1/20 on 2026-10-21 (Battle
Points 557,841). The bot claims any "Get", fights the first stage with a lit Challenge once,
waits the fight out pressing nothing (never SKIP), and logs it to logs/walls.csv.
Auto progression (10-22): each result is recorded per stage (progression); after a win the
next stage is tried an hour later, a lost stage the next day, or the same day once our Battle
Points are 5% above the loss's.
Server state (10-26): SC_ChallengeCamp_Info_Ret, sent as the window opens, lists every stage's
BattleStatus (-1 locked, 0 open, 1 cleared), Status (1 = victory reward taken) and its own
"Challenge Attempts" (per stage: 14 on stage 1 after a loss, 15 on the others). With it the run
visits only the tabs that matter (rewards waiting, then the first open stage) and takes attempts from
it; without it, every tab and the OCR'd count as before.
Never: "+" (Add attempts, gold), SKIP.
"""
import json
import os
import re
import time

import numpy as np

import ocr
import progression
import ui
from modules.myoboku import COST_WORDS, battle_points, log_wall, wait_fight

NAME = "ninjatraining"
EVERY = 60 * 60        # once a day (ready), again the same day only after a loss once power is up 5%
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ninjatraining_state.json")

TITLE = (520, 60, 690, 92)                # "Ninja Training"
TAB_X, TAB_Y0, TAB_DY = 312, 164, 33      # Stage 1..10 tabs
ATTEMPTS = (800, 175, 935, 193)           # "Challenge Attempts: 13"
BUTTONS = (590, 500, 735, 545)            # Challenge / Get under the detail
WINDOW = (250, 100, 1010, 560)


def _grey(img, xy):
    x, y = int(xy[0]), int(xy[1])
    a = np.asarray(img.convert("RGB").crop((x - 30, y - 8, x + 30, y + 8))).astype(int)
    return ((a.max(2) - a.min(2)) <= 8).mean()


def _attempts(img):
    m = re.search(r"(\d+)\s*$", ocr.read(img, ATTEMPTS, scale=3).replace("O", "0"))
    return int(m.group(1)) if m else None


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ready(bot):
    """Once a day (it was DAILY); the same day again after a win (the next stage), or after a
    loss once our Battle Points have grown 5% since (progression.can_try)."""
    import state
    from bot import server_day
    st = _state()
    if st.get("day") != server_day() or st.get("won"):
        info = state.latest("SC_ChallengeCamp_Info_Ret", today=True)
        has_rewards = False
        if info and info.get("stages"):
            stages = info["stages"][:10]
            rewards = [s for s in stages if s.get("battle") == 1 and s.get("status") != 1]
            has_rewards = bool(rewards)
            open_s = [s for s in stages if s.get("battle") == 0]
            if not rewards and (not open_s or not open_s[0].get("attempts")):
                return False
        step = st.get("lost")
        if step and not has_rewards and not progression.can_try(NAME, step)[0]:
            return False
        return True
    step = st.get("lost")
    return bool(step and progression.can_try(NAME, step)[0])


def run(bot):
    from bot import server_day
    if not ui.to_town(bot):
        return "not in town"
    bp = progression.power(bot) or battle_points(bot.shot())  # remember our power (tap, else this OCR)
    prev = _state()
    prev["day"] = server_day()
    json.dump(prev, open(STATE, "w", encoding="utf-8"))
    import statehook
    t_open = time.time()
    if not ui.open_function(bot, "Ninja Training"):
        ui.to_town(bot)
        return "Ninja Training not found"
    info = statehook.wait_for("SC_ChallengeCamp_Info_Ret", t_open, timeout=6)
    time.sleep(1.5)
    bot.g.move(1150, 630)
    img = bot.shot()
    if "training" not in ocr.read(img, TITLE).lower():
        ui.to_town(bot)
        return "Ninja Training window didn't open"
    stages = (info or {}).get("stages")
    left = _attempts(img)
    tabs = range(10)
    if stages:
        rewards = [i for i, st_ in enumerate(stages[:10]) if st_["battle"] == 1 and st_["status"] != 1]
        first_open = next((i for i, st_ in enumerate(stages[:10]) if st_["battle"] == 0), None)
        tabs = rewards + ([first_open] if first_open is not None else [])
        if first_open is not None:
            left = stages[first_open]["attempts"]
    log = []
    for i in tabs:
        bot.g.click(TAB_X, TAB_Y0 + TAB_DY * i)
        time.sleep(1.5)
        bot.g.move(1150, 630)
        img = bot.shot()
        get = ui.find_text(img, BUTTONS, "Get")
        if get:                                           # cleared, reward waiting: free
            bot.g.click(*get)
            time.sleep(1.5)
            log.append(f"stage {i + 1} reward claimed")
            continue
        fight = ui.find_text(img, BUTTONS, "Challenge")
        if not fight:
            continue                                      # cleared and claimed
        if _grey(img, fight) > 0.5:
            log.append(f"stage {i + 1} locked" if i else "stage 1 locked?")
            break
        if not left:
            log.append(f"no attempts left this week ({left})")
            break
        ok, why = progression.can_try(NAME, f"stage {i + 1}")
        if not ok:
            log.append(f"stage {i + 1}: {why}")
            from bot import server_day           # ready() fights it as soon as power passes the wall
            json.dump({"day": server_day(), "lost": f"stage {i + 1}"},   # (12-03: the once-a-day run met the wall at 00:51; BP passed it by ~02:00, but no fight until the next day)
                      open(STATE, "w", encoding="utf-8"))
            break
        bot.g.click(*fight)
        for _ in range(8):
            time.sleep(1)
            img = bot.shot()
            still = "training" in ocr.read(img, TITLE).lower()  # else loading / fight (tips not read)
            if not still:
                break
        words = " ".join(t.lower() for t, _ in ocr.groups(img, WINDOW)) if still else ""
        if any(w in words for w in COST_WORDS):
            img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-ninjatraining-cost.png")
            c = ui.find_text(img, WINDOW, "Cancel")
            if c:
                bot.g.click(*c)
            log.append("a dialog mentioning gold appeared: stopped")
            break
        if still:
            img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-ninjatraining-nofight.png")
            log.append(f"stage {i + 1}: Challenge started no fight (screen saved)")
            break
        res = wait_fight(bot)
        log_wall(NAME, f"stage {i + 1}", res or "unknown", bp)
        if res in ("win", "lose"):
            progression.record(NAME, f"stage {i + 1}", "win" if res == "win" else "loss")
            json.dump({"day": server_day(), "lost" if res == "lose" else "won": f"stage {i + 1}"},
                      open(STATE, "w", encoding="utf-8"))
        log.append(f"stage {i + 1}: {res or 'no result seen'} (BP {bp}, attempts {left} -> "
                   f"{_attempts(bot.shot())})")
        break
    ui.to_town(bot)
    return "; ".join(log) or "nothing to do"
