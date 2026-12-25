"""Forbidden Jutsu Lab (Lv.100; Functions -> "Forbidden Jutsu Lab"; game code Blood Soul Purgatory;
docs/lv100-functions.md section 1, mapped live 10-25: shots/lv100-forbidden.png, lv100p-lab-*.png,
lv100q-lab-*.png).

Island map: one tile per jutsu line (Blood, then Soul, then Spirit: each opens when the previous line's
15 stages are passed; Pneuma and Fairy need reincarnations), and "Forbidden Jutsu" (the four research
bars), "Get all materials" (the passed stages' jades, once a day) and "Redeem" (jade exchange: never).
Per day:
1. "Get all materials" when SC_BloodSoulPurgatory_Customs_Ret says today's is unclaimed
   (reward_taken 0) and a stage has been passed; SC_BloodSoulPurgatory_GetReward_Ret confirms.
2. Each open line's tile -> "Fight" on its current boss, confirmed by SC_BloodSoulPurgatory_Combat_Ret,
   until a loss or a refusal (752 cooling down: later; 753 attempts used up; 749 locked; 755 passed).
3. "Forbidden Jutsu": hovering a bar shows its research popup; "Basic Research" costs 100,000 silver
   and no dialog, 5 a day for the lab (SC_BloodSoulPurgatory_Initili_Ret silver_times), on the
   lowest-level bar whose line has a passed stage. Each press is confirmed by
   SC_BloodSoulPurgatory_Practice_Ret.
Gold, coupons and silver are checked after every press (lv100.guard: data/jutsulab_stopped).
4. Jade research (11-19, 1,030 Jade of Blood held): on the Blood bar only, "Batch Research" (x20)
   while the bag holds 20+ Jade of Blood, then "Adv. Research" (x1) while it holds one. The client
   asks "Cost N Gold or 20 Jade of Blood ..." every time ("don't remind" never ticked); the server
   charges gold or coupons only when the jades run short, so a press needs the jades in the bag first,
   the dialog's "Current Jade of ... Amount: N" must cover the count, and afterwards the jade used
   (Blood first, then the universal Jade of Sage once Blood is gone: Keshav 11-19 "use the jade of
   sage too") must be down by exactly the count and gold/coupons unchanged, else the module stops
   for good.
Never: "Redeem", any "don't remind" box, research paid in gold.
"""
import json
import re
import os
import time

import lv100
import ocr
import progression
import statehook
import ui

NAME = "jutsulab"
EVERY = 60 * 60
STATE = os.path.join(lv100.HERE, "data", "jutsulab_state.json")
TITLE = (520, 52, 730, 88)                  # "Forbidden Jutsu Lab" (the island)
STAGE_TITLE = (335, 132, 620, 165)          # "Forbidden Jutsu of Blood" (a line's stage view)
LINES = [("Blood", (491, 245), 100001), ("Soul", (735, 210), 100016), ("Spirit", (481, 393), 100031)]
# the island's buttons have two-line labels OCR splits: fixed spots, each checked by one word
JUTSU_BTN, JUTSU_BOX = (713, 538), (670, 518, 760, 556)            # "Forbidden / Jutsu"
MATERIALS_BTN, MATERIALS_BOX = (808, 538), (765, 518, 852, 556)    # "Get all / materials"
FIGHT = (590, 438, 715, 470)
BACK = (375, 188)                           # "View Forbidden Jutsu Lab"
BARS_X = (392, 552, 712, 872)               # Assaulter (Blood), Vanguard (Soul), Support (Spirit), All
BASIC_DY = (70, 205)                        # Basic Research icon, from the hovered bar's x
SILVER_PER_DAY, SILVER_PRICE = 5, 100_000
BLOOD_JADE, SOUL_JADE, SPIRIT_JADE, SAGE_JADE = 14107073, 14107072, 14107074, 14107119
SLOT_JADES = (BLOOD_JADE, SOUL_JADE, SPIRIT_JADE)
ADV_DY, BATCH_DY = 340, 420                 # Adv. Research / Batch Research x20 icons (x as Basic)
JADE_PRESSES = 80


def _slot_jades_ready(cur=None):
    import state
    if cur is None:
        cur = (state.latest("SC_BloodSoulPurgatory_Customs_Ret") or {}).get("cur_custom") or 0
    total = lv100.count(SAGE_JADE)
    for i, jid in enumerate(SLOT_JADES):
        if cur >= LINES[i][2] or (i == 0 and cur == 0):
            total += lv100.count(jid)
    return total


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day()}
    return st


