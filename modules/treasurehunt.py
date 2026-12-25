"""Treasure Hunt (top bar "Treasure Map" -> Treasure Hunt), 5 hunts a day.

Keshav (2026-10-21): use all the silver refreshes, then start. The Select Map dialog shows
five maps from Death Coffin (green, 20 min) up to Golem Treasure (red); "Silver Refresh(N)"
re-rolls the offered map for silver, N times a day. The bot presses it while the label
still reads "Silver Refresh" with N > 0, then Start.

Guards: only a button whose text says "Silver" is pressed; the top bar's gold digits are
compared before and after each refresh and any change stops the module for good
(data/treasure_state.json "stopped"). Never: Robbery, VIP unlock, a gold refresh.

ready() reads the server (decoders 10-26): hunts used today from SC_Enter_TreasureMap /
SC_TreasureMap_UpdataUserBaseInfo (the 00:00 push) plus each SC_TreasureMap_StartRet since, and the
running hunt's end from StartRet's hero (last_time = the start, Unix s; Digtime 1200 s for every map,
300 s less after a won dial: TConfigValue 60150004). It opened the window every 8 min before.
"""
import json
import os
import re
import time

import numpy as np

import ocr
import ui

NAME = "treasurehunt"
EVERY = 8 * 60

HUNT_BTN = (984, 607)
REFRESH_BOX = (890, 303, 1005, 337)     # "Silver Refresh(5)"
COMPLETED_BOX = (900, 262, 990, 285)    # "0/5"
END_BOX = (865, 615, 945, 640)          # "End Time 00:00:00"
RECORD_BOX = (865, 568, 945, 612)       # Robbery 0/4, Treasure Hunt 0/5
START = (923, 521)
TIME_BOX = (385, 388, 510, 408)
CARD_TOPS = [(352, 157), (470, 157), (589, 157), (709, 157), (828, 157)]
GOLD_DIGITS = (195, 33, 250, 55)        # this window's own top bar ("353")
SILVER_REFRESHES = 5                    # a hunt: "5 silver refresh and 10 gold refresh" (help)
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "treasure_state.json")


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        return {}


HUNTS = 5                               # TConfigValue 60150014
DIG_TIME, DIAL_BONUS = 1200, 300


def server_plan():
    """(hunts used today, the running hunt's end in Unix s or None) from the server, or None
    without a base message since today's reset."""
    import state
    import statehook
    day = statehook.day_start()
    base = [d for d in (state.latest("SC_Enter_TreasureMap", since=day),
                        state.latest("SC_TreasureMap_UpdataUserBaseInfo", since=day))
            if d and "hunts_used" in d]
    if not base:
        return None
    b = max(base, key=lambda d: d["_t"])
    used = b["hunts_used"]
    start = state.latest("SC_TreasureMap_StartRet", since=day)
    end = None
    if start and start.get("heroes") and start["_t"] > b["_t"]:
        used += 1                               # the client counts its own start the same way
    for d in (start, b):
        heroes = (d or {}).get("heroes") or []
        if heroes:
            h = max(heroes, key=lambda h: h["last_time"])
            end = h["last_time"] + DIG_TIME - (DIAL_BONUS if h["dial_won"] else 0)
            break
    if b.get("hunting") is False and not (start and start["_t"] > b["_t"]):
        end = None
    return used, end


def ready(bot):
    import statehook
    from bot import server_day
    st = _state()
    if st.get("stopped") or st.get("all_done") == server_day():
        return False
    plan = server_plan()
    if plan is None:
        return statehook.ring_act(5) is not False
    used, end = plan
    return used < HUNTS and (end is None or time.time() >= end + 5)


def _changed(a, b, box):
    x = np.asarray(a.convert("L").crop(box)).astype(int)
    y = np.asarray(b.convert("L").crop(box)).astype(int)
    return int((np.abs(x - y) > 35).sum())


def _selected(img):
    """Index of the highlighted map (its frame glows orange)."""
    best, idx = 0, None
    for i, (x, y) in enumerate(CARD_TOPS):
        a = np.asarray(img.crop((x - 60, y - 25, x + 60, y + 8)).convert("RGB")).astype(int)
        n = int(((a[..., 0] > 200) & (a[..., 1] > 130) & (a[..., 2] < 90)).sum())
        if n > best:
            best, idx = n, i
    return idx


