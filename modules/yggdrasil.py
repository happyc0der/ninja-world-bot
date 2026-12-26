"""Yggdrasil (Functions -> "Yggdrasil"), Keshav 2026-10-21: "spend an hour there everyday when
nothing else would overlap" -> 03:00-04:00 US Eastern, holding the game like tournament does.

Mapped 2026-10-21 (game code: TheWorldTree*; tree Lv.1, 100 basic EXP and 1 energy a minute,
+20% for being online):
- The scene shows Start (635,578); comprehending, the same spot reads Stop. Start and Stop are
  free and send at once. Drops go into the bag by themselves (the client requests them on
  Start; a full bag loses them).
- Comprehending, the scene can't be closed ("can't quit, please quit the comprehension first"),
  so other modules can't reach the town: the module stays for the hour, and whenever it finds
  the scene outside its window (a reload restores it, or a cut-short run) it settles and leaves.
- Stop -> "Comprehension finished" popup -> Rewards -> "Settle rewards" (EXP, energy, Adventure
  Tickets, items) -> Confirm. Only then does the scene close; the module leaves through
  "Main Scene". A test on 2026-10-21 left that popup open: ui.to_town reloaded the page, the
  game restored the scene, and every module failed to reach town for 11 minutes.
- List -> "List of drops": a chest per 10 tree levels ("Lv.10 Rewards"...), a free gift pack
  once the tree reaches that level. A chest that isn't ready ignores clicks; a claimed one is
  hidden. Opened only once the tree is Lv.10+.
- After the hour: the Doll adventure (the doll picture; game code TheWorldTree_RiskPanel /
  DuoTasking_*, RISK_TOY packets; no gold anywhere in it). "Adventure Type": Primary has one
  free game a day, otherwise games cost Adventure Tickets (Primary 1, Advanced 9, Top 25), which
  drop while comprehending. The board is Deal or No Deal: 26 dolls hiding the 26 prizes on the
  sides (Primary 1..8,000,000 silver, mean ~1.18M); pick a doll, "Confirm", open 6/5/4/3/2/1/1/1/
  1/1 dolls a round, after each round Sakura offers silver for your doll (Accept / Not accept).
  Played by hand 2026-10-21 23:50 to map it: offers ran 4-36% of the average left, the last one
  above it (accepted: +1,810).
Never: Rain / Water (gold only), Buy (the EXP/drop buffs, gold).
Buttons are clicked by their OCR'd label only, and never with Gold/Coupon/Buy/Spend beside them.
Tested live 2026-10-21 with a 3-minute window: Start, held, Stop -> Rewards -> Confirm (385 EXP,
3 energy for 3:13), town; then the scene opened outside the window was left cleanly.
"""
import datetime as dt
import json
import os
import re
import time

import ocr
import ui
import vision
from bot import SERVER_TZ, server_day

NAME = "yggdrasil"
EVERY = 60

WINDOW = ("03:00", "04:00")              # US Eastern: no event overlaps it
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "yggdrasil_state.json")
TRAIL = os.path.join(HERE, "logs", "yggdrasil")

TITLE_BOX = (540, 8, 720, 66)            # "Yggdrasil", or "Settle rewards" over it
SCREEN = (0, 40, 1259, 650)
BOTTOM = (560, 555, 710, 600)            # Start / Stop
POPUP = (380, 150, 900, 560)             # Rewards (632,385), Confirm (625,532)
LIST = (790, 448, 860, 475)
MAIN_SCENE = (940, 555, 1070, 600)       # "Main Scene" (1005,575): back to town
CHESTS = [(866, 232 + 63 * k) for k in range(4)]   # Lv.10 / 20 / 30 / 40 Rewards, unscrolled
NEUTRAL = (1250, 645)
NEVER = ("gold", "coupon", "buy", "spend", "recharge")

# Doll adventure (the doll picture right of the tree; mapped 2026-10-21 by playing the free one)
DOLL_PIC = (1125, 410)
TYPES_X = (927, 197)                     # the "Adventure Type" panel's X
TYPE_TILES = {"primary": (376, 320), "advanced": (591, 320), "top": (804, 320)}
TYPE_START, BOARD_START, BOARD_CONFIRM = (597, 483), (650, 573), (674, 558)
ACCEPT, NOT_ACCEPT, RESULT_X = (588, 567), (716, 567), (761, 174)
DOLLS = [(546, 88), (638, 88), (730, 88), (494, 158), (590, 158), (686, 158), (782, 158),
         (446, 228), (544, 228), (642, 228), (740, 228), (838, 228),
         (390, 298), (489, 298), (590, 298), (689, 298), (789, 298), (889, 298),
         (338, 372), (425, 372), (511, 372), (597, 372), (684, 372), (770, 372), (856, 372), (942, 372)]
