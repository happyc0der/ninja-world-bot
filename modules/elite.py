"""Elite Match (Functions -> Elite Match), Lv72+.

Registration: "Join" under "Tomorrow's Match" between 05:30 and 24:00 enters the next day's
match (12:00-22:00); it lapses after 3 days without a challenge. On a day without a match
the Join sits bottom right; on match days it moves to the top left. The bot presses it
wherever it shows.

Match day (mapped 2026-10-21 12:01): six rivals on the right, the selected one in the
middle with "Challenge". Challenge -> "Whether to skip battles and display results
directly?" (free; ui.battle_step confirms it with Don't-remind ticked) -> VICTORY/FAILURE ->
Confirm -> "Congrats! You get 20 Points"; the beaten rival shows KO and the next one is
selected. "Today's Challenges: 18" a day (the "+" next to it buys more: never). Points
come even from a loss (about 2, a win 20), so every challenge is used.

Rival choice (Keshav 2026-10-21; game code TProcessorWindowCrossServerWar): the 18 rivals
sit on five floors of 6/5/4/2/1, and the right column shows only the first floor with a
rival left (the next one opens once all of a floor are KO'd). "View All" only shows the
floors: clicking a rival there does nothing. Hovering a portrait opens a card just left of
the mouse: name, level ("1 RI Lv.3" for a reincarnated ninja), "Server:", "PVP Combat Power
Rating:N", tailed beast, points. Clicking a portrait selects that rival. Before every
Challenge the bot reads the cards of the rivals not yet KO'd (greyed out) and selects the
weakest, skipping RI ones while others are left; a rival weaker than our "PvP Combat Power"
is likely beatable, and if none is, the weakest still gets the challenges.
Since 10-26 the rivals come from the server first: SC_CrossServerWar_EliteTargetChartRet (sent as
the window opens and after fights) lists every rival's index, PvP power, RI and defeated flag; index
i sits on floor/slot i in the 6/5/4/2/1 layout (_slot_of). The weakest live one is picked from it
and only its card is hovered to check (a mismatch turns the chart off for the run and every live
card is hovered, as before), instead of up to six hovers per pick.
Never: "+", Super Challenge (not mapped), Kaguya auto challenge, Challenge Token / Top Stone
shops, Toast.
"""
import json
import os
import re
import time

import numpy as np

import ocr
import statehook
import ui
from bot import server_day
from modules import arena

NAME = "elite"
EVERY = 30 * 60

JOIN_BOXES = [(840, 465, 945, 500), (230, 78, 325, 108)]   # no-match day / match day
CHALLENGE_BOX = (765, 455, 880, 495)
LEFT_BOX = (118, 226, 159, 244)          # Today's Challenges (a wider box reads the frame as "1")
POINTS_BOX = (105, 175, 185, 195)        # Today's Challenge Point
POWER_BOX = (105, 125, 187, 143)         # our "PvP Combat Power"
RIVAL_X = 1195                           # rival portraits, right column
FLOOR_Y = (75, 115, 150, 222, 257)       # each floor's first portrait (centre), then 83 px apart
FLOOR_N = (6, 5, 4, 2, 1)
FLOOR_PROBE = (60, 100, 130, 200, 250)   # a y only that floor's portraits cover (tried in order)
CARD_BOX = (540, 0, 1178, 650)           # the hover card ends 20 px left of the mouse
PARK = (640, 590)                        # mouse rest spot (closes the card)
MAX_FIGHTS = 18
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "elite_state.json")


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "joined": False, "fights": 0, "done": False}
    return st


def _save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _num(img, box):
    """White digits on the dark field: inverted, upscaled and padded, which OCR reads."""
    from PIL import Image, ImageOps
    c = img.convert("RGB").crop(box)
    g = ImageOps.invert(c.convert("L")).resize((c.width * 4, c.height * 4), Image.LANCZOS)
    pad = Image.new("L", (g.width + 80, g.height + 80), 255)
    pad.paste(g, (40, 40))
    pad = pad.convert("RGB")
    m = re.search(r"\d+", ocr.read(pad, (0, 0, pad.width, pad.height), scale=1))
    return int(m.group()) if m else None


