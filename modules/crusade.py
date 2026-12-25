"""Ninja Crusade: 10 battles a day, big EXP/silver and material drops.

Learned from Keshav's run (2026-10-20): Functions -> Ninja Crusade -> Create a Team
(keeps the plan and difficulty he selected) -> room: Start -> Preparation: "Begin to
Fight" (else a 14 s countdown) -> 6-7 one-on-one rounds, each with a SKIP button ->
VICTORY: "Confirm" (else a 19 s countdown) -> back in the room for the next battle.

Speed-ups: press Begin to Fight and Confirm at once, and SKIP whenever it's lit.
In Crusade SKIP is free (no skip-card prompt in his run); if pressing it ever opens
a dialog (a card or gold cost), the dialog is closed, SKIP is marked as costing for
Crusade in data/skip_policy.json, and the bot stops pressing it there.
Never: Purchases (extra battles for gold), Quit while a battle runs.
"""
import json
import os
import time

import safety
import ui
import vision

NAME = "crusade"
EVERY = 1800
# Keshav (2026-10-21 01:20): create our own room (no Quick Join) on the Lv60 plan, "Battle of
# Valley of The End" - the character is too weak for the Lv80 one, where solo fights were all
# lost. 5 wins on Normal, then 5 on Hard. A lost fight doesn't use a battle, so two battles in a
# row that don't lower "Battles left today" end the run (no endless losing loop).
# Friends' shadow clones are invited when any are offered; "World Invite" (a world-chat
# message) is never used.
PLAN_ROW = "Battle of Valley of The End"
MODES = {"normal": (687, 201), "hard": (740, 201)}
# Auto progression (Keshav 10-22: "if we are strong enough to tackle a harder stage ... it should
# go ahead and do that"). Each plan pays more per battle won (data/progression.json from the game
# data: Valley 200k/250k EXP + silver, One-tail Capture Plan (Lv80) 300k/350k, Against Akatsuki
# (Lv100) 400k/450k). Each mode runs on the hardest plan open at our level whose last loss isn't
# blocking (progression.can_try: a lost plan comes back the next day, or at 5% more power); one
# lost battle there (it doesn't use a battle) records the loss, quits the room and falls back a
# plan. Valley of The End (Keshav's pick, 10-21) is the floor and never blocked. On 10-21 at
# 553k Battle Points solo One-tail Normal was lost every time.
BASE_PLAN = {"normal": 16100201, "hard": 16100202}
PLAN_LIST = (150, 125, 375, 285)          # lobby: plan rows ("One-tail Capture Plan  Lv.80")
PLAYERS_BOX = (1010, 284, 1200, 302)     # room: "Players 1/3"
LOBBY_LEFT_BOX = (665, 333, 790, 352)    # lobby: "Battles left today: 10"
LOBBY_STRONG_BOX = (640, 325, 820, 360)  # the same line, room for the label, for the second pass
LEFT_BOX = (1040, 402, 1259, 424)        # room: "Battles left today: 10"
DIFF_BOX = (1150, 92, 1259, 110)         # room: "Difficulty Level  Normal"
INVITE_BTN = (1222, 292)
INVITE_CLOSE = (831, 111)
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "crusade_state.json")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = os.path.join(HERE, "data", "skip_policy.json")

SKIP_BOX = (570, 597, 690, 632)
R_SKIP = (560, 590, 700, 640)
POLL = 0.25
SKIP_CAP = 30            # SKIP presses on one unchanged battle screen before it just watches


def skip_free():
    return ui.skip_free("crusade")


