"""Soul Janken in the Bar: the soul colour the ninja plan needs next (ninjagoals.soul_need():
Purple for Nine-Tail Naruto, Blue for Gossip Neji, docs/ninjas.md), else Golden.

Path: Upgrade -> Become Stronger -> Bar Recruitment, then the tavern page with that button:
GoldSoul Janken on the 90-level tavern (300K silver a game; 180K back if round 1 is lost),
PurpleSoul (150K) and BlueSoul (100K) Janken on the 50-level tavern (10-22 22:58: three
left-arrow pages from the 90 one; the lower pages have them too). Each colour is played on the page
where its game is the normal-wine one (no VIP): Blue on the 50-level page, Purple on the 70-level page,
Golden on the 80-level page (PAGE_OF), while a ninja goal still lacks that colour, then Golden.
The soul counts before and after come from the server (wallet). Buttons are found by template.
The opponent is recognised from their portrait (data/janken_refs/<name>.jpg), and the
throw with the best expected result against that opponent's logged throws is played
(Laplace-smoothed; rock when there's no history). Every throw is appended to
data/janken.csv, so the choices sharpen over time.
Never: WIN (gold), AutoWin / AutoJanken (VIP), Raging Janken (paid).
"""
import csv
import os
import time

import cv2
import numpy as np
from PIL import Image

import ocr
import ui
import vision

NAME = "janken"
DAILY = True
GAMES_PER_DAY = 10
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(HERE, "data", "janken.csv")
REFS = os.path.join(HERE, "data", "janken_refs")

THROWS = {"rock": (476, 504), "scissors": (584, 504), "paper": (692, 504)}
BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
GOLDSOUL = (957, 455)
TAVERN_LEFT, TAVERN_RIGHT = (272, 240), (1000, 240)
TITLE = (590, 12, 670, 40)
BUTTON_TPL = {"gold_soul": "goldsoul_btn", "purple_soul": "purplesoul_btn", "blue_soul": "bluesoul_btn"}
GAMES = {"gold_soul": GAMES_PER_DAY, "purple_soul": 30, "blue_soul": 20}   # 300K / 150K / 100K a game
OPPONENT_BOX = (930, 230, 1120, 470)
UPGRADE = (40, 200)
BECOME_STRONGER_TAB = (356, 214)
BAR_RECRUITMENT = (851, 357)
CAROUSEL_LEFT = (308, 357)


def _gray(img):
    return cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2GRAY)


def identify(portrait):
    best, name = 0.0, None
    if not os.path.isdir(REFS):
        return None
    g = _gray(portrait)
    for f in os.listdir(REFS):
        ref = _gray(Image.open(os.path.join(REFS, f)))
        if ref.shape != g.shape:
            ref = cv2.resize(ref, (g.shape[1], g.shape[0]))
        s = float(cv2.matchTemplate(g, ref, cv2.TM_CCOEFF_NORMED)[0][0])
        if s > best:
            best, name = s, f.rsplit(".", 1)[0]
    return name if best >= 0.8 else None


def history(opponent):
    """Laplace-smoothed counts of the opponent's logged throws; with fewer than 5 of them, every
    opponent's (10-28: opponents unrecognised, no history, so rock every time while they threw paper
    93 / scissors 53 / rock 38 of 184: rock was the worst throw)."""
    counts, every = {t: 1.0 for t in THROWS}, {t: 1.0 for t in THROWS}
    if os.path.exists(LOG):
        for r in csv.DictReader(open(LOG, encoding="utf-8")):
            if r.get("foe_threw") in counts:
                every[r["foe_threw"]] += 1
                if opponent and r.get("opponent") == opponent:
                    counts[r["foe_threw"]] += 1
    return counts if sum(counts.values()) >= 3 + 5 else every


def choose(opponent):
    c = history(opponent)
    total = sum(c.values())
    p = {t: c[t] / total for t in c}
    # expected value of each throw: +1 win, -1 loss
    ev = {m: p[BEATS[m]] - p[[k for k, v in BEATS.items() if v == m][0]] for m in THROWS}
    return max(sorted(ev), key=lambda m: (ev[m], m == "rock"))


def _result(frames):
    for f in frames:
        for b in ("win", "lose", "draw"):
            if vision.find(f, f"janken_{b}", 0.75):
                return b
    return ""


def _record(bot, secs, click):
    x, y, w, h, dpr = bot.g.frame()
    out = []
    for img, meta in bot.g.s.screencast(secs, lambda: bot.g.click(*click)):
        k = img.width / meta["deviceWidth"]
        im = img.crop(tuple(round(v * k) for v in (x, y, x + w, y + h))).resize((1259, 650))
        im.info["dpr"] = round(dpr * 100)
        out.append(im)
    return out


def _at_table(bot, wait=0):
    end = time.time() + wait
    while True:
        if vision.find(bot.shot(), "janken_rock", 0.85):
            return True
        if time.time() >= end:
            return False
        time.sleep(1)