def _ko(img, y):
    """A beaten rival's portrait is drawn in grey (and stamped KO). KO'd ones are ~70% grey
    pixels, a dark-haired pale ninja ~30%."""
    a = np.asarray(img.convert("RGB").crop((RIVAL_X - 30, y - 28, RIVAL_X + 40, y + 8))).astype(int)
    return ((a.max(2) - a.min(2)) <= 2).mean() > 0.5


def _card(bot, y):
    """Hover the portrait at y and read its card: (power or None, reincarnated?, card text);
    the text is "" when no card showed."""
    bot.g.move(*PARK)
    time.sleep(0.2)
    bot.g.move(RIVAL_X, y)
    time.sleep(0.8)
    img = bot.shot()
    found = ocr.lines(img, CARD_BOX)
    rating = [(t, b) for t, b in found if "rating" in t.lower()]
    if not rating:
        return None, False, ""
    t, (x1, y1, _, _) = rating[0]
    m = re.search(r"rating\D{0,3}(\d[\d,. ]*)", t, re.I)
    digits = re.sub(r"\D", "", m.group(1)) if m else ""
    card = [s for s, b in found if b[0] > x1 - 60 and y1 - 100 < b[1] <= y1]   # name, level, server, rating
    ri = any(re.search(r"\bR[Il1|]\b", s) for s in card)
    if not digits:
        img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-elite-card.png")
    return (int(digits) if digits else None), ri, " / ".join(card)


def _slot_of(index):
    """(floor, slot) of the chart's rival index in the 6/5/4/2/1 layout, or None."""
    for f, n in enumerate(FLOOR_N):
        if index < n:
            return f, index
        index -= n
    return None


