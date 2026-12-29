"""Trials (Functions -> Trials): Genin (Lv30), Akatsuki (Lv50), Kage (Lv70), Warlord (Lv80), God (Lv90),
each in Normal and Hard; "Challenged 0/1" = one free run a day each. Drops Lv30-80 blue and
purple materials, plus EXP.

Pressed: the trial row, the mode, "Battle"; then the fights are fought like a story stage
(modules.fights.fight_once, never Auto-Battle - Keshav: Auto-Battle spends vitality). A fight
still going after LONG_FIGHT seconds is skipped with one Skip Card (Keshav 2026-10-22: "skip
trials only when fights are getting long"; a 20-round trial ran 45 min). A trial cleared today
("passed": every enemy beaten, Enemies 22/22) shows no Battle and no Normal/Hard; the state tap's
SC_Enter_WorldMap marks it (layer/enemy 99) and it's skipped, and once all five are, the window
isn't opened at all. A trial whose run is spent is also written to data/trials_state.json for the
day: the tap lives in the page and a health reload empties it, which used to send a fresh run back
to the first row. Never pressed: "Auto-Battle" (a timed sweep; Keshav: it spends vitality),
"Reset Trials" (needs VIP 1 - hover "Vip 1 unlocks" - and later resets cost gold).
"""
import re
import time

import ocr
import progression
import ui
from modules import fights

NAME = "trials"
EVERY = 60             # one trial per run, back to back (Keshav 10-27: "prioritize trials now for more
                       # resources over stage fight"; fights wait while one is left, fortify presses
                       # run in the direct worker meanwhile)
STATE = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.dirname(
    __import__("os").path.abspath(__file__))), "data", "trials_state.json")

ROWS = {"genin": 157, "akatsuki": 185, "kage": 213, "warlord": 241, "god": None,   # one "Challenged" count
        "samsara": None, "mentor": None, "reanimation": None, "ninetails": None}   # per trial, shared by both modes; None = found by name below
# Samsara Trial opens at Lv.100, Mentor's at Lv.110, Reanimation at Lv.120, Nine Tails at Lv.130
# (TCampChoose.initList lists every trial with main level >= TSingle.Level and Prev == 0;
# SC_Enter_WorldMap omits trials never entered yet).
# Normal mode's TSingle id per trial (Hard = +1): data/progression.json has their level and
# recommended power (RecommendForce, e.g. Samsara 490,680 / 726,120).
TRIAL_IDS = {"genin": 15200001, "akatsuki": 15200003, "kage": 15200005, "warlord": 15200007,
             "god": 15200009, "samsara": 15200011, "mentor": 15200013,
             "reanimation": 15200015, "ninetails": 15200017}
TRIAL_MAP_IDS = {15110001: "genin", 15110002: "akatsuki", 15110003: "kage", 15110004: "warlord",
                 15110005: "god", 15110006: "samsara", 15110007: "mentor", 15110008: "reanimation",
                 15110009: "ninetails"}
TITLE_ALIASES = {"god": ("god", "sixthpath", "sixpath"),
                 "samsara": ("samsara", "transmorph"),
                 "reanimation": ("reanimation", "animation", "nimation", "animat"),
                 "ninetails": ("ninetails", "ninetail", "kurama", "9tail")}   # the window title when it isn't the trial's name
UNLOCK_LEVEL = {"genin": 30, "akatsuki": 50, "kage": 70, "warlord": 80, "god": 90,
                "samsara": 100, "mentor": 110, "reanimation": 120, "ninetails": 130}


def _unlocked():
    import statehook
    lv = progression.level() or 90
    tbl = progression.table("trials")
    return [k for k in ROWS if statehook.level_meets(lv, tbl.get(str(TRIAL_IDS[k]), {}).get("level", UNLOCK_LEVEL[k]))]
ROW_X = 340
LIST_UP, LIST_DOWN = (341, 125), (341, 280)   # list arrows; the list keeps its scroll between openings
TRIAL_TITLE = (600, 150, 880, 200)      # big "<name> Trial" title
MODES = {"hard": (942, 170), "normal": (891, 170)}
BATTLE = (928, 215)
LONG_FIGHT = 90         # seconds before a Trials fight is skipped with a Skip Card
CHALLENGED_BOX = (640, 206, 765, 232)
TITLE_BOX = (540, 40, 690, 78)


def _norm(s):
    return "".join(ch for ch in s.lower() if ch.isascii() and ch.isalnum())