def ready(bot):
    if lv100.stopped(NAME):
        return False
    st = _state()
    if not st.get("done"):
        return time.time() >= st.get("next", 0)
    if st.get("walled") and progression.ladder_wall(NAME)[1][0] and time.time() >= st.get("next", 0):
        return True
    return st.get("jade_off") != st.get("day") and _slot_jades_ready() >= 1 and time.time() >= st.get("jade_next", 0)


def _open(bot):
    # the label wraps to "Forbidden / Jutsu Lab" since the panel gained icons (11-06): match its first line
    if not ui.open_function(bot, "Forbidden"):
        return False
    time.sleep(2)
    return lv100.title(bot.shot(), TITLE, "forbidden")


def _materials(bot, customs, log):
    if not customs or customs.get("reward_taken") != 0 or not customs.get("cur_custom"):
        return
    img = bot.shot()
    # glowing while claimable, the label doesn't OCR (10-26): its spot inside the verified island
    # (Redeem, never pressed, is 90 px to its right)
    if not lv100.title(img, TITLE, "forbidden"):
        log.append("materials claimable but the Lab island isn't showing")
        return
    hit = MATERIALS_BTN
    before = lv100.money()
    t = time.time()
    bot.g.click(*hit)
    r = statehook.wait_for("SC_BloodSoulPurgatory_GetReward_Ret", t, timeout=6)
    if lv100.guard(NAME, before, "Get all materials"):
        raise RuntimeError("money moved on Get all materials")
    log.append(f"materials: {r.get('awards')}" if r and not r.get("error") else f"materials refused ({r})")
    time.sleep(1.5)


def _fights(bot, st, customs, log):
    cur = (customs or {}).get("cur_custom") or 0
    ui_fail = False
    t_run = time.time()
    for name, tile, first in LINES:
        if time.time() - t_run > 300:
            log.append("time budget reached (300s): yielding game lock")
            return
        if cur and cur >= first + 14:
            continue                                          # this line is passed
        if cur < first - 1 and first != LINES[0][2]:
            break                                             # locked until the previous line is passed
        if not lv100.title(bot.shot(), TITLE, "forbidden"):
            ui.to_town(bot)
            if not _open(bot):
                return
        bot.g.click(*tile)
        time.sleep(2.5)
        if name.lower() not in ocr.read(bot.shot(), STAGE_TITLE).lower():
            log.append(f"{name}: the stage view didn't open")
            ui_fail = True
            continue
        for _ in range(16):
            hit = None
            img = bot.shot()
            for _w in range(12):                       # BeginPlayerEffect() hides Fight during floor intro (~5 s)
                hit = lv100.button(img, FIGHT, "Fight")
                if not hit and "fight" in ocr.read(img, (600, 440, 700, 475), scale=4).lower():
                    import numpy as np
                    a = np.asarray(img.convert("RGB").crop((600, 440, 690, 468))).astype(int)
                    if float(((a[..., 0] > 120) & (a[..., 1] < 80) & (a[..., 2] < 50)).mean()) >= 0.25:
                        hit = (650, 454)
                if hit:
                    break
                time.sleep(1.0)
                img = bot.shot()
            if not hit:
                img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-jutsulab-nofight.png"))
                log.append(f"{name}: no Fight button (screen saved)")
                st["ui_fails"] = st.get("ui_fails", 0) + 1
                if st["ui_fails"] >= 2:
                    st["fights_done"] = True
                    log.append("fights paused for today after 2 missing Fight buttons")
                    return
                ui_fail = True
                break
            before = lv100.money()
            t = time.time()
            bot.g.click(*hit)
            r = statehook.wait_for("SC_BloodSoulPurgatory_Combat_Ret", t, timeout=8)
            if not r:
                time.sleep(1)
                groups = lv100.dialog(bot.shot())
                if groups:
                    lv100.cancel(bot, groups)
                log.append(f"{name}: Fight started nothing")
                return
            if r.get("error"):
                code = r["error"]
                log.append(f"{name}: {r.get('error_text') or code}")
                if code == 752:
                    st["next"] = time.time() + 15 * 60       # cooling down: again later
                elif code in (753, 751):
                    st["fights_done"] = True
                return
            res = lv100.fight(bot, "jutsulab", lambda im: name.lower() in ocr.read(im, STAGE_TITLE).lower()
                              or lv100.title(im, TITLE, "forbidden"))
            if lv100.guard(NAME, before, "a Lab fight"):
                raise RuntimeError("money moved in a Lab fight")
            win = r.get("win") == 1 or (r.get("win") is None and res == "win")
            stage = r.get("cur_custom") or 0
            if win and stage:
                cur = max(cur, stage)
            progression.record(NAME, f"{name} {stage}", "win" if win else "loss")
            log.append(f"{name} stage {stage}: {'won' if win else 'lost'}")
            if not win:
                st["fights_done"] = True
                return
            if time.time() - t_run > 300:
                log.append("time budget reached (300s): yielding game lock")
                st["next"] = time.time() + 60
                return
            if stage >= first + 14:
                break
            time.sleep(1.5)
        if name.lower() in ocr.read(bot.shot(), STAGE_TITLE).lower():
            bot.g.click(*BACK)
            time.sleep(2)
    if not ui_fail:
        st["fights_done"] = True
    else:
        st["next"] = time.time() + 30 * 60