def _from_chart(bot, img, seen):
    """(y, power, ri) of the weakest live rival per the server's chart, checked by hovering its card
    once; None without a chart, or after a card disagreed this run (then seen["nochart"])."""
    if seen.get("nochart"):
        return None
    d = statehook.latest("SC_CrossServerWar_EliteTargetChartRet", since=seen.get("since"))
    if not d or "rivals" not in d:
        return None
    slots = {_slot_of(r["index"]): r for r in d["rivals"] if _slot_of(r["index"])}
    floors = sorted({fs[0] for fs, r in slots.items() if not r["ko"]})
    if not floors:
        return None
    f = floors[0]
    live = [(r["power"], bool(r["ri"]), FLOOR_Y[f] + 83 * i) for (ff, i), r in slots.items()
            if ff == f and not r["ko"] and not _ko(img, FLOOR_Y[f] + 83 * i)]
    if not live:
        return None
    power, ri, y = min([c for c in live if not c[1]] or live)
    card = _card(bot, y)[0]
    bot.g.move(*PARK)
    if card is not None and abs(card - power) > max(1, power // 100):
        seen["nochart"] = f"chart said {power:,} at floor {f} y {y}, the card {card:,}"
        return None
    seen["chart"] = seen.get("chart", 0) + 1
    return y, power, ri


def _choose(bot, img, seen):
    """The rival to challenge: the weakest by its card's power among those not KO'd on the
    floor shown, RI ones only when no one else is left. Returns (y, power, ri) or (None, why).
    `seen` keeps this run's cards and the floor shown."""
    pick = _from_chart(bot, img, seen)
    if pick:
        return pick
    for _ in range(2):
        if "floor" not in seen:
            seen["floor"] = next((f for f, y in enumerate(FLOOR_PROBE) if _card(bot, y)[2]), None)
            bot.g.move(*PARK)
            if seen["floor"] is None:
                del seen["floor"]
                return None, "no rival card showed on hover"
        f = seen["floor"]
        live = [y for y in (FLOOR_Y[f] + 83 * i for i in range(FLOOR_N[f])) if not _ko(img, y)]
        if live:
            break
        del seen["floor"]                   # all KO'd: the next floor is showing now
    else:
        return None, "no rival left"
    for y in live:
        if (f, y) not in seen:
            seen[(f, y)] = _card(bot, y)
    bot.g.move(*PARK)
    known = [(seen[(f, y)][0], seen[(f, y)][1], y) for y in live if seen[(f, y)][0]]
    if not known:
        return None, "rival cards unreadable"
    power, ri, y = min([k for k in known if not k[1]] or known)
    return y, power, ri


def _record(since):
    """Today's Elite record from the state tap (SC_CrossServerWar_EliteRecRet: sent when the
    window opens and after every fight): challenges_left, pvp_power, points... None without it."""
    import state                                       # survives reloads (state.py)
    rec = state.latest("SC_CrossServerWar_EliteRecRet", since=since)
    return rec if rec and "challenges_left" in rec else None


def _press_challenge(bot, hit):
    """Press Challenge. With the state tap, a "Challenge Cooldown" reply (error 282: pressed too
    soon after the last fight; 10-22 12:24 one came 9 s after a win) is waited out and pressed
    again instead of losing the turn. Returns None, or the error that stopped it."""
    for _ in range(12):
        t = time.time()
        bot.g.click(*hit)
        r = statehook.wait_for("SC_CrossServerWar_EliteFightRet", t, timeout=2.5)
        if not r or not r.get("error"):
            return None                     # started (or no tap: _fight watches the screen)
        if r["error"] != 282:
            return r.get("error_text") or f"error {r['error']}"
        time.sleep(2.5)
    return "Challenge Cooldown didn't end"


def _settle(bot, timeout=15):
    """Wait until the match screen is back and idle: Challenge showing and no "Congrats! You
    get 20 Points" (a Challenge click while it shows is lost; right after Confirm the screen
    is still black). Returns the screenshot, or None if it never settled."""
    time.sleep(1.5)
    end = time.time() + timeout
    while time.time() < end:
        img = bot.shot()
        text = " ".join(t for t, _ in ocr.groups(img, (330, 150, 960, 520))).lower()
        if "congrats" not in text and ui.find_text(img, CHALLENGE_BOX, "Challenge"):
            return img
        time.sleep(1)
    return None


def _fight(bot):
    """After Challenge: the free skip dialog, then the result. 'win' / 'lose' / 'cost' / 'none'
    ('none' = nothing started within 12 s, or no result within 60 s)."""
    t0 = time.time()
    started = False
    while time.time() < t0 + 60:
        time.sleep(1.0)
        img = bot.shot()
        text = " ".join(t for t, _ in ocr.groups(img, (330, 150, 960, 520))).lower()
        if not started and ui.find_text(img, CHALLENGE_BOX, "Challenge"):
            if time.time() > t0 + 12:
                return "none"
        else:
            started = True
        if "gold" in text or "coupon" in text:      # e.g. buying a challenge: never
            c = ui.find_text(img, (330, 150, 960, 520), "Cancel")
            if c:
                bot.g.click(*c)
                time.sleep(1)
            return "cost"
        res = arena.result_screen(img)
        if res:
            bot.g.click(*arena.result_confirm(img))
            time.sleep(2)
            return res
        did = ui.battle_step(bot, "elite", img)
        if did == "confirm":
            return "win" if arena.failure_glow(img) < 800 else "lose"
    return "none"


TOAST_BOXES = [(340, 465, 455, 505), (10, 370, 110, 402)]   # pre-match / match-day layouts


TOAST_COST = (375, 428, 450, 444)         # Plum Wine's price (the first drink): "10000 Silver"
TOAST_BTN = (375, 453, 500, 476)          # its button: "Toast", or "Toasted" once done


def _tpl(img, name, region):
    import vision
    hit = vision.find(img, name, 0.85, region=region)
    return (hit[0], hit[1]) if hit else None


def _today():
    from bot import server_day
    return server_day()


def _wait_window(bot, wait=8):
    """The window slides in (11-21: a fixed 2 s left 17 runs reading the town: "toast: button not
    found", ~16 min): wait until one of its buttons shows."""
    img = bot.shot()
    for _ in range(wait):
        if any(ui.find_text(img, box, w) for box in TOAST_BOXES + list(JOIN_BOXES) + [CHALLENGE_BOX]
               for w in ("Toast", "Join", "Challenge", "Registered"))                 or _tpl(img, "elite_toast", (330, 450, 470, 510)) or _tpl(img, "elite_join", (820, 450, 960, 510)):
            break
        time.sleep(1)
        img = bot.shot()
    return img


def _toast(bot, st):
    """The daily Toast window (mapped 10-22): three drinks, Plum Wine (10000 Silver: Prestige
    +500, Large EXP Scroll), Sake (100 Gold) and Soju (500 Gold), each with its own button that
    reads "Toasted" once used. Keshav: "use silver to get some exp" -> only Plum Wine, and only
    while its price reads Silver (no "g") and its button reads exactly "Toast". Sake and Soju:
    never."""
    import os
    img = bot.shot()
    hit = next((h for b in TOAST_BOXES for h in [ui.find_text(img, b, "Toast")] if h), None)         or _tpl(img, "elite_toast", (330, 450, 470, 510))       # OCR reads nothing on it (11-24)
    if not hit:
        st["toast_missed"] = _today()           # once a day: the server's record keeps saying "not toasted"
        _save(st)
        return "toast: button not found (left for today)"
    bot.g.click(*hit)
    time.sleep(2)
    img = bot.shot()
    os.makedirs("logs", exist_ok=True)
    img.save(os.path.join("logs", f"{time.strftime('%m%d-%H%M%S')}-elite-toast.png"))
    if "toast" not in ocr.read(img, (560, 135, 700, 165)).lower():
        ui.to_town(bot)
        return "toast: window didn't open"
    cost = ocr.read(img, TOAST_COST).lower()
    label = "".join(ch for ch in " ".join(t for t, _ in ocr.groups(img, TOAST_BTN)).lower() if ch.isalpha())
    st["toasted"] = True
    _save(st)
    if label != "toast":                       # "Toasted" (OCR: "toastecw"...): done today
        ui.to_town(bot)
        return "toast: already done today"
    if "g" in cost or not ("v" in cost or "sil" in cost):
        ui.to_town(bot)
        return f"toast: Plum Wine's price doesn't read Silver ({cost!r}); not pressed"
    t_toast = time.time()
    bot.g.click((TOAST_BTN[0] + TOAST_BTN[2]) / 2, (TOAST_BTN[1] + TOAST_BTN[3]) / 2)
    reply = statehook.wait_for("SC_CrossServerWar_EliteToastRet", t_toast, timeout=5)
    time.sleep(1.5)
    after = "".join(ch for ch in " ".join(t for t, _ in ocr.groups(bot.shot(), TOAST_BTN)).lower() if ch.isalpha())
    ui.to_town(bot)
    ok = (reply and not reply.get("error")) or after.startswith("toaste")
    return "toasted Plum Wine (10000 silver)" if ok else "toast: pressed, not confirmed"


LAST_DAY_BOX = (650, 455, 950, 512)             # "Today is the last day of the season" (bottom right)


def _between_seasons():
    """The server's SeasonStatusRet says the next season hasn't started (11-17/18: "Match will start
    at 11/20/2026", no Join button, and the bot pressed for one every ~35 min, 16 "no reply")."""
    import state
    s = state.latest("SC_CrossServerWar_SeasonStatusRet")
    return bool(s and s.get("start") and s["start"] > time.time())


def ready(bot):
    """From EliteRecRet (every login, pushed at midnight) and EntrantStatus: join from 05:30 until
    applied, toast once, fight 12-22 with challenges left on a match day (docs/speed-polling.md).
    No snapshot today: look."""
    import datetime as dt
    import lv100
    from bot import SERVER_TZ
    import state                                       # survives reloads (state.py)
    if lv100.stopped(NAME):
        return False
    rec = state.latest("SC_CrossServerWar_EliteRecRet", today=True)
    ent = state.latest("SC_CrossServerWar_EntrantStatus")
    if _between_seasons():
        return False
    if not rec or "applied" not in rec:
        import statehook
        return statehook.live()
    now = dt.datetime.now(SERVER_TZ)
    ok = state.latest("SC_CrossServerWar_EliteApplyRet", since=rec["_t"])
    join = not (rec["applied"] or (ok and ok.get("applied"))) and (now.hour, now.minute) >= (5, 30) \
        and _state().get("no_join_day") != _today()
    toast = rec.get("toasts") == 0 and _state().get("toast_missed") != _today()
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
    fight = 12 <= now.hour < 22 and rec.get("challenges_left", 0) > 0 and (
        ent is None or ent["_t"] < noon or bool(ent.get("today_is_join")))
    return join or toast or fight


def run(bot):
    import lv100
    if lv100.stopped(NAME):
        return "stopped (data/elite_stopped; delete it to resume)"
    st = _state()
    import state, datetime as dt, direct
    from bot import SERVER_TZ
    rec = state.latest("SC_CrossServerWar_EliteRecRet", today=True)
    if st["done"] and st["joined"] and st.get("toasted") and (rec is None or rec.get("challenges_left", 0) <= 0):
        return f"done today ({st['fights']} challenges)"
    log = []
    if (not rec or "applied" not in rec or (time.time() - rec.get("_t", 0) > 600 and not st.get("toasted"))) \
            and direct.available("__nwEliteRecReq"):
        tr = time.time()
        if direct.call("__nwEliteRecReq") is not None:
            fresh = statehook.wait_for("SC_CrossServerWar_EliteRecRet", tr, timeout=5)
            if fresh and "applied" in fresh:
                rec = fresh
    applied = rec.get("applied") if rec and "applied" in rec else None
    if rec and (rec.get("toasts") or 0) >= 1 and not st.get("toasted"):
        st["toasted"] = True
        _save(st)
    ok = state.latest("SC_CrossServerWar_EliteApplyRet", since=rec["_t"] if rec else None, today=True)
    if ok and ok.get("applied"):
        applied = 1                                   # joined since that record
    now = dt.datetime.now(SERVER_TZ)
    hit = None
    # Wave O: try zero-UI __nwEliteApply BEFORE opening the Elite Match window.
    if (now.hour, now.minute) >= (5, 30) and (applied == 0 or (applied is None and not st["joined"])) \
            and direct.available("__nwEliteApply"):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwEliteApply")
        if rc == 0:
            reply = statehook.wait_for("SC_CrossServerWar_EliteApplyRet", t, timeout=6)
            prob = lv100.guard(NAME, before, "elite match register")
            if prob:
                return f"STOP: {prob}"
            if reply and reply.get("applied"):
                st["joined"] = True
                applied = 1
                log.append("joined tomorrow's match (direct)")
                _save(st)
                hit = "direct"
    # Wave P: try zero-UI __nwEliteToast (hardcoded 10001 Plum Wine, 10K silver ONLY) BEFORE opening UI.
    if not st.get("toasted") and direct.available("__nwEliteToast") and rec and rec.get("toasts") == 0:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwEliteToast")
        if rc == 3:
            st["toasted"] = True
            _save(st)
            log.append("already toasted today (direct)")
        elif rc == 0:
            reply = statehook.wait_for("SC_CrossServerWar_EliteToastRet", t, timeout=6)
            prob = lv100.guard(NAME, before, "elite toast (direct)", silver_max=10_000)
            if prob:
                return f"STOP: {prob}"
            if reply and not reply.get("error"):
                st["toasted"] = True
                _save(st)
                log.append("toasted Plum Wine (10K silver, direct)")
            elif reply:
                log.append(f"toast direct refused ({reply.get('error_text') or reply.get('error')})")
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
    ent = state.latest("SC_CrossServerWar_EntrantStatus")
    fight_due = (12 <= now.hour < 22
                 and ((rec is not None and rec.get("challenges_left", 0) > 0)
                      or (rec is None and not st["done"]))
                 and (ent is None or ent["_t"] < noon or bool(ent.get("today_is_join"))))
    join_pending = (now.hour, now.minute) >= (5, 30) and not (st["joined"] or applied == 1) \
        and st.get("no_join_day") != _today()
    toast_pending = not st.get("toasted") and st.get("toast_missed") != _today()
    if not fight_due and not join_pending and not toast_pending:
        return "; ".join(log) or f"done today ({st['fights']} challenges)"
    if not ui.open_function(bot, "Elite Match"):
        ui.to_town(bot)
        return "; ".join(log + ["Elite Match not found"])
    img = _wait_window(bot)
    # the server's word first: 10-27/28 the Join wasn't found on screen, "no Join" was taken for
    # "joined", and the server's applied stayed 0 two days running (no match on 10-27 or 10-28)
    if (now.hour, now.minute) >= (5, 30) and (applied == 0 or (applied is None and not st["joined"])) and not hit:
        t = time.time()
        reply = None
        if not hit:
            hit = next((h for h in (ui.find_text(img, box, "Join") for box in JOIN_BOXES) if h), None) \
                or _tpl(img, "elite_join", (820, 450, 960, 510))     # OCR reads the red button as "boin" (11-24)
            if hit:
                bot.g.click(*hit)
                reply = statehook.wait_for("SC_CrossServerWar_EliteApplyRet", t, timeout=6)
                time.sleep(1.5)
                img = bot.shot()
        if hit == "direct":
            pass
        elif reply and reply.get("applied"):
            st["joined"] = True
            log.append("joined tomorrow's match (server: applied)")
        elif hit:
            st["joined"] = False
            log.append(f"Join pressed: {(reply or {}).get('error_text') or 'no reply from the server'}")
        else:
            st["joined"] = False
            img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-elite-nojoin.png")
            # 12-17: "Today is the last day of the season" has no Join, and the bot looked for one
            # every ~35 min all day: stop for the day on that text, or after 4 looks without a Join
            last = "lastday" in ocr.read(img, LAST_DAY_BOX).lower().replace(" ", "")
            misses = st.get("nojoin", [None, 0])
            misses = [_today(), (misses[1] if misses[0] == _today() else 0) + 1]
            st["nojoin"] = misses
            if last or misses[1] >= 4:
                st["no_join_day"] = _today()
            log.append("not applied (server) and no Join found on screen (saved)"
                       + ("; the season's last day: no Join until the next season" if last else
                          "; no more looks today" if misses[1] >= 4 else ""))
        _save(st)
    if not st.get("toasted") and st.get("toast_missed") != _today():
        log.append(_toast(bot, st))
        if not ui.open_function(bot, "Elite Match"):          # the dialog may have left the window
            ui.to_town(bot)
            return "; ".join(log)
        time.sleep(2)
        img = bot.shot()
    if ui.find_text(img, CHALLENGE_BOX, "Challenge"):      # a match is on
        won = lost = misses = 0
        t_open = time.time() - 30
        rec = _record(t_open)
        mine = rec["pvp_power"] if rec else _num(img, POWER_BOX)
        seen, targets, unpicked = {"since": t_open}, {}, None
        while st["fights"] < MAX_FIGHTS + 4:
            img = _settle(bot)
            if img is None:
                log.append("stopped: the match screen didn't come back")
                break
            rec = _record(t_open)
            left = rec["challenges_left"] if rec else _num(img, LEFT_BOX)
            if left == 0:
                log.append("no challenges left")
                break
            if rec is None and st["fights"] >= MAX_FIGHTS:
                break
            pick = _choose(bot, img, seen) if not unpicked else (None, unpicked)
            if pick[0] is None:
                unpicked = pick[1]                          # the game's own pick gets this one
                target = "default"
            else:
                y, power, ri = pick
                target = f"{power}{' RI' if ri else ''}"
                bot.g.click(RIVAL_X, y)
                img = _settle(bot) or img
            hit = ui.find_text(img, CHALLENGE_BOX, "Challenge")
            if not hit:
                log.append("stopped: no Challenge after picking a rival")
                break
            refused = _press_challenge(bot, hit)
            if refused:
                log.append(f"stopped: Challenge refused ({refused})")
                break
            res = _fight(bot)
            if res == "none" and misses == 0:
                misses += 1                 # the click can be eaten by a fading popup: once more
                continue
            if res in ("cost", "none"):
                log.append(f"stopped: {res}")
                break
            misses = 0
            st["fights"] += 1
            _save(st)
            won += res == "win"
            lost += res == "lose"
            targets.setdefault(target, []).append(res)
            if res == "win":
                seen.pop("floor", None)                     # a floor may be cleared: look again
        else:
            left = 0
        if won or lost:
            log.append(f"challenges: {won} won, {lost} lost; points today {_num(bot.shot(), POINTS_BOX)}")
            log.append(f"rivals by power (ours {mine}): " + ", ".join(
                f"{t} {r.count('win')}W/{r.count('lose')}L" for t, r in targets.items()))
        if seen.get("chart") or seen.get("nochart"):
            log.append(f"rivals from the server chart: {seen.get('chart', 0)} picks"
                       + (f"; chart off ({seen['nochart']})" if seen.get("nochart") else ""))
        if unpicked:
            log.append(f"rival choice failed ({unpicked}): the game's pick was used from then on")
        if left == 0 or (rec is None and st["fights"] >= MAX_FIGHTS):
            st["done"] = True
            _save(st)
    elif dt.datetime.now(SERVER_TZ).hour >= 22:
        st["done"] = True                                   # no match today / it's over
        _save(st)
    ui.to_town(bot)
    return "; ".join(log) or ("registered" if st["joined"] else "nothing to do")
