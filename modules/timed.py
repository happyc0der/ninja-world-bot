"""Timed events from the Activities window (times = in-game clock = US Eastern).

At each event's start the module opens Activities, picks the event's tab and
presses the join button once it's active (outside event hours it's a greyed
"Not started"). It then stays in the event, screenshotting every 30 s to
logs/events/<event>/ so the in-event scenes can be mapped; in-event actions are
added per event once mapped (see ACTIONS).

The guild events (beasts, Konoha Conquest/Defense, Rebels) need a guild: the account
joined one (DSS) on 2026-10-20.
"""
import datetime as dt
import os
import time

import ui
import vision
from bot import SERVER_TZ

NAME = "timed"
EVERY = 60
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TAB_X = 355
JOIN_BOX = (830, 522, 942, 553)  # "Not started" while closed
EVENTS = [  # name, tab y, start, end (HH:MM, US Eastern)
    ("uchiha_beast", 157, "12:59", "13:30"),
    ("uzumaki_beast", 233, "12:59", "13:30"),
    ("senju_beast", 303, "12:59", "13:30"),
    ("konoha_conquest", 376, "19:30", "19:50"),   # registration window
    ("konoha_conquest_battle", 376, "20:00", "20:30"),  # same tab: join again if the button lights up
    ("konoha_defense", 448, "20:59", "21:30"),
    ("rebels_attack", 520, "21:59", "22:30"),
]
TYPE_IDS = {
    "uchiha_beast": 5, "uzumaki_beast": 6, "senju_beast": 7,
    "konoha_conquest": 4, "konoha_conquest_battle": 4,
    "konoha_defense": 2, "rebels_attack": 8,
}
PANEL_EVENTS = []  # Tournament has its own module (modules/tournament.py)
STAY_MIN = 30          # minutes to stay in an event scene recording it
_joined = {}           # event -> date joined (server day)
_inactive = {}         # event -> when its Join was last seen inactive


def _da_status():
    """{activity_type: status} from __nwRings().da, else packet state (0=BeforeOpen,1=SignUp,2=Battle,3=End,4=Added,5=EndJoin)."""
    import state
    import statehook
    r = statehook.rings()
    if r and r.get("da"):
        return dict(r["da"])
    base = state.latest("SC_Organization_ActivityStatusRet")
    out = dict(base.get("status") or {}) if base else {}
    t0 = base["_t"] if base else 0
    for _t, _n, d, _p in (statehook.messages(t0, {"SC_Organization_ChangeActivityRet"}) or []):
        if d and "type" in d and "status" in d:
            out[d["type"]] = d["status"]
    cmd = statehook.latest("SC_OrganizationWar_CommandRet", since=t0)
    if cmd and not cmd.get("error") and cmd.get("cmd") == 1 and "status" in cmd:
        out[4] = cmd["status"]
    return out


def _own_beast():
    """Pajeet's clan beast type id (country 1->5 Uchiha, 2->6 Uzumaki, 3->7 Senju), or None."""
    import state
    info = state.latest("SC_Account_CharInfoNtf") or {}
    c = info.get("country")
    return (4 + c) if c in (1, 2, 3) else None


def _now():
    return dt.datetime.now(SERVER_TZ)


def _in_window(start, end, now):
    s = dt.datetime.strptime(start, "%H:%M").time()
    e = dt.datetime.strptime(end, "%H:%M").time()
    return s <= now.time() <= e


def due_events(now=None):
    import statehook
    now = now or _now()
    day = now.strftime("%Y-%m-%d")
    if statehook.ring_act(9) is False:
        return []
    da = _da_status()
    own = _own_beast()
    out = []
    for e in EVENTS:
        name, _y, start, end = e
        if not _in_window(start, end, now) or _joined.get(name) == day:
            continue
        if time.time() - _inactive.get(name, 0) <= 300:
            continue
        tid = TYPE_IDS.get(name)
        if tid in (5, 6, 7) and own is not None and tid != own and da.get(tid) != 2:
            continue
        if tid in da and da[tid] not in (1, 2):
            continue
        out.append(e)
    return out


def urgent():
    """An event window is open and not yet attended today: bot.py runs this module before any
    other (2026-10-21 the beast event was reached 22 min late, after a whole lap of modules)."""
    return bool(due_events())