CELLS = [(189, round(79 + 29.6 * i)) for i in range(13)] + [(1074, round(80 + 29.0 * i)) for i in range(13)]
# the board's 26 prizes, ascending (game config 90800018/19/20), keyed by the top prize's digits
PRIZES = {7: [1, 10, 50, 100, 250, 500, 750, 1000, 2500, 5000, 7500, 10000, 25000, 50000, 75000, 100000,
              250000, 500000, 750000, 1000000, 2000000, 3000000, 4000000, 5000000, 6000000, 8000000],
          8: [10, 100, 500, 1000, 2500, 5000, 7500, 10000, 25000, 50000, 75000, 100000, 250000, 500000,
              750000, 1000000, 2500000, 5000000, 7500000, 10000000, 20000000, 30000000, 40000000,
              50000000, 60000000, 80000000],
          9: [30, 300, 1500, 3000, 7500, 15000, 22500, 30000, 75000, 150000, 225000, 300000, 750000,
              1500000, 2250000, 3000000, 7500000, 15000000, 22500000, 30000000, 60000000, 90000000,
              120000000, 150000000, 180000000, 240000000]}


def in_window(now=None):
    t = (now or dt.datetime.now(SERVER_TZ)).time()
    return dt.time.fromisoformat(WINDOW[0]) <= t < dt.time.fromisoformat(WINDOW[1])


def urgent():
    """bot.py runs this module before any other while its hour is open and not done."""
    return in_window() and not load()["done"]


def ready(bot):
    """During its hour: only while not done today (avoid 60s spam wakeups). Outside its hour: only
    when the server's world-tree info (DB-backed across reloads) shows a comprehension still going."""
    if in_window():
        return not load().get("done")
    import state
    w = state.latest("S2C_World_Tree_Get_Info")
    if w is None:
        return False
    return bool(w.get("state") or w.get("begin"))


def load():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "done": False, "starts": 0, "exp": 0, "energy": 0, "tickets": 0}
    return st


def save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


def in_scene(img):
    t = ocr.read(img, TITLE_BOX).lower()       # the settlement window and the doll board cover it
    return "yggdrasil" in t or "settle rewards" in t or "doll adventure" in t