def open_bar(bot):
    if not ui.to_town(bot):
        return False
    bot.g.click(*UPGRADE)
    time.sleep(2)
    bot.g.click(*BECOME_STRONGER_TAB)
    time.sleep(1.5)
    for _ in range(2):            # the card carousel keeps its page: back to the first (10-22 22:51
        bot.g.click(*CAROUSEL_LEFT)  # it showed S-Ninja Recruitment / Inlay Jade, Bar was off-page)
        time.sleep(0.6)
    bot.g.click(*BAR_RECRUITMENT)
    time.sleep(4)
    img = bot.shot()                 # the Bar keeps its tavern page: any page with the title counts
    return bool(vision.find(img, "goldsoul_btn", 0.8)) or "bar" in ocr.read(img, TITLE).lower()         or _at_table(bot)


PAGE_OF = {"blue_soul": 2, "purple_soul": 3, "gold_soul": 4}   # tavern pages: 1 = Lv.20, 2 = Lv.50, 3 = Lv.70 ...
PAGE_TPL = {("purple_soul", 3): "purplesoul70_btn"}   # the 70-level page draws its Purple button differently
# Each page has one normal-wine game (no VIP) and one that needs VIP1, per the buttons' tooltips
# (10-28): the 50-level page's Blue (100K; its Purple needs VIP1), the 70-level page's Purple (150K,
# "normal wine"; its Gold needs VIP1: why Golden "couldn't start" before), the 80/90-level pages' Gold
# (300K). Keshav 10-28: "janken has multiple screens each one is best for some of them". A game is three
# rounds against three ninjas of that colour shown at the top; each round won pays that ninja's souls
# (game data TTavernWarrior: 70-level Purple Darui 6 / Hanzou 10 / Danzo 4; 80-level Gold avg 4.5,
# 90-level 4.25).


def _goto_page(bot, page):
    """The tavern page by position: all the way left (page 1, the Lv.20 tavern), then right."""
    for _ in range(9):
        bot.g.click(*TAVERN_LEFT)
        time.sleep(0.5)
    for _ in range(page - 1):
        bot.g.click(*TAVERN_RIGHT)
        time.sleep(0.8)
    time.sleep(0.6)


def _soul_button(bot, soul):
    """Page the tavern until the `soul` janken button shows (templates goldsoul_btn /
    purplesoul_btn / bluesoul_btn; GoldSoul sits elsewhere on the 70-level page); its centre."""
    arrow = TAVERN_RIGHT if soul == "gold_soul" else TAVERN_LEFT
    for _ in range(6):
        hit = vision.find(bot.shot(), BUTTON_TPL[soul], 0.8)
        if hit:
            return int(hit[0]), int(hit[1])
        bot.g.click(*arrow)
        time.sleep(1.2)
    return None


def _souls_today():
    """The janken colours to play today: Purple and Blue while a ninja goal still lacks them (the most
    complete goal's colour first), or while a free hero slot can recruit an F2P Ninja Bond ninja
    (e.g. Rock Lee 200 Purple Souls -> Team 3 +672 Support Speed) after Six Paths Pain's 2,160 Gold
    Souls are covered, then Golden."""
    import ninjagoals, statehook
    order = []
    first = ninjagoals.soul_need()
    if first:
        order.append(first)
    for _g, parts, _ in ninjagoals.status() or []:
        for k, (n, need) in parts.items():
            if k in ("purple_soul", "blue_soul") and n < need and k not in order:
                order.append(k)
    w = statehook.wallet() or {}
    if ((w.get("gold_soul") or 0) >= 2160 and (w.get("silver") or 0) >= 100_000_000
            and "purple_soul" not in order):
        try:
            import state
            from modules import ninjabond
            info = state.latest("SC_NinjaRelation_Get_Hero_Ret")
            owned = ninjabond._ever_recruited(info)
            roster = statehook.roster() or []
            if len(roster) < ninjabond._max_heroes(w):
                need_p = any(key == "purple_soul" and hid not in owned and (w.get("purple_soul") or 0) < cost
                             for _wid, hid, _nm, key, cost, _note in ninjabond.RECRUIT_TARGETS)
                if need_p:
                    order.append("purple_soul")
        except Exception:
            pass
    # once Golden is the goal's own colour it is already first: listing it twice played its page a
    # second time and logged "gold soul janken button not found" every run (11-09)
    return order + [s for s in ["gold_soul"] if s not in order]


def _play(bot, button, games, w, f):
    played, wins, why = 0, 0, ""
    for _ in range(games):
        if not _at_table(bot):
            bot.g.click(*button)
            if not _at_table(bot, wait=10):
                why = "couldn't start a game"
                break
        gid = time.strftime("%m%d-%H%M%S")
        played += 1
        for n in range(1, 10):
            img = bot.shot()
            if not vision.find(img, "janken_rock", 0.85):
                break
            opp = identify(img.crop(OPPONENT_BOX))
            mine = choose(opp)
            res = _result(_record(bot, 6, THROWS[mine]))
            foe = mine if res == "draw" else BEATS[mine] if res == "win" else                 [k for k, v in BEATS.items() if v == mine][0] if res == "lose" else ""
            wins += res == "win"
            w.writerow([gid, n, opp or "", "", mine, res, foe])
            f.flush()
            time.sleep(1.5)
    return played, wins, why


