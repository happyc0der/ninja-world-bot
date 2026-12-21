"""Ninja World War (Functions -> Ninja World War), Lv90+: the free registration (Keshav
2026-10-21, via the audit).

The window shows Mass Audition / Register / Enter / Shop over the rules. Registration is open
on the 1st-2nd and the 16th-17th of each month, until 17:00 on the 2nd / 17th (game code
TProcessorKingWar.CheckSignUpEnable on the server clock, US Eastern; the help: "Open at 1st
(16th) every month, register time end at next day's 17:00"). Outside it, or once registered,
Register is greyed out and does nothing.
Register -> "The current registration formation is the mass audition formation. It cannot be
modified after submission. Countinue to registration?" -> OK sends CS_KingWar_Apply_Req (no
cost, no fight) -> "Register Success". The mass audition then runs by itself (3 losses = out);
every participant gets rewards by mail. The bot confirms only that dialog, read by OCR.
Never: Shop (World War points), betting, Mass Audition / formation commits, Enter.
"""
import datetime as dt
import json
import os
import time

import numpy as np

import ocr
import ui
import vision
from bot import SERVER_TZ

NAME = "worldwar"
EVERY = 2 * 3600

WINDOW_BOX = (330, 160, 1100, 280)        # title + the four buttons
DIALOG_BOX = (280, 140, 980, 540)         # the registration confirmation (a TUIWindowConfirmation)
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "worldwar_state.json")


def _period(now=None):
    """'YYYY-MM-01' / 'YYYY-MM-16' while registration is open, else None."""
    now = now or dt.datetime.now(SERVER_TZ)
    if now.day in (1, 2):
        first = 1
    elif now.day in (16, 17):
        first = 16
    else:
        return None
    if now.day == first + 1 and now.hour * 60 + now.minute > 17 * 60:
        return None
    return now.strftime(f"%Y-%m-{first:02d}")


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _done():
    return _state().get("registered")


def _is_open(img):
    return bool(ui.find_text(img, WINDOW_BOX, "Register") or ui.find_text(img, WINDOW_BOX, "Mass Audition"))


def _open(bot):
    """Open the window. OCR garbles its two-line panel label ("Worlhar", 2026-10-22), so after
    the label tries it clicks the item between its row neighbours Collections and Badge."""
    for label in ("Ninja World War", "World War"):
        if ui.open_function(bot, label):
            time.sleep(1)
            return _is_open(bot.shot())                   # (something else opened: run() goes to town)
    img = bot.shot()                                      # a missed label leaves the panel open
    if not vision.find(img, "functions_panel", 0.85):
        return False
    c, b = ui.panel_label(img, "Collections"), ui.panel_label(img, "Badge")
    if not (c and b and abs(c[1] - b[1]) < 12 and 100 < b[0] - c[0] < 170):
        return False
    bot.g.click((c[0] + b[0]) / 2, (c[1] + b[1]) / 2 - 22)
    time.sleep(2.5)
    return _is_open(bot.shot())


def ready(bot):
    import lv100
    if lv100.stopped(NAME):
        return False
    p = _period()
    return p is not None and p != _done()


def _grey(img, xy):
    """Share of grey pixels on a button: Register greyed out (closed / registered) ~0.75, a
    live button 0.0 (2026-10-22)."""
    x, y = int(xy[0]), int(xy[1])
    a = np.asarray(img.convert("RGB").crop((x - 30, y - 10, x + 30, y + 10))).astype(int)
    return ((a.max(2) - a.min(2)) <= 8).mean()


def run(bot):
    import direct, lv100, statehook
    if lv100.stopped(NAME):
        return "stopped (data/worldwar_stopped; delete it to resume)"
    period = _period()
    if period is None:
        return "registration closed (open the 1st-2nd and 16th-17th until 17:00)"
    if period == _done():
        return f"already registered for {period}"
    # Wave L: try 1-click zero-UI free registration first
    if direct.available("__nwKingWarApply"):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwKingWarApply")
        if rc == 0:
            r = statehook.wait_for("SC_KingWar_Apply_Ret", t, timeout=6)
            prob = lv100.guard(NAME, before, "world war register")
            if prob:
                return f"STOP: {prob}"
            if r:
                raw = r.get("_raw") or b""
                err = int.from_bytes(raw[:4], "big", signed=False) if len(raw) >= 4 else r.get("error")
                if err in (0, 1411):
                    json.dump({"registered": period}, open(STATE, "w", encoding="utf-8"))
                    return f"registered for the {period} World War (direct: error {err})"
                return f"registration refused by the server (direct: error {err})"
    if not _open(bot):
        ui.to_town(bot)
        return "Ninja World War not found"
    img = bot.shot()
    reg = ui.find_text(img, WINDOW_BOX, "Register")
    if not reg:
        img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-worldwar-window.png")
        ui.to_town(bot)
        return "no Register button (screen saved)"
    if _grey(img, reg) > 0.5:                             # registered already (Keshav?), or data late
        ui.to_town(bot)
        st = _state()
        misses = st.get("misses", 0) + 1 if st.get("period") == period else 1
        st = {"registered": period} if misses >= 2 else {"period": period, "misses": misses}
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        return f"Register greyed out {misses}x: " + (f"taken as registered for {period}" if misses >= 2
                                                     else "looking again next run")
    before = {t for t, _ in ocr.groups(img, DIALOG_BOX)}     # the rules text under the dialog
    bot.g.click(*reg)
    time.sleep(1.5)
    img = bot.shot()
    text = " ".join(t for t, _ in ocr.groups(img, DIALOG_BOX) if t not in before).lower()
    if "registration" not in text or any(w in text for w in ("gold", "coupon", "cost", "spend")):
        img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-worldwar-register.png")
        cancel = ui.find_text(img, DIALOG_BOX, "Cancel")
        if cancel:
            bot.g.click(*cancel)
            time.sleep(1)
        ui.to_town(bot)
        return f"unexpected register dialog ({text[:80]!r}): cancelled, screen saved"
    ok = ui.find_text(img, DIALOG_BOX, "OK") or ui.find_text(img, DIALOG_BOX, "Confirm")
    if not ok:
        img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-worldwar-register.png")
        ui.to_town(bot)
        return "register dialog without an OK button (screen saved)"
    import statehook
    t = time.time()
    bot.g.click(*ok)
    # the server's answer decides (11-16 the bot wrote "registered" with no Register Success on the
    # screen, and on 11-17 the Register button was still lit): SC_KingWar_Apply_Ret, error first;
    # 1411 = "You already registered" (data/error_codes.json; the button stays lit, 11-17)
    r = statehook.wait_for("SC_KingWar_Apply_Ret", t, timeout=6)
    raw = (r or {}).get("_raw") or b""
    err = int.from_bytes(raw[:4], "big", signed=True) if len(raw) >= 4 else (r or {}).get("error")
    after = bot.shot()
    said = " ".join(t_ for t_, _ in ocr.groups(after, (300, 150, 960, 500))).lower()
    after.save(f"logs/{time.strftime('%m%d-%H%M%S')}-worldwar-registered.png")
    ui.to_town(bot)
    if r is None:
        return "Register pressed: no reply from the server (trying again next run)"
    if err not in (0, 1411, None) and "success" not in said:
        return f"registration refused by the server (error {err}; {said[:60]!r})"
    json.dump({"registered": period}, open(STATE, "w", encoding="utf-8"))
    return f"registered for the {period} World War (server: error {err})" + (" (Register Success)" if "success" in said else "")