def _in_window(bot):
    return "trials" in _norm(ocr.read(bot.shot(), TITLE_BOX))


def _open(bot):
    if _in_window(bot):
        return True
    if not ui.open_function(bot, "Trials"):
        return False
    for _ in range(8):                         # Functions -> Trials opens a map of trial sites first
        img = bot.shot()
        if "trials" in _norm(ocr.read(img, TITLE_BOX)):
            return True
        site = ui.find_label(img, (0, 60, 1259, 590), "Genin'sTrial")
        if site:
            bot.g.click(site[0], site[1] - 28)    # the site's icon sits above its label
        time.sleep(1.5)
    return False


def _list_top(bot):
    for _ in range(10):
        bot.g.click(*LIST_UP)
        time.sleep(0.25)


def _challenged(img):
    for scale in (3, 4, 5):
        m = re.search(r"(\d+)\s*/\s*(\d+)", ocr.read(img, CHALLENGED_BOX, scale=scale))
        if m:
            return int(m.group(1)), int(m.group(2))
    return None, None


def _battle_btn_active(img):
    """True when the red Battle button in (885, 198, 972, 232) is lit (cleared trials show grey Auto-Battle)."""
    import numpy as np
    a = np.asarray(img.convert("RGB").crop((885, 198, 972, 232))).astype(int)
    sat = float((a.max(2) - a.min(2)).mean())
    red_frac = float(((a[..., 0] > 140) & (a[..., 1] < 80) & (a[..., 2] < 60)).mean())
    return sat >= 45.0 and red_frac >= 0.02


def _fight_through(bot, log):
    """Fight every group of the trial like a story stage."""
    s, _ = fights.wait_state(bot, ("stage", "battle"), 30)
    if s not in ("stage", "battle"):
        return "no stage"
    result = "won"
    while result == "won":
        result = fights.fight_once(bot, log, card_skip_after=LONG_FIGHT)
    if result == "post-stage":
        fights.post_stage(bot, log)
    return result


MAX_TRIAL_MISSES = 2


def _state():
    import json
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "all_done": False, "blocked": [], "done": {}, "misses": {}}
    st.setdefault("blocked", [])
    st.setdefault("done", {})
    st.setdefault("misses", {})
    return st


def _miss_trial(trial):
    st = _state()
    m = st.setdefault("misses", {})
    m[trial] = m.get(trial, 0) + 1
    if m[trial] >= MAX_TRIAL_MISSES:
        st.setdefault("done", {})[trial] = True
    _save(st)