GRADE_OF = {"blue_soul": 30130002, "purple_soul": 30130003, "gold_soul": 30130004}


def _gold_games():
    """20 games/day while closing the 114-soul gap to Kisame (+12,600 HP bond), else GAMES_PER_DAY."""
    import statehook
    w = statehook.wallet() or {}
    if (w.get("gold_soul") or 0) < 3160 and (w.get("silver") or 0) >= 460_000_000:
        return 20
    return GAMES_PER_DAY


def _run_direct(bot, games=None):
    """Direct Soul Janken (silver-only mode=0, normal throw=0; RPS is cosmetic client-side)."""
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not (direct.available("__nwTavernMoraStart") and direct.available("__nwTavernMoraThrow")):
        return None
    log, opened = [], False
    try:
        for soul in _souls_today():
            gid = GRADE_OF.get(soul)
            if not gid:
                continue
            target = games or (_gold_games() if soul == "gold_soul" else GAMES[soul])
            before_soul = (statehook.wallet() or {}).get(soul)
            played = wins = 0
            why = ""
            for _ in range(target):
                sil_now = (statehook.wallet() or {}).get("silver") or 0
                if sil_now < 400_000 or (soul == "gold_soul" and target > GAMES_PER_DAY and sil_now < 460_000_000):
                    why = f"silver floor ({sil_now:,})"
                    break
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwTavernMoraStart", gid)
                if rc == 4 and not opened:
                    if not open_bar(bot):
                        return "bar not found"
                    opened = True
                    t = time.time()
                    rc = direct.call("__nwTavernMoraStart", gid)
                r = statehook.wait_for("SC_TavernMoraRet", t, timeout=5) if rc == 0 else None
                statehook.wait_for("SC_Account_CharBaseInfoUpdate", t, timeout=0.6)
                prob = lv100.guard(NAME, before, f"janken {soul} start", silver_max=400_000)
                if prob:
                    return f"STOP: {prob}"
                if rc != 0 or not r or r.get("error"):
                    why = f"start refused ({rc}, {(r or {}).get('error_text') or r})"
                    break
                played += 1
                heroes = r.get("heroes") or []
                for _i in range(len(heroes)):
                    before_t = lv100.money()
                    tt = time.time()
                    rc2 = direct.call("__nwTavernMoraThrow")
                    r2 = statehook.wait_for("SC_TavernNormalMoraRet", tt, timeout=5) if rc2 == 0 else None
                    prob2 = lv100.guard(NAME, before_t, "janken throw", silver_max=0)
                    if prob2:
                        return f"STOP: {prob2}"
                    if rc2 != 0 or not r2 or r2.get("error"):
                        why = f"throw refused ({rc2}, {(r2 or {}).get('error_text') or r2})"
                        break
                    if r2.get("win"):
                        wins += 1
                    else:
                        break
                if why:
                    break
                time.sleep(0.15)
            after_soul = (statehook.wallet() or {}).get(soul)
            gained = f"{soul.replace('_soul', '')} {before_soul} -> {after_soul}" if before_soul is not None and after_soul is not None else ""
            log.append(f"grade {gid} (direct): {played} games, {wins} round wins; {gained}" + (f" ({why})" if why else ""))
        return "; ".join(log)
    finally:
        if opened:
            ui.to_town(bot)


def run(bot, games=None):
    import lv100, statehook
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped; delete it to resume)"
    dres = _run_direct(bot, games=games)
    if dres is not None:
        return dres
    if not open_bar(bot):
        ui.to_town(bot)
        return "bar not found"
    log = []
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["game", "throw_no", "opponent", "opponent_img", "mine", "result", "foe_threw"])
        for soul in _souls_today():
            _goto_page(bot, PAGE_OF[soul])
            img = bot.shot()
            hit = vision.find(img, PAGE_TPL.get((soul, PAGE_OF[soul]), BUTTON_TPL[soul]), 0.85)
            button = (int(hit[0]), int(hit[1])) if hit else None
            if not button:
                log.append(f"{soul.replace('_', ' ')} janken button not found")
                continue
            kinds = (soul,)
            before = {k: (statehook.wallet() or {}).get(k) for k in kinds}
            played, wins, why = _play(bot, button, games or (_gold_games() if soul == "gold_soul" else GAMES[soul]), w, f)
            after = {k: (statehook.wallet() or {}).get(k) for k in kinds}
            gained = ", ".join(f"{k.replace('_soul', '')} {before[k]} -> {after[k]}" for k in kinds
                               if before[k] is not None and after[k] is not None)
            log.append(f"page {PAGE_OF[soul]}: {played} games, {wins} round wins; {gained}"
                       + (f" ({why})" if why else ""))
            if _at_table(bot):
                break                          # a game left open: the next run picks it up
    ui.to_town(bot)
    return "; ".join(log)
