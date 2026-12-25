"""Mount Myoboku (Functions -> Mount Myoboku), Lv80+: keep trying the next stage, and do the
silver Senjutsu trainings once they unlock (Keshav 2026-10-22, via the main session: modules
that keep trying what the account can't win yet, so they pay off as his power grows).

Stages (game code Processors.Game.Lobby.Magic, mapped live 2026-10-21): the map shows seven
"Fairyland" mountains; the next one to fight reads "Enter Challenge" (others "Locked" /
"Stage cleared"). It opens a strip of three stage portraits ("Wood Stone"); clicking the next
stage's portrait starts the fight at once (CS_Magic_StageFightReq, no cost, no attempt count in
the client); clicking any other portrait does nothing. Stage 1 was lost after ~3.5 min on
2026-10-21 (Battle Points 557,841). The bot waits fights out pressing nothing (never SKIP) and
stops for the day on a loss; the loss is recorded (progression) and the stage is tried again the
next day, or the same day once our Battle Points are 5% above the loss's.

Senjutsu ("To Practice Senjutsu"): Silver Training is free of gold: its tooltip reads "Each
training costs %0 Silver and gives %1 EXP. You can have %2 trainings today." (5 a day,
Mew_Silver_number), "Times Left: N/5" under it, no dialog. It stays locked ("Clear Mount
Myoboku Wood Stone Stage 1 to unlock Lv.1 Training") until stage 1 is cleared. The selected
Senjutsu (Vanguard's Power, the default) is the one trained.
Never: Gold Training / Advanced Training (gold, CONSUME_STRING_032/033), Fairy / Deity
Training (items), Reincarnated Mount Myoboku, SKIP.
Each fight is logged to logs/walls.csv with our Battle Points.
"""
import json
import os
import re
import time

import ocr
import progression
import ui
import vision
from modules import arena

NAME = "myoboku"
EVERY = 60 * 60        # once a day (ready), again the same day only after a loss once power is up 5%
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "myoboku_state.json")
FRONTIER = "next"      # progression step: the next uncleared stage (its name is only read once open)

TITLE = (520, 95, 740, 120)               # "Mount Myoboku" / "Senjutsu" (window title)
MAP_BOX = (330, 130, 925, 520)
STAGE_NAME = (350, 230, 520, 260)         # "Wood Stone" over the three portraits
STAGE_XS = (408, 502, 596)
STAGE_Y = 313
STRIP_X = (810, 258)                      # the stage strip's red X: the window's own X ignores
                                          # clicks while the strip is open (to_town reloaded, 10-22)
PRACTICE = (395, 483)                     # "To Practice Senjutsu" (fallback when OCR misses it)
SENJUTSU_TITLE = (530, 85, 690, 115)
SILVER = (640, 490)                       # Silver Training
SILVER_LEFT = (595, 517, 690, 533)        # "Times Left: N/5"
TIP_BOX = (560, 540, 1190, 645)           # the training tooltip, bottom right
BP_BOX = (55, 190, 190, 214)              # town: Battle Points under the avatar
COST_WORDS = ("gold", "coupon", "spend", "recharge")
MAX_FIGHTS = 3
WALLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "walls.csv")


def battle_points(img):
    """Our Battle Points from the town avatar panel (also visible over most windows)."""
    m = re.search(r"\d{4,}", " ".join(t for t, _ in ocr.groups(img, BP_BOX)).replace(",", ""))
    return int(m.group()) if m else None


def log_wall(module, stage, result, bp):
    """One line per fight for the morning report: when a wall falls, it shows here."""
    new = not os.path.exists(WALLS)
    with open(WALLS, "a", encoding="utf-8") as f:
        if new:
            f.write("time,module,stage,result,battle_points\n")
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')},{module},{stage},{result},{bp or ''}\n")


def wait_fight(bot, timeout=420):
    """Wait a fight out pressing nothing, confirm its result. 'win' / 'lose' / None."""
    end, started = time.time() + timeout, time.time()
    while time.time() < end:
        img = bot.shot()
        res = arena.result_screen(img)
        if res:
            bot.g.click(*arena.result_confirm(img))
            time.sleep(3)
            return res
        if time.time() - started > 15 and (ui.in_town(img) or _is_open(img)):
            return None      # out of the battle with no panel to confirm (the game closed it):
                             # the old loop then sat out the whole 420 s (10-24 01:42)
        time.sleep(3)
    return None


def _is_open(img):
    return "myoboku" in ocr.read(img, TITLE).lower()


def _close_strip(bot):
    """Close the stage strip so the window (and to_town) can close."""
    if "stone" in ocr.read(bot.shot(), STAGE_NAME).lower():
        bot.g.click(*STRIP_X)
        time.sleep(1.5)


