"""Samsara Land (Lv.100; Functions -> "Samsara Land"; docs/lv100-functions.md section 5, mapped live
10-25: shots/lv100p-samsara-*.png, lv100q-samsara-*.png).

The window opens on three areas: "Eternal Path" (ETERNAL) is the Lv.100 realm (Normal / Scary /
Nightmare); the other two are the reincarnation realms (recommended power 37M-445M). One difficulty
a day, chosen by its first fight: the module takes the hardest whose stage-10 recommended power is
within our Battle Points (Normal <= 331,866, Scary <= 994,236, Nightmare <= 2,076,006; the fights are
the main character alone against one boss, so the real wall comes earlier: 10-25 Normal stage 3), presses its
"Challenge" (never "Auto Challenge": Kaguya Power, gold) and then the next stage's Challenge until
stage 10 falls, a fight is lost twice in a row, or the server refuses. Each fight is confirmed by
SC_RebirthRealm_Combat_Ret (the last cleared stage id: 10101-10110 Normal, 102xx Scary, 103xx
Nightmare).
After a full clear: "Wheel of Fate" -> "Spin the Wheel" once (a permanent protagonist attribute,
SC_RebirthRealm_turntable_Ret). Then "Rinne Six Paths" -> "Upgrade" while the Samsara Stones
(14107082) cover the next star (100, 200, ... per star; SC_RebirthRealm_Upgrade_Ret).
Gold and coupons are checked after every press (lv100.guard: data/samsara_stopped).

Difficulty (12-17 rewrite, Keshav: "samsara land is highlighted, work on it"): the recommended power
says nothing here (the main character fights alone). From 11-09 the bot took Scary because Battle
Points passed its 994,236, lost Scary stage 1 every day for 39 days and earned 0 Samsara Stones,
where Normal had paid stages 1-6 (75 stones) a day at 900k. Now `_choose` takes the difficulty whose
last result pays most (stones per stage cleared, plus a Wheel of Fate spin for a full clear, counted
as 100 stones), and tries the next harder one only after the easier is fully cleared and Battle
Points have grown 5% since that harder one last failed (data/samsara_diffs.json). The stages reset
every day and a loss costs nothing, so it fights every day (no 3-day wall wait).
Never: Auto Challenge, any accelerate / Kaguya Power control, the reincarnation realms.
"""
import json
import os
import re
import time

import lv100
import ocr
import progression
import statehook
import ui

NAME = "samsara"
EVERY = 60 * 60
STATE = os.path.join(lv100.HERE, "data", "samsara_state.json")
TITLE = (500, 25, 740, 92)                  # "Samsara Land" (y 44 on the opening screen, 68 inside)
STAGES_TITLE = (540, 152, 720, 184)         # the stage list's own small title (y 168)
STAGE_BUTTON = (438, 433, 528, 461)         # the stage list: Challenge under the left card
CARD_X = (483, 628, 773)                    # the stage list's three boss cards; the next boss can be any
                                            # of them (12-18: stage 9 in the middle, the bot looked only
                                            # left and retried every 3 h with "no Challenge button")
ETERNAL = (425, 443)                        # the Lv.100 realm on the opening screen
CHANCES = (300, 118, 520, 140)              # "Today's Challenge Chances:0/1"
TILES = {1: ("Normal", 426, 331_866), 2: ("Scary", 622, 994_236), 3: ("Nightmare", 822, 2_076_006)}
TILE_BUTTONS = (330, 400, 920, 435)         # the three tiles' Challenge buttons
WHEEL, RINNE = (804, 538), (897, 538)
SPIN = (623, 318)                           # the Wheel of Fate's hub
STONE = 14107082
STAGE_COST = lambda star: 100 * (star + 1)  # Preta Path: 100 for 1 star ... 1,000 for 10 (TRebirth)
DIFFS = os.path.join(lv100.HERE, "data", "samsara_diffs.json")
SPIN_WORTH = 100                            # a Wheel of Fate spin (permanent attribute), in stones
RETRY_GROWTH = 1.05                         # a harder difficulty again once Battle Points grew 5%


