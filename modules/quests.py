"""Main and side quests, driven by the server's quest state (statehook.quests()).

Keshav 2026-10-22: "make auto quest rewards claim, basically the questing bot which accepts quests
if available and does them (its the same as doing stages so very easy to do)"; "if the ocr is
struggling too much use the server info".

Everything is decided from the state tap; the screen is only used to find what to click:
- a quest the server counts as done is handed in at once: quest tracker "Current" tab -> a green
  "(Complete)" entry -> Auto Route walks to its NPC -> Complete. A main quest's NPC then offers the
  next main quest: Continue accepts it only when the server state lists it as available.
- an available quest (what the tracker's "Available" tab lists; statehook.quests() applies the
  client's rules: previous main quest handed in, level reached) is accepted: the blue NPC name
  under its title ("Accept Quest From: <NPC>", the only clickable part) -> its NPC -> Accept Quest.
  A main quest above its level is listed first in red ("Available to Lv.96") and is skipped.
- an accepted quest still short of its count is a stage to clear: fights asks stage_wanted() and
  clears that stage before any 1-army replay. Side quests ("Collect ...") need 10 clears of one
  stage, and the Vitality those clears cost also pays the quest's reward.
The tracker is opened only when the server state has something to hand in or accept (no timer).
Tracker entries are found by their text colour and left margin, not by OCR (10-22 OCR read
"(MainlTo�o lth�ormt" for "[Main]Top of the" and missed "[Side]Collect Algae(Complete)": the text is
small and the town shows through). Every completable quest is wanted, so the top green entry is
clicked; links are matched to the server's available quests by the title above them (OCR, fuzzy),
else taken in order. The server's SC_Task_QuestActionRet says which quest it was. If nothing is
confirmed, that action waits RETRY s.

Nothing here costs anything: Accept / Complete / Continue are free, and no story quest has instant
completion (TTask Instant = 0 for all 397). Other dialog buttons are never pressed.

10-22 (why this exists): the server had "Top of the World" (main, Lv95) and "Collect Algae" (side,
78/10) complete all day while fights replayed stages: fights' green check wanted g - r > 50 and the
text is (129, 172, 72).
"""
import time

import numpy as np

import ui
import vision

NAME = "quests"
EVERY = 60           # ready() reads the server state each lap; the module runs only when it has work
RETRY = 900          # an action the server didn't confirm waits this long

CURRENT_TAB = (1113, 171)
AVAILABLE_TAB = (1204, 172)
TABS_BOX = (1040, 155, 1259, 188)
TRACKER_BOX = (1045, 186, 1235, 330)    # the entries (the scroll bar is right of 1235)
LEFT_MARGIN = (1052, 1072)              # entries start at x 1061; town labels behind the panel don't
TRACKER_UP = (1242, 193)                # the tracker's scroll arrows (right of the entries)
TRACKER_DOWN = (1242, 299)
DIALOG_BOX = (640, 420, 1100, 580)      # the NPC dialog's button row (Complete / Accept / Continue)
QUEST_BTN = (840, 480, 990, 530)        # fights.R_QUEST_BTN: where the dialog's button sits
DIALOG_WAIT = 40                        # Auto Route walks there; a long walk takes ~20 s

_failed = {}                            # (action, quest id) -> when it last went unconfirmed


def state():
    """statehook.quests(): None without the tap (then fights falls back to its old tracker look)."""
    import statehook
    try:
        return statehook.quests()
    except Exception:
        return None


def todo(q=None):
    """[(action, quest)] the server state asks for, hand-ins first, main quests first; actions that
    went unconfirmed in the last RETRY s are left out."""
    q = q if q is not None else state()
    if not q:
        return []
    out = ([("hand_in", e) for e in q["completable"]] + [("accept", e) for e in q["available"]])
    out.sort(key=lambda a: (a[0] != "hand_in", a[1]["kind"] != "main", a[1]["id"]))
    return [a for a in out if time.time() - _failed.get((a[0], a[1]["id"]), 0) > RETRY]