def _left(img):
    """Silver trainings left from "Times Left: N/5" (OCR reads the small digits as O / S)."""
    m = re.search(r"([0-9OoIl|]+)\s*/\s*([0-9OoSs]+)\s*$", ocr.read(img, SILVER_LEFT, scale=4))
    return int(m.group(1).translate(str.maketrans("OoIl|", "00111"))) if m else None


def _open(bot):
    """Mount Myoboku's two-line label OCRs as "Myoboku" or not at all: the label, then its row
    neighbours (Elite Match +61, Lost Tower -70), then the panel template's offset."""
    if not ui.open_function(bot, "Mount Myoboku"):
        img = bot.shot()                                  # a missed label leaves the panel open
        if not vision.find(img, "functions_panel", 0.85):
            return False
        for ref, dx in (("Elite Match", 61), ("Lost Tower", -70)):
            r = ui.find_label(img, (250, 60, 1100, 420), ref)
            if r:
                bot.g.click(r[0] + dx, r[1] - 26)
                break
        else:
            return False
    time.sleep(4)
    bot.g.move(1150, 630)
    return _is_open(bot.shot())


def _fight_stages(bot, bp, log):
    """Enter the mountain marked "Enter Challenge" and fight its next stage, again after a
    win (up to MAX_FIGHTS). Returns False when a fight was lost or something looked off."""
    for _ in range(MAX_FIGHTS):
        img = bot.shot()
        enter = ui.find_text(img, MAP_BOX, "Enter Chall", exact=False)
        if not enter:
            log.append("no mountain to challenge (all cleared?)")
            return True
        bot.g.click(*enter)
        time.sleep(3)
        bot.g.move(1150, 630)
        stage = ocr.read(bot.shot(), STAGE_NAME).strip() or "?"
        started = None
        for k, x in enumerate(STAGE_XS, 1):
            bot.g.click(x, STAGE_Y)                       # only the next stage starts a fight
            for _ in range(6):
                time.sleep(1)
                img = bot.shot()
                if not _is_open(img):                     # loading screen / fight (its tips can
                    started = k                           # mention gold: not read)
                    break
            if started:
                break
            # only a real dialog (it has a Cancel) whose own text names a cost: the window's map
            # label "Gold Fairyland" matched "gold" every day 11-26..29 and stage 3 was never tried
            import lv100
            groups = lv100.dialog(img)
            words = " ".join(t for t, _ in groups or [])
            if groups and any(w in words for w in COST_WORDS):
                lv100.cancel(bot, groups)
                img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-myoboku-cost.png")
                log.append(f"{stage} {k}: cost wording on screen, stopped")
                return False
        if not started:
            _close_strip(bot)
            log.append(f"{stage}: no stage portrait started a fight")
            return False
        res = wait_fight(bot)
        log_wall(NAME, f"{stage} {started}", res or "unknown", bp)
        log.append(f"{stage} stage {started}: {res or 'no result seen'} (BP {bp})")
        if res in ("win", "lose"):
            progression.record(NAME, FRONTIER, "win" if res == "win" else "loss", label=f"{stage} {started}")
        _close_strip(bot)                                 # back on the strip after the result
        if res != "win":
            return False
        ui.to_town(bot)                                   # back to the map for the next stage
        if not _open(bot):
            return False
    return True