def _stones(diff, stages):
    """Samsara Stones for clearing `stages` stages of `diff` (TRebirth_battle: Normal 10..19 per stage,
    Hard 20..29, Nightmare 30..39), plus the spin a full clear gives."""
    return sum(diff * 10 + i for i in range(stages)) + (SPIN_WORTH if stages >= 10 else 0)


def _diffs():
    try:
        with open(DIFFS, encoding="utf-8") as f:
            return {int(k): v for k, v in json.load(f).items()}
    except (OSError, ValueError):
        return {}


def _choose(bp):
    """The difficulty to take today (see the docstring)."""
    h = _diffs()
    best = 1
    for d in (2, 3):
        easier, this = h.get(d - 1), h.get(d)
        if not easier or easier.get("best", 0) < 10:
            break                                # the easier one isn't fully cleared yet: stay there
        if this is None or (bp or 0) >= this.get("bp", 0) * RETRY_GROWTH:
            best = d                             # never tried, or worth a new try at this power
            break
        if _stones(d, this.get("best", 0)) > _stones(d - 1, easier.get("best", 0)):
            best = d                             # it pays more than the easier one
            continue
        break
    return best


def _record(diff, cleared_stage, bp):
    from bot import server_day
    h = _diffs()
    h[diff] = {"best": cleared_stage, "bp": bp, "day": server_day()}
    with open(DIFFS, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(h.items())}, f, indent=1)


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day()}
    return st


def _save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def _spin_due(st):
    return (bool(st.get("done")) and not st.get("spun") and st.get("spin_tries", 0) < 3
            and (st.get("cleared") or 0) >= 10000 + (st.get("diff") or 1) * 100 + 10)


def ready(bot):
    if lv100.stopped(NAME):
        return False
    st = _state()
    if st.get("done"):
        if st.get("walled") and not st.get("diff"):
            return True                      # today was skipped by the old 3-day wall wait (before 12-17)
        if _spin_due(st):
            return True
        return bool(st.get("upgrade_check")) and lv100.count(STONE) >= st.get("next_cost", 10 ** 9)
    return time.time() >= st.get("next", 0)


def _card_button(img):
    """The stage list's Challenge (under whichever of the three boss cards holds the next stage):
    its word, else its colour (the live button is red, cleared and locked cards show an empty brown
    slot: 149-440 red pixels against 0 on the 12-18 screens, where OCR missed the hovered button)."""
    import numpy as np
    y0, y1 = STAGE_BUTTON[1], STAGE_BUTTON[3]
    for cx in CARD_X:
        if "chall" in ocr.read(img, (cx - 45, y0, cx + 45, y1), scale=3).lower().replace(" ", ""):
            return cx, (y0 + y1) / 2
    a = np.asarray(img.convert("RGB").crop((0, y0, img.width, y1))).astype(int)
    red = [int(((a[:, cx - 45:cx + 45, 0] > 170) & (a[:, cx - 45:cx + 45, 1] < 90)
                & (a[:, cx - 45:cx + 45, 2] < 70)).sum()) for cx in CARD_X]
    hot = [cx for cx, n in zip(CARD_X, red) if n >= 80]
    return (hot[0], (y0 + y1) / 2) if len(hot) == 1 else None


def _stage(st, diff):
    """The last stage of `diff` cleared today (st["cleared"] = the server's stage id, 10106 = Normal 6)."""
    cur = st.get("cleared") or 0
    return cur % 100 if cur // 100 % 100 == diff else 0


def _here(img):
    """A Samsara Land window of any kind is showing (the main one or the stage list)."""
    return lv100.title(img, TITLE, "samsara") or lv100.title(img, STAGES_TITLE, "samsara")


def _open(bot):
    if not ui.open_function(bot, "Samsara Land"):
        return False
    time.sleep(2)
    return lv100.title(bot.shot(), TITLE, "samsara")