def look(bot):
    """(kind, OCR groups, image). kind: "settle" (Settle rewards window), "finished" (the
    Comprehension finished popup), "list", "board" (the Doll Adventure board), "types" (its
    Adventure Type panel), "running" (Stop), "idle" (Start), "town" or None."""
    bot.g.move(*NEUTRAL)
    time.sleep(0.6)
    img = bot.shot()
    if vision.find(img, "disconnected", 0.85):
        return "disconnected", [], img
    if ui.in_town(img):
        return "town", [], img
    title = ocr.read(img, TITLE_BOX).lower()
    if not ("yggdrasil" in title or "settle rewards" in title or "doll adventure" in title):
        return None, [], img
    g = [(t.strip(), (x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in ocr.groups(img, SCREEN)]
    text = " ".join(t.lower() for t, x, y in g if not (x < 395 and y > 430))
    if "wrong server static data" in text:
        return "alert", g, img
    if "settle rewards" in text:
        return "settle", g, img
    if "comprehension finished" in text:
        return "finished", g, img
    if "list of drops" in text:
        return "list", g, img
    if "adventure type" in text:
        return "types", g, img
    if ("doll adventure" in title
            or "silver owned" in text or "selected doll" in text or "congratulations" in text
            or "choose a doll" in text or "sakura will use" in text or "confirm to quit" in text):
        return "board", g, img
    for t, x, y in g:
        if BOTTOM[0] <= x <= BOTTOM[2] and BOTTOM[1] <= y <= BOTTOM[3]:
            if t.lower() == "stop":
                return "running", g, img
            if t.lower() == "start":
                return "idle", g, img
    return None, g, img


def _press(bot, g, img, label, box):
    """Click the full-screen OCR group reading `label` inside `box` (small crops don't read the
    button font), unless a forbidden word sits around it."""
    for t, x, y in g:
        if t.lower().rstrip(".!,") == label.lower() and box[0] <= x <= box[2] and box[1] <= y <= box[3]:
            near = ocr.read(img, (max(0, x - 150), max(0, y - 40), min(1259, x + 150), min(650, y + 40))).lower()
            if any(w in near for w in NEVER):
                _trail(img, f"refused-{label}")
                return False
            bot.g.click(x, y)
            time.sleep(2.5)
            return True
    return False


def _settled(g, st):
    """Totals from S2C_World_Tree_Get_Calcu_Info when available, else OCR of 'Settle rewards'."""
    try:
        import statehook
        c = statehook.latest("S2C_World_Tree_Get_Calcu_Info", since=time.time() - 30)
        if c and any(c.get(k) is not None for k in ("exp", "energy", "tickets")):
            got = []
            for key in ("exp", "energy", "tickets"):
                val = int(c.get(key) or 0)
                st[key] = st.get(key, 0) + val
                if val or key in ("exp", "energy"):
                    got.append(f"{key} {val}")
            return ", ".join(got)
    except Exception:
        pass
    text = " ".join(t for t, _, _ in g)
    got = []
    for key, pat in (("exp", r"Total Exp obtained\D*(\d+)"), ("energy", r"Energy obtained\D*(\d+)"),
                     ("tickets", r"Tickets obtained\D*(\d+)")):
        m = re.search(pat, text, re.I)
        if m:
            st[key] += int(m.group(1))
            got.append(f"{key} {m.group(1)}")
    return ", ".join(got) or "totals unread"


def finish(bot, st, log):
    """Stop (if comprehending), Rewards, Confirm. True once the scene is idle (Start showing)."""
    for _ in range(6):
        kind, g, img = look(bot)
        if kind in ("idle", "town"):
            return True
        if kind == "disconnected":
            log.append("disconnected")
            return False
        if kind == "running":
            ok = _press(bot, g, img, "Stop", BOTTOM)
        elif kind == "finished":
            ok = _press(bot, g, img, "Rewards", POPUP)
            if not ok and "comprehension" in ocr.read(img, (500, 250, 760, 285)).lower():
                try:
                    bot.g.move(5, 5)
                    time.sleep(0.15)
                    bot.g.move(*NEUTRAL)
                    time.sleep(0.2)
                except Exception:
                    pass
                fresh = bot.shot()
                fresh_hit = ui.find_text(fresh, (560, 365, 700, 405), "Rewards")
                if fresh_hit:
                    bot.g.click(*fresh_hit)
                    time.sleep(2.5)
                    ok = True
                elif "comprehension" in ocr.read(fresh, (500, 250, 760, 285)).lower() and not any(
                        w in ocr.read(fresh, (380, 150, 900, 560)).lower() for w in NEVER):
                    bot.g.click(632, 385)
                    time.sleep(2.5)
                    ok = True
        elif kind == "alert":
            _trail(img, "alert")
            ok = _press(bot, g, img, "confirm", POPUP)
            if not ok:
                hit = ui.find_text(img, (520, 350, 760, 440), "confirm")
                if hit:
                    bot.g.click(*hit)
                    time.sleep(1.5)
                    ok = True
        elif kind == "settle":
            _trail(img, "settle")
            log.append(_settled(g, st))
            save(st)
            ok = _press(bot, g, img, "Confirm", POPUP)
        elif kind == "list":
            ok = _close_list(bot, img)
        elif kind in ("board", "types"):
            ok = dolls(bot, st, log)              # a game left half-played: finish it (free)
        else:
            ok = False
            time.sleep(3)
        if not ok:
            time.sleep(2)
    _trail(bot.shot(), "finish-stuck")
    log.append("couldn't settle")
    return False


def _close_list(bot, img):
    outs = [o for o in ui.ways_out(img) if not (o[0] > 1200 and o[1] < 50)]   # not the scene's X
    if not outs:
        return False
    bot.g.click(outs[0][0], outs[0][1])
    time.sleep(1.5)
    return True


def tree_level(g):
    for t, _, _ in g:
        m = re.search(r"yggdra\w*\W*l[vy]\W*(\d+)", t, re.I)
        if m:
            return int(m.group(1))
    return None


def gifts(bot, g, img, log):
    """Click the gift chests the tree has reached (Lv.10, 20, ...): free, one each."""
    level = tree_level(g)
    if not level or level < 10:
        return
    if not _press(bot, g, img, "List", LIST) or look(bot)[0] != "list":
        return
    for x, y in CHESTS[:level // 10]:
        bot.g.click(x, y)
        time.sleep(2)
        _trail(bot.shot(), f"gift-{y}")
    log.append(f"gift chests tried up to Lv.{min(level // 10, len(CHESTS)) * 10}")
    kind, g, img = look(bot)
    if kind == "list":
        _close_list(bot, img)


def _num(g, box):
    """Digits of the OCR group inside `box` ("3,22 77" -> 32277), or None."""
    for t, x, y in g:
        if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
            d = re.sub(r"\D", "", t.replace("O", "0").replace("o", "0"))
            if d:
                return int(d)
    return None


def _board(img, g):
    """(prizes still on the board, dolls still standing) of the Doll Adventure board. An opened
    prize's cell goes dark (V <= 57 against >= 67 on 2026-10-21 shots); a taken doll leaves sky."""
    import numpy as np
    a = np.asarray(img.convert("HSV")).astype(int)
    top = [t for t, x, y in g if abs(x - 1074) < 40 and abs(y - 428) < 12]
    prizes = PRIZES.get(len(re.sub(r"\W", "", top[0])) if top else 7, PRIZES[7])
    left = [v for v, (x, y) in zip(prizes, CELLS) if a[y - 9:y + 9, x - 34:x + 34, 2].mean() > 62]
    standing = [i for i, (x, y) in enumerate(DOLLS)
                if ((a[y - 10:y + 10, x - 10:x + 10, 1] > 120) & (a[y - 10:y + 10, x - 10:x + 10, 2] < 170)).mean() > 0.25]
    return left, standing


def dolls(bot, st, log, games=4):
    """Doll adventure (Deal or No Deal with 26 dolls): the daily free Primary game, then any
    Adventure Tickets (Top 25 a game, Advanced 9, Primary 1; ~1.2-1.4M silver a ticket on
    average). Pick doll 1, open the dolls a round asks for, and take Sakura's offer only when it
    is at least the average of the prizes left (her early offers are far below it). Ends on the
    idle scene; True if it got there.
    The free games and tickets come from the server when it has sent them (S2C_RISK_TOY_GET_USER_INFO:
    tickets, games played today per type, free = 90800004's [1, 0, 0] less those; it answers the
    doll click and stays valid for the day): nothing left today = the doll isn't even clicked."""
    import statehook
    toy = statehook.latest("S2C_RISK_TOY_GET_USER_INFO", since=statehook.day_start())
    if toy and "tickets" in toy and not toy["progress"] and not any(toy["free"]) and toy["tickets"] < 1:
        st["doll_done"] = True
        save(st)
    played, tries, starts, clicked = 0, 0, 0, time.time()
    deadline = time.time() + 480
    last_sig, same_sig = None, 0
    for _ in range(150):
        if time.time() > deadline:
            break
        kind, g, img = look(bot)
        title = ocr.read(img, TITLE_BOX).lower()
        text = " ".join(t.lower() for t, x, y in g if not (x < 395 and y > 430))
        sig = (kind, text[:120], len(text))
        if sig == last_sig and kind not in ("idle",):
            same_sig += 1
            if same_sig >= 6:
                break
        else:
            last_sig, same_sig = sig, 0
        if kind == "idle":
            if tries or st.get("doll_done"):
                return True
            tries += 1
            clicked = time.time()
            bot.g.click(*DOLL_PIC)                 # asks for the adventure state; opens a panel
            time.sleep(3)
        elif kind == "types":
            toy = statehook.latest("S2C_RISK_TOY_GET_USER_INFO", since=clicked - 1)
            free = _num(g, (300, 380, 430, 400))   # Primary's "Today's free chance N"
            # "Adventure Ticket N": only digits after "...cket" (0 read as "a'4dventure Ttcket()")
            own = [re.search(r"cket\W*(\d+)", t.replace("O", "0")) for t, x, y in g if 500 < x < 660 and 437 < y < 457]
            tickets = int(own[0].group(1)) if own and own[0] else 0
            if toy and "tickets" in toy:           # the server's numbers over the OCR'd labels
                free, tickets = toy["free"][0], toy["tickets"]
            mode = ("primary" if free else "top" if tickets >= 25 else "advanced" if tickets >= 9
                    else "primary" if tickets >= 1 else None)
            if mode is None or played >= games or starts >= games + 2:
                st["doll_done"] = True
                save(st)
                bot.g.click(*TYPES_X)
                time.sleep(2)
                continue
            bot.g.click(*TYPE_TILES[mode])
            time.sleep(1)
            starts += 1                            # (a Start the server refuses leaves this panel up)
            if not _press(bot, g, img, "Start Adventure", (520, 465, 680, 500)):
                bot.g.click(*TYPES_X)
                st["doll_done"] = True
                save(st)
            log.append(f"doll adventure: {mode} ({'free' if mode == 'primary' and free else f'{tickets} tickets'})")
        elif kind == "board":
            if "congratulations" in text and ("doll adventure" in title or "silver owned" in text or "selected doll" in text):
                won = _num(g, (480, 260, 700, 290))
                _trail(img, "doll-result")
                log.append(f"doll adventure: +{won} silver")
                st["doll_silver"] = st.get("doll_silver", 0) + (won or 0)
                save(st)
                played += 1
                bot.g.click(*RESULT_X)
                time.sleep(2)
            elif "sakura will use" in text:
                offer = _num(g, (600, 505, 790, 540))
                left, _ = _board(img, g)
                ev = sum(left) / len(left) if left else 0
                take = offer is not None and left and offer >= ev
                bot.g.click(*(ACCEPT if take else NOT_ACCEPT))
                time.sleep(2.5)
            elif "confirm to quit" in text:
                if not _press(bot, g, img, "Confirm", (600, 540, 750, 575)):
                    bot.g.click(*BOARD_CONFIRM)
                time.sleep(1)
            elif "choose a doll" in text or "quit again" in text:
                _, standing = _board(img, g)
                if not standing:
                    time.sleep(2)
                    continue
                bot.g.click(*DOLLS[standing[0]])
                time.sleep(2.2)
            elif "start adventure" in text or ("chance to win" in text and "silvers" not in text):
                if not _press(bot, g, img, "Start Adventure", (560, 555, 740, 590)):
                    bot.g.click(*BOARD_START)
                    time.sleep(2.5)
            else:
                time.sleep(2)
        else:
            time.sleep(2)
    _trail(bot.shot(), "dolls-stuck")
    log.append("doll adventure: stuck")
    return False


def leave(bot, st, log):
    """Settle, then out through "Main Scene" (the X calls the same CloseThisPanel; both refuse
    until the comprehension is settled). On disconnect, reload directly instead of ui.to_town()."""
    ok = finish(bot, st, log)
    if "disconnected" in log:
        from modules import health
        rok = health.reload_game(bot)
        log.append(f"reloaded ({'ok' if rok else 'failed'})")
        return rok
    kind, g, img = look(bot)
    if kind == "disconnected":
        log.append("disconnected")
        from modules import health
        rok = health.reload_game(bot)
        log.append(f"reloaded ({'ok' if rok else 'failed'})")
        return rok
    if kind == "idle":
        _press(bot, g, img, "Main Scene", MAIN_SCENE)
    ui.to_town(bot)
    return ok


def run(bot):
    img = bot.shot()
    st = load()
    if not in_window():
        if ui.in_town(img) or not in_scene(img):
            return "not Yggdrasil time"
        log = []                                  # left in the scene: settle and leave
        leave(bot, st, log)
        return "; ".join(["left Yggdrasil"] + log)
    if st["done"]:
        return "done today"
    import direct
    import statehook
    t0 = time.time()
    throttled = False

    def _restore():
        nonlocal throttled
        if throttled:
            throttled = False
            try:
                direct.call("__nwSetFps", 15)
                if direct.available("__nwSetQuality"):
                    direct.call("__nwSetQuality", "medium")
            except Exception:
                pass

    log, last, since, gifted, reloads = [], None, time.time(), False, 0
    try:
        while in_window():
            kind, g, img = look(bot)
            last_look = time.time()
            if kind != last:
                _trail(img, kind or "other")
                last, since = kind, time.time()
            if kind == "disconnected":
                _restore()
                if reloads < 2:
                    reloads += 1
                    from modules import health
                    rok = health.reload_game(bot)
                    log.append(f"reconnected ({'ok' if rok else 'failed'})")
                    if rok:
                        last, since = None, time.time()
                        continue
                log.append("disconnected")
                break
            elif kind == "town":
                if not ui.open_function(bot, "Yggdrasil"):
                    log.append("Yggdrasil not found")
                    break
                time.sleep(3)
            elif kind == "idle":
                if not gifted:
                    gifts(bot, g, img, log)
                    gifted = True
                    continue
                now_srv = dt.datetime.now(SERVER_TZ)
                end = dt.datetime.combine(now_srv.date(), dt.time.fromisoformat(WINDOW[1]), tzinfo=SERVER_TZ)
                if (end - now_srv).total_seconds() < 120:
                    break                             # too little time left for another round
                if _press(bot, g, img, "Start", BOTTOM):
                    st["starts"] += 1
                    save(st)
            elif kind == "running":
                if not throttled and direct.available("__nwSetFps"):
                    try:
                        direct.call("__nwSetFps", 5)
                        throttled = True
                        if direct.available("__nwSetQuality"):
                            direct.call("__nwSetQuality", "low")
                    except Exception:
                        pass
                while in_window():
                    time.sleep(20)
                    if statehook.latest("S2C_World_Tree_Get_Calcu_Info", since=last_look) is not None or time.time() - last_look >= 600:
                        break
                _restore()
            elif kind == "alert":
                _restore()
                _trail(img, "alert")
                if not _press(bot, g, img, "confirm", POPUP):
                    hit = ui.find_text(img, (520, 350, 760, 440), "confirm")
                    if hit:
                        bot.g.click(*hit)
                        time.sleep(1.5)
            elif kind in ("finished", "settle", "list"):
                _restore()
                finish(bot, st, log)                  # (a comprehension can also end at its limit)
            else:
                if vision.find(img, "play_btn", 0.85) or vision.find(img, "disconnected", 0.85) or ui._flash_splash(img):
                    ui.to_town(bot)                   # a reload: PLAY, then the game restores the scene
                    continue
                if time.time() - since > 120:
                    log.append("stuck on an unknown screen")
                    break
                time.sleep(3)
    finally:
        _restore()
    ran_dolls = False
    if finish(bot, st, log) and look(bot)[0] == "idle":
        ran_dolls = bool(dolls(bot, st, log))     # the free doll game (and any tickets), after the hour
    ok = leave(bot, st, log)
    st["done"] = bool(ok and st["starts"] > 0 and (not in_window() or st.get("doll_done") or ran_dolls))
    save(st)
    return f"{st['starts']} comprehension(s); " + "; ".join(log)


IDLE_MIN = 10 * 60          # (old fixed session length, kept for callers)
# 11-17 Keshav: "came out of yggdrasil did nothing for 1-2 minutes then went back in, this effectively
# wastes time": a session now lasts until a module has real work (the bot's work() check, server
# state), at most IDLE_MAX, and always ends before the next fixed-time window
IDLE_MAX = 2 * 3600
WORK_EVERY = 60             # seconds between work() checks while comprehending
WORK_AFTER = 3 * 60         # no check in a session's first minutes (Start/settle cost ~1 min)


def next_window(now=None):
    """Seconds until the next fixed-time window opens (Tournament, the timed events, Yggdrasil's
    own hour), skipping wrong-clan beasts, already-joined events, and done windows today."""
    from modules import timed, tournament
    now = now or dt.datetime.now(SERVER_TZ)
    day = now.strftime("%Y-%m-%d")
    da = timed._da_status()
    own = timed._own_beast()
    ygg_done = bool(load().get("done"))
    tt_left = tournament._left()
    cands = []
    for s, e in tournament.WINDOWS:
        skip = (tt_left == 0) or (
            dt.time.fromisoformat(s) <= now.time() <= dt.time.fromisoformat(e)
            and not tournament.ready(None)
        )
        cands.append((s, skip))
    for name, _y, s, _e in timed.EVENTS:
        tid = timed.TYPE_IDS.get(name)
        if tid in (5, 6, 7) and own is not None and tid != own:
            continue
        skip = (timed._joined.get(name) == day) or (
            da.get(tid) == 3 and dt.time.fromisoformat(s) <= now.time()
        )
        cands.append((s, skip))
    cands.append((WINDOW[0], ygg_done))
    best = 24 * 3600
    for s, skip_today in cands:
        t = dt.datetime.combine(now.date(), dt.time.fromisoformat(s), tzinfo=SERVER_TZ)
        if t <= now or skip_today:
            t += dt.timedelta(days=1)
        best = min(best, (t - now).total_seconds())
    return best


def idle(bot, work=None, tick_direct=None):
    """Keshav 10-26: "either it should be fighting trials/stages or go afk in the yggdrasil". The
    bot calls this when no module has had anything to do for a while: comprehend (free: Start,
    then Stop, Rewards, Confirm; EXP, energy and Adventure Tickets) for IDLE_MIN, ended early
    before the next fixed-time window, then settle and back to town. Never Rain/Water/Buy.
    Drops Flash to 5 fps / LOW quality while comprehending (restored on exit) and avoids redundant
    15 s full-screen WinRT OCR while the server confirms comprehension is running. Zero-UI direct
    modules run via tick_direct() inside the loop without exiting Yggdrasil."""
    import direct
    import statehook
    seconds = min(IDLE_MAX if work else IDLE_MIN, next_window() - 90)
    if seconds < 180:
        return None
    t0 = checked = last_look = time.time()
    st, log, end, started, last, since = load(), [], time.time() + seconds, False, None, time.time()
    throttled = False

    def _restore():
        nonlocal throttled
        if throttled:
            throttled = False
            try:
                direct.call("__nwSetFps", 15)
                if direct.available("__nwSetQuality"):
                    direct.call("__nwSetQuality", "medium")
            except Exception:
                pass

    disconnected = False
    cleared_unknown = False
    try:
        while time.time() < end:
            kind, g, img = look(bot)
            last_look = time.time()
            if kind != last:
                last, since = kind, time.time()
                cleared_unknown = False
            if kind == "disconnected":
                log.append("disconnected")
                disconnected = True
                break
            elif kind == "town":
                if started:
                    break
                if not ui.open_function(bot, "Yggdrasil"):
                    log.append("Yggdrasil not found")
                    break
                time.sleep(3)
            elif kind == "idle":
                if started or end - time.time() < 120:
                    break
                if _press(bot, g, img, "Start", BOTTOM):
                    started = True
                    st["starts"] += 1
                    save(st)
            elif kind == "running":
                started = True
                if not throttled and direct.available("__nwSetFps"):
                    try:
                        direct.call("__nwSetFps", 5)
                        throttled = True
                        if direct.available("__nwSetQuality"):
                            direct.call("__nwSetQuality", "low")
                    except Exception:
                        pass
                exit_all = False
                while time.time() < end:
                    time.sleep(min(15, max(1, end - time.time())))
                    if time.time() - checked >= WORK_EVERY:
                        checked = time.time()
                        if tick_direct:
                            try:
                                tick_direct()
                            except Exception:
                                pass
                        if work and time.time() - t0 > WORK_AFTER:
                            waiting = work()
                            if waiting:
                                log.append(f"left for {waiting}")
                                exit_all = True
                                break
                    if statehook.latest("S2C_World_Tree_Get_Calcu_Info", since=last_look) is not None or time.time() - last_look >= 600:
                        break
                _restore()
                if exit_all:
                    break
            elif kind == "alert":
                _restore()
                _trail(img, "alert")
                if not _press(bot, g, img, "confirm", POPUP):
                    hit = ui.find_text(img, (520, 350, 760, 440), "confirm")
                    if hit:
                        bot.g.click(*hit)
                        time.sleep(1.5)
            elif kind in ("finished", "settle", "list"):
                _restore()
                finish(bot, st, log)
            else:
                if not started and not cleared_unknown and time.time() - since >= 6:
                    cleared_unknown = True
                    ui.to_town(bot)
                    continue
                if time.time() - since > 60:
                    log.append("unknown screen")
                    break
                time.sleep(3)
    finally:
        _restore()
    if disconnected:
        from modules import health
        ok = health.reload_game(bot)
        log.append(f"reloaded ({'ok' if ok else 'failed'})")
    else:
        after_win = dt.datetime.now(SERVER_TZ).time() >= dt.time.fromisoformat(WINDOW[1])
        if (after_win and not st.get("doll_done") and st.get("doll_tries", 0) < 2
                and next_window() > 600):
            if finish(bot, st, log) and look(bot)[0] == "idle":
                st["doll_tries"] = st.get("doll_tries", 0) + 1
                save(st)
                dolls(bot, st, log)
        leave(bot, st, log)
    return f"idle in Yggdrasil {(time.time() - t0) / 60:.0f} min ({'comprehended' if started else 'no start'})" +         ("; " + "; ".join(log) if log else "")
