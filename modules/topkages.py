"""Top Kages (Functions -> Top Kages), Keshav 2026-10-21: claim what it gives.

The map shows the Kages; the ones beaten have "Practice" and "Auto" under them, the next one
"Challenge" (Mizukage on 2026-10-21). Hovering Practice reads "Today you can obtain Kazekage
Soul x10 for free"; pressing it is instant (no battle): Kage's Soul +10 and some EXP.
The bot presses Practice once a day, only while that tooltip says "free", and checks the
soul count went up.

Challenge (auto progression, Keshav 10-22: "if we are strong enough to tackle a harder stage ...
it should go ahead and do that"; mapped live 10-22 19:54): the yellow "Challenge" label sits
under the next Kage stage (TSevenHeroArmy, 3 per Kage: Vanguard, Elite, the Kage; the server's
SC_Enter_SevenKing gives it as `progress`: 82000006 = the Mizukage on 10-22). Clicking it opens a
"Challenge" window: "Select Ninja" (Pajeet selected, the game's default: GetMainHero), our ninja
against the stage's, "Start", Best/First Kill. Start sends CS_SevenKing_FightReq: a 1-v-1 fight,
waited out pressing nothing (never SKIP; up to 20 combat rounds, ~5 min), then the Arena-style
VICTORY / FAILURE panel with Confirm (10-22 21:47: FAILURE after 20/20 rounds, "Challenge failed,
please boost your power and come back", Battle Points 586,367). Tried once a day; after a loss
not again until the next day (or at 5% more Battle Points: progression); after a win the next
stage is challenged in the same run (up to MAX_CHALLENGES). Win or loss is read from the server:
the stage the window opens on (SC_Enter_SevenKing.progress) moves on after a win.
Never: Auto (cost unknown), "Continue" on the result (it fights the next stage at once),
Mystical Shadow, NinjaStars, Ninja Star Exchange, anything mentioning gold or coupons.
"""
import os
import re
import time

import ocr
import progression
import statehook
import ui

NAME = "topkages"
EVERY = 60 * 60

PRACTICE = (347, 465)
SOUL_BOX = (60, 95, 125, 112)         # Kage's Soul Owned, first row (Kazekage, pink)
TIP_BOX = (300, 130, 1000, 170)
MAP_ROW = (300, 420, 1100, 560)       # the circles under the Kages and their labels
MAX_CHALLENGES = 3
COST_WORDS = ("gold", "coupon", "spend", "recharge", "purchase", "buy")
WINDOW = (300, 150, 975, 555)         # the Challenge window
START_BOX = (540, 300, 935, 365)      # its "Start", between the two ninjas
TRAIL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "topkages")


def challenge_label(img):
    """Centre of the map's yellow "Challenge" label (under the next Kage stage), or None. The
    outlined text reads only at OCR scale 2 ("Chah\\en e" at 1), so both, fuzzily."""
    import difflib
    for s in (2, 1):
        for t, (x1, y1, x2, y2) in ocr.groups(img, MAP_ROW, scale=s):
            w = "".join(ch for ch in t.lower() if ch.isalpha())
            if difflib.SequenceMatcher(None, w, "challenge").ratio() >= 0.75:
                return (x1 + x2) / 2, (y1 + y2) / 2
    return None


def _start_button(img):
    """The Challenge window's "Start" (OCR at scales 1 and 2; its glow can hide it at one)."""
    for s in (1, 2):
        for t, (x1, y1, x2, y2) in ocr.groups(img, START_BOX, scale=s):
            if "".join(ch for ch in t.lower() if ch.isalpha()) in ("start", "stari", "slart"):
                return (x1 + x2) / 2, (y1 + y2) / 2
    return None


def _souls(img):
    m = re.search(r"\d+", ocr.read(img, SOUL_BOX, scale=4))
    return int(m.group()) if m else None


def _is_map(img):
    return "soul" in ocr.read(img, (15, 75, 130, 95)).lower()


def _open(bot):
    """Open Top Kages and wait for it to draw (it can take a few seconds). True when open."""
    if not ui.open_function(bot, "Top Kages"):
        return False
    for _ in range(10):
        time.sleep(1)
        if _is_map(bot.shot()):
            return True
    return False