def _realm(bot):
    """The Eternal Path page (the three Lv.100 tiles), or False."""
    for _ in range(3):
        img0 = bot.shot()
        if lv100.button(img0, TILE_BUTTONS, "Challenge"):
            return True
        bot.g.click(*ETERNAL)
        for _w in range(3):
            time.sleep(1.2)
            img = bot.shot()
            txt = ocr.read(img, CHANCES, scale=3).lower().replace(" ", "")
            if "chances" in txt or re.search(r"\d/1", txt) or lv100.button(img, TILE_BUTTONS, "Challenge"):
                return True
    return False


def _chances(img):
    m = re.search(r"(\d)\s*/\s*1", ocr.read(img, CHANCES, scale=3).replace("O", "0").replace("o", "0"))
    return int(m.group(1)) if m else None


def _fights(bot, st, diff, log):
    """Stage after stage on `diff` until the 10th falls; True once the difficulty is fully cleared."""
    name, x, _ = TILES[diff]
    last = 10000 + diff * 100 + 10
    losses = 0
    for _ in range(14):
        img = bot.shot()
        hit = lv100.button(img, TILE_BUTTONS, "Challenge")
        if hit and abs(hit[0] - x) > 60:                      # the tile row: only our tile's button
            hit = lv100.button(img, (x - 70, 400, x + 70, 435), "Challenge")
        if not hit and lv100.title(img, STAGES_TITLE, "samsara"):
            hit = _card_button(img)
        if not hit:
            hit = lv100.button(img, (250, 100, 1010, 560), "Challenge")
        if not hit:
            img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-samsara-nobutton.png"))
            log.append("no Challenge button (screen saved)")
            return False
        before = lv100.money()
        t = time.time()
        bot.g.click(*hit)
        r = statehook.wait_for("SC_RebirthRealm_Combat_Ret", t, timeout=8)
        if not r:
            time.sleep(1.5)
            groups = lv100.dialog(bot.shot())
            if groups:
                lv100.cancel(bot, groups)
                log.append("a dialog instead of a fight (cancelled): " + " ".join(g for g, _ in groups)[:120])
                return False
            continue                                          # a panel opened (the stage list): again
        if r.get("error"):
            log.append(f"{name}: challenge refused ({r.get('error_text') or r['error']})")
            st["refused"] = r.get("error_text") or r["error"]
            return False
        st["diff"] = diff
        res = lv100.fight(bot, "samsara", _here)
        problem = lv100.guard(NAME, before, "a Samsara fight")
        if problem:
            log.append("STOP: " + problem)
            return False
        cur = r.get("cur_custom") or 0
        after = statehook.latest("SC_RebirthRealm_Combat_Ret", t) or r
        won = (after.get("win") == 1) if "win" in after else res == "win"
        st["cleared"] = cur
        log.append(f"{name} stage {cur % 100 + (0 if won else 1)}: {'won' if won else 'lost'}")
        if won:
            losses = 0
            progression.record(NAME, f"{name} stage {cur % 100}", "win")
        else:
            losses += 1
            progression.record(NAME, f"{name} stage {(cur % 100) + 1 if cur else 1}", "loss")
            if losses >= 2:
                log.append("lost twice in a row: stopping for today")
                st["lost"] = True
                return False
        if cur >= last:
            return True
        time.sleep(1)
    return False


def _spin(bot, log):
    before = lv100.money()
    bot.g.click(*WHEEL)
    time.sleep(2.5)
    try:
        img = bot.shot()
        hub_text = " ".join(ocr.read(img, box, scale=s).lower()
                            for box in ((540, 280, 710, 360), (585, 292, 665, 346))
                            for s in (2, 3, 4))
        if "spin" not in hub_text and "wheel" not in hub_text:   # "Spin the / Wheel" in the hub
            log.append("Wheel of Fate: no Spin button")
            return False
        t = time.time()
        bot.g.click(*SPIN)
        r = statehook.wait_for("SC_RebirthRealm_turntable_Ret", t, timeout=8)
        time.sleep(4)                                             # the wheel turns
        problem = lv100.guard(NAME, before, "the Wheel of Fate")
        if problem:
            log.append("STOP: " + problem)
            return False
        ok = bool(r and not r.get("error"))
        log.append(f"Wheel of Fate: {r}" if ok else f"Wheel of Fate refused ({r})")
        return ok
    finally:
        bot.g.click(835, 130)                                     # the Wheel's own red round X
        time.sleep(1.0)


