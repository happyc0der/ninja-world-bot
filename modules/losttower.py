"""Lost Tower (Functions -> Lost Tower): towers by level (Lotus Land Lv75, Ice Mirage Lv85,
Ghostdom Lv95 ...) with 30 stages each; they drop enchant items for the tower's level band
(Ice Mirage: Lv85-94). One "explore" a day opens the tower; inside, "Challenge" fights the
next stage (a few waves), then the game drops back to town. "Left HP" = lives: a lost stage
costs one.

The bot clears up to STAGES_PER_RUN stages per run (so fortify gets turns in between) and
stops for the day as soon as a stage costs a life. Never pressed: "Auto Challenge" (its cost
is unknown), the "+" next to HP.

Auto progression (10-22): the hardest tower open at our level is tried (towers and levels from
the game data, data/progression.json), unless it last cost a life before clearing a single stage
that day: then it waits for 5% more Battle Points (or a week) and the next tower down is used,
the same run if lives are left. The lowest open tower is the floor.
"""
import datetime as dt
import json
import os
import re
import time

import ocr
import progression
import ui
from modules import arena, fights

NAME = "losttower"
EVERY = 10 * 60
STAGES_PER_RUN = 3

# (lowest level, tower name, its picture on the Lost Tower map [None = direct-only], 1-based Tower index)
TOWERS = [(75, "Lotus Land", (487, 470), 1), (85, "Ice Mirage", (655, 440), 2), (95, "Ghostdom", (800, 320), 3),
          (105, "Sand Binding Land", (443, 330), 4), (115, "Nirvana Ruins", (685, 230), 5),
          (125, "Sacred Realm", (452, 190), 6), (1001, "Land of Hermits", None, 7)]
CHALLENGE = (553, 557)
HP_BOX = (300, 90, 460, 112)
TITLE_BOX = (540, 35, 720, 62)
CHESTS = [(407, 500), (585, 500), (762, 500), (938, 500)]    # progress-bar chests: stage 1/10/20/30
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "losttower_state.json")


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "done": False}
    return st


def _server_hp():
    """Lives left today from the server (the newest SC_Tower_LoadInfo_Ret / Challenge_Ret since
    the daily reset); None if unseen."""
    import state, statehook
    day = statehook.day_start()
    d = max((x for x in (state.latest("SC_Tower_LoadInfo_Ret", since=day),
                         state.latest("SC_Tower_Challenge_Ret", since=day)) if x and "hp" in x),
            key=lambda x: x["_t"], default=None)
    return d and d["hp"]


def _fit_towers(level, has_direct=False):
    import statehook
    return [t for t in TOWERS if statehook.level_meets(level, t[0]) and (has_direct or t[2] is not None)]


def ready(bot):
    import statehook
    st = _state()
    if st["done"] or _server_hp() == 0:
        return False
    wp = st.get("wall_power")
    if wp:
        p = progression.power()
        if p and p < wp * progression.DAILY_GROWTH:
            return False
    lv = statehook.level()
    if lv:
        import direct
        fit = _fit_towers(lv, has_direct=direct.available("__nwTowerChallenge"))
        cleared = st.get("cleared") or {}
        if fit and not any(cleared.get(t[1]) for t in fit):
            walls = _walls()
            if all(t[1] in walls and not progression.can_try(NAME, t[1], retry="growth")[0] for t in fit):
                return False
    return True


def _tower(level, log=None, has_direct=False):
    """The hardest tower open at `level` that progression allows (retry="growth": a tower that
    gave nothing - a life lost before any stage cleared that day - waits for 5% more power or a
    week); the lowest open tower is the floor."""
    fit = _fit_towers(level or 0, has_direct=has_direct)
    for t in reversed(fit[1:]):
        ok, why = progression.can_try(NAME, t[1], retry="growth")
        if ok:
            return t
        if log is not None:
            log.append(f"{t[1]}: {why}")
    return fit[0] if fit else None


def _hp(img):
    m = re.search(r"(\d+)\s*$", ocr.read(img, HP_BOX, scale=4).replace("O", "0"))
    return int(m.group(1)) if m else None