def stage_wanted(q=None):
    """The accepted quest whose stage fights should clear next, or None: kill quests short of their
    count (main first, then the fewest clears to go), skipping a stage lost today (progression's
    rule: tomorrow or +5% power) and one whose card wasn't found a moment ago."""
    import progression
    import statehook
    q = q if q is not None else state()
    if not q:
        return None
    done = {e["id"] for e in q["completable"]}
    # a stage never cleared is a new stage: fights takes it by its Current Stage tag, under the
    # new-stage loss rule (lv<level>), so it isn't offered here (SC_Enter_WorldMap: stars per stage)
    wm = statehook.latest("SC_Enter_WorldMap") or {}
    stars = wm.get("stage_stars")
    open_ = [e for e in q["accepted"] if e["id"] not in done and e["stage"]
             and (statehook.task(e["id"]) or {}).get("event") == 2
             and (stars is None or stars.get(e["stage"], 0) > 0)]
    open_.sort(key=lambda e: (e["kind"] != "main", (e["need"] or 0) - e["progress"], e["id"]))
    for e in open_:
        if time.time() - _failed.get(("stage", e["id"]), 0) < RETRY:
            continue
        ok, _why = progression.can_try("story", f"quest-{e['stage']}", retry="daily")
        if ok:
            return e
    return None


def stage_missing(quest):
    """fights couldn't find this quest's stage card: leave it for RETRY s (the 1-army replay runs)."""
    _failed[("stage", quest["id"])] = time.time()