def _train(bot, log):
    """The free silver Senjutsu trainings, while "Times Left" allows."""
    img = bot.shot()
    hit = ui.find_text(img, (330, 450, 470, 510), "To Practice", exact=False) or PRACTICE
    t_open = time.time()
    bot.g.click(*hit)
    time.sleep(3)
    bot.g.move(1150, 630)
    img = bot.shot()
    if "senjutsu" not in ocr.read(img, SENJUTSU_TITLE).lower():
        log.append("Senjutsu window didn't open")
        return
    import statehook
    # today's newest count: it isn't always re-sent when the window opens (10-25 16:36 the run saw
    # none and called the training locked; one arrived 16:47 saying 0 of 5 used)
    srv = statehook.wait_for("SC_Magic_InitEnergyRet", t_open, timeout=3)
    if srv and "silver_used" in srv:
        used = srv["silver_used"]
    else:                                  # not re-sent: today's count less the presses since
        left0 = _trainings_left()
        used = None if left0 is None else 5 - left0
    done = 0
    for _ in range(6):
        img = bot.shot()
        # the server's count first: "Times Left: N/5" OCR'd as nothing on 10-25 and the module
        # called the training locked all day while the ring said 0 of 5 used
        left = (5 - used) if used is not None else _left(img)
        if not left:
            if not done:
                log.append(f"Silver Training: Times Left {left} (locked until Wood Stone 1 is cleared, or used today)")
            break
        before = {t for t, _ in ocr.groups(img, (250, 80, 1010, 600))}   # has "Gold Training"
        bot.g.move(*SILVER)                               # read its tooltip before every press
        time.sleep(1.2)
        tip = ocr.read(bot.shot(), TIP_BOX).lower()
        if "silver" not in tip or any(w in tip for w in COST_WORDS):
            log.append(f"silver training tooltip unexpected ({tip[:70]!r}): stopped")
            break
        t_click = time.time()
        bot.g.click(*SILVER)
        time.sleep(2)
        bot.g.move(1150, 630)
        after = bot.shot()
        words = " ".join(t.lower() for t, _ in ocr.groups(after, (250, 80, 1010, 600)) if t not in before)
        if any(w in words for w in COST_WORDS):
            after.save(f"logs/{time.strftime('%m%d-%H%M%S')}-myoboku-train-dialog.png")
            log.append("a dialog mentioning gold appeared after Silver Training: stopped")
            break
        if used is not None:
            replies = statehook.messages(t_click, {"SC_Magic_LevelupRet", "SC_Magic_EnergyUpdate"})
            if not replies:
                log.append("no server reply to Silver Training: stopped")
                break
            err = next((d.get("error") for _t, n, d, _p in replies if n == "SC_Magic_LevelupRet" and d), 0)
            if err:
                log.append(f"Silver Training refused ({statehook.error_text(err) or err}): stopped")
                break
            used += 1
            done += 1
            continue
        now = _left(after)
        if now is None or now >= left:
            log.append("Times Left didn't drop: stopped")
            break
        done += 1
    if done:
        log.append(f"{done} silver Senjutsu trainings")
    _fairy(log)


FAIRY = 14107003


def _fairy(log):
    """Fairy Training (11-21; Keshav: use every resource for Battle Points): each Fairy is 10 Senjutsu
    EXP with the gold training's crit chances, and the module never spent them (73 piled up). All of
    them go to the lowest-level unlocked Senjutsu (the cheapest levels) through the client's own
    TProcessorMagic.ProcessorOnPracticeClick(null, index, 4, count): type 4 = Fairy only (1 silver,
    2 gold, 3 gold batch can't pass direct.py). Confirmed by SC_Magic_LevelupRet error 0 type 4, the
    Fairy down by exactly count and gold/coupons unchanged, else data/myoboku_stopped."""
    import direct
    import lv100
    import statehook
    if lv100.stopped(NAME) or not direct.available("__nwMagicPractice"):
        return
    have = lv100.count(FAIRY)
    srv = statehook.latest("SC_Magic_InitEnergyRet")
    if have < 1 or not srv:
        return
    lv = [(e[0] % 1000000, i) for i, e in enumerate(srv["energies"]) if e[0] % 1000000 >= 1]
    if not lv:
        return
    _lvl, idx = min(lv)
    money, t = lv100.money(), time.time()
    direct.call("__nwMagicPractice", None, idx, 4, have)
    r = statehook.wait_for("SC_Magic_LevelupRet", t, timeout=6)
    time.sleep(1.0)
    if lv100.guard(NAME, money, "Fairy Training"):
        log.append("STOP: gold/coupons fell on Fairy Training")
        return
    left = lv100.count(FAIRY)
    if not r or r.get("error") or r.get("type") != 4:
        log.append(f"Fairy Training refused ({(r or {}).get('error_text') or r})")
        return
    if left != have - have:
        with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"Fairy {have} -> {left} after training {have}")
        log.append(f"STOP: Fairy {have} -> {left} after training {have}")
        return
    log.append(f"Fairy Training: {have} Fairy into Senjutsu {idx + 1} (was Lv.{_lvl})")


def _ran_today():
    from bot import server_day
    try:
        return json.load(open(STATE, encoding="utf-8")).get("day") == server_day()
    except (OSError, ValueError):
        return False


def _trainings_left():
    """Silver Senjutsu trainings left today by the server (SC_Magic_InitEnergyRet silver_used of 5,
    kept across reloads by state.py), or None when today's count isn't known."""
    import state
    import statehook
    srv = state.latest("SC_Magic_InitEnergyRet", today=True)
    if not srv or "silver_used" not in srv:
        return None
    ms = statehook.messages(srv["_t"], {"SC_Magic_LevelupRet"})
    if ms is None or (srv.get("_stored") and statehook.latest("SC_Magic_InitEnergyRet") is None):
        return None              # a count from an earlier page load: the presses since aren't all known
    if any(d and d.get("error") == 289 for _t, _n, d, _p in ms):
        return 0                 # "no trainings left" (10-25: after the fifth)
    done = sum(1 for _t, _n, d, _p in ms if d and d.get("error") == 0 and d.get("type") == 1)
    return max(0, 5 - srv["silver_used"] - done)