def _practice(bot, since=None):
    """The free daily Practice. From the server when SC_Enter_SevenKing came with the map (flags[0]
    = Kazekage's practices today, the tooltip says "free" while 0; souls[1] = Kazekage's Soul), the
    press confirmed by SC_SevenKing_RespectRet; else the tooltip and soul label by OCR."""
    import statehook
    enter = statehook.latest("SC_Enter_SevenKing", since=since) if since else None
    if enter and "flags" in enter:
        if enter["flags"][0]:
            return f"no free practice (done today; Kazekage's Soul {enter['souls'][1]})"
        bot.g.move(*PRACTICE)                   # the tooltip still has to say "free" (a second guard)
        time.sleep(1.5)
        tip = ocr.read(bot.shot(), TIP_BOX)
        if "free" not in tip.lower():
            return f"server says free, tooltip doesn't ({tip.strip()[:60] or 'no tooltip'}): not pressed"
        t = time.time()
        bot.g.click(*PRACTICE)
        r = statehook.wait_for("SC_SevenKing_RespectRet", t, timeout=6)
        time.sleep(1)
        if r and not r.get("error"):
            return f"practice: Kazekage's Soul {enter['souls'][1]} -> {enter['souls'][1] + r['gained']}"
        return f"practice pressed: {(r or {}).get('error_text') or 'no reply'}"
    before = _souls(bot.shot())
    bot.g.move(*PRACTICE)
    time.sleep(1.5)
    tip = ocr.read(bot.shot(), TIP_BOX)
    if "free" not in tip.lower():
        return f"no free practice ({tip.strip()[:60] or 'no tooltip'})"
    bot.g.click(*PRACTICE)
    time.sleep(3)
    bot.g.move(640, 600)
    time.sleep(0.5)
    after = _souls(bot.shot())
    if before is not None and after is not None and after > before:
        return f"practice: Kage's Soul {before} -> {after}"
    return f"practice pressed; souls {before} -> {after}"


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


def _next_stage(since):
    """The next Kage stage (TSevenHeroArmy id) from the server, or None without the tap."""
    d = statehook.wait_for("SC_Enter_SevenKing", since, timeout=4)
    return d.get("progress") if d else None


def _fight_out(bot, log):
    """After Start: wait the duel out pressing nothing, then close its result window (never its
    Continue). True once the Top Kages map (with no window over it) or the town is back."""
    from modules import arena, fights
    end, last, ended_at = time.time() + 480, None, None    # 20 combat rounds took ~5 min (10-22)
    while time.time() < end:
        time.sleep(1.5)
        img = bot.shot()
        res = arena.result_screen(img)            # the VICTORY / FAILURE panel over the duel (its
        if res:                                   # SKIP still shows behind it): Confirm
            _trail(img, f"fight-{res}")
            bot.g.click(*arena.result_confirm(img))
            time.sleep(2)
            continue
        s = fights.state(img)
        if s != last:
            _trail(img, f"fight-{s}")
            last = s
        if s == "battle":
            ended_at = None
            continue
        text = " ".join(t.lower() for t, _ in ocr.groups(img, (250, 100, 1010, 600)))
        if _is_map(img) and not any(w in text for w in ("start", "continue", "cleared", "congratulations")):
            return True
        if ui.in_town(img):
            return True
        if any(w in text for w in COST_WORDS):
            _trail(img, "cost")
            c = ui.find_text(img, (250, 100, 1010, 600), "Cancel")
            if c:
                bot.g.click(*c)
            log.append("a dialog mentioning gold: cancelled")
            continue
        ended_at = ended_at or time.time()
        if "morale" in text and "continue" in text:
            if any(w in text for w in ("victory", "successful", "congratulations")) and "failed" not in text:
                _trail(img, "fight-won-morale")
                hit = ui.find_text(img, (250, 100, 1010, 600), "Continue")
                if hit:
                    bot.g.click(*hit)
                    time.sleep(2)
                    continue
            # "Failed: You challenge failed, our morale -50, enemy morale +50" with ChangeNinja /
            # Continue and no X (10-25 10:12: the corner was clicked every 6 s until the 8-min
            # timeout). Continue fights again at lower morale; ChangeNinja only opens the free team
            # picker, whose X closes it: the duel is lost either way.
            _trail(img, "fight-failed-morale")
            hit = ui.find_text(img, (250, 100, 1010, 600), "ChangeNinja") or \
                ui.find_text(img, (250, 100, 1010, 600), "Change", exact=False)
            if hit:
                bot.g.click(*hit)
                time.sleep(2)
                outs = ui.ways_out(bot.shot())
                if outs:
                    bot.g.click(outs[0][0], outs[0][1])
                    time.sleep(1.5)
            log.append("duel lost (morale dialog)")
            return False
        for label in ("Confirm", "OK", "Close", "Back"):  # the result window's way out (not Continue)
            hit = ui.find_text(img, (250, 100, 1010, 600), label)
            if hit:
                bot.g.click(*hit)
                break
        else:
            outs = ui.ways_out(img)
            if outs and time.time() - ended_at > 4:
                bot.g.click(outs[0][0], outs[0][1])    # its X (innermost first)
    _trail(bot.shot(), "fight-timeout")
    return False