def _research(bot, customs, log):
    hit = JUTSU_BTN if "forbidden" in ocr.read(bot.shot(), JUTSU_BOX).lower() else None
    if not hit:
        ui.to_town(bot)
        if _open(bot):
            hit = JUTSU_BTN if "forbidden" in ocr.read(bot.shot(), JUTSU_BOX).lower() else None
    if not hit:
        log.append("no Forbidden Jutsu button")
        return
    t0 = time.time()
    bot.g.click(*hit)
    info = statehook.wait_for("SC_BloodSoulPurgatory_Initili_Ret", t0, timeout=6)
    time.sleep(1.5)
    if not info or info.get("error"):
        log.append(f"no research data ({info})")
        return
    cur = (customs or {}).get("cur_custom") or 0
    used = info.get("silver_times") or 0
    done = 0
    while used < SILVER_PER_DAY:
        # bars whose line has a passed stage, lowest jutsu level first
        open_bars = [(s["soul"] % 1000000, i) for i, s in enumerate(info["souls"][:3])
                     if cur >= LINES[i][2]]
        if not open_bars:
            log.append("research: no line has a passed stage yet")
            break
        _, i = min(open_bars)
        x = BARS_X[i]
        bot.g.move(x, 320)
        time.sleep(1.2)
        img = bot.shot()
        bx, by = x + BASIC_DY[0], BASIC_DY[1]
        if "basic" not in ocr.read(img, (bx - 50, by + 18, bx + 50, by + 38)).lower():
            log.append("research: the Basic Research popup didn't show")
            break
        before = lv100.money()
        t = time.time()
        bot.g.click(bx, by)
        r = statehook.wait_for("SC_BloodSoulPurgatory_Practice_Ret", t, timeout=5)
        time.sleep(0.6)
        groups = lv100.dialog(bot.shot())
        if groups:
            lv100.cancel(bot, groups)
            with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "a dialog after Basic Research")
            log.append("STOP: a dialog after Basic Research (cancelled)")
            break
        if lv100.guard(NAME, before, "Basic Research", silver_max=SILVER_PRICE):
            log.append("STOP: money moved on Basic Research")
            break
        if not r or r.get("error"):
            log.append(f"Basic Research refused ({(r or {}).get('error_text') or r})")
            break
        done += 1
        used += 1
        info["souls"][i]["soul"] = r.get("soul") or info["souls"][i]["soul"]
        time.sleep(0.8)
    if done:
        log.append(f"{done} Basic Research ({done * SILVER_PRICE:,} silver)")
    if cur >= LINES[0][2] and _state().get("jade_off") != _state().get("day"):
        _jade_research(bot, log)


