"""Six Paths Arcanum (Lv.100; Functions -> "Six Paths Arcanum"; docs/lv100-functions.md section 4,
mapped live 10-25: shots/lv100p-sixpaths-main.png, lv100q-sixpaths-practice.png).

Stage map: tiles "Stage 1".."Stage 6" per page, the next one with "Challenge" under it; "Available
challenge attempts 5" (a loss costs one, a win none); "Cleared stages N" + "Claim All" (each cleared
stage's Jinchuriki Practice Pills, once a day); "Go to practice Jinchuriki".
Per day: Claim All when the server says it's claimable (SC_SixFairyMan_CustomsInitili_Ret
reward_state 0, sent when the window opens); then the next stage's Challenge, confirmed by
SC_SixFairyMan_Combat_Ret, until a second loss, the attempts run out or no stage is left.
Practice panel ("Jinchuriki Practice"; the bonus goes to every formation ninja): "Practise" one pill
at a time while the bag holds Practice Pills (14107080), each confirmed by SC_SixFairyMan_Practice_Ret.
With no pill the same button asks for 10 gold, so the count is read before every press and any dialog
is cancelled and stops the module. Gold/coupons are checked after every press (lv100.guard:
data/sixpaths_stopped).
Promote (MC_BreakThrough, no dialog, can fail; 11-19 for the 105 Promotion Pills in the bag): only
when the server's CurPetId (SC_SixFairyMan_AttributeInitili_Ret / Practice_Ret) is Lv.10 of its tail,
the next tail's UserLv (data/spirit_energy.json = TSpiritEnergy) is at most the character's level, and
the bag holds the tail's Promotion Pills (config 60400013: 15, 60, 150 ...). The button's label must
read "Promote" (Forced Promotion, gold, sits right beside it); each press is confirmed by
SC_SixFairyMan_Breakthrough_Ret, any dialog is cancelled and stops the module.
Never: "Practise in Bulk" (x100: gold below 100 pills), "Forced Promotion" (gold).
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

NAME = "sixpaths"
EVERY = 60 * 60
STATE = os.path.join(lv100.HERE, "data", "sixpaths_state.json")
TITLE = (520, 72, 740, 106)                 # "Six Paths Arcanum" / "Jinchuriki Practice"
MAP = (330, 120, 925, 450)
ATTEMPTS = (335, 430, 530, 450)             # "Available challenge attempts 5"
CLAIM = (835, 472, 925, 500)                # "Claim All"
CLAIM_BTN = (880, 486)
PRACTICE_GO = (836, 517)
PRACTISE = (520, 515, 605, 545)             # "Practise" under the single-practice icon
PRACTISE_ICON = (562, 500)
PILL = 14107080
PROMO_PILL = 14107081
PROMOTE = (530, 418, 608, 441)              # "Promote" (Forced Promotion is at x 620-698: never)
PROMOTE_BTN = (569, 429)
PROMO_COST = [15, 60, 150, 300, 525, 840, 840, 840, 840, 1000, 1200, 2400, 3600, 4800, 5600, 7400, 9600,
              10800, 12400]                 # config 60400013, by the current tail
FIRST_STAGE = 20700400                      # TSpiritStage: the Lv.100 set is 20700400-20700429
MAX_LOSSES = 2


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day()}
    return st


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def ready(bot):
    if lv100.stopped(NAME):
        return False
    st = _state()
    if not st.get("fought"):
        return True
    if st.get("walled") and progression.ladder_wall(NAME)[1][0]:
        import state
        info = state.latest("SC_SixFairyMan_CustomsInitili_Ret", today=True)
        if not (info and (info.get("losses") or 0) >= 5):
            return True                          # the wall fell today and daily attempts remain
    return lv100.count(PILL) > 0 and time.time() >= st.get("next", 0)


def _open(bot):
    if not ui.open_function(bot, "Six Paths Arcanum"):
        return False
    time.sleep(2)
    return lv100.title(bot.shot(), TITLE, "arcanum")


def _attempts(img):
    m = re.search(r"(\d+)\s*$", ocr.read(img, ATTEMPTS, scale=3).replace("O", "0"))
    return int(m.group(1)) if m else None


def _claim(bot, info, log):
    if not info or info.get("reward_state") != 0:
        return
    img = bot.shot()
    # the button glows while rewards wait and its label then doesn't OCR (10-26: "no Claim All
    # button" with the server saying claimable): its spot, inside the verified window
    if not lv100.title(img, TITLE, "arcanum"):
        log.append("rewards claimable but the Six Paths window isn't showing")
        return
    hit = lv100.button(img, CLAIM, "Claim All") or CLAIM_BTN
    before = lv100.money()
    t = time.time()
    bot.g.click(*hit)
    r = statehook.wait_for("SC_SixFairyMan_GetReward_Ret", t, timeout=6)
    if lv100.guard(NAME, before, "Claim All"):
        raise RuntimeError("money moved on Claim All")
    got = sum(c for _, item, c in (r or {}).get("awards") or [] if item == PILL)
    log.append(f"Claim All: {got} Practice Pills" if r and not r.get("error") else f"Claim All refused ({r})")
    time.sleep(1.5)


def _challenge(img):
    """The Challenge label under the next stage's tile. OCR over the whole map finds no text at all
    (11-18/19: "no stage with Challenge" with Stage 7's plainly there), so it is read in strips."""
    x0, y0, x1, y1 = MAP
    for ry in range(y0, y1, 50):
        for rx in range(x0, x1, 150):
            hit = lv100.button(img, (rx, ry, min(rx + 200, x1), min(ry + 70, y1)), "Challenge", slack=4)
            if hit:
                return hit
    return None


def _fights(bot, info, log):
    losses = 0
    won, reopened = 0, 0
    for _ in range(12):
        img = bot.shot()
        if not lv100.title(img, TITLE, "arcanum"):
            # after some fights the game drops back to town instead of the map
            if reopened >= 3 or not (ui.to_town(bot) and _open(bot)):
                log.append("the window closed")
                break
            reopened += 1
            img = bot.shot()
        left = _attempts(img)
        if left == 0 or losses >= MAX_LOSSES:
            break
        # the tile frames add letters ("L L-Challengej"); the map has no Auto Challenge to confuse
        hit = _challenge(img)
        if not hit:
            img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-sixpaths-nochallenge.png"))
            log.append("no stage with Challenge on this page (screen saved)")
            break
        before = lv100.money()
        t = time.time()
        bot.g.click(*hit)
        r = statehook.wait_for("SC_SixFairyMan_Combat_Ret", t, timeout=8)
        if not r:
            time.sleep(1)
            groups = lv100.dialog(bot.shot())
            if groups:
                lv100.cancel(bot, groups)
                log.append("a dialog instead of a fight (cancelled)")
            else:
                log.append("Challenge started no fight (no server reply: check the state tap is fresh)")
            break
        if r.get("error"):
            log.append(f"challenge refused ({r.get('error_text') or r['error']})")
            break
        res = lv100.fight(bot, "sixpaths", lambda im: lv100.title(im, TITLE, "arcanum"))
        if lv100.guard(NAME, before, "a Six Paths fight"):
            raise RuntimeError("money moved in a fight")
        cur = r.get("cur_custom") or FIRST_STAGE - 1               # the last stage cleared
        won_it = r.get("win") == 1 or (r.get("win") is None and res == "win")
        stage = cur - FIRST_STAGE + 1 + (0 if won_it else 1)
        if won_it:
            won += 1
            progression.record(NAME, f"stage {stage}", "win")
        else:
            losses += 1
            progression.record(NAME, f"stage {stage}", "loss")
            log.append(f"stage {stage} lost")
        time.sleep(1)
    if won:
        log.append(f"{won} stages won")
    return losses


def _practise(bot, log, since=0):
    bot.g.click(*PRACTICE_GO)
    time.sleep(2.5)
    if not lv100.title(bot.shot(), TITLE, "practice"):
        log.append("the practice panel didn't open")
        return
    done = 0
    for _ in range(400):
        pills = lv100.count(PILL)
        if pills < 1:
            break
        for _ in range(4):                                    # the EXP/crit animation covers it a moment
            bot.g.move(1150, 630)                             # and the icon's hover tip covers the label
            time.sleep(0.3)
            img = bot.shot()
            if lv100.button(img, PRACTISE, "Practise", slack=3):
                break
            time.sleep(1)
        else:
            img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-sixpaths-nopractise.png"))
            log.append("no Practise button (screen saved)")
            break
        before = lv100.money()
        t = time.time()
        bot.g.click(*PRACTISE_ICON)
        r = statehook.wait_for("SC_SixFairyMan_Practice_Ret", t, timeout=5)
        if not r:
            time.sleep(0.8)
            groups = lv100.dialog(bot.shot())
            if groups:
                lv100.cancel(bot, groups)
                with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "a dialog after Practise with pills in the bag")
                log.append("STOP: a dialog after Practise (cancelled)")
            else:
                log.append("Practise: no reply")
            break
        if lv100.guard(NAME, before, "a practice"):
            log.append("STOP: money moved on a practice")
            break
        if r.get("error"):
            log.append(f"Practise refused ({r.get('error_text') or r['error']})")
            break
        done += 1
        time.sleep(0.5)
    if done:
        log.append(f"{done} practices ({lv100.count(PILL)} pills left)")
    statehook.wait_for("SC_SixFairyMan_AttributeInitili_Ret", since, timeout=3)
    _promote(bot, since, log)