def _open_tower(bot, tower):
    if not ui.open_function(bot, "Lost Tower"):
        return False
    time.sleep(3)
    bot.g.click(*tower[2])
    time.sleep(3)
    return tower[1].split()[0].lower() in ocr.read(bot.shot(), TITLE_BOX).lower()


def _out_of_battle(img, tower=None, s=None):
    """The tower window (its Challenge button) or the town is back: the stage is over. Used only as
    positive evidence, so a slow-loading battle can't be cut short."""
    if (s if s is not None else fights.state(img)) == "town":
        return True
    if _challenge_active(img):
        if ui.find_text(img, (500, 540, 610, 572), "Challenge", exact=False):
            return True
        if tower:
            return tower[1].split()[0].lower() in ocr.read(img, TITLE_BOX).lower()
    return False


WALLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "losttower_walls.json")


def _walls():
    """{tower: {"cleared": stages cleared that day before the life was lost, "power", "day"}}."""
    try:
        return json.load(open(WALLS, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _challenge_active(img):
    """True when the red Challenge button in (508, 544, 598, 570) is lit."""
    import numpy as np
    a = np.asarray(img.convert("RGB").crop((508, 544, 598, 570))).astype(int)
    sat = float((a.max(2) - a.min(2)).mean())
    red_frac = float(((a[..., 0] > 140) & (a[..., 1] < 80) & (a[..., 2] < 60)).mean())
    return sat >= 45.0 and red_frac >= 0.03


def _run_direct(bot, st, level):
    """Zero-click Lost Tower via __nwTowerLoad + __nwTowerChallenge (supports 1RI Land of Hermits!).
    Returns summary string, or None to fall back to UI clicks."""
    import direct, lv100, statehook
    if not (direct.available("__nwTowerLoad") and direct.available("__nwTowerChallenge")):
        return None
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    t0 = time.time()
    if not direct.ok(direct.call("__nwTowerLoad")):
        return None
    info = statehook.wait_for("SC_Tower_LoadInfo_Ret", t0, timeout=6)
    if not info:
        return None
    hp = int(info.get("hp") or 0)
    if hp <= 0:
        st["done"] = True
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        return "done today (0 HP)"
    log = []
    cleared = st.setdefault("cleared", {})
    # Respect tower already active today if free_explores == 0 (one explore opens one tower/day)
    towers_map = info.get("towers") or {}
    active_idx = next((idx for idx, tid in towers_map.items() if tid and tid > 0), None)
    by_idx = {t[3]: t for t in TOWERS}
    if info.get("free_explores", 0) == 0 and active_idx in by_idx:
        tower = by_idx[active_idx]
    else:
        tower = next((t for t in TOWERS if cleared.get(t[1])), None) or _tower(level, log, has_direct=True)
    if not tower:
        return f"no tower for Lv{level}"
    fought = False
    t_run = time.time()
    try:
        for n in range(STAGES_PER_RUN):
            if n > 0 and time.time() - t_run > 240:
                log.append("time budget reached (240s): yielding game lock")
                break
            if hp <= 0:
                st["done"] = True
                break
            wall = _walls().get(tower[1])
            if wall and cleared.get(tower[1], 0) >= wall["cleared"]:
                p = progression.power()
                days = (dt.date.fromisoformat(progression._day()) - dt.date.fromisoformat(wall["day"])).days
                if not (p and p >= wall["power"] * progression.DAILY_GROWTH) and days < progression.DAILY_DAYS:
                    log.append(f"stopped before stage {wall['cleared'] + 1}: cost a life on {wall['day']} at {wall['power']:,}")
                    st["wall_power"] = wall["power"]
                    break
            st.pop("wall_power", None)
            before = lv100.money()
            tc = time.time()
            rc = direct.call("__nwTowerChallenge", tower[3])
            reply = statehook.wait_for("SC_Tower_Challenge_Ret", tc, timeout=8) if direct.ok(rc) else None
            if lv100.guard(NAME, before, f"lost tower {tower[1]}"):
                log.append("STOP: gold/coupons fell on Lost Tower")
                break
            if not reply:
                log.append(f"challenge no reply ({rc}): will retry later")
                break
            if reply.get("error"):
                err_s = reply.get("error_text") or reply["error"]
                log.append(f"challenge refused ({err_s})")
                st["done"] = True
                break
            fought = True
            lv100.fight(bot, NAME, ui.has_town_bar)
            after = int(reply.get("hp", hp))
            won = bool(reply.get("is_win"))
            log.append(f"{tower[1]} stage {reply.get('tower_id')} {'won' if won else 'lost'} in {time.time() - tc:.0f}s (HP {hp} -> {after})")
            if after < hp or not won:
                floor = _fit_towers(level or 0, has_direct=True)[0]
                if not cleared.get(tower[1]) and tower is not floor:
                    progression.record(NAME, tower[1], "loss", label=f"{tower[1]} (no stage cleared)")
                    lower = _tower(level, log, has_direct=True)
                    if lower and lower is not tower and after > 0 and reply.get("free_explores", 0) > 0:
                        log.append(f"lost a life on {tower[1]}'s first stage: dropping to {lower[1]}")
                        tower, hp = lower, after
                        continue
                w = _walls()
                w[tower[1]] = {"cleared": cleared.get(tower[1], 0), "power": progression.power() or 0, "day": progression._day()}
                json.dump(w, open(WALLS, "w", encoding="utf-8"))
                log.append("lost a life: stopping for today")
                st["done"] = True
                break
            if not cleared.get(tower[1]):
                progression.record(NAME, tower[1], "win", label=f"{tower[1]} stage cleared")
            cleared[tower[1]] = cleared.get(tower[1], 0) + 1
            hp = after
    finally:
        if fought:
            time.sleep(1.5)
            ui.to_town(bot)
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    return f"{tower[1]} (direct): " + "; ".join(log)


def run(bot):
    from modules import sellstale, quiz
    import statehook
    st = _state()
    if st["done"]:
        return "done today"
    level = statehook.level() or sellstale._known_level() or quiz._last_level()
    if level:
        res_d = _run_direct(bot, st, level)
        if res_d is not None:
            return res_d
    if not ui.to_town(bot):
        return "town not found"
    level = level or sellstale.char_level(bot.shot())
    log = []
    cleared = st.setdefault("cleared", {})                 # stages cleared today per tower
    # One explore a day opens one tower ("Today's explores 0" on the map afterwards): a tower with
    # stages cleared today keeps the day, even once the Battle Points reach a harder one's mark
    # (10-25 11:18: Ghostdom's wait ended after Ice Mirage's explore, and its picture opened
    # nothing: "Ghostdom not found"). The harder tower gets tomorrow's explore.
    tower = next((t for t in TOWERS if cleared.get(t[1])), None) or _tower(level, log)
    if not tower:
        return f"no tower for Lv{level}"
    t_run = time.time()
    for n in range(STAGES_PER_RUN):
        if n > 0 and time.time() - t_run > 240:
            log.append("time budget reached (240s): yielding game lock")
            break
        here = tower[1].split()[0].lower() in ocr.read(bot.shot(), TITLE_BOX).lower()   # reopened after a battle
        if not here and not _open_tower(bot, tower):
            ui.to_town(bot)
            return "; ".join(log + [f"{tower[1]} not found"])
        # (the four progress chests send nothing: the research found no chest request; dropped)
        hp = _server_hp()
        if hp is None:
            hp = _hp(bot.shot())
        if hp == 0:
            st["done"] = True
            break
        # the wall (Keshav 11-29: zero wasted time): the stage that cost a life last time comes back
        # only with 2% more power or after 3 days, so the day's run ends before it
        wall = _walls().get(tower[1])
        if wall and cleared.get(tower[1], 0) >= wall["cleared"]:
            p = progression.power()
            days = (dt.date.fromisoformat(progression._day()) - dt.date.fromisoformat(wall["day"])).days
            if not (p and p >= wall["power"] * progression.DAILY_GROWTH) and days < progression.DAILY_DAYS:
                log.append(f"stopped before stage {wall['cleared'] + 1}: it cost a life on {wall['day']} at "
                           f"{wall['power']:,} (waiting for {int(wall['power'] * progression.DAILY_GROWTH):,} or "
                           f"{progression.DAILY_DAYS} days)")
                st["wall_power"] = wall["power"]
                break
        st.pop("wall_power", None)
        shot_now = bot.shot()
        if not (ui.find_text(shot_now, (500, 540, 610, 572), "Challenge", exact=False)
                or ((hp is None or hp > 0) and _challenge_active(shot_now))):
            misses = st.get("misses", 0) + 1
            st["misses"] = misses
            log.append(f"no Challenge button (miss {misses}/3)")
            if misses >= 3:
                st["done"] = True
            json.dump(st, open(STATE, "w", encoding="utf-8"))
            break
        st.pop("misses", None)
        import statehook
        t0 = time.time()
        bot.g.click(*CHALLENGE)
        reply = statehook.wait_for("SC_Tower_Challenge_Ret", t0, timeout=10)
        if reply and reply.get("error"):
            log.append(f"challenge refused ({reply.get('error_text') or reply['error']})")
            st["done"] = True
            break
        # the client reopens the Tower window after the battle, not town: 10-23 the loop waited for
        # town and sat out its 300 s timeout every stage (11:54-12:13 for one run)
        t, fought, quiet = time.time(), False, None
        while time.time() - t < 300:                       # the stage's waves
            img = bot.shot()
            s = fights.state(img)
            if s in ("battle", "victory", "failure"):
                fought, quiet = True, None
            elif time.time() - t > 12 and _out_of_battle(img, tower, s=s):
                # Only positive evidence ends the stage early: the tower window or town is back.
                # fights.state doesn't know the tower's battle screen (it matched SKIP twice in
                # 57 stages), so the old test needed a server reply and every stage sat out the
                # whole 300 s - 19 min a run, 6.3 h a day of the game lock.
                quiet = quiet or time.time()
                if time.time() - quiet > 3:
                    break
            if s == "battle":
                ui.battle_step(bot, "lost_tower", img)
            else:
                c = arena.result_confirm(img)
                if c:
                    bot.g.click(*c)
                    time.sleep(1.5)
            if s == "victory":
                h = fights.find(img, "victory_confirm") or ui.find_text(img, (440, 220, 820, 400), "Confirm")
                if h:
                    bot.g.click(h[0], h[1])
            if fought and s == "town":
                break
            time.sleep(1.5 if s == "battle" else 1.0)
        if tower[1].split()[0].lower() not in ocr.read(bot.shot(), TITLE_BOX).lower() and not _open_tower(bot, tower):
            break
        after = reply["hp"] if reply and "hp" in reply else _hp(bot.shot())
        log.append(f"{tower[1]} stage fought in {time.time() - t:.0f}s (HP {hp} -> {after})")
        if hp is not None and after is not None and after < hp:
            floor = _fit_towers(level or 0, has_direct=False)[0]
            if not cleared.get(tower[1]) and tower is not floor:
                # nothing cleared here today: too hard for now. Remember it and drop a tower.
                progression.record(NAME, tower[1], "loss", label=f"{tower[1]} (no stage cleared)")
                lower = _tower(level, log)
                if lower and lower is not tower and after:
                    log.append(f"lost a life on {tower[1]}'s first stage today: {lower[1]} instead")
                    tower = lower
                    continue
            w = _walls()
            w[tower[1]] = {"cleared": cleared.get(tower[1], 0), "power": progression.power() or 0,
                           "day": progression._day()}
            json.dump(w, open(WALLS, "w", encoding="utf-8"))
            log.append("lost a life: stopping for today")
            st["done"] = True
            break
        if hp is not None and after is not None:
            if not cleared.get(tower[1]):
                progression.record(NAME, tower[1], "win", label=f"{tower[1]} stage cleared")
            cleared[tower[1]] = cleared.get(tower[1], 0) + 1
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    ui.to_town(bot)
    return f"{tower[1]}: " + "; ".join(log)