def _mask(img, kind):
    """Text pixels of the tracker: "green" = a quest the client shows as complete (129, 172, 72);
    "text" = green or the pale in-progress / available text (218, 209, 191)."""
    a = np.asarray(img.crop(TRACKER_BOX).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    green = (g > 140) & (g - b > 60) & (g - r > 20) & (r > 60)
    if kind == "green":
        return green
    pale = (r > 175) & (g > 170) & (b > 130) & (np.abs(r - g) < 40)
    return green | pale


def tracker_entries(img, kind="text"):
    """Quest entries in the open tracker tab, top down, as (x1, y1, x2, y2, y of the first line):
    rows of text-coloured pixels make lines; lines that start at the tracker's left margin are kept
    (an NPC's name label in the town behind doesn't), and lines under 10 px apart are one entry (a
    long name wraps: "[Main]Top of the" / "World(Complete)")."""
    m = _mask(img, kind)
    x0, y0 = TRACKER_BOX[0], TRACKER_BOX[1]
    rows = np.nonzero(m.sum(axis=1) >= 2)[0]
    lines = []
    for y in rows:
        if lines and y - lines[-1][1] <= 2:
            lines[-1][1] = y
        else:
            lines.append([y, y])
    kept = []
    for ya, yb in lines:
        xs = np.nonzero(m[ya:yb + 1].any(axis=0))[0]
        if yb - ya < 4 or len(xs) == 0 or m[ya:yb + 1].sum() < 25:
            continue
        if LEFT_MARGIN[0] <= x0 + xs.min() <= LEFT_MARGIN[1] and xs.max() - xs.min() >= 30:
            kept.append([x0 + xs.min(), y0 + ya, x0 + xs.max(), y0 + yb])
    entries = []
    for x1, y1, x2, y2 in kept:
        if entries and y1 - entries[-1][3] <= 10:
            e = entries[-1]
            e[2], e[3] = max(e[2], x2), y2
        else:
            entries.append([x1, y1, x2, y2, (y1 + y2) / 2])
    return [tuple(int(v) for v in e) for e in entries]


def link_points(img):
    """The tracker's blue underlined links, top down, as (x, y, y1, y2): in the Available tab each
    quest has "Accept Quest From: <NPC name>" and only that NPC name is clickable ("Click on the
    underlined text to have auto pathfinding"). A name that wraps ("Sage" / "Naruto(Konoha
    Village)") is one link; its click point is on its widest line."""
    a = np.asarray(img.crop(TRACKER_BOX).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # link blue: (88, 112, 148) over the dark panel, (74, 91, 113) over a bright shop front
    m = (b - (r + g) / 2 > 20) & (b > 95) & (b - g > 12)
    x0, y0 = TRACKER_BOX[0], TRACKER_BOX[1]
    lines = []
    for y in np.nonzero(m.sum(axis=1) >= 3)[0]:
        if lines and y - lines[-1][1] <= 2:
            lines[-1][1] = y
        else:
            lines.append([y, y])
    bands = []
    for ya, yb in lines:
        xs = np.nonzero(m[ya:yb + 1].any(axis=0))[0]
        if yb - ya >= 3 and xs.max() - xs.min() >= 15:
            bands.append((x0 + xs.min(), y0 + ya, x0 + xs.max(), y0 + yb))
    links = []
    for x1, y1, x2, y2 in bands:
        if links and y1 - links[-1][3] <= 10:          # the wrapped rest of the same name
            l = links[-1]
            if x2 - x1 > l[5] - l[4]:
                l[0], l[1], l[4], l[5] = (x1 + x2) / 2, (y1 + y2) / 2, x1, x2
            l[3] = y2
        else:
            links.append([(x1 + x2) / 2, (y1 + y2) / 2, y1, y2, x1, x2])
    return [(int(l[0]), int(l[1]), l[2], l[3]) for l in links]


def _name_score(name, text):
    """How much of quest `name` the OCR'd `text` holds: the longest common run of letters over
    the name's length (OCR mangles a letter or two, so whole-word matching would miss)."""
    import difflib
    a, b = "".join(ch for ch in name.lower() if ch.isalnum()), "".join(ch for ch in text.lower() if ch.isalnum())
    if not a or not b:
        return 0.0
    sm = difflib.SequenceMatcher(None, a, b)
    return sum(blk.size for blk in sm.get_matching_blocks()) / len(a)


def accept_link(img, q, positional=True):
    """The Available tab's link for a quest the server lists as available: the quest title above
    each link is OCR'd and matched against the available names; without a match (and only when
    `positional`), the links in order (the level-locked main quest the client shows first,
    q["next_main"], is skipped)."""
    import ocr
    links = link_points(img)
    if not links:
        return None, None
    names = [e["name"] for e in q["available"]]
    locked = q["next_main"]["name"] if q.get("next_main") else None
    top = TRACKER_BOX[1]
    for x, y, y1, y2 in links:
        y0 = max(top, y1 - 40)
        # two links close together leave no room for a title (11-30..12-02: an empty crop raised in
        # ocr.read, and every quests and fights run failed for three days)
        text = ocr.read(img, (TRACKER_BOX[0], y0, TRACKER_BOX[2], y1)).replace(" | ", " ") if y1 - y0 >= 4 else ""
        top = y2 + 1
        best = max(names, key=lambda n: _name_score(n, text)) if names else None
        if best and _name_score(best, text) >= 0.75 and not (locked and _name_score(locked, text) > _name_score(best, text)):
            return (x, y), best
    k = 1 if locked else 0
    return (links[k][:2], None) if positional and len(links) > k else (None, None)


def find_accept_link(bot, img, q):
    """accept_link, scrolling the tracker with its arrow buttons when the wanted link is out of
    view (10-22: "Collect Dragon Grass"'s NPC name wrapped below the panel's edge): down 3 clicks,
    then up 6. Never the mouse wheel (it scrolls the page and hides the game)."""
    spot, what = accept_link(img, q)
    for arrow in [TRACKER_DOWN] * 3 + [TRACKER_UP] * 6:
        if spot:
            break
        bot.g.click(*arrow)
        time.sleep(0.3)
        spot, what = accept_link(bot.shot(), q, positional=False)
    return spot, what


TOWN_BOX = (0, 110, 1040, 480)          # the town left of the tracker: NPC name labels
OPTIONS_BOX = (560, 360, 1010, 480)     # an NPC dialog's option lines ("QuestCollect ...(Acceptable)")


def click_npc(bot, name):
    """Click an NPC standing in view in the town, by its name label over its head (OCR); True if
    it was there. The walk and the dialog follow like a tracker link's."""
    import ocr
    if not name:
        return False
    want = "".join(ch for ch in name.lower() if ch.isalnum())
    for text, (x1, y1, x2, y2) in ocr.groups(bot.shot(), TOWN_BOX):
        got = "".join(ch for ch in text.lower() if ch.isalnum())
        if got and _name_score(name, text) >= 0.85 and len(got) <= len(want) + 3:
            bot.g.click((x1 + x2) / 2, y2 + 40)          # its body, under the label
            return True
    return False


def accept_at_npc(bot, quest, log):
    """Accept `quest` at its NPC in the town when its tracker link can't be reached (10-22: the
    second side quest's NPC name wraps below the panel's edge and the scroll arrows don't move
    it). NPC dialog -> the option "Quest<name>(Acceptable)" -> Accept Quest. Returns the server's
    answer or None (NPC not in view: the next level's shorter list shows the link)."""
    import ocr
    import statehook
    name = (statehook.task(quest["id"]) or {}).get("start_npc_name")
    if not ui.to_town(bot):
        return None
    t = time.time() - 0.5
    if not click_npc(bot, name):
        log.append(f"'{quest['name']}': its link is out of the tracker's view and {name} isn't in view")
        _failed[("accept", quest["id"])] = time.time() + 2700   # look again in an hour
        return None
    end, picked = time.time() + DIALOG_WAIT, False
    while time.time() < end:
        img = bot.shot()
        b = dialog_button(img, ["Accept Quest", "Accept"])
        if b:
            bot.g.click(*b[1])
            d = _answer("accepted", t)
            if d and not d.get("error"):
                log.append(_done_text("accepted", d["quest"]) + f" at {name}")
            ui.to_town(bot)
            return d
        if not picked:
            for text, (x1, y1, x2, y2) in ocr.groups(img, OPTIONS_BOX, gap=6):
                if "accept" in text.lower() and _name_score(quest["name"], text) >= 0.75:
                    bot.g.click((x1 + x2) / 2, (y1 + y2) / 2)
                    picked = True
                    break
            else:
                green = green_options(img)       # OCR can't read the green line (10-25)
                if green:
                    bot.g.click(*green[0])
                    picked = True
        time.sleep(0.4)
    log.append(f"'{quest['name']}': {name}'s dialog had no Accept Quest ({_snap(bot, 'npc-dialog')})")
    ui.to_town(bot)
    return None


def entry_text(img, entry):
    """Best-effort OCR of an entry, for the log only."""
    import ocr
    try:
        return ocr.read(img, (entry[0] - 3, entry[1] - 3, min(entry[2] + 3, 1250), entry[3] + 3)).replace(" | ", " ")
    except Exception:
        return "?"


def open_tab(bot, which):
    """Show the tracker's "Current" or "Available" tab; returns the screenshot."""
    import ocr
    img = bot.shot()
    spot = CURRENT_TAB if which == "current" else AVAILABLE_TAB
    for text, (x1, y1, x2, y2) in ocr.groups(img, TABS_BOX):
        if text.strip().lower().startswith(which[:5]):
            spot = ((x1 + x2) / 2, (y1 + y2) / 2)
    bot.g.click(*spot)
    time.sleep(0.6)
    return bot.shot()


def dialog_button(img, labels):
    """(label, point) of the NPC dialog button reading one of `labels` (exactly: "Complete" never
    matches a "Complete Now"), else None. OCR first; the quest_complete_btn template only as a
    fallback for "Complete" (never quest_continue_btn: at 150% vision's blurred fallback took a
    "Complete" button for it and learned that picture as tpl/dpr150/quest_continue_btn.png, 10-22)."""
    import ocr
    # letters and digits only, and a clear prefix counts: live frames OCR the button as "Accept Q"
    # every time (10-25 12:00-12:10: the Accept Quest page sat unpressed while the saved JPEG read
    # "Accept Quest"). At least 7 letters and at most 4 missing, so "Complete Now" (gold) never
    # passes for "Complete" or "Complete Quest".
    norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())

    def same(t, lab):
        return t == lab or (lab.startswith(t) and len(t) >= 7 and len(lab) - len(t) <= 4)
    found = [(norm(t), ((x1 + x2) / 2, (y1 + y2) / 2)) for t, (x1, y1, x2, y2) in ocr.groups(img, DIALOG_BOX)]
    for lab in labels:                          # (the same test as ui.find_text, one OCR pass)
        hit = next((p for t, p in found if same(t, norm(lab))), None)
        if hit:
            return lab, hit
    if "Complete" in labels:
        hit = vision.find(img, "quest_complete_btn", 0.85, region=QUEST_BTN)
        if hit:
            return "Complete", (hit[0], hit[1])
    return None


def _wait_dialog(bot, labels, timeout=DIALOG_WAIT, done=None):
    """Wait for an NPC dialog button; (None, img) on timeout or as soon as `done()` is true (the
    server already answered: the client may send an accept itself when the walk ends)."""
    end = time.time() + timeout
    while time.time() < end:
        img = bot.shot()
        b = dialog_button(img, labels)
        if b:
            return b, img
        if done and done():
            break
        time.sleep(0.4)
    return None, bot.shot()


def green_options(img):
    """Click points of an NPC dialog's green option lines, top first. Green = "Quest<name>
    (Acceptable)", gold = already accepted. Windows OCR reads nothing of that small green-on-beige
    text (10-25 11:21 / 11:53, Tsunade's "QuestCollect Pearl(Acceptable)": not one word at scale
    1-3), so the line is found by colour; the server's SC_Task_QuestActionRet says which quest was
    taken. Only on the dialog's beige panel (a town bush matched on 10-23 frames), text-height
    rows (6-15 px), at least 40 px wide, right of the portrait (x >= 600)."""
    import numpy as np
    x0, y0, x1, y1 = OPTIONS_BOX
    a = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1))).astype(int)
    med = np.median(a.reshape(-1, 3), axis=0)
    if not (150 <= med[0] <= 220 and 120 <= med[1] <= 190 and 60 <= med[2] <= 135):
        return []                                # no beige dialog panel here
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (g > r + 20) & (g > b + 35)
    rows = np.where(m.sum(axis=1) >= 3)[0]
    runs, run = [], []
    for y in rows:
        if run and y - run[-1] > 2:
            runs.append(run)
            run = []
        run.append(y)
    if run:
        runs.append(run)
    out = []
    for run in runs:
        cols = np.where(m[run[0]:run[-1] + 1].any(axis=0))[0]
        if 6 <= len(run) <= 15 and cols.size and cols.max() - cols.min() >= 40 and x0 + cols.min() >= 600:
            out.append((float(x0 + (cols.min() + cols.max()) / 2), float(y0 + (run[0] + run[-1]) / 2)))
    return out