def _challenge(bot, log, opened_at):
    """Challenge the next Kage stage while progression allows (see the module docstring)."""
    kages = progression.table("kages")
    for _ in range(MAX_CHALLENGES):
        stage = _next_stage(opened_at)
        info = kages.get(str(stage), {}) if stage else {}
        name = info.get("name", f"stage {stage}" if stage else "the next stage")
        if stage and not info:
            log.append(f"challenge: no stage {stage} in the data (all beaten?)")
            return
        if not statehook.level_meets(progression.level() or 0, info.get("level", 0)):
            log.append(f"challenge: {name} opens at Lv.{info['level']}")
            return
        ok, why = progression.can_try("kages", stage or "next")
        if not ok:
            log.append(f"challenge {name}: {why}")
            return
        hit = challenge_label(bot.shot())
        if not hit:
            log.append("challenge: no Challenge on the map")
            return
        bot.g.click(hit[0], hit[1] - 30)              # the stage's circle above its label
        why = None
        for _ in range(4):                            # the window draws over ~2-3 s
            time.sleep(1.5)
            img = bot.shot()
            text = " ".join(t.lower() for t, _ in ocr.groups(img, WINDOW))
            start = _start_button(img)
            cost = [w for w in COST_WORDS if w in text]
            mapped = any(k in text for k in ("select", "ninja", "kill"))   # "Select Ninja", "Best Kill"
            why = (f"cost words {cost}" if cost else None) or (None if mapped else "no 'Select Ninja' / 'Kill'") \
                or (None if start else "no Start")
            if not why or cost:
                break
        _trail(img, "challenge-window")
        if why:
            log.append(f"challenge {name}: not the mapped window ({why}): closed")
            ui.to_town(bot)
            return
        bot.g.click(*start)
        back = _fight_out(bot, log)
        ui.to_town(bot)
        t = time.time()
        if not _open(bot):
            log.append(f"challenge {name}: fought; Top Kages didn't reopen")
            return
        after = _next_stage(t)
        if stage is None or after is None:
            log.append(f"challenge {name}: fought (result unknown without the tap)")
            return
        won = after != stage
        progression.record("kages", stage, "win" if won else "loss", label=name)
        log.append(f"challenge {name}: {'won' if won else 'lost'}" + ("" if back else " (result window unclear)"))
        if not won:
            return
        opened_at = t


def _claimable_practices(d):
    if not d or not d.get("flags"):
        return []
    prog = d.get("progress") or 0
    return [k for k, f in enumerate(d["flags"]) if k < 10 and f == 0 and prog > 82000000 + (k + 1) * 3]


def ready(bot):
    import state
    d = state.latest("SC_Enter_SevenKing", today=True)
    if not d or "flags" not in d:
        return True
    if _claimable_practices(d):
        return True
    stage = d.get("progress")
    info = progression.table("kages").get(str(stage), {}) if stage else {}
    if not info:
        return False
    if not statehook.level_meets(progression.level() or 0, info.get("level", 0)):
        return False
    return bool(progression.can_try("kages", stage)[0])


def run(bot):
    import direct, lv100
    log = []
    if direct.available("__nwSevenKingInfo") and direct.available("__nwSevenKingRespect"):
        t = time.time()
        rc_i = direct.call("__nwSevenKingInfo")
        d = statehook.wait_for("SC_Enter_SevenKing", t, timeout=5) if rc_i is not None else None
        if d and "flags" in d and d["flags"]:
            knames = ("Kazekage", "Mizukage", "Tsuchikage", "Raikage", "Hokage",
                      "4th Hokage", "1st Hokage", "2nd Tsuchikage", "6th Hokage", "7th Hokage")
            todo_k = _claimable_practices(d)
            if todo_k:
                claimed = []
                for k in todo_k:
                    souls = d.get("souls") or []
                    s0 = souls[k + 1] if len(souls) > k + 1 else 0
                    before = lv100.money()
                    tp = time.time()
                    rc = direct.call("__nwSevenKingRespect", k)
                    r = statehook.wait_for("SC_SevenKing_RespectRet", tp, timeout=6) if rc == 0 else None
                    prob = lv100.guard(NAME, before, f"topkages practice k={k} (direct)")
                    if prob:
                        return f"STOP: {prob}"
                    kn = knames[k] if k < len(knames) else f"Kage{k}"
                    if r and not r.get("error"):
                        claimed.append(f"{kn} {s0}->{s0 + r.get('gained', 0)}")
                        ti2 = time.time()
                        if direct.call("__nwSevenKingInfo") is not None:
                            d = statehook.wait_for("SC_Enter_SevenKing", ti2, timeout=4) or d
                    elif rc == 3:
                        continue
                    else:
                        log.append(f"practice {kn} direct failed (rc={rc}, r={r})")
                if claimed:
                    log.append("practice (direct): " + ", ".join(claimed))
                else:
                    log.append("no free practice (done today)")
            else:
                souls = d.get("souls") or []
                s0 = souls[1] if len(souls) > 1 else 0
                log.append(f"no free practice (done today; Kazekage's Soul {s0})")
            stage = d.get("progress")
            info = progression.table("kages").get(str(stage), {}) if stage else {}
            fight_ok = (bool(info) and statehook.level_meets(progression.level() or 0, info.get("level", 0))
                        and bool(progression.can_try("kages", stage)[0]))
            if not fight_ok:
                if info and statehook.level_meets(progression.level() or 0, info.get("level", 0)):
                    log.append(f"challenge {info.get('name') or stage}: {progression.can_try('kages', stage)[1]}")
                return "; ".join(log)
    t = time.time()
    if not _open(bot):
        ui.to_town(bot)
        return "; ".join(log + ["Top Kages didn't open"])
    if not log:
        log.append(_practice(bot, t))
    _challenge(bot, log, t)
    ui.to_town(bot)
    return "; ".join(log)