def _gold_label(img):
    """True if the refresh button appears to mention Gold at any OCR scale (including inverted gray)."""
    from PIL import Image
    reads = [ocr.read(img, REFRESH_BOX, scale=s).lower() for s in (2, 3, 4, 5)]
    gray = np.asarray(img.crop(REFRESH_BOX).convert("L"))
    inv = Image.fromarray(np.where(gray < 160, 255, 0).astype(np.uint8)).convert("RGB")
    reads += [ocr.read(inv, scale=s).lower() for s in (3, 4)]
    return any(re.search(r"g\W?[o0]\W?[l1i]|[j6qc]old|old\s*ref", r) for r in reads)


def _silver_label(img):
    """True when the refresh button says "Silver Refresh(N)", N > 0. Its white outlined text OCRs
    badly, so it is read at four scales plus inverted grayscale; Gold always returns False."""
    if _gold_label(img):
        return False
    from PIL import Image
    reads = [ocr.read(img, REFRESH_BOX, scale=s).lower() for s in (2, 3, 4, 5)]
    if not any(r.strip() for r in reads):
        gray = np.asarray(img.crop(REFRESH_BOX).convert("L"))
        inv = Image.fromarray(np.where(gray < 160, 255, 0).astype(np.uint8)).convert("RGB")
        reads = [ocr.read(inv, scale=s).lower() for s in (3, 4, 5)]
    if any(re.search(r"g\W?[o0]\W?[l1i]", r) for r in reads):
        return False
    silverish = [r for r in reads if re.search(r"s[\w:.]{0,2}v\w?r", r)]
    nums = [int(m.group(1)) for r in silverish for m in [re.search(r"\((\d+)", r)] if m]
    return bool(silverish) and (not nums or min(nums) > 0)


def _keep_label(img, log):
    """Log the refresh label that ended the silver refreshes (the gold refresh's, or a count of
    0) and keep a full-size crop of it in logs/treasure (nothing is clicked)."""
    label = ocr.read(img, REFRESH_BOX, scale=4).strip()
    log.append(f"no silver refresh ({label!r}, reads as silver: {_silver_label(img)})")
    d = os.path.join(os.path.dirname(STATE), "..", "logs", "treasure")
    os.makedirs(d, exist_ok=True)
    img.crop((880, 295, 1010, 345)).save(os.path.join(d, f"{time.strftime('%m%d-%H%M%S')}-refresh-label.png"))


def _start_button(img):
    """The Start button's label at any of four OCR scales (10-22 01:13 one read missed it)."""
    for s in (3, 4, 2, 5):
        for text, (x1, y1, x2, y2) in ocr.groups(img, (860, 500, 990, 545), scale=s):
            if text.strip().lower().rstrip(".!") == "start":
                return (x1 + x2) / 2, (y1 + y2) / 2
    return None