def _jade_research(bot, log):
    import safety
    x = BARS_X[0]
    bx = x + BASIC_DY[0]
    used = sage_used = 0
    for _ in range(JADE_PRESSES):
        blood, sage = lv100.count(BLOOD_JADE), lv100.count(SAGE_JADE)
        use_sage = blood < 1                        # Blood first; then the universal Jade of Sage (Keshav 11-19)
        have = sage if use_sage else blood
        n = 20 if have >= 20 else 1 if have >= 1 else 0
        if not n:
            break
        by, word = (BATCH_DY, "batch") if n == 20 else (ADV_DY, "adv")
        bot.g.move(x, 320)
        time.sleep(1.2)
        if word not in ocr.read(bot.shot(), (bx - 50, by + 12, bx + 50, by + 36)).lower():
            log.append(f"jade research: the {word} button didn't show")
            break
        before, t = lv100.money(), time.time()
        bot.g.click(bx, by)
        groups = None
        for _w in range(5):                         # 11-19: once it took longer than 1.2 s to show
            time.sleep(0.9)
            img = bot.shot()
            groups = lv100.dialog(img)
            if groups:
                break
        if not groups:                              # no dialog: nothing was sent
            log.append("jade research: no confirmation dialog (left for the next run)")
            break
        text = " ".join(g[0] for g in groups).lower()
        okb = ui.find_text(img, safety.DIALOG_REGION, "OK") or ui.find_text(img, safety.DIALOG_REGION, "Confirm")
        if not use_sage:
            # TProcessorBloodSoul.FAlonePopFrameF always prints "Cost 200Gold or N Jade of Blood ..."
            # followed by "Current Jade of Sage Amount:<sage>" (never "Current Jade of Blood Amount")
            enough = ("jade of blood" in text and bool(re.search(rf"\b{n}\s*jade of blood", text))
                      and "current jade of sage" in text and have >= n)
        else:
            shown = re.search(r"current jade of sage amount\D{0,3}([0-9o]+)", text)
            enough = (int(shown.group(1).replace("o", "0")) >= n if shown
                      else ("jade of sage" in text and bool(re.search(rf"\b{n}\s*jade of sage", text))
                            and "current jade of sage" in text and have >= n))
        if "jade" not in text or not okb or not enough:
            # cancelled: nothing was sent. Until 12-17 this stopped the whole lab for good (fights,
            # Basic Research, materials: 6 days lost after the 12-11 dialog named both jades and the
            # Sage amount read "10 70"); now only jade research waits for the next day
            lv100.cancel(bot, groups)
            img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-jutsulab-jade-dialog.png"))
            st = _state()
            st["jade_off"] = st["day"]
            json.dump(st, open(STATE, "w", encoding="utf-8"))
            log.append(f"jade research: dialog not verified, cancelled; none today (screen saved): {text[:120]!r}")
            break
        t = time.time()
        with safety.allowing("cost_dialog"):
            bot.g.click(*okb)
        r = statehook.wait_for("SC_BloodSoulPurgatory_Practice_Ret", t, timeout=5)
        time.sleep(1.0)
        if lv100.guard(NAME, before, "jade research"):
            raise RuntimeError("money moved on jade research")
        b2, s2 = lv100.count(BLOOD_JADE), lv100.count(SAGE_JADE)
        if not r or r.get("error"):
            log.append(f"jade research refused ({(r or {}).get('error_text') or r})")
            break
        want = (blood, sage - n) if use_sage else (blood - n, sage)
        if (b2, s2) != want:
            raise RuntimeError(_stop(f"jade research took Blood {blood}->{b2}, Sage {sage}->{s2} "
                                     f"({n} {'Sage' if use_sage else 'Blood'} expected)"))
        used += n
        sage_used += n if use_sage else 0
    if used:
        log.append(f"jade research: {used - sage_used} Jade of Blood, {sage_used} Jade of Sage "
                   f"({lv100.count(BLOOD_JADE)} / {lv100.count(SAGE_JADE)} left)")


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    return msg