def _wait_quest(bot, labels, names, timeout=DIALOG_WAIT, done=None):
    """Like _wait_dialog, but an option LINE naming one of `names` wins over a button: some NPCs
    offer a side quest as a dialog option ("Quest: Collect Pearl (Acceptable)") next to a
    "Continue", and pressing Continue walks into the chapter's Choose Stages window instead of
    accepting it (10-24 21:42: 'Collect Pearl': no Accept Quest confirmed (pressed Continue)).
    Returns (kind, hit, img) with kind "option" / "button", or (None, None, img)."""
    import ocr
    end = time.time() + timeout
    while time.time() < end:
        img = bot.shot()
        if names:
            for text, (x1, y1, x2, y2) in ocr.groups(img, OPTIONS_BOX, gap=6):
                if "accept" in text.lower() and any(_name_score(n, text) >= 0.75 for n in names):
                    return "option", (text, ((x1 + x2) / 2, (y1 + y2) / 2)), img
            green = green_options(img)
            if green:
                return "option", ("green option line", green[0]), img
        b = dialog_button(img, labels)
        if b:
            return "button", b, img
        if done and done():
            break
        time.sleep(0.4)
    return None, None, bot.shot()


def _answer(verb, after, timeout=6, quest_id=None):
    """The server's SC_Task_QuestActionRet with this action (and quest) since `after`, as the
    decoded dict (an "error" key = refused), or None (no answer: tap down or nothing was sent)."""
    import statehook
    end = time.time() + timeout
    while True:
        for _t, _n, d, _p in statehook.messages(after, {"SC_Task_QuestActionRet"}) or []:
            if d and d.get("action") == verb and (quest_id is None or d.get("quest") == quest_id):
                return d
        if time.time() >= end:
            return None
        time.sleep(0.2)