def ready(bot):
    now = _now()
    day = now.strftime("%Y-%m-%d")
    if due_events(now):
        return True
    return any(_in_window(s, e, now) and _joined.get(n) != day for n, _it, s, e in PANEL_EVENTS)


def in_event_scene(img):
    """The event's own scene (Auto Battle / Auto Gold Revive options) or a fight in it."""
    return bool(vision.find(img, "event_auto_battle", 0.8, region=(1040, 80, 1180, 120))
                or vision.find(img, "crusade_skip", 0.85) or vision.find(img, "skip", 0.85))


AUTO_LABELS = ("autoent", "autobat")               # free: queue / attack automatically (OCR
NEVER_LABELS = ("autogold", "autoskip")            # drops letters: "Auto Battl"); gold / skip
                                                   # cards: never ticked


AUTO_BOX = (1059, 92)                              # the scene's "Auto Battle" checkbox (every event, 10-22..28)
AUTO_LABEL = (1068, 82, 1185, 103)                 # its label, right of it


def _box_ticked(img, x=AUTO_BOX[0], y=AUTO_BOX[1]):
    """The checkbox's inside: ~39 brightness empty, ~120 with the tick (measured on 6 event frames)."""
    import numpy as np
    return float(np.asarray(img.convert("L").crop((x - 5, y - 5, x + 5, y + 5))).mean()) > 80


def auto_battle(bot, img):
    """Tick "Auto Battle" at its fixed spot when the label beside it reads Auto Battle (so never the
    gold revive or skip rows below) and the box is empty; True if it clicked. 10-27 Konoha Defence
    sat unticked 21:00-21:08+ while the OCR-placed click (auto_enter) missed the box."""
    import ocr
    label = "".join(ch for ch in ocr.read(img, AUTO_LABEL).lower() if ch.isalpha())
    if not label.startswith("autob"):              # "Auto Battle" (OCR: "Auto Baftl"); never autogold / autoskip
        return False
    if _box_ticked(img):
        return False
    bot.g.click(*AUTO_BOX)
    time.sleep(0.8)
    return True


def auto_enter(bot, img):
    """Event scenes have checkboxes top right: Konoha Conquest "Auto Enter", Konoha Defence /
    clan beasts / Rebels "Auto Battle" (+ "Auto Gold Revive" and "Auto Skip the battle",
    which cost gold / skip cards and are never ticked). Without the free one the character
    just stands in the scene. Ticks it; returns True if it clicked."""
    import numpy as np
    import ocr

    def tick(bx, by):
        a = np.asarray(img.convert("L").crop((int(bx) - 7, int(by) - 7, int(bx) + 7, int(by) + 7))).astype(int)
        if (a > 200).mean() > 0.02:
            return False                          # already ticked
        bot.g.click(bx, by)
        return True

    # By OCR first ("Auto Battl" is enough), then the label template. 2026-10-21 both missed
    # (template 0.84 < 0.85 at 175%, OCR "Auto Battl" != "autobattle") and the character
    # stood idle in the beast event; the template's centre also sits 7 px below the box's.
    for text, (x1, y1, x2, y2) in ocr.groups(img, (1040, 80, 1259, 320)):
        key = "".join(ch for ch in text.lower() if ch.isalpha())
        if any(key.startswith(n) for n in NEVER_LABELS) or not any(key.startswith(a) for a in AUTO_LABELS):
            continue
        return tick(x1 - 13, (y1 + y2) / 2)       # the box sits just left of its label
    hit = vision.find(img, "event_auto_battle", 0.8, region=(1030, 70, 1200, 130))
    if hit:
        return tick(hit[0] - 46, hit[1] - 7)      # label centre -> the box left of it
    return False