def mark_skip_costs(note):
    try:
        with open(ui.SKIP_POLICY_LOCAL, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d["crusade"] = "costs"
    d["crusade_note"] = note
    with open(ui.SKIP_POLICY_LOCAL, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


def skip_lit(img):
    a = img.crop(SKIP_BOX).convert("L")
    return sum(a.get_flattened_data()) / (a.width * a.height) > 55  # lit ~65, greyed ~42


def state(img):
    if vision.find(img, "crusade_victory", 0.85, region=(500, 40, 760, 110)):
        return "victory"
    if vision.find(img, "title_preparation", 0.85, region=(540, 90, 720, 135)):
        return "prep"
    # 0.8: the duel layout's SKIP scores 0.84 (11-24 01:42-07:11: nine "stuck" runs on a battle
    # still going, each leaving it and coming back 35 min later)
    if vision.find(img, "crusade_skip", 0.8, region=R_SKIP):
        return "battle"
    if vision.find(img, "crusade_start", 0.85, region=(1040, 350, 1180, 430)):
        return "room"
    if vision.find(img, "crusade_cancel", 0.85, region=(1040, 350, 1180, 400)):
        return "room_auto"  # Auto Battle ticked: "about to start...5" countdown (never press Cancel)
    if vision.find(img, "title_ninja_crusade", 0.85, region=(380, 30, 560, 80)):
        return "lobby"
    if ui.in_town(img):
        return "town"
    return "other"


def _num(text, pat):
    import re
    text = re.sub(r"(?<=:)\s*[Oo]", "0", text).replace(": O", ": 0")   # OCR reads 0 as O
    m = re.search(pat, text)
    return int(m.group(1)) if m else None


def load_state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "normal": 0, "hard": 0}
    return st


def ready(bot):
    """Battles left by our count, unless the server's today says none: SC_GroupBattlt_LeagueInfoNtf_Ret
    (login; [i16 PVP][i16 PVE = the lobby's "Battles left today"]...; the client never lowers it after
    a battle itself, so a 0 is trusted and a higher number only as of its arrival)."""
    import state
    import statehook
    st = load_state()
    srv = state.latest("SC_GroupBattlt_LeagueInfoNtf_Ret", since=statehook.day_start())
    if srv and srv.get("pve_left") == 0:
        return False
    return st["normal"] < 5 or st["hard"] < 5


def _left_strong(img):
    """The lobby's "Battles left today: N" read with contrast and upscaling, for the frames where
    the plain read returns nothing (Windows OCR returns '' on a plain grey conversion; contrast on
    the colour crop and a 2x resize both read it). 10-21/10-22 the module never saw the 0 - a
    "stuck in the lobby" run every 30 minutes, all day - and this pass costs nothing because it
    only runs after two failed attempts."""
    from PIL import Image, ImageOps
    import ocr
    import re
    c = ImageOps.autocontrast(img.crop(LOBBY_STRONG_BOX))
    for im in (c, c.resize((c.width * 2, c.height * 2), Image.LANCZOS)):
        t = ocr.read(im).strip()
        m = re.search(r"(\d+)\s*$", t)          # "... today: 10"
        if m:
            return int(m.group(1))
        if re.search(r"[Oo]\s*$", t):           # "... today: O" - the colon is often read as '
            return 0
    return None


def _invite_clones(bot):
    """Room -> Invite: invite up to two friends' shadow clones from the list. True if any."""
    import ocr
    bot.g.click(*INVITE_BTN)
    time.sleep(2)
    img = bot.shot()
    rows = [b for t, b in ocr.groups(img, (440, 180, 700, 460)) if t.strip()]
    for (x1, y1, x2, y2) in rows[:2]:
        bot.g.click(790, (y1 + y2) / 2)           # the row's "Operate" (invite) button
        time.sleep(1.2)
    bot.g.click(*INVITE_CLOSE)
    time.sleep(1)
    return bool(rows)


def plan_for(mode, log=None):
    """(plan id, name) for `mode`: the hardest plan open at our level that progression allows,
    else Valley of The End. Plans below Valley (Konoha Lv40) are never picked."""
    import progression, statehook
    lv = progression.level()
    base = BASE_PLAN[mode]
    plans = sorted(((int(k), v) for k, v in progression.table("crusade").items()
                    if v["mode"] == mode and int(k) > base and lv and statehook.level_meets(lv, v["level"])), reverse=True)
    for pid, v in plans:
        ok, why = progression.can_try("crusade", pid)
        if ok:
            return pid, v["name"]
        if log is not None:
            log.append(f"{v['name']} {mode}: {why}")
    return base, PLAN_ROW


def press(bot, name, region=None):
    hit = vision.find(bot.shot(), name, 0.85, region=region)
    if hit:
        bot.g.click(hit[0], hit[1])
    return bool(hit)


def _results(since):
    """WinTypes (0 won, 1 lost) of the Crusade battles that ended since `since`, from the server
    (SC_GroupBattlt_BatttleResult_Ret); None without the state tap."""
    import statehook
    msgs = statehook.messages(since, {"SC_GroupBattlt_BatttleResult_Ret"})
    if msgs is None:
        return None
    return [d["win_type"] for _t, _n, d, _p in msgs if d and "win_type" in d]


def _lost_streak(results):
    n = 0
    for w in reversed(results):
        if w == 0:
            break
        n += 1
    return n


def run(bot, budget_min=40):
    import ocr
    import progression
    t0 = time.time()
    seen, ck = 0, 0             # server results handled so far; where the last plan change was
    auto_pending = False        # an Auto Battle countdown started a battle (no Start press)
    st = load_state()
    mode = "normal" if st["normal"] < 5 else "hard"
    log = []
    plan, plan_name = plan_for(mode, log)
    invited, prev_left, lobby_visits = False, None, 0
    battles_started, wins_seen = 0, 0
    battles, skips = 0, 0
    end = time.time() + budget_min * 60
    room_start_t = None
    last = None
    tried_town = False
    skips_here = 0              # SKIP clicks on the current screen
    while time.time() < end:
        img = bot.shot()
        s = state(img)
        # 10-23 00:05: with Auto Battle ticked the room only shows its countdown ("room_auto"), so
        # the "room" branch below (Start, wins counted from "Battles left", the loss guards) never
        # ran and solo One-tail Normal was lost 20+ times in a row. Wins and losses now come from
        # the server's battle result, and the guards run in both room states.
        res = _results(t0)
        if res is not None:
            for w in res[seen:]:
                if w == 0:
                    st[mode] += 1
                    json.dump(st, open(STATE, "w", encoding="utf-8"))
                    log.append(f"{mode} win ({st['normal']} normal, {st['hard']} hard)")
                    progression.record("crusade", plan, "win", label=f"{plan_name} {mode}")
                    battles += 1
            seen = len(res)
            lost = _lost_streak(res[ck:])
        else:
            lost = battles_started - wins_seen
        if s in ("room", "room_auto") and res is not None:
            if st["normal"] >= 5 and st["hard"] >= 5:
                press(bot, "crusade_quit")
                break
            if mode == "normal" and st["normal"] >= 5:
                mode = "hard"
                plan, plan_name = plan_for(mode, log)
                ck = len(res)
                press(bot, "crusade_quit")       # switch the room to Hard
                time.sleep(2)
                continue
            if lost >= 1 and plan != BASE_PLAN[mode]:
                progression.record("crusade", plan, "loss", label=f"{plan_name} {mode}")
                log.append(f"{plan_name} {mode} lost: back to an easier plan")
                plan, plan_name = plan_for(mode, log)
                ck = len(res)
                press(bot, "crusade_quit")
                time.sleep(2)
                continue
            if lost >= 2:
                log.append(f"{lost} fights in a row lost (losses don't use a battle): stopping for today")
                press(bot, "crusade_quit")
                time.sleep(2)
                break
        if s != last:
            last, since = s, time.time()
            skips_here = 0
            d = os.path.join(HERE, "logs", "crusade")
            os.makedirs(d, exist_ok=True)
            img.save(os.path.join(d, f"{time.strftime('%m%d-%H%M%S')}-{s}.jpg"), quality=75)  # review trail
        if s == "town":
            if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_ninja_crusade"):
                log.append("Ninja Crusade not found")
                break
            ui.wait_tpl(bot, "title_ninja_crusade", 8)
        elif s == "lobby":
            left = _num(ocr.read(img, LOBBY_LEFT_BOX), r"(\d+)")
            if left is None and lobby_visits >= 2:   # a second pass before giving up (see _left_strong)
                left = _left_strong(img)
            if left == 0:                            # all 10 used (the counts may lag a win)
                log.append("no battles left today")
                st["normal"], st["hard"] = max(st["normal"], 5), max(st["hard"], 5)
                json.dump(st, open(STATE, "w", encoding="utf-8"))
                break
            if st["normal"] >= 5 and st["hard"] >= 5:
                # 10-23 02:09: after the 10th win the room closes straight to the lobby and the
                # module tried to create another team six times ("stuck in the lobby").
                log.append("10/10 battles done today")
                break
            lobby_visits += 1
            if lobby_visits > 6:                     # Create a Team keeps doing nothing
                log.append(f"stuck in the lobby (read {ocr.read(img, LOBBY_LEFT_BOX).strip()!r})")
                break
            row = ui.find_label(img, PLAN_LIST, plan_name)
            if not row and plan != BASE_PLAN[mode]:      # the harder plan's row unreadable: the base one
                log.append(f"{plan_name}: row not found, {PLAN_ROW} instead")
                plan, plan_name = BASE_PLAN[mode], PLAN_ROW
                row = ui.find_label(img, PLAN_LIST, plan_name)
            if row:
                bot.g.click(row[0], row[1])              # the plan (Valley of The End: Keshav's Lv60 one)
                time.sleep(0.8)
            bot.g.click(*MODES[mode])                # Keshav: 5 Normal, then 5 Hard
            time.sleep(0.8)
            press(bot, "crusade_create_team")
            time.sleep(2)
        elif s == "room":
            left = _num(ocr.read(img, LEFT_BOX), r"(\d+)")
            if res is None and prev_left is not None and left is not None and left < prev_left:
                diff = "hard" if "hard" in ocr.read(img, DIFF_BOX).lower() else "normal"
                st[diff] += prev_left - left
                wins_seen = battles_started
                json.dump(st, open(STATE, "w", encoding="utf-8"))
                log.append(f"{diff} win ({st['normal']} normal, {st['hard']} hard)")
                if diff == mode:
                    progression.record("crusade", plan, "win", label=f"{plan_name} {mode}")
                if st[diff] >= 5 and diff == mode and mode == "normal":
                    mode = "hard"
                    plan, plan_name = plan_for(mode, log)
                    press(bot, "crusade_quit")       # switch the room to Hard
                    time.sleep(2)
                    continue
                if st["normal"] >= 5 and st["hard"] >= 5:
                    press(bot, "crusade_quit")
                    break
            prev_left = left if left is not None else prev_left
            players = _num(ocr.read(img, PLAYERS_BOX), r"(\d)\s*/\s*3")
            if players is not None and players < 3 and not invited and vision.find(img, "crusade_start", 0.85):
                invited = True
                _invite_clones(bot)                  # friends' clones, if any are offered
                continue
            if (mode == "hard" and plan != BASE_PLAN[mode] and battles_started == wins_seen
                    and "normal" in ocr.read(img, DIFF_BOX).lower()):
                # the plan's Hard isn't open yet (its Normal must be cleared first: the game kept
                # Normal): not today on this plan
                progression.record("crusade", plan, "loss", note="Hard not open", label=f"{plan_name} hard (not open)")
                log.append(f"{plan_name}: Hard not open yet")
                plan, plan_name = plan_for(mode, log)
                press(bot, "crusade_quit")
                time.sleep(2)
                continue
            if res is None and battles_started - wins_seen >= 1 and plan != BASE_PLAN[mode]:
                # a harder plan lost (back in the room, no battle used): remember it, fall back
                progression.record("crusade", plan, "loss", label=f"{plan_name} {mode}")
                log.append(f"{plan_name} {mode} lost: back to an easier plan")
                plan, plan_name = plan_for(mode, log)
                wins_seen = battles_started
                press(bot, "crusade_quit")
                time.sleep(2)
                continue
            if res is None and battles_started - wins_seen >= 2:
                log.append("two fights in a row didn't use a battle (lost): stopping for today")
                press(bot, "crusade_quit")
                time.sleep(2)
                break
            if room_start_t and time.time() - room_start_t < 15:
                time.sleep(0.8)        # pressed Start; battle loading (or auto battle will start it)
                continue
            if room_start_t:            # Start did nothing for 15 s: no battles left today
                log.append("no battles left")
                press(bot, "crusade_quit")
                time.sleep(2)
                break
            press(bot, "crusade_start")
            room_start_t = time.time()
            time.sleep(1.5)
            after = bot.shot()
            outs = [o for o in ui.ways_out(after) if not (o[0] > 1200 and o[1] < 50)]
            if outs and state(after) == "room":  # e.g. "no battles left, buy more?": never buy
                path = os.path.join(HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-crusade-start-dialog.png")
                after.save(path)
                bot.g.click(outs[0][0], outs[0][1])
                log.append(f"Start opened a dialog ({os.path.basename(path)}); stopping")
                time.sleep(1)
                press(bot, "crusade_quit")
                break
        elif s == "room_auto":
            room_start_t = None
            auto_pending = True
            time.sleep(0.8)
        elif s == "prep":
            if room_start_t or auto_pending:
                battles_started += 1
            room_start_t, auto_pending = None, False
            press(bot, "crusade_begin_fight", (580, 495, 700, 535))
            time.sleep(1)
        elif s == "battle":
            room_start_t = None
            if skip_free() and skip_lit(img):
                if skips_here >= SKIP_CAP:
                    # 10-23 00:05: a battle screen that never changed took 439 SKIP clicks in
                    # 40 minutes. Stop clicking and watch; the result (or the budget) ends it.
                    if skips_here == SKIP_CAP:
                        log.append(f"{SKIP_CAP} SKIPs on one screen: waiting it out")
                    skips_here += 1
                    time.sleep(1)
                    continue
                with safety.allowing("skip"):
                    bot.g.click(629, 614)
                skips += 1
                skips_here += 1
                time.sleep(0.6)
                after = bot.shot()
                outs = [o for o in ui.ways_out(after) if not (o[0] > 1200 and o[1] < 50)]
                if outs and state(after) == "other":  # a dialog popped up: SKIP isn't free here
                    path = os.path.join(HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-crusade-skip-dialog.png")
                    after.save(path)
                    bot.g.click(outs[0][0], outs[0][1])
                    mark_skip_costs(f"dialog after SKIP, see {os.path.basename(path)}")
                    log.append("SKIP opened a dialog: stopped skipping in Crusade")
            else:
                time.sleep(0.8)
        elif s == "victory":
            press(bot, "crusade_confirm", (580, 500, 680, 545))
            if res is None:
                battles += 1
                log.append(f"battle {battles} won")
            time.sleep(1.5)
        else:
            if time.time() - since > 20 and not tried_town:
                # another window in front (11-24 05:25: Yggdrasil's comprehension screen; 60 s lost and
                # the run given up): the normal way back to town, then the crusade from there
                tried_town = True
                ui.to_town(bot)
                since = time.time()
                continue
            if time.time() - since > 60:  # stuck on an unknown screen
                path = os.path.join(HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-crusade-stuck.png")
                img.save(path)
                log.append(f"stuck ({os.path.basename(path)})")
                break
            time.sleep(POLL)
    ui.to_town(bot)
    return f"{battles} crusade battles, {skips} skips; " + "; ".join(log[-6:])