def _research_direct(customs, info, log):
    """Zero-UI Basic Research (5/day silver) + Blood/Sage Jade Research via Wave N __nwLab* hooks."""
    import direct
    cur = (customs or {}).get("cur_custom") or 0
    used = (info or {}).get("silver_times") or 0
    souls = (info or {}).get("souls") or []
    done = 0
    while used < SILVER_PER_DAY and len(souls) >= 3:
        open_bars = [(s["soul"] % 1000000, i) for i, s in enumerate(souls[:3]) if cur >= LINES[i][2]]
        if not open_bars:
            log.append("research: no line has a passed stage yet")
            break
        _, i = min(open_bars)
        before, t = lv100.money(), time.time()
        rc = direct.call("__nwLabBasicResearch", i)
        if rc != 0:
            log.append(f"Basic Research direct rc={rc}")
            break
        r = statehook.wait_for("SC_BloodSoulPurgatory_Practice_Ret", t, timeout=5)
        time.sleep(0.25)
        if lv100.guard(NAME, before, "Basic Research (direct)", silver_max=SILVER_PRICE):
            log.append("STOP: money moved on Basic Research (direct)")
            return
        if not r or r.get("error"):
            log.append(f"Basic Research refused ({(r or {}).get('error_text') or r})")
            break
        done += 1
        used += 1
        souls[i]["soul"] = r.get("soul") or souls[i]["soul"]
    if done:
        log.append(f"{done} Basic Research ({done * SILVER_PRICE:,} silver, direct)")
    if cur >= LINES[0][2] and _state().get("jade_off") != _state().get("day"):
        slot_jades = SLOT_JADES
        jade_names = {BLOOD_JADE: "Blood", SOUL_JADE: "Soul", SPIRIT_JADE: "Spirit"}
        jade_used = {j: 0 for j in slot_jades}
        sage_used = 0
        probed = False
        for _ in range(JADE_PRESSES):
            sage = lv100.count(SAGE_JADE)
            own_open = [(i, slot_jades[i], lv100.count(slot_jades[i])) for i in range(3)
                        if cur >= LINES[i][2] and lv100.count(slot_jades[i]) >= 1]
            if own_open:
                slot, sj_id, have_sj = own_open[0]
                batch = 20 if (probed and have_sj >= 20) else 1
            elif sage >= 1:
                open_bars = [(s["soul"] % 1000000, i) for i, s in enumerate(souls[:3]) if cur >= LINES[i][2]]
                slot = min(open_bars)[1] if open_bars else 0
                sj_id = slot_jades[slot]
                have_sj = lv100.count(sj_id)
                batch = 20 if (probed and sage >= 20) else 1
            else:
                break
            if batch < 1:
                break
            want_sj = max(0, have_sj - batch)
            want_sage = sage - max(0, batch - have_sj)
            before, t = lv100.money(), time.time()
            rc = direct.call("__nwLabJadeResearch", slot, batch)
            if rc != 0:
                break
            r = statehook.wait_for("SC_BloodSoulPurgatory_Practice_Ret", t, timeout=5)
            if lv100.guard(NAME, before, "jade research (direct)"):
                raise RuntimeError("money moved on jade research (direct)")
            if not r or r.get("error"):
                log.append(f"jade research refused ({(r or {}).get('error_text') or r})")
                break
            want = (want_sj, want_sage)
            deadline = time.time() + 1.2
            c_sj, c_sage = lv100.count(sj_id), lv100.count(SAGE_JADE)
            while (c_sj, c_sage) != want and time.time() < deadline:
                time.sleep(0.2)
                c_sj, c_sage = lv100.count(sj_id), lv100.count(SAGE_JADE)
            if (c_sj, c_sage) != want:
                raise RuntimeError(_stop(f"jade research slot {slot} took jade {have_sj}->{c_sj}, Sage {sage}->{c_sage} "
                                         f"(expected {want_sj}, {want_sage})"))
            if slot < len(souls) and r.get("soul"):
                souls[slot]["soul"] = r["soul"]
            probed = True
            jade_used[sj_id] += have_sj - c_sj
            sage_used += sage - c_sage
        total_j = sum(jade_used.values()) + sage_used
        if total_j:
            parts = [f"{n} {jade_names[j]}" for j, n in jade_used.items() if n]
            if sage_used or not parts:
                parts.append(f"{sage_used} Sage")
            log.append(f"jade research (direct): {', '.join(parts)} "
                       f"({lv100.count(BLOOD_JADE)} / {lv100.count(SAGE_JADE)} left)")


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/jutsulab_stopped; delete it to resume)"
    st = _state()
    log = []
    zero_ui = all(direct.available(k) for k in (
        "__nwLabInfo", "__nwLabMaterials", "__nwLabBasicResearch", "__nwLabJadeResearch"))
    claimed_direct = False
    if zero_ui:
        t0 = time.time()
        direct.call("__nwLabInfo")
        customs = statehook.wait_for("SC_BloodSoulPurgatory_Customs_Ret", t0, timeout=4) or \
            statehook.latest("SC_BloodSoulPurgatory_Customs_Ret")
        info = statehook.wait_for("SC_BloodSoulPurgatory_Initili_Ret", t0, timeout=4) or \
            statehook.latest("SC_BloodSoulPurgatory_Initili_Ret")
        try:
            if customs and customs.get("reward_taken") == 0 and customs.get("cur_custom"):
                before, t_m = lv100.money(), time.time()
                if direct.call("__nwLabMaterials") == 0:
                    r_m = statehook.wait_for("SC_BloodSoulPurgatory_GetReward_Ret", t_m, timeout=5)
                    if lv100.guard(NAME, before, "Get all materials (direct)"):
                        raise RuntimeError("money moved on Get all materials (direct)")
                    if r_m and not r_m.get("error"):
                        claimed_direct = True
                    log.append(f"materials (direct): {r_m.get('awards')}" if r_m and not r_m.get("error") else f"materials refused ({r_m})")
            if info and not info.get("error"):
                _research_direct(customs, info, log)
        except RuntimeError as e:
            log.append(f"STOP: {e}")
        if lv100.stopped(NAME):
            return "; ".join(log)
        need_fights = (not st.get("fights_done") or st.get("walled")) and time.time() >= st.get("next", 0)
        if need_fights:
            wall, (ok, why) = progression.ladder_wall(NAME)
            if not ok:
                log.append(f"no fight: {wall} {why}")
                st["fights_done"] = True
                st["walled"] = True
                need_fights = False
        if not need_fights:
            if st.get("fights_done"):
                st["done"] = True
            st["jade_next"] = time.time() + 3 * 3600
            json.dump(st, open(STATE, "w", encoding="utf-8"))
            return "; ".join(log) or "nothing to do (direct)"
    t0 = time.time()
    if not _open(bot):
        ui.to_town(bot)
        st["next"] = time.time() + 3600
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        return "; ".join(log + ["the Forbidden Jutsu Lab window didn't open"])
    customs = statehook.wait_for("SC_BloodSoulPurgatory_Customs_Ret", t0, timeout=4) or \
        statehook.latest("SC_BloodSoulPurgatory_Customs_Ret")
    try:
        claimed_mat = claimed_direct or bool(customs and customs.get("reward_taken") == 0 and customs.get("cur_custom"))
        if not zero_ui:
            _materials(bot, customs, log)
        if (not st.get("fights_done") or st.get("walled")) and time.time() >= st.get("next", 0):
            wall, (ok, why) = progression.ladder_wall(NAME)
            if ok:
                _fights(bot, st, customs, log)
                st["walled"] = not progression.ladder_wall(NAME)[1][0]
            else:                            # the last fight was lost and power hasn't grown since
                log.append(f"no fight: {wall} {why}")
                st["fights_done"] = True
                st["walled"] = True
            customs = statehook.latest("SC_BloodSoulPurgatory_Customs_Ret") or customs
            c2 = statehook.latest("SC_BloodSoulPurgatory_Combat_Ret", t0)
            if c2 and c2.get("cur_custom"):
                customs = dict(customs or {}, cur_custom=max(c2["cur_custom"], (customs or {}).get("cur_custom") or 0))
            if ok and not claimed_mat:
                if zero_ui:
                    before_m, t_m = lv100.money(), time.time()
                    if direct.call("__nwLabMaterials") == 0:
                        r_m = statehook.wait_for("SC_BloodSoulPurgatory_GetReward_Ret", t_m, timeout=5)
                        if lv100.guard(NAME, before_m, "Get all materials (direct)"):
                            raise RuntimeError("money moved on Get all materials (direct)")
                        if r_m and not r_m.get("error"):
                            log.append(f"materials (direct): {r_m.get('awards')}")
                else:
                    ui.to_town(bot)
                    if _open(bot):
                        t1 = time.time()
                        customs = statehook.wait_for("SC_BloodSoulPurgatory_Customs_Ret", t1, timeout=4) or customs
                        _materials(bot, customs, log)
        if not zero_ui and lv100.title(bot.shot(), TITLE, "forbidden"):
            _research(bot, customs, log)
    except RuntimeError as e:
        log.append(f"STOP: {e}")
    if st.get("fights_done"):
        st["done"] = True
    st["jade_next"] = time.time() + 3 * 3600
    if _state().get("jade_off"):
        st["jade_off"] = _state()["jade_off"]
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    ui.to_town(bot)
    return "; ".join(log) or "nothing to do"