def _upgrade(bot, st, log):
    """Rinne Six Paths: Upgrade while the stones cover the next star (the client refuses otherwise)."""
    bot.g.click(*RINNE)
    time.sleep(2.5)
    ups = 0
    for _ in range(10):
        img = bot.shot()
        realm = statehook.latest("SC_RebirthRealm") or {}
        upg = statehook.latest("SC_RebirthRealm_Upgrade_Ret") or {}
        six = upg.get("six_samsara") if upg.get("_t", 0) >= realm.get("_t", 0) and upg.get("six_samsara") else realm.get("six_samsara")
        srv_need = STAGE_COST(six % 100) if six else None
        m = re.search(r"(\d+)\s*/\s*(\d+)", ocr.read(img, (610, 455, 690, 480), scale=3).replace("O", "0"))
        need = int(m.group(2)) if m else (srv_need or st.get("next_cost") or 100)
        have = lv100.count(STONE)
        st["next_cost"] = need or st.get("next_cost")
        if need is None or have < need:
            log.append(f"Rinne Six Paths: {have} Samsara Stones, next star needs {need}")
            break
        hit = lv100.button(img, (720, 435, 860, 470), "Upgrade")
        if not hit:
            log.append("Rinne Six Paths: no Upgrade button")
            break
        before = lv100.money()
        t = time.time()
        bot.g.click(*hit)
        r = statehook.wait_for("SC_RebirthRealm_Upgrade_Ret", t, timeout=6)
        problem = lv100.guard(NAME, before, "a Rinne Six Paths upgrade")
        if problem:
            log.append("STOP: " + problem)
            break
        if not r or r.get("error"):
            # the "214/300" counter rarely OCRs, so a stale cost (100) made the bot press a disabled
            # button every hour (44 times 11-05..11-08): a refusal means the stones don't cover it yet
            st["next_cost"] = max(st.get("next_cost") or 0, have + 1)
            log.append(f"Rinne Six Paths: upgrade refused ({r}) with {have} stones: waiting for more")
            break
        ups += 1
        time.sleep(1.5)
    if ups:
        log.append(f"Rinne Six Paths: {ups} stars")
    st["upgrade_check"] = True


def _spin_direct(log):
    import direct
    if not direct.available("__nwRebirthSpin"):
        return None
    before, t = lv100.money(), time.time()
    rc = direct.call("__nwRebirthSpin")
    if rc == 3:
        log.append("Wheel of Fate (direct) skipped (no turns or data not loaded)")
        return None
    if rc != 0:
        log.append(f"Wheel of Fate (direct) rc={rc}")
        return False
    r = statehook.wait_for("SC_RebirthRealm_turntable_Ret", t, timeout=8)
    problem = lv100.guard(NAME, before, "the Wheel of Fate (direct)")
    if problem:
        log.append("STOP: " + problem)
        return False
    ok = bool(r and not r.get("error"))
    log.append(f"Wheel of Fate (direct): {r}" if ok else f"Wheel of Fate refused ({r})")
    return ok