def _energy():
    try:
        return json.load(open(os.path.join(lv100.HERE, "data", "spirit_energy.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _pet(since):
    """The server's current TSpiritEnergy id (the latest practice or panel reply), or None."""
    got = [m for m in statehook.messages(since, ["SC_SixFairyMan_AttributeInitili_Ret",
                                                  "SC_SixFairyMan_Practice_Ret"]) or [] if m[2] and not m[2].get("error")]
    return got[-1][2].get("pet") if got else None


def _can_promote(pet):
    table = _energy()
    row, nxt = table.get(str(pet)), table.get(str((pet or 0) + 1))
    level = (statehook.wallet() or {}).get("level") or 0
    if not row or not nxt or row["lv"] != 10 or nxt["tail"] != row["tail"] + 1:
        return None
    if nxt["user_lv"] > level:
        return f"Promote waits for character Lv.{nxt['user_lv']}"
    cost = PROMO_COST[min(row["tail"], len(PROMO_COST)) - 1]
    if lv100.count(PROMO_PILL) < cost:
        return f"Promote waits for {cost} Promotion Pills ({lv100.count(PROMO_PILL)})"
    return cost


def _promote(bot, since, log):
    """On the practice panel: Promote while the server says the tail is at Lv.10 and the pills cover it."""
    for _ in range(10):
        pet = _pet(since)
        ok = _can_promote(pet)
        if not isinstance(ok, int):
            if ok:
                log.append(ok)
            return
        bot.g.move(1150, 630)
        time.sleep(0.5)
        if not lv100.button(bot.shot(), PROMOTE, "Promote", slack=2):
            log.append("no Promote label (left)")
            return
        before, t, pills = lv100.money(), time.time(), lv100.count(PROMO_PILL)
        bot.g.click(*PROMOTE_BTN)
        r = statehook.wait_for("SC_SixFairyMan_Breakthrough_Ret", t, timeout=5)
        if not r:
            time.sleep(0.8)
            groups = lv100.dialog(bot.shot())
            if groups:
                lv100.cancel(bot, groups)
                with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "a dialog after Promote")
                raise RuntimeError("a dialog after Promote (cancelled)")
            log.append("Promote: no reply")
            return
        if lv100.guard(NAME, before, "a Promote"):
            raise RuntimeError("money moved on a Promote")
        if r.get("error"):
            log.append(f"Promote refused ({r.get('error_text') or r['error']})")
            return
        time.sleep(2)
        log.append(f"Promote {'succeeded' if r.get('success') else 'failed'} "
                   f"(pills {pills} -> {lv100.count(PROMO_PILL)})")
        if r.get("success"):
            return                       # the next tail starts at Lv.1: ten levels of practice first


def _noncombat_direct(log):
    """Zero-UI Claim All + 1x Practice Pill loop + normal Promote via Wave P __nwSixFairy* hooks."""
    import direct
    if not all(direct.available(k) for k in ("__nwSixFairyCustoms", "__nwSixFairyClaim", "__nwSixFairyAttr",
                                             "__nwSixFairyPractice", "__nwSixFairyPromote")):
        return False
    tc = time.time()
    if direct.call("__nwSixFairyCustoms") is not None:
        info = statehook.wait_for("SC_SixFairyMan_CustomsInitili_Ret", tc, timeout=5)
        if info and info.get("reward_state") == 0:
            before, t = lv100.money(), time.time()
            rc = direct.call("__nwSixFairyClaim")
            r = statehook.wait_for("SC_SixFairyMan_GetReward_Ret", t, timeout=6) if _ok(rc) else None
            if lv100.guard(NAME, before, "Claim All (direct)"):
                raise RuntimeError("money moved on Claim All (direct)")
            got = sum(c for _, item, c in (r or {}).get("awards") or [] if item == PILL)
            log.append(f"Claim All (direct): {got} Practice Pills" if r and not r.get("error") else f"Claim All refused ({r})")
    ta = time.time()
    attr = statehook.wait_for("SC_SixFairyMan_AttributeInitili_Ret", ta, timeout=5) if direct.call("__nwSixFairyAttr") is not None else None
    if attr is None:
        log.append("attribute info timed out (direct)")
        return True
    pet = attr.get("pet")
    table = _energy()
    done = 0
    for _ in range(400):
        if lv100.count(PILL) < 1:
            break
        row = table.get(str(pet)) if pet else None
        if row and row.get("lv") == 10:
            break
        before, t = lv100.money(), time.time()
        rc = direct.call("__nwSixFairyPractice")
        if rc == 5:
            break                                # Lv.10: promote next
        if rc != 0:
            log.append(f"practice direct rc={rc}")
            break
        r = statehook.wait_for("SC_SixFairyMan_Practice_Ret", t, timeout=5)
        time.sleep(0.2)
        if lv100.guard(NAME, before, "a practice (direct)"):
            raise RuntimeError("money moved on a practice (direct)")
        if not r or r.get("error"):
            log.append(f"Practise refused ({(r or {}).get('error_text') or r})")
            break
        pet = r.get("pet") or pet
        done += 1
    if done:
        log.append(f"{done} practices ({lv100.count(PILL)} pills left, direct)")
    for _ in range(10):
        ok = _can_promote(pet)
        if not isinstance(ok, int):
            if ok:
                log.append(ok)
            break
        before, t, pills = lv100.money(), time.time(), lv100.count(PROMO_PILL)
        rc = direct.call("__nwSixFairyPromote")
        if rc != 0:
            log.append(f"Promote direct rc={rc}")
            break
        r = statehook.wait_for("SC_SixFairyMan_Breakthrough_Ret", t, timeout=5)
        time.sleep(0.2)
        if lv100.guard(NAME, before, "a Promote (direct)"):
            raise RuntimeError("money moved on a Promote (direct)")
        if not r or r.get("error"):
            log.append(f"Promote refused ({(r or {}).get('error_text') or r})")
            break
        log.append(f"Promote {'succeeded' if r.get('success') else 'failed'} (pills {pills} -> {lv100.count(PROMO_PILL)}, direct)")
        if r.get("success"):
            break
    return True


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/sixpaths_stopped; delete it to resume)"
    st = _state()
    log = []
    try:
        did_direct = _noncombat_direct(log)
        fight_due = not st.get("fought") or st.get("walled")
        if did_direct:
            if fight_due:
                wall, (ok, why) = progression.ladder_wall(NAME)
                if not ok:
                    log.append(f"no fight: {wall} {why}")
                    st["walled"] = True
                    st["fought"] = True
                    st["next"] = time.time() + 3 * 3600
                    json.dump(st, open(STATE, "w", encoding="utf-8"))
                    return "; ".join(log) or "nothing to do"
            else:
                st["next"] = time.time() + 3 * 3600
                json.dump(st, open(STATE, "w", encoding="utf-8"))
                return "; ".join(log) or "nothing to do"
        t0 = time.time()
        if not _open(bot):
            ui.to_town(bot)
            return "; ".join(log + ["the Six Paths Arcanum window didn't open"])
        info = statehook.wait_for("SC_SixFairyMan_CustomsInitili_Ret", t0, timeout=5) or \
            statehook.latest("SC_SixFairyMan_CustomsInitili_Ret")
        if not did_direct:
            _claim(bot, info, log)
        if fight_due:
            wall, (ok, why) = progression.ladder_wall(NAME)
            if ok:
                _fights(bot, info, log)
                st["walled"] = not progression.ladder_wall(NAME)[1][0]
            else:                            # the last fight was lost and power hasn't grown since
                log.append(f"no fight: {wall} {why}")
                st["walled"] = True          # ready() comes back once power passes the wall today
            st["fought"] = True
            json.dump(st, open(STATE, "w", encoding="utf-8"))
            if not did_direct and not lv100.title(bot.shot(), TITLE, "arcanum"):
                ui.to_town(bot)
                _open(bot)
        if not did_direct:
            t_panel = time.time()
            if lv100.count(PILL) > 0 or lv100.count(PROMO_PILL) >= PROMO_COST[0]:
                _practise(bot, log, t_panel)
    except RuntimeError as e:
        log.append(f"STOP: {e}")
    st["next"] = time.time() + 3 * 3600
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    ui.to_town(bot)
    return "; ".join(log) or "nothing to do"