def _snap(bot, label):
    try:
        return bot.save(f"quests-{label}")
    except Exception:
        return "?"


def _done_text(verb, qid):
    import statehook
    t = statehook.task(qid) or {}
    name = f"{t.get('kind', '')} quest '{t.get('name', qid)}'"
    if verb == "handed in":
        return f"handed in {name} (+{t.get('exp', 0)} EXP, +{t.get('silver', 0)} silver)"
    return f"accepted {name} (clear stage {t.get('stage')} x{t.get('need')})"


def act(bot, action, log, q=None, used_ui=None):
    """Hand in ("hand_in": the top green entry of the Current tab) or accept ("accept": an
    available quest's NPC link in the Available tab) one quest: click it, Auto Route walks to the
    NPC, press Complete / Accept Quest (a "Continue" talk page first is paged through). Returns
    the server's answer (the SC_Task_QuestActionRet dict, "quest" = which one) or None."""
    verb = "handed in" if action == "hand_in" else "accepted"
    d = _direct(action, verb, q, log)
    if d is not None:
        return d
    if used_ui is not None:
        used_ui[0] = True
    if not ui.to_town(bot):
        log.append("quests: not in town")
        return None
    img = open_tab(bot, "current" if action == "hand_in" else "available")
    if action == "hand_in":                      # the green "(Complete)" text is the link itself
        entries = tracker_entries(img, "green")
        # The tracker keeps its scroll position and find_accept_link leaves it scrolled down, so on
        # 10-24 19:56 the complete main quest was one entry above the view and the run reported
        # "nothing to hand in" all day (27,500 EXP + 7,460 silver waiting). Walk the list first.
        for arrow in [TRACKER_UP] * 6 + [TRACKER_DOWN] * 6:
            if entries:
                break
            bot.g.click(*arrow)
            time.sleep(0.35)
            img = bot.shot()
            entries = tracker_entries(img, "green")
        spot = (min(entries[0][0] + 45, entries[0][2]), entries[0][4]) if entries else None
        what = entry_text(img, entries[0]) if entries else ""
    else:                                        # the NPC name under the quest title
        q = q or state() or {"available": [], "next_main": None}
        spot, what = find_accept_link(bot, img, q)
        if not spot and q["available"]:          # out of the tracker's view: its NPC in the town
            return accept_at_npc(bot, q["available"][0], log)
    if not spot:
        log.append(f"quests: nothing to {action.replace('_', ' ')} on the tracker ({_snap(bot, 'no-entry')})")
        return None
    t = time.time() - 0.5
    bot.g.click(*spot)                           # Auto Route to the quest's NPC
    want = ["Complete", "Complete Quest"] if action == "hand_in" else ["Accept Quest", "Accept"]
    names = [e["name"] for e in (q or state() or {}).get("available", [])] if action == "accept" else []
    d, pressed = None, []
    for _ in range(4):                           # a talk page ("Continue") can come before the button
        # after an option line the quest's own page (Accept Quest) can take ~10 s to come up
        # (10-25 11:56: the 5-s wait ended before it), and only its button matters then
        opt = any(p.startswith("option") for p in pressed)
        kind, hit, img = _wait_quest(bot, want + ["Continue"], [] if opt else names,
                                     10 if opt else 5 if pressed else DIALOG_WAIT,
                                     done=lambda: _answer(verb, t, 0) is not None)
        if not kind:
            d = _answer(verb, t, 0.5)
            break
        bot.g.click(*hit[1])
        pressed.append(hit[0] if kind == "button" else f"option {hit[0][:24]!r}")
        d = _answer(verb, t, 3 if kind == "option" else (3 if hit[0] == "Continue" else 6))
        if d:
            break
    if d and not d.get("error"):
        log.append(_done_text(verb, d["quest"]))
    elif d:
        log.append(f"{d.get('name', d['quest'])}: server refused ({d['error']} {d.get('error_text', '')}) "
                   f"({_snap(bot, 'refused')})")
    else:
        log.append(f"'{what or '?'}': no {want[0]} confirmed" + (f" (pressed {', '.join(pressed)})" if pressed else
                                                         " (no NPC dialog)") + f" ({_snap(bot, 'unconfirmed')})")
    time.sleep(0.8)
    if d and not d.get("error") and verb == "handed in" and (d.get("quest") or 0) < 16200000:
        _next_main(bot, log)                     # a main quest (16100xxx): its NPC offers the next
    return d