def _save(st):
    import json
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _entered():
    """{trial: done today} from the state tap (SC_Enter_WorldMap, sent whenever the world map is
    entered): challenged ("Challenged <entered>/1") or passed (layer 99: cleared today, no Battle
    left; 10-22 Kage/Warlord/God read 0/1 but were cleared at 02:13/10:53/11:16). {} without it."""
    import datetime as dt
    import state, statehook
    from bot import SERVER_TZ
    day_start = dt.datetime.now(SERVER_TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    d = statehook.latest("SC_Enter_WorldMap", since=day_start) or state.latest("SC_Enter_WorldMap", since=day_start) or {}   # yesterday's says nothing
    out = {}
    for t in d.get("trials", []):
        k = TRIAL_MAP_IDS.get(t.get("id"))
        if k:
            out[k] = bool(t["entered"] or t["layer"] == 99)
    return out


def _done():
    """{trial: True} for the trials whose one run today is spent: our own record plus the state tap.

    The tap is kept in the page (`window.__nwlast`), so a health reload empties it until the game
    enters the world map again - a run that starts in that gap saw every trial undone and fought
    from the first row. And a trial that was just fought must stay finished for the day: the tap
    can land a few seconds later and disagree (10-24 02:59: Kage's layer 99, `entered` 0). Union,
    never a subtraction: re-fighting a finished trial costs minutes and the day's drops.
    """
    done = {k: True for k, v in (_state().get("done") or {}).items() if v}
    done.update({k: True for k, v in _entered().items() if v})
    return done


def _mark_done(trial):
    st = _state()
    st.setdefault("done", {})[trial] = True
    _save(st)


def _camp_stars():
    """{trial mode id: stars} from the state tap (SC_Enter_WorldMap camp_stars: the TSingle ids
    cleared at least once, e.g. 15200011 = Samsara Normal), or None without it."""
    import state, statehook
    d = statehook.latest("SC_Enter_WorldMap") or state.latest("SC_Enter_WorldMap")
    return d.get("camp_stars") if d and "camp_stars" in d else None


def _modes(trial, stars, log):
    """The modes to press for a trial, in order (auto progression, Keshav 10-22). Hard (better
    drops) only when it is open - Normal cleared once, which the server's camp stars show - and
    our Battle Points reach Hard's recommended power (game data, data/progression.json), and no
    Hard loss is waiting for more power; else Normal. A trial has one run a day whichever mode
    is picked, so a lost Hard costs the day's trial: a loss waits for 5% more power
    (retry="growth"). Without data for the trial: Hard first, as before."""
    normal = TRIAL_IDS.get(trial)
    if normal is None:
        return list(MODES)
    hard = normal + 1
    if stars is not None and not stars.get(normal) and not stars.get(hard):
        log.append(f"{trial}: Normal (Hard opens once Normal is cleared)")
        return ["normal"]
    import state, statehook
    wm = statehook.latest("SC_Enter_WorldMap") or state.latest("SC_Enter_WorldMap") or {}
    t_row = next((t for t in (wm.get("trials") or []) if TRIAL_MAP_IDS.get(t.get("id")) == trial), None)
    if t_row and 0 < (t_row.get("layer") or 0) < 99 and t_row.get("difficulty") == 1:
        ok_h, why_h = progression.can_try("trials", hard, progression.table("trials").get(str(hard), {}).get("power"), retry="growth")
        if not ok_h:
            log.append(f"{trial}: Hard paused mid-tower (layer {t_row['layer']}, {why_h}); skipping Normal")
            return []
        return ["hard"]
    need = progression.table("trials").get(str(hard), {}).get("power")
    ok, why = progression.can_try("trials", hard, need, retry="growth")
    if not ok:
        log.append(f"{trial}: Normal ({why} for Hard)")
        return ["normal"]
    return ["hard", "normal"]


def _all_done_today():
    return _state().get("all_done")


def _mark_all_done():
    st = _state()
    st["all_done"] = True
    _save(st)


def ready(bot):
    import datetime as dt
    from bot import SERVER_TZ
    now_t = dt.datetime.now(SERVER_TZ).time()
    if dt.time(2, 40) <= now_t < dt.time(3, 0):
        return False                          # avoid starting slow trials before Yggdrasil 03:00
    if time.time() < _state().get("next", 0):
        return False
    done = _done()
    unlocked = _unlocked()
    if unlocked and all(done.get(t) for t in unlocked):
        return False                          # the server (or our own record) says every trial is done
    stars = _camp_stars()
    if unlocked and not any(not done.get(t) and _modes(t, stars, []) for t in unlocked):
        return False                          # remaining trial(s) paused for power growth (no hourly wake spam)
    return not _all_done_today()


_open_failed = [0.0]          # when the Trials window last failed to open (fights waits on trials)


def blocks_fights(bot):
    """Trials go before fights (Keshav 10-27), but only while they can be opened: 12-01/02 the
    winter town hid the Functions label, every trials run was "Trials not found", and fights sat
    behind it all day with Vitality full. After a failed open, fights runs for the next hour."""
    return ready(bot) and time.time() - _open_failed[0] > 3600


def run(bot):
    if _all_done_today():
        return "all trials done today"
    try:
        return _run_inner(bot)
    finally:
        try:
            ui.to_town(bot)
        except Exception:
            pass


def _run_inner(bot):
    if not _open(bot):
        _open_failed[0] = time.time()
        return "Trials not found"
    log = []
    unlocked = _unlocked()
    stars = _camp_stars()
    skipped = [t for t in unlocked if _done().get(t)]
    skipped_err = False
    if skipped:
        log.append("done today: " + ", ".join(skipped))   # so the log says why a run started mid-list
    for trial, y in ROWS.items():
        if _done().get(trial):
            continue                                # run spent today (ours or the server's): no clicks
        if trial not in unlocked:
            continue                                # below unlock level
        for mode in _modes(trial, stars, log):
            pos = MODES[mode]
            if not _open(bot):
                log.append("lost the Trials window")
                skipped_err = True
                break
            _list_top(bot)
            if y is None:
                aliases = TITLE_ALIASES.get(trial, (trial,))
                row = None
                for _ in range(8):                  # one press scrolls one row (31 px)
                    row = next((((x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2)
                                in ocr.groups(bot.shot(), (235, 140, 455, 252))
                                if any(a in _norm(t) for a in aliases)), None)   # not fuzzy: "lord's Trial" is close to god's
                    if row:
                        break
                    bot.g.click(*LIST_DOWN)
                    time.sleep(0.8)
                if row:
                    bot.g.click(ROW_X, row[1])
                    time.sleep(1.0)
                else:
                    # Deterministic fallback: rows follow ROWS order; LIST_DOWN scrolls exactly 1 row (31 px)
                    k = list(ROWS).index(trial)
                    _list_top(bot)
                    for _ in range(max(0, k - 3)):
                        bot.g.click(*LIST_DOWN)
                        time.sleep(0.35)
                    bot.g.click(ROW_X, 238)
                    time.sleep(1.0)
                    t_chk = _norm(ocr.read(bot.shot(), TRIAL_TITLE))
                    matched = bool(t_chk and any(a in t_chk for a in aliases))
                    if not matched:
                        for step_clicks in (((LIST_DOWN, 1),), ((LIST_UP, 2),)):
                            for arrow, cnt in step_clicks:
                                for _ in range(cnt):
                                    bot.g.click(*arrow)
                                    time.sleep(0.35)
                            bot.g.click(ROW_X, 238)
                            time.sleep(1.0)
                            t_chk = _norm(ocr.read(bot.shot(), TRIAL_TITLE))
                            if t_chk and any(a in t_chk for a in aliases):
                                matched = True
                                break
                    if not matched:
                        log.append(f"{trial}'s trial not in the list")
                        _miss_trial(trial)
                        skipped_err = True
                        break
                log.append(f"{trial}'s trial: {ocr.read(bot.shot(), TRIAL_TITLE).strip()}")
            else:
                bot.g.click(ROW_X, y)
                time.sleep(1.0)
            bot.g.click(*pos)
            time.sleep(1.0)
            img = bot.shot()
            title = _norm(ocr.read(img, TRIAL_TITLE))
            # titles: Genin Trial, Akatsuki Lair, Hokage Trial, Warlord Trial; God's is "Sixth Path"
            # (10-25: both God modes were skipped as "the row opened 'sixthpath'", and God Hard is a
            # Thunder-material source)
            if title and not any(a in title for a in TITLE_ALIASES.get(trial, (trial,))):
                # the row click opened another trial (10-22 10:53: "warlord hard" fought and won a
                # trial while Warlord's stayed Challenged 0/1): never Battle in the wrong one
                log.append(f"{trial} {mode}: the row opened {title!r}: skipped")
                _miss_trial(trial)
                skipped_err = True
                continue
            done, total = _challenged(img)
            if done is None:
                if _battle_btn_active(img) and not _entered().get(trial) and f"{trial} {mode}" not in _state()["blocked"]:
                    log.append(f"{trial} {mode}: Challenged unreadable, Battle active")
                    done, total = 0, 1
                else:
                    log.append(f"{trial} {mode}: Challenged unreadable, skipped")
                    _miss_trial(trial)
                    skipped_err = True
                    continue
            if done >= total or f"{trial} {mode}" in _state()["blocked"]:
                continue
            bot.g.click(*BATTLE)                    # fixed spot: OCR misses the red "Battle" label
            time.sleep(2)
            res = _fight_through(bot, log)
            log.append(f"{trial} {mode}: {res}")
            if res in ("post-stage", "cleared", "lost"):
                _mark_done(trial)               # the day's one run is spent, won or lost
            if trial in TRIAL_IDS and res in ("post-stage", "cleared", "lost"):
                step = TRIAL_IDS[trial] + (mode == "hard")
                progression.record("trials", step, "loss" if res == "lost" else "win",
                                   label=f"{trial} {mode}")
            if res == "no stage":
                # Battle starts nothing (10-22: Kage hard, left mid-run earlier; every run retried it
                # and never reached Warlord or God): skip it today and go on to the next trial.
                try:
                    import lv100
                    dlg = lv100.dialog(bot.shot())
                    if dlg:
                        lv100.cancel(bot, dlg)
                except Exception:
                    pass
                st = _state()
                st["blocked"].append(f"{trial} {mode}")
                _save(st)
                ui.to_town(bot)
                continue
            ui.to_town(bot)
            return "; ".join(log)                 # one trial per run; the next run picks up the rest
    ui.to_town(bot)
    done_now = _done()
    if not skipped_err and unlocked and all(done_now.get(t) for t in unlocked):
        _mark_all_done()
    else:
        st = _state()
        st["next"] = time.time() + 3600
        _save(st)
        if skipped_err:
            _open_failed[0] = time.time()
    return "; ".join(log) or "all trials already done today"