def record_scene(bot, name, minutes):
    """Stay in the event: speed fights up (SKIP while lit, if free; confirm results),
    keep Auto Battle on, never touch Auto Gold Revive. Frames every 30 s for mapping."""
    d = os.path.join(HERE, "logs", "events", name)
    os.makedirs(d, exist_ok=True)
    end = time.time() + minutes * 60
    last_frame, skips, last_check, outside, ticked = 0, 0, 0, None, False
    while time.time() < end:
        try:
            img = bot.shot()
        except Exception as e:            # 12-02 21:29: one screenshot timed out (30 s) as Konoha Defence
            if "Timeout" not in type(e).__name__:   # ended and the whole 30-min run logged as failed;
                raise                     # UserBack and everything else still end the run
            time.sleep(2)
            continue
        # standing in town is not being in the event (10-25 22:00 the Join was clicked under a
        # Marriage window and the whole Rebels Attack was "recorded" from town): give up after
        # 20 s so run() joins again
        if ui.in_town(img) and not in_event_scene(img):
            outside = outside or time.time()
            if time.time() - outside > 20:
                return None
        else:
            outside = None
        if time.time() - last_frame > 30:
            img.save(os.path.join(d, f"{time.strftime('%m%d-%H%M%S')}.jpg"), quality=80)
            last_frame = time.time()
        if time.time() - last_check > (5 if ticked else 2):   # the boxes only show between fights
            last_check = time.time()
            if auto_battle(bot, img) or auto_enter(bot, img):
                ticked = _box_ticked(bot.shot())
                continue
            ticked = ticked or _box_ticked(img)
            time.sleep(0.5)
            continue
        did = ui.battle_step(bot, f"event_{name}", img)
        skips += did == "skip"
        time.sleep(0.5 if did else (2.0 if (ticked and not ui.skip_free(f"event_{name}")) else 1))
    return skips


def run(bot):
    now = _now()
    day = now.strftime("%Y-%m-%d")
    log = []
    for name, tab_y, start, end in EVENTS:  # already inside an event scene (e.g. after a restart)
        if _in_window(start, end, now) and in_event_scene(bot.shot()):
            _joined[name] = day
            left = (dt.datetime.combine(now.date(), dt.datetime.strptime(end, "%H:%M").time(),
                                        tzinfo=SERVER_TZ) - now).total_seconds() / 60
            n = record_scene(bot, name, max(1, left))
            ui.to_town(bot)
            if n is None:
                return f"{name}: back in town (not in the event scene)"
            return f"{name}: stayed in the event, {n} skips"
    for name, item, start, end in PANEL_EVENTS:
        if _in_window(start, end, now) and _joined.get(name) != day:
            if ui.open_panel_item(bot, "functions", "functions_panel", item):
                _joined[name] = day
                log.append(f"{name}: opened")
                record_scene(bot, name, 2)   # map the in-event screen first
            ui.to_town(bot)
    todo = due_events()
    if not todo:
        return "; ".join(log) or "no event open"
    for name, tab_y, start, end in todo:
        if not ui.open_icon(bot, "activity"):
            log.append("activities: icon not found")
            break
        time.sleep(1.5)
        bot.g.click(TAB_X, tab_y)
        time.sleep(1.5)
        img = bot.shot()
        if not ui.active(img, JOIN_BOX, min_sat=60):
            _inactive[name] = time.time()        # not today's beast / not open yet: retry in 5 min
            log.append(f"{name}: join button not active")
            ui.to_town(bot)
            continue
        t_join = time.time()
        bot.g.click((JOIN_BOX[0] + JOIN_BOX[2]) / 2, (JOIN_BOX[1] + JOIN_BOX[3]) / 2)
        if name == "konoha_conquest":
            import statehook
            cmd = statehook.wait_for("SC_OrganizationWar_CommandRet", t_join, timeout=6)
            if (cmd and not cmd.get("error")) or _da_status().get(4) == 4:
                _joined[name] = _now().strftime("%Y-%m-%d")
                log.append(f"{name}: signed up")
            else:
                _inactive[name] = time.time()
                log.append(f"{name}: signup unconfirmed ({cmd})")
            ui.to_town(bot)
            continue
        for _ in range(16):                # into the scene as soon as it shows: Auto Battle is ticked
            time.sleep(0.5)                # first thing (10-25 21:00 Keshav had to press it himself)
            if in_event_scene(bot.shot()):
                break
        log.append(f"{name}: joined")
        left = (dt.datetime.combine(_now().date(), dt.datetime.strptime(end, "%H:%M").time(),
                                    tzinfo=SERVER_TZ) - _now()).total_seconds() / 60
        if record_scene(bot, name, max(1, min(STAY_MIN, left))) is None:
            log.append(f"{name}: not in the event scene after joining: will join again")
            ui.to_town(bot)
            continue
        _joined[name] = _now().strftime("%Y-%m-%d")   # only after staying: if Keshav takes over
        ui.to_town(bot)
    return "; ".join(log)