def _direct(action, verb, q, log):
    """The NPC dialog's own Accept Quest / Complete through the client's sender (statehook
    nwQuestAction), for the first quest the server lists as available / completable. The server's
    SC_Task_QuestActionRet confirms it. None: not callable or no answer (then the click flow)."""
    import direct
    q = q or state()
    pool = (q or {}).get("completable" if action == "hand_in" else "available") or []
    if not pool or not direct.available("__nwQuestAction"):
        return None
    quest = pool[0]
    t = time.time() - 0.2
    if direct.call("__nwQuestAction", 1 if action == "hand_in" else 0, quest["id"]) is None:
        return None
    d = _answer(verb, t, 6, quest_id=quest["id"])
    if d and not d.get("error"):
        log.append(_done_text(verb, d["quest"]))
    elif d:
        log.append(f"{quest['name']}: server refused ({d['error']} {d.get('error_text', '')})")
    return d


def _next_main(bot, log):
    """After a main quest's Complete the NPC may offer the next main quest ("Continue"). Accept it
    only when the server state lists it as available (level reached); otherwise close the dialog."""
    b, _img = _wait_dialog(bot, ["Continue", "Accept Quest", "Accept"], timeout=3)
    if b:
        nxt = next((e for e in (state() or {}).get("available", []) if e["kind"] == "main"), None)
        if nxt:
            t = time.time() - 0.5
            bot.g.click(*b[1])
            d = _answer("accepted", t, quest_id=nxt["id"])
            log.append(_done_text("accepted", nxt["id"]) if d and not d.get("error") else
                       f"next main quest '{nxt['name']}': not confirmed ({d})")
    ui.to_town(bot)