def _upgrade_direct(st, log):
    import direct
    if not direct.available("__nwRebirthUpgrade"):
        return False
    ups = 0
    for _ in range(10):
        realm = statehook.latest("SC_RebirthRealm") or {}
        upg = statehook.latest("SC_RebirthRealm_Upgrade_Ret") or {}
        six = upg.get("six_samsara") if upg.get("_t", 0) >= realm.get("_t", 0) and upg.get("six_samsara") else realm.get("six_samsara")
        need = STAGE_COST(six % 100) if six else (st.get("next_cost") or 100)
        have = lv100.count(STONE)
        st["next_cost"] = need
        if have < need:
            log.append(f"Rinne Six Paths: {have} Samsara Stones, next star needs {need}")
            break
        before, t = lv100.money(), time.time()
        rc = direct.call("__nwRebirthUpgrade")
        if rc == 4 and ups == 0:
            log.append("Rinne Six Paths (direct) data not loaded: falling back to UI")
            return False
        if rc != 0:
            log.append(f"Rinne Six Paths (direct) rc={rc}")
            break
        r = statehook.wait_for("SC_RebirthRealm_Upgrade_Ret", t, timeout=6)
        problem = lv100.guard(NAME, before, "a Rinne Six Paths upgrade (direct)")
        if problem:
            log.append("STOP: " + problem)
            break
        if not r or r.get("error"):
            st["next_cost"] = max(st.get("next_cost") or 0, have + 1)
            log.append(f"Rinne Six Paths: upgrade refused ({r}) with {have} stones: waiting for more")
            break
        ups += 1
        time.sleep(0.3)
    if ups:
        log.append(f"Rinne Six Paths: {ups} stars (direct)")
    st["upgrade_check"] = True
    return True


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/samsara_stopped; delete it to resume)"
    st = _state()
    if st.get("done") and st.get("walled") and not st.get("diff"):
        st["done"] = st["walled"] = False    # skipped by the old 3-day wall today (before 12-17): fight now
    log = []
    if st.get("done") and direct.available("__nwRebirthSpin") and direct.available("__nwRebirthUpgrade"):
        if _spin_due(st):
            res = _spin_direct(log)
            if res is not None:
                st["spin_tries"] = st.get("spin_tries", 0) + 1
            if res:
                st["spun"] = True
        if _upgrade_direct(st, log):
            _save(st)
            return "; ".join(log) or "nothing to do"
    bp = progression.power(bot)
    if not _open(bot):
        ui.to_town(bot)
        st["next"] = time.time() + 3600
        _save(st)
        return "the Samsara Land window didn't open"
    if not st.get("done"):
        if not _realm(bot):
            ui.to_town(bot)
            st["next"] = time.time() + 3600
            _save(st)
            return "the Eternal Path page didn't open"
        login = statehook.latest("SC_RebirthRealm") or {}
        diff = st.get("diff") or login.get("today_type") or _choose(bp)
        cleared = _fights(bot, st, diff, log)
        if st.get("diff"):                   # fought today: what this difficulty pays at this power
            _record(diff, _stage(st, diff), bp)
        if diff > 1 and st.get("lost") and _stage(st, diff) == 0:
            # a harder try lost its first stage: the easier one today, if the server still allows
            # it (whether a lost first fight fixes the day's difficulty is unknown: a refusal says so)
            log.append(f"{TILES[diff][0]} stage 1 lost: {TILES[diff - 1][0]} instead")
            st["lost"] = False
            st.pop("diff", None)
            ui.to_town(bot)
            if _open(bot) and _realm(bot):
                diff -= 1
                cleared = _fights(bot, st, diff, log)
                if st.get("diff") == diff:
                    _record(diff, _stage(st, diff), bp)
        if cleared or (st.get("cleared") or 0) >= 10000 + diff * 100 + 10:
            st["done"] = True
            if direct.available("__nwRebirthSpin"):
                res = _spin_direct(log)
                if res is not None:
                    st["spin_tries"] = st.get("spin_tries", 0) + 1
                if res:
                    st["spun"] = True
            else:
                ui.to_town(bot)
                if _open(bot) and _realm(bot):
                    st["spin_tries"] = st.get("spin_tries", 0) + 1
                    if _spin(bot, log):
                        st["spun"] = True
        elif st.get("refused") or st.get("lost"):
            st["done"] = True                                 # refused, or today's wall: tomorrow
        else:
            st["next"] = time.time() + 3 * 3600
        if not lv100.stopped(NAME):
            if not _upgrade_direct(st, log):
                ui.to_town(bot)
                if _open(bot) and _realm(bot):
                    _upgrade(bot, st, log)
    else:
        if _realm(bot):
            if _spin_due(st):
                st["spin_tries"] = st.get("spin_tries", 0) + 1
                if _spin(bot, log):
                    st["spun"] = True
            _upgrade(bot, st, log)
    _save(st)
    ui.to_town(bot)
    return f"BP {bp}: " + ("; ".join(log) or "nothing to do")