def ready(bot):
    """Once a day (it was DAILY); the same day again when the server says silver trainings are left
    (10-25 the day's run saw no count and skipped them; Keshav did them by hand), or when today's
    fight was lost and our Battle Points have grown 5% since (auto progression, progression.can_try)."""
    from bot import server_day
    if not _ran_today():
        return True
    left = _trainings_left()
    if (left or 0) > 0:
        return True
    r = progression.last(NAME, FRONTIER)
    return bool(r and r.get("result") == "loss" and r.get("day") == server_day()
                and progression.can_try(NAME, FRONTIER)[0])


def _train_direct(log):
    """Zero-UI daily Silver Senjutsu training via __nwMagicPractice(null, idx, 1, 1) (5/day),
    then Fairy training. Returns True if handled directly, False to fall back to UI."""
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwMagicPractice"):
        return False
    srv = statehook.latest("SC_Magic_InitEnergyRet")
    if not srv or not srv.get("energies"):
        return False
    lv = [(e[0] % 1000000, i) for i, e in enumerate(srv["energies"]) if e[0] % 1000000 >= 1]
    if not lv:
        return False
    left0 = _trainings_left()
    if left0 is None:
        return False
    _lvl, idx = min(lv)
    done = 0
    for _ in range(min(left0, 5)):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwMagicPractice", None, idx, 1, 1)
        if rc is None:
            return False
        if not (rc is True or (type(rc) is int and rc == 0)):
            log.append(f"Silver Training direct refused (rc={rc})")
            break
        r = statehook.wait_for("SC_Magic_LevelupRet", t, timeout=6)
        time.sleep(0.25)
        if lv100.guard(NAME, before, "Silver Senjutsu direct", silver_max=1_000_000):
            log.append("STOP: currency guard triggered on Silver Senjutsu")
            return True
        if not r:
            log.append("no server reply to Silver Training (direct)")
            break
        if r.get("error"):
            if r["error"] != 289:
                log.append(f"Silver Training refused ({statehook.error_text(r['error']) or r['error']})")
            break
        done += 1
    if done:
        log.append(f"{done} silver Senjutsu trainings (direct)")
    elif left0 == 0:
        log.append("Silver Training: 0 left today")
    _fairy(log)
    return True


def _all_cleared_state():
    import statehook
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(st.get("all_cleared") and st.get("all_cleared_lv") == statehook.logic_level(statehook.level() or 0))


def _mark_all_cleared():
    import statehook
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st["all_cleared"] = True
    st["all_cleared_lv"] = statehook.logic_level(statehook.level() or 0)
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def run(bot):
    from bot import server_day
    ok, why = progression.can_try(NAME, FRONTIER)
    train_only = (_all_cleared_state() or _ran_today()) and (_trainings_left() or 0) > 0 and not (
        ok and (progression.last(NAME, FRONTIER) or {}).get("result") == "loss")
    if not ok and not _ran_today():
        try:
            cur_st = json.load(open(STATE, encoding="utf-8"))
        except (OSError, ValueError):
            cur_st = {}
        cur_st["day"] = server_day()
        json.dump(cur_st, open(STATE, "w", encoding="utf-8"))
        train_only = True
    if not ok and _ran_today() and not train_only:
        return f"no fight: {why}"
    if train_only:
        log = []
        if not _train_direct(log):
            if _open(bot):
                _train(bot, log)
            ui.to_town(bot)
        return "; ".join(log) or "nothing trained"
    if not ui.to_town(bot):
        return "not in town"
    bp = progression.power(bot) or battle_points(bot.shot())  # remember our power (tap, else this OCR)
    if not _open(bot):
        ui.to_town(bot)
        return "Mount Myoboku not found"
    log = []
    if ok:
        _fight_stages(bot, bp, log)
        if any("all cleared" in str(x).lower() for x in log):
            _mark_all_cleared()
    else:
        log.append(f"no fight ({why})")
    try:
        cur_st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        cur_st = {}
    cur_st["day"] = server_day()
    json.dump(cur_st, open(STATE, "w", encoding="utf-8"))
    ui.to_town(bot)
    if not _train_direct(log):
        if _open(bot):
            _train(bot, log)
        ui.to_town(bot)
    return "; ".join(log) or "nothing done"
