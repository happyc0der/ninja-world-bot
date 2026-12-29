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
STAY_MIN = 32          # minutes to stay in an event scene recording it (past 30-min end)
_joined = {}           # event -> date joined (server day)
_inactive = {}         # event -> (ts, da_status) when its Join was last seen inactive


def _is_inactive(name, cur_status):
    v = _inactive.get(name)
    if not v:
        return False
    wait_s = 300 if name == "konoha_conquest" else 900
    if isinstance(v, tuple):
        ts, old_status = v
        if old_status != cur_status:
            _inactive.pop(name, None)
            return False
        return (time.time() - ts) <= wait_s
    return (time.time() - v) <= wait_s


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
        tid = TYPE_IDS.get(name)
        if _is_inactive(name, da.get(tid)):
            continue
        if tid in (5, 6, 7) and own is not None and tid != own:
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


def _accept_invite_popup(bot, img, todo):
    """If the event-start invite modal ('event has started ... event interface') matches a due
    event (and contains no gold/coupon text), click Confirm directly instead of letting
    ui.to_town() click Cancel. Returns matched event tuple or None."""
    import ocr
    text = ocr.read(img, (430, 215, 830, 415)).lower()
    if not ("event has started" in text or "event interface" in text):
        return None
    if any(w in text for w in ("gold", "coupon", "cost", "spend", "top up", "recharge", "vip")):
        return None
    own = _own_beast()
    matched = None
    for e in todo:
        name = e[0]
        if name == "rebels_attack" and "rebel" in text:
            matched = e
            break
        if name == "konoha_defense" and "konoha" in text and ("defen" in text):
            matched = e
            break
        if TYPE_IDS.get(name) in (5, 6, 7) and (own is None or TYPE_IDS[name] == own) and (
                "beast" in text or name.split("_")[0] in text):
            matched = e
            break
    if not matched:
        return None
    hit = ui.find_text(img, (490, 355, 630, 410), "confirm")
    if not hit:
        return None
    bot.g.click(*hit)
    for _ in range(16):
        time.sleep(0.5)
        if in_event_scene(bot.shot()):
            break
    return matched


def _loading_resources(img):
    import ocr
    return "loading game resources" in ocr.read(img, (480, 330, 800, 420)).lower()


def auto_battle(bot, img):
    """Tick "Auto Battle" at its fixed spot when the label beside it reads Auto Battle (so never the
    gold revive or skip rows below) and the box is empty. Returns True if clicked, False if
    already ticked / handled, or None if 'Auto Battle' label was not visible."""
    import ocr
    label = "".join(ch for ch in ocr.read(img, AUTO_LABEL).lower() if ch.isalpha())
    if not label.startswith("autob"):              # "Auto Battle" (OCR: "Auto Baftl"); never autogold / autoskip
        return None
    if _box_ticked(img):
        return False
    bot.g.click(*AUTO_BOX)
    bot.g.move(1250, 645)                          # clear hover tooltip so OCR stays clean
    time.sleep(0.8)
    return True


def auto_enter(bot, img):
    """Event scenes have checkboxes top right: Konoha Conquest "Auto Enter", Konoha Defence /
    clan beasts / Rebels "Auto Battle" (+ "Auto Gold Revive" and "Auto Skip the battle",
    which cost gold / skip cards and are never ticked). Without the free one the character
    just stands in the scene. Ticks it; returns True if it clicked."""
    import ocr

    def tick(bx, by):
        if _box_ticked(img, int(bx), int(by)):
            return False                          # already ticked
        bot.g.click(bx, by)
        bot.g.move(1250, 645)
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


def _disconnected_popup(img):
    """True when the Flash 'Sorry, you disconnected... Please click Ok to refresh the page' modal is up."""
    import ocr
    txt = ocr.read(img, (430, 220, 830, 340)).lower()
    return "disconnected" in txt or "refresh the page" in txt