def settle(bot, log, q=None, limit=6, used_ui=None):
    """Hand in every quest the server counts as done and accept every available one (at most
    `limit` actions). Returns how many the server confirmed. No clicks when there's nothing to do."""
    done = 0
    for _ in range(limit):
        items = todo(q)
        if not items:
            break
        action = items[0][0]
        d = act(bot, action, log, q, used_ui=used_ui)
        if d and not d.get("error"):
            done += 1
        else:                                     # nothing confirmed: every quest of this kind waits
            for a, e in items:
                if a == action:
                    _failed[(a, e["id"])] = max(time.time(), _failed.get((a, e["id"]), 0))
        q = None                                  # re-read: a hand-in opens new quests
    return done


def summary(q):
    acc = [f"{e['name']} {min(e['progress'], e['need'] or 0)}/{e['need']}" for e in q["accepted"]]
    s = "accepted: " + (", ".join(acc) or "none")
    if q["next_main"]:
        s += f"; next main quest at Lv{q['next_main']['level']}"
    return s


def ready(bot):
    """bot.py asks before each lap: run (and take the game lock) only when the server state has a
    quest to hand in or accept. Reads the tap only: no clicks, no screenshots."""
    return bool(todo())


def run(bot):
    q = state()
    if q is None:
        return "no quest state (tap not live or no login quest info); fights' tracker look covers it"
    if not todo(q):
        return "nothing to hand in or accept; " + summary(q)
    log = []
    used_ui = [False]
    n = settle(bot, log, q, used_ui=used_ui)
    if used_ui[0]:
        ui.to_town(bot)
    q = state() or q
    return f"{n} quest actions confirmed; " + "; ".join(log[-8:]) + "; " + summary(q)