def run(bot):
    st = _state()
    if st.get("stopped"):
        return f"stopped: {st['stopped']}"
    import statehook
    t_open = time.time()
    if not ui.open_icon(bot, "treasure_map"):
        ui.to_town(bot)
        return "Treasure Map not found"
    time.sleep(3)
    img = bot.shot()
    hunts = re.findall(r"(\d)\s*/\s*(\d)", ocr.read(img, RECORD_BOX))
    if hunts and len(hunts) >= 2 and int(hunts[1][0]) >= int(hunts[1][1]):
        from bot import server_day
        st["all_done"] = server_day()
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        ui.to_town(bot)
        return "all hunts done today"
    bot.g.click(*HUNT_BTN)
    time.sleep(2.5)
    if "select map" not in ocr.read(bot.shot(), (540, 82, 720, 108)).lower():
        bot.shot().save(os.path.join(os.path.dirname(STATE), "..", "logs", f"treasure-{time.strftime('%m%d-%H%M%S')}.png"))
        ui.to_town(bot)
        return "no Select Map (a hunt is probably running)"
    log = []
    def _srv_left():
        cands = [d for nm in ("SC_Enter_TreasureMap", "SC_TreasureMap_UpdataUserBaseInfo")
                 for d in [statehook.latest(nm, since=t_open)]
                 if d and not d.get("error") and "silver_refreshes_left" in d]
        if not cands:
            return None
        best = max(cands, key=lambda d: d.get("_t", 0))
        used_since = sum(1 for _t, _n, d, _p in (statehook.messages(best["_t"], {"SC_TreasureMap_RefreshRet"}) or [])
                         if d and not d.get("error"))
        return max(best["silver_refreshes_left"] - used_since, 0)
    import direct
    did_ui_refresh = False
    for _ in range(SILVER_REFRESHES - st.get("refreshes", 0)):   # (also counted: never a 6th)
        srv_left = _srv_left()
        if srv_left is not None and srv_left <= 0:
            break
        w0 = statehook.wallet() or {}
        g0, c0 = w0.get("gold"), w0.get("coupons")
        if direct.available("__nwTreasureRefresh"):
            t_ref = time.time()
            rc = direct.call("__nwTreasureRefresh")
            if rc == 5:
                break
            if rc == 0:
                r = statehook.wait_for("SC_TreasureMap_RefreshRet", t_ref, timeout=4)
                statehook.wait_for("SC_Account_CharBaseInfoUpdate", t_ref, timeout=1.0)
                time.sleep(0.25)
                w1 = statehook.wallet() or {}
                g1, c1 = w1.get("gold"), w1.get("coupons")
                if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
                    st["stopped"] = f"gold/coupons changed after direct refresh ({g0}/{c0} -> {g1}/{c1})"
                    json.dump(st, open(STATE, "w", encoding="utf-8"))
                    ui.to_town(bot)
                    return "STOP: gold/coupons changed after a refresh"
                if r and r.get("error"):
                    log.append(f"refresh refused ({r.get('error_text') or r['error']})")
                    break
                st["refreshes"] = st.get("refreshes", 0) + 1
                json.dump(st, open(STATE, "w", encoding="utf-8"))
                log.append(f"refresh (direct) -> {r.get('quality') if r else '?'}")
                continue
        img = bot.shot()
        did_ui_refresh = True
        if _gold_label(img) or not _silver_label(img):
            _keep_label(img, log)
            break
        t_ref = time.time()
        bot.g.click((REFRESH_BOX[0] + REFRESH_BOX[2]) / 2, (REFRESH_BOX[1] + REFRESH_BOX[3]) / 2)
        r = statehook.wait_for("SC_TreasureMap_RefreshRet", t_ref, timeout=3)
        statehook.wait_for("SC_Account_CharBaseInfoUpdate", t_ref, timeout=1.5)
        time.sleep(0.5)
        after = bot.shot()
        w1 = statehook.wallet() or {}
        g1, c1 = w1.get("gold"), w1.get("coupons")
        if (_changed(img, after, GOLD_DIGITS) > 6
                or (g0 is not None and g1 is not None and g1 < g0)
                or (c0 is not None and c1 is not None and c1 < c0)):
            st["stopped"] = f"gold/coupons changed after a refresh ({g0}/{c0} -> {g1}/{c1})"
            json.dump(st, open(STATE, "w", encoding="utf-8"))
            after.save(os.path.join(os.path.dirname(STATE), "..", "logs", f"treasure-gold-{time.strftime('%m%d-%H%M%S')}.png"))
            ui.to_town(bot)
            return "STOP: gold/coupons changed after a refresh"
        if r and r.get("error"):
            log.append(f"refresh refused ({r.get('error_text') or r['error']})")
            break
        st["refreshes"] = st.get("refreshes", 0) + 1
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        log.append(f"refresh -> map {_selected(after)}")
    else:
        if did_ui_refresh and st.get("refreshes", 0) >= SILVER_REFRESHES:   # stopped by the count: what does it say now?
            _keep_label(bot.shot(), log)
    img = bot.shot()
    if not _start_button(img):
        ui.to_town(bot)
        return "; ".join(log + ["no Start button"])
    bot.g.click(*START)
    time.sleep(2)
    st["refreshes"] = 0                   # the next hunt gets its own 5 silver refreshes
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    log.append(f"started map {_selected(img)} ({ocr.read(img, TIME_BOX).strip()})")
    # Keshav: "hit the tab so that it takes least time" - the Space Bar dial: the first press
    # spins the pointer once round, a press in the red zone cuts the hunt by 5 minutes.
    import dial
    if dial.play_live(bot, log) == "won":   # logs its line; saves logs/treasure/<time>-result.jpg
        log.append("hunt cut by 5 minutes")
    time.sleep(2)
    ui.to_town(bot)
    return "; ".join(log)