def record_scene(bot, name, minutes):
    """Stay in the event: speed fights up (SKIP while lit, if free; confirm results),
    keep Auto Battle on, never touch Auto Gold Revive. Frames every 30 s for mapping."""
    d = os.path.join(HERE, "logs", "events", name)
    os.makedirs(d, exist_ok=True)
    end = time.time() + minutes * 60
    last_frame, skips, last_check, outside, ticked, saw_event = 0, 0, 0, None, False, False
    try:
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
            in_ev = in_event_scene(img)
            if in_ev or skips:
                saw_event = True
            if ui.in_town(img) and not in_ev:
                outside = outside or time.time()
                if time.time() - outside > 20:
                    return skips if saw_event else None
            else:
                outside = None
            if time.time() - last_frame > 300:
                img.save(os.path.join(d, f"{time.strftime('%m%d-%H%M%S')}.jpg"), quality=80)
                last_frame = time.time()
            if time.time() - last_check > (5 if ticked else 2):   # the boxes only show between fights
                last_check = time.time()
                if _disconnected_popup(img):
                    from modules import health
                    health.reload_game(bot)
                    return skips if saw_event else None
                if not _loading_resources(img):
                    ab = auto_battle(bot, img)
                    if ab is True or (ab is None and auto_enter(bot, img)):
                        saw_event = True
                        ticked = _box_ticked(bot.shot())
                        continue
                if in_ev:
                    ticked = ticked or _box_ticked(img)
                time.sleep(0.5)
                continue
            did = ui.battle_step(bot, f"event_{name}", img)
            skips += did == "skip"
            time.sleep(0.5 if did else (2.0 if (ticked and not ui.skip_free(f"event_{name}")) else 1))
        # Wave O/T: if the window ended mid-battle, finish/wait up to 90s and dismiss event-over popup.
        fin_end = time.time() + 90
        while time.time() < fin_end:
            try:
                img = bot.shot()
            except Exception as e:
                if "Timeout" not in type(e).__name__:
                    raise
                break
            if _disconnected_popup(img):
                from modules import health
                health.reload_game(bot)
                break
            if ui._event_over(bot, img):
                break
            c = ui.result_confirm(img)
            if c:
                bot.g.click(c[0], c[1])
                time.sleep(1.2)
                continue
            if not (vision.find(img, "skip", 0.85) or vision.find(img, "crusade_skip", 0.85)
                    or vision.find(img, "combat_round", 0.8, region=(520, 90, 740, 150))):
                break
            did = ui.battle_step(bot, f"event_{name}", img)
            skips += did == "skip"
            time.sleep(0.8)
        return skips
    finally:
        try:
            bot.g.move(50, 50)
            time.sleep(0.1)
            bot.g.move(5, 5)
            time.sleep(0.1)
            bot.g.move(1250, 645)
        except Exception:
            pass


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
    invite = _accept_invite_popup(bot, bot.shot(), todo)
    if invite:
        name, _tab_y, _start, end = invite
        left = (dt.datetime.combine(_now().date(), dt.datetime.strptime(end, "%H:%M").time(),
                                    tzinfo=SERVER_TZ) - _now()).total_seconds() / 60
        skips = record_scene(bot, name, max(1, min(STAY_MIN, left + 1)))
        if skips is None:
            log.append(f"{name}: invite accepted but not in event scene")
            ui.to_town(bot)
        else:
            _joined[name] = _now().strftime("%Y-%m-%d")
            log.append(f"{name}: joined via invite ({skips} skips)")
            ui.to_town(bot)
        return "; ".join(log)
    import ocr
    for name, tab_y, start, end in todo:
        if not ui.open_icon(bot, "activity"):
            log.append("activities: icon not found")
            break
        time.sleep(1.5)
        if "activit" not in ocr.read(bot.shot(), (520, 40, 750, 92)).lower():
            log.append("activities: window didn't open")
            ui.to_town(bot)
            break
        bot.g.click(TAB_X, tab_y)
        time.sleep(1.5)
        img = bot.shot()
        btn_txt = ocr.read(img, JOIN_BOX).lower()
        if not ui.active(img, JOIN_BOX, min_sat=60) or "registered" in btn_txt or not any(
                w in btn_txt for w in ("battle", "join", "enter", "sign", "regist")):
            _inactive[name] = (time.time(), _da_status().get(TYPE_IDS.get(name)))
            log.append(f"not ready: {name} join button not active ({btn_txt.strip()!r})")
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
                _inactive[name] = (time.time(), _da_status().get(4))
                log.append(f"not ready: {name} signup unconfirmed ({cmd})")
            ui.to_town(bot)
            continue
        for _ in range(16):                # into the scene as soon as it shows: Auto Battle is ticked
            time.sleep(0.5)                # first thing (10-25 21:00 Keshav had to press it himself)
            if in_event_scene(bot.shot()):
                break
        if name == "konoha_conquest_battle":
            import statehook
            ew = statehook.latest("SC_Enter_OrganizationWar", since=t_join)
            if ew and ew.get("error"):
                _joined[name] = _now().strftime("%Y-%m-%d")
                log.append(f"not ready: {name} refused (err {ew['error']})")
                ui.to_town(bot)
                continue
        left = (dt.datetime.combine(_now().date(), dt.datetime.strptime(end, "%H:%M").time(),
                                    tzinfo=SERVER_TZ) - _now()).total_seconds() / 60
        skips = record_scene(bot, name, max(1, min(STAY_MIN, left + 1)))
        if skips is None:
            _inactive[name] = (time.time(), _da_status().get(TYPE_IDS.get(name)))
            log.append(f"not ready: {name} not in event scene after joining (backing off)")
            ui.to_town(bot)
            continue
        _joined[name] = _now().strftime("%Y-%m-%d")   # only after staying: if Keshav takes over
        log.append(f"{name}: joined ({skips} skips)")
        ui.to_town(bot)
    return "; ".join(log)
