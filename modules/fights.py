"""Clear the latest main-quest stage, hand in the quest, take the next one, repeat.

Keshav, 2026-10-20: only the latest stage ("maximum output"); never Auto-battle
(spends vitality; its buttons are in safety.FORBIDDEN); never SKIP. Runs as many
stages as it can in one go and as fast as the game allows.

Cycle (all timings are polls, not fixed sleeps):
  town -> quests the server counts as done are handed in and available ones accepted
  (modules/quests.py, from the state tap; the tracker is opened only then) -> Maps -> area ->
  Choose Stages -> the stage (enter_stage: a new stage by its CurrentStage tag, else an accepted
  quest's stage, else the 1-army replay)
  -> in stage: click enemies (walk right if none in reach) -> watch fight -> Confirm
  -> ... last fight drops back to town -> post-stage popups -> next cycle.
  Without the tap: the old tracker look (green "(Complete)" line, "Pass the stage" link).
Unrecognised screens are saved to logs/ and the cycle stops.
"""
import json
import os
import re
import time

import numpy as np

import ui
import vitalityplan
import vision


def _known_level():
    """The server's level, or the last one it gave (progression keeps it; levels never go down):
    the town OCR of the level corner reads nothing at times (10-25 09:59 sellstale was "stuck")."""
    import progression
    try:
        return progression.level()
    except Exception:
        return None

NAME = "fights"
EVERY = 1     # one stage per run, back to back (Keshav 10-26: no idle gaps); fortify's turn comes
              # after every module in bot.py anyway
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CURRENT_TAB = (1113, 171)
QUEST_LINK = (1180, 215)
TRACKER = (1055, 192, 1250, 240)
WALK = (1050, 470)
ENEMY = (1090, 440)
SAFE_MOUSE = (640, 110)
POLL = 0.4
FIGHT_TIMEOUT = 240

R_VICTORY = (380, 150, 880, 330)
R_SKIP = (520, 540, 740, 610)
R_BACK = (1140, 20, 1259, 90)
R_QUEST_BTN = (840, 480, 990, 530)


def find(img, name, region=None, thr=0.85):
    return vision.find(img, name, thr, region=region)


def state(img):
    if find(img, "failure_banner", (480, 200, 780, 280)):
        return "failure"
    if find(img, "victory", R_VICTORY):
        return "victory"
    if (find(img, "skip", R_SKIP) or find(img, "crusade_skip", R_SKIP)
            or find(img, "combat_round", (520, 90, 740, 150), 0.8)):   # scenery can hide SKIP
        return "battle"
    # a stage entered straight from town (direct entry) reads "Back To City" there, not "Back":
    # 12-03 06:22/08:33 two runs saw no stage for 20 s and stopped "stuck" with no reason
    if find(img, "stage_back", R_BACK, 0.8) or find(img, "stage_back_city", R_BACK, 0.75):
        return "stage"
    if find(img, "quest_complete_btn", R_QUEST_BTN) or find(img, "quest_continue_btn", R_QUEST_BTN):
        return "quest_dialog"
    if find(img, "title_choose_stages", (480, 70, 780, 130)):
        return "choose"
    if ui.in_town(img):
        return "town"
    return "unknown"


def wait_state(bot, wanted, timeout):
    end = time.time() + timeout
    while time.time() < end:
        img = bot.shot()
        s = state(img)
        if s in wanted:
            return s, img
        time.sleep(POLL)
    return None, bot.shot()


def close_result(bot, img=None, tries=6):
    """Press a VICTORY / FAILURE panel's Confirm until the panel is gone (Keshav 10-29 09:14: a
    realm FAILURE panel stayed up with the bot gone, "why is the bot stuck here?"): one click can
    land while the panel is still sliding in and the game ignores it, so each try re-finds the
    button and checks the next shot. True once neither panel shows."""
    for _ in range(tries):
        img = img or bot.shot()
        s = state(img)
        if s not in ("victory", "failure"):
            return True
        hit = (ui.result_confirm(img) or find(img, "failure_confirm") or find(img, "victory_confirm")
               or find(img, "confirm_text") or ui.find_text(img, (440, 220, 820, 480), "Confirm"))
        if hit:
            bot.g.click(hit[0], hit[1])
        time.sleep(1.2)
        img = None
    return state(bot.shot()) not in ("victory", "failure")


def complete_line(img):
    """The first green "(Complete)" quest entry in the tracker's Current tab (a point on its text),
    or None. The text is (129, 172, 72): the old test (g - r > 50, 300 px) missed it, so on 10-22
    "Top of the World" and "Collect Algae" stayed complete all day. Used only without the state
    tap; with it, modules/quests.py hands quests in."""
    from modules import quests
    es = quests.tracker_entries(img, "green")
    return (min(es[0][0] + 45, es[0][2]), es[0][4]) if es else None


def snapshot(bot, img, label, log):
    path = os.path.join(HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-fights-{label}.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    log.append(f"stopped on '{label}' ({os.path.basename(path)})")


def quest_dialog(bot, log, timeout=25):
    """Wait for the NPC dialog (Auto Route walks there), Complete then Continue."""
    s, img = wait_state(bot, ("quest_dialog", "choose"), timeout)
    while s == "quest_dialog":
        done = find(img, "quest_complete_btn", R_QUEST_BTN)
        hit = done or find(img, "quest_continue_btn", R_QUEST_BTN)
        bot.g.click(hit[0], hit[1])
        log.append("quest " + ("handed in" if done else "accepted"))
        time.sleep(1)
        s, img = wait_state(bot, ("quest_dialog", "choose", "town"), 6)
    return s


TRACKER = (1055, 180, 1255, 300)
MAPS_BTN = (1197, 42)                  # top-right "Maps" (world map)


def tracker_stage_link(img):
    """The underlined stage link in the quest tracker, found by its blue colour (OCR can't read
    the tracker: small text over an animated NPC). The main quest's "Pass the stage <link>"
    when there is one; between main quests (the next needs Lv94) a side quest's
    "Clear stage <link>", which any-stage daily tasks accept too. Widest blue band wins."""
    x0, y0 = TRACKER[0], TRACKER[1]
    a = np.asarray(img.crop(TRACKER).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (b - r > 55) & (b > 140) & (g > 95)
    bands, cur = [], None
    for y in range(m.shape[0]):
        xs = np.nonzero(m[y])[0]
        if len(xs) >= 4:
            cur = (cur[0], y, min(cur[2], xs.min()), max(cur[3], xs.max())) if cur and y - cur[1] <= 2 else (y, y, xs.min(), xs.max())
            if not bands or bands[-1][0] != cur[0]:
                bands.append(cur)
            else:
                bands[-1] = cur
    bands = [bd for bd in bands if bd[3] - bd[2] >= 40]
    if not bands:
        return None
    y1, y2, xa, xb = max(bands, key=lambda bd: bd[3] - bd[2])
    return x0 + (xa + xb) / 2, y0 + (y1 + y2) / 2


# World map story areas (the map never moves): (lowest level, name, icon to click).
AREAS = [(1, "Ninja Bridge", (1005, 405)), (11, "Death Forest", (622, 425)), (21, "Final Exam Arena", (500, 282)),
         (31, "Eastern Forest", (778, 365)), (40, "Valley of the End", (898, 318)), (51, "Sand Country", (285, 465)),
         (61, "Tenchi Bridge", (360, 285)), (69, "Deer Lair", (560, 140)), (81, "Thunder Gorge", (700, 105)),
         (91, "Top of the World", (648, 228)), (101, "Kage Summit", (365, 195)),
         (111, "Mystical Land", (970, 140)), (121, "Duskland", (242, 118))]


def area_for_level(level):
    """The newest story area the character's level reaches (Lv93 -> Top of the World; 1RI Lv.1015 -> logic Lv.135)."""
    import statehook
    logic = statehook.logic_level(level)
    fit = [a for a in AREAS if a[0] <= min(logic, 150)]
    return fit[-1] if fit else None


_SESSION_CLEARED = set()
CLEARED_PATH = os.path.join(HERE, "data", "fights_cleared.json")
STORY_STAGES_PATH = os.path.join(HERE, "data", "story_stages.json")
_STORY_STAGES_CACHE = None
_CLEARED_LOADED = False


def _load_cleared():
    global _CLEARED_LOADED
    if not _CLEARED_LOADED:
        _CLEARED_LOADED = True
        try:
            data = json.load(open(CLEARED_PATH, encoding="utf-8"))
            _SESSION_CLEARED.update(int(x) for x in (data.get("cleared") or []))
        except (OSError, ValueError, TypeError):
            pass
    return _SESSION_CLEARED


def _record_cleared(stage_id):
    if not stage_id:
        return
    cleared = _load_cleared()
    sid = int(stage_id)
    if sid in cleared:
        return
    cleared.add(sid)
    tmp = CLEARED_PATH + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"cleared": sorted(cleared)}, f)
        os.replace(tmp, CLEARED_PATH)
    except OSError:
        pass


def _story_stages_db():
    global _STORY_STAGES_CACHE
    if _STORY_STAGES_CACHE is None:
        try:
            _STORY_STAGES_CACHE = json.load(open(STORY_STAGES_PATH, encoding="utf-8")).get("stages") or []
        except (OSError, ValueError):
            _STORY_STAGES_CACHE = []
    return _STORY_STAGES_CACHE


def _tap_level():
    import statehook
    lv = statehook.level()
    if lv:
        return lv
    d = statehook.latest("SC_Account_CharInfoNtf") or {}
    return d.get("level")


def latest_passed_card(img):
    """Stage picker with every open stage passed (the next one locked, e.g. "Lv.94 required"):
    the picture of the highest-numbered unlocked chapter card. Keshav: "keep on playing the
    latest stage"."""
    import ocr
    locked_x = [(x1 + x2) / 2 for t, (x1, y1, x2, y2) in ocr.groups(img, (280, 300, 1000, 340))
                if "required" in t.lower()]
    cards = [(c, x) for c, x in chapter_numbers(img) if not any(abs(x - lx) < 60 for lx in locked_x)]
    return (max(cards)[1] + 5, 400) if cards else None


# The newest story stage with ONE army (a single boss group), by the level that opens it: it pays
# about the same EXP per entry as the newest 3-army stage in about half the time (10-22, 15110007:
# ~39k EXP in ~50 s = 47k/min vs 15110010: ~40k in ~90 s = 27k/min; docs/level-up.md). Its card
# reads "Chapter <id % 1000>" in the latest area's stage picker.
ONE_ARMY = {94: 15110007, 98: 15110015, 100: 15110019, 103: 15111005, 108: 15111015,
            109: 15111017, 110: 15111019}
PICKER_LEFT = (270, 400)                       # the picker's page arrows
PICKER_RIGHT = (990, 400)


def _worldmap_stars():
    """Server stage stars from SC_Enter_WorldMap (live tap first, else persisted state.db)."""
    import state, statehook
    d = statehook.latest("SC_Enter_WorldMap") or state.latest("SC_Enter_WorldMap")
    return d.get("stage_stars") if d and "stage_stars" in d else None


def _story_stages_up_to(level):
    """Ordered list of story stage IDs unlocked at `level`, using TBlockPoint's exact FTransLevel
    (when level >= 1000) or FLevel (when level < 1000) from data/story_stages.json."""
    if not level:
        return None
    lv = int(level)
    db = _story_stages_db()
    if db:
        if lv >= 1000:
            return [int(r["id"]) for r in db if int(r.get("trans_lv") or 0) <= lv]
        return [int(r["id"]) for r in db if int(r.get("lv") or 999) <= lv]
    # Fallback to level_unlocks.json only if data/story_stages.json is absent
    import statehook
    try:
        unlocks = json.load(open(os.path.join(HERE, "data", "level_unlocks.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    story_lvs = sorted(int(k) for k, es in unlocks.items() if k.isdigit()
                       and any(e.get("kind") == "story_stages" for e in es))
    if not story_lvs:
        return None
    cap_lv = min(statehook.logic_level(lv), max(story_lvs))
    out = []
    for k in story_lvs:
        if k > cap_lv:
            break
        for e in unlocks[str(k)]:
            if e.get("kind") == "story_stages":
                out.extend(int(st) for st in e.get("stages", []))
    return out


def _next_uncleared_stage(level, skip_refused=False):
    """First unlocked story stage ID not yet cleared (stars <= 0 and not persisted cleared)."""
    stars = _worldmap_stars()
    need = _story_stages_up_to(level)
    if stars is None or not need:
        return None
    cleared = _load_cleared()
    now = time.time()
    for st in need:
        if stars.get(st, 0) > 0 or st in cleared:
            continue
        if skip_refused and now - _direct_refused.get(st, 0) < 6 * 3600:
            continue
        return st
    return None


def all_passed(level):
    """True when the server shows every story stage open at `level` cleared (stars > 0): the
    stage stars in SC_Enter_WorldMap (sent as the world map opens) plus persisted direct clears
    against data/story_stages.json (exact FTransLevel for 1RI+, FLevel pre-RI). None without tap."""
    stars = _worldmap_stars()
    need = _story_stages_up_to(level)
    if stars is None or not need:
        return None
    cleared = _load_cleared()
    return all((stars.get(st, 0) > 0 or st in cleared) for st in need)


PREFER_ONE_ARMY = False       # Keshav 11-04: Vitality is the limit, not time: 3-army stages drop about 3.5x the Spirit Jade


def one_army_stage(level):
    if not PREFER_ONE_ARMY:
        return None
    lv = max((k for k in ONE_ARMY if level and k <= level), default=None)
    return ONE_ARMY[lv] if lv else None


def chapter_numbers(img):
    """[(chapter number, card x)] from the stage picker's label line. OCR mangles the word
    ("'Chapter", "iCha?ter", "Cliapteru" on 10-22) but reads the number cleanly, so the digit
    groups are used; a lock card's "Lv.96 required" has letters and is left out."""
    import ocr
    for region, scale in (((280, 300, 1000, 322), None), ((280, 296, 1000, 326), 2)):
        out = []
        groups = ocr.groups(img, region) if scale is None else ocr.groups(img, region, scale=scale)
        for t, (x1, y1, x2, y2) in groups:
            s = t.strip().lower()
            m = re.fullmatch(r"\W*(?:[a-z\W]*?ter\w?)?\W*([0-9oil]{1,3})\W*", s)
            if m:
                num = int(m.group(1).translate(str.maketrans("oil", "011")))
                out.append((num, x2 - 18 if (x2 - x1) > 20 else (x1 + x2) / 2 - 18))
        if out:
            return out
    return []


def chapter_card(img, n):
    """The picture of the stage card labelled "Chapter <n>", or None."""
    return next(((x, 400) for c, x in chapter_numbers(img) if c == n), None)


def goto_chapter(bot, n, pages=5):
    """In the stage picker (6 cards a page): turn pages toward the card "Chapter <n>" and return
    (its picture's point or None, page turns made: negative = left), so a caller can turn back."""
    turns, blank, misses = 0, 0, 0
    while abs(turns) <= pages:
        img = bot.shot()
        nums = chapter_numbers(img)
        card = next(((x, 400) for c, x in nums if c == n), None)
        if card:
            return card, turns
        if not nums:                              # the cards draw a moment after the picker opens
            blank += 1
            if blank > 8:
                break
            time.sleep(POLL)
            continue
        left = n < min(c for c, _ in nums)
        if not left and n < max(c for c, _ in nums):
            misses += 1                           # in this page's range: OCR missed its label
            if misses > 2:
                break
            time.sleep(POLL)
            continue
        bot.g.click(*(PICKER_LEFT if left else PICKER_RIGHT))
        turns += -1 if left else 1
        time.sleep(0.8)
    return None, turns


def area_of_stage(stage):
    """World-map area of a story stage id (151AACCC: AA = area number, 15110009 -> Top of the
    World), or None when AREAS doesn't list it (a newer area: found by its level text)."""
    k = (int(stage) // 1000) % 100
    return AREAS[k - 1] if 1 <= k <= len(AREAS) else None


def latest_area(img, with_level=False):
    """On the world map (Maps): the stage area with the highest level range, e.g.
    "Top of the World (Lv.91~100)". Trial sites ("Lv.90 Trial") are skipped. Returns the
    point to click (the area's icon, above its name and level line) or None."""
    import ocr
    best = None
    for text, (x1, y1, x2, y2) in ocr.groups(img, (0, 60, 1259, 590)):
        if "trial" in text.lower():
            continue
        # OCR reads the map's 1 and 0 as I and O at times: "(LV.IOI-IIO)" for Kage Summit (11-29:
        # the newest area was missed, Thunder Gorge clicked, 20 s lost before the fallback)
        m = re.search(r"L[VvU][.,:]?\s*([\dIOl]{1,3})\s*[^\dIOl]{1,3}\s*([\dIOl]{0,3})", text)
        if m:
            lo = int(m.group(1).translate(str.maketrans("IOl", "101")))
            if best is None or lo > best[0]:
                best = (lo, (x1 + x2) / 2 - 10, y1 - 45)
    return (best if with_level else best[1:]) if best else None


def open_world_map(bot):
    """Town -> Maps (the world map). The click can land mid-transition, so up to 3 tries; on as
    soon as the town goes (its icons draw just after)."""
    for _ in range(3):
        bot.g.click(*MAPS_BTN)
        end = time.time() + 3
        while time.time() < end and ui.in_town(bot.shot()):
            time.sleep(0.3)
        time.sleep(0.4)
        if not ui.in_town(bot.shot()):
            return True
    return False


def map_to_latest_stage(bot, log, stage=None):
    """No stage link in the quest tracker (between main quests): Maps -> the newest area ->
    its stage picker. Keshav: "when there is no stage picker go the latest stage".
    With `stage` (an accepted quest's stage): that stage's area (the same one, but for a quest
    left over from an older area)."""
    if not ui.to_town(bot):
        return None
    from modules import sellstale, quiz
    level = _tap_level()
    for _ in range(3):                           # right after a quest hand-in the corner can be mid-fade
        if level:
            break
        level = _known_level() or sellstale.char_level(bot.shot())
        if not level:
            time.sleep(1.5)
    level = level or quiz._last_level()
    open_world_map(bot)
    known = area_of_stage(stage) if stage else None
    if not known and level:
        import statehook
        logic_lv = statehook.logic_level(level)
        known = area_for_level(level)
        if known and logic_lv > known[0] + 9:
            # past the table's newest area: a newer one only if the map shows one with a higher
            # level (11-29 Lv116: OCR read Kage Summit's label as "LV.IOI-IIO" or not at all, so
            # Thunder Gorge was clicked and 20 s lost before the fallback)
            newer = latest_area(bot.shot(), with_level=True)
            if newer and newer[0] > known[0] + 9:  # areas step by ~10; a split "(Lv.110" of a trial is not one
                known = None
    if known and _LOCKED.get(known[1], 0) > time.time():
        if not _area_unlocked_by_server(known[1], level):
            import statehook
            logic_lv = statehook.logic_level(level)
            prev = [a for a in AREAS if a[0] <= logic_lv and a[1] != known[1]]
            known = prev[-1] if prev else known      # its stages still locked (tried < 3 h ago)
    if known:
        area = known[2]                          # e.g. Lv93 -> Top of the World (Lv91-100)
    else:
        area = latest_area(bot.shot())           # a newer area than the table knows: by its level text
    if not area:
        snapshot(bot, bot.shot(), "no-latest-area", log)
        return None
    srv_ok = _area_unlocked_by_server(known[1], level) if known else False
    bot.g.click(*area)
    s, _ = wait_state(bot, ("choose", "quest_dialog"), 60 if (s_prev_ok(known) or srv_ok) else 20)
    if s is None and srv_ok:
        bot.g.click(*area)
        s, _ = wait_state(bot, ("choose", "quest_dialog"), 30)
    log.append(f"{known[1] if known else 'latest area'} via Maps")
    if s is None and level:
        import statehook
        logic_lv = statehook.logic_level(level)
        # a new area whose stages a main quest still locks (10-26 Lv.101: Kage Summit opened no
        # stage picker for 2 h, every fights run "stuck"): replay in the area before it
        prev = [a for a in AREAS if a[0] <= logic_lv and a[2] != area]
        if known and not srv_ok:
            _LOCKED[known[1]] = time.time() + 3 * 3600
        if prev:
            ui.to_town(bot)
            open_world_map(bot)
            bot.g.click(*prev[-1][2])
            s, _ = wait_state(bot, ("choose", "quest_dialog"), 60)
            log.append(f"no stages yet: {prev[-1][1]} instead")
    return s


_LOCKED = {}          # area name -> until when its stages are known to be locked (no picker)


def _area_unlocked_by_server(area_name, level):
    """True when SC_Enter_WorldMap already holds cleared stars for a stage in `area_name`'s level band."""
    import json, statehook
    d = statehook.latest("SC_Enter_WorldMap") or {}
    stars = d.get("stage_stars") or {}
    if not stars or not level:
        return False
    area_row = next((a for a in AREAS if a[1] == area_name), None)
    logic_lv = statehook.logic_level(level)
    if not area_row or logic_lv < area_row[0]:
        return False
    lo, hi = area_row[0], min(area_row[0] + 9, logic_lv)
    try:
        with open(os.path.join(HERE, "data", "level_unlocks.json"), encoding="utf-8") as f:
            unlocks = json.load(f)
    except (OSError, ValueError):
        return False
    return any(stars.get(st, 0) > 0 for lv, es in unlocks.items()
               if lv.isdigit() and lo <= int(lv) <= hi
               for e in es if e.get("kind") == "story_stages" for st in e.get("stages", []))


def _highest_cleared_stage(level):
    """Highest cleared unlocked story stage ID at `level` from SC_Enter_WorldMap + persisted clears."""
    stars = _worldmap_stars()
    need = _story_stages_up_to(level)
    if stars is None or not need:
        return None
    cleared = _load_cleared()
    passed = [st for st in need if stars.get(st, 0) > 0 or st in cleared]
    return max(passed) if passed else None


def s_prev_ok(known):
    """A long wait only for an area the bot has entered before (a new one answers fast or not at all)."""
    return bool(known) and known != AREAS[-1]


# The quest tracker is looked at every TRACKER_EVERY runs while it shows no stage quest (each look
# cost ~5 s of a ~41 s replay on 10-22); a level change (new quests) makes the next run look.
TRACKER_EVERY = 10
_tracker = {"level": None, "skip": 0}


def to_stage_picker(bot, log, stage=None):
    """Into a stage picker. With the state tap, the quest tracker is opened only when the server
    has a quest to hand in or accept (modules/quests.py: nothing on a timer), then Maps -> the area
    (of `stage`, an accepted quest's stage, else the newest). Without the tap, the old look: the
    tracker's green "(Complete)" line, then its stage link, every TRACKER_EVERY runs."""
    s = state(bot.shot())
    if s in ("choose", "stage"):
        return s
    if s == "quest_dialog":
        s = quest_dialog(bot, log)
        if s == "choose":
            return s
    if s != "town" and not ui.to_town(bot):
        return None
    from modules import quests
    q = quests.state()
    if q is not None:
        if quests.todo(q):
            try:
                quests.settle(bot, log, q)
            except Exception as e:              # a quest step must never stop fights (12-02: 68
                log.append(f"quest step failed ({e!r})")   # runs lost to one OCR crash)
            s = state(bot.shot())
            if s == "stage":
                return s
            if s != "town" and not ui.to_town(bot):
                return None
        return map_to_latest_stage(bot, log, stage)
    level = _tap_level()
    if _tracker["level"] == level and _tracker["skip"] > 0:
        _tracker["skip"] -= 1                   # no stage quest at the last look: straight to Maps
        return map_to_latest_stage(bot, log)
    bot.g.click(*CURRENT_TAB)
    time.sleep(0.5)
    done = complete_line(bot.shot())
    if done:
        bot.g.click(*done)                     # Auto Route to the quest NPC
        s = quest_dialog(bot, log)
        if s == "choose":                      # accepting the next quest routes to its stage
            return s
        bot.g.click(*CURRENT_TAB)
        time.sleep(0.5)
    link = tracker_stage_link(bot.shot())
    if not link:                               # no main or side stage quest right now
        _tracker.update(level=level, skip=TRACKER_EVERY - 1)
        return map_to_latest_stage(bot, log)
    _tracker.update(level=level, skip=0)
    bot.g.click(*link)                         # "Pass the stage ..." / "Clear stage ..." -> Auto Route
    s, img = wait_state(bot, ("choose", "quest_dialog"), 60)   # auto-route walks can take a while
    if s == "quest_dialog":
        s = quest_dialog(bot, log)
    return s


_entry = {"new": False, "quest": None}   # the last enter_stage: a new (uncleared) stage / a quest's stage


STAGE_CITIES = os.path.join(HERE, "data", "stage_cities.json")


def _cities():
    try:
        return json.load(open(STAGE_CITIES, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _learn_city(since):
    """Remember the city the server gave for a stage entered by clicks (SC_Enter_Hurdle), for
    direct replays of that stage."""
    import statehook
    r = statehook.latest("SC_Enter_Hurdle", since=since)
    if r and not r.get("error") and r.get("city") and r.get("stage"):
        _entry["stage"] = int(r["stage"])
        c = _cities()
        if c.get(str(r["stage"])) != r["city"]:
            c[str(r["stage"])] = r["city"]
            json.dump(c, open(STAGE_CITIES, "w", encoding="utf-8"), indent=0, sort_keys=True)


_direct_refused = {}      # stage -> when the server refused its direct entry


def _enter_direct(bot, stage, log):
    """A cleared stage straight from town through the client's own stage-entry write
    (statehook nwEnterStage; Keshav 10-23 "optimize ... for speed with these new clicks"), instead
    of Maps -> area -> chapter page -> card. True in the stage, False on a refusal, None when it
    can't be used (no learned city, no callback, a battle running): the click flow then enters.
    A 2-4 s pause in town first keeps the pace a person's (docs/speed-fights.md)."""
    import random
    import direct
    import statehook
    cities = _cities()
    city = cities.get(str(stage))
    if not city:
        # stage ids are 151AACCC (AA = area): every stage of an area has city 15100000 + AA
        # (verified in 01000000.bin through Area 15: 15113xxx->15100013, 15114xxx->15100014, 15115xxx->15100015).
        city = next((c for st, c in cities.items() if int(st) // 1000 == stage // 1000), None)
        if not city and 15101001 <= int(stage) <= 15199999:
            city = 15100000 + (int(stage) // 1000) % 100
    refused = _direct_refused.get(stage)
    # why it can't go in directly is logged (12-03 09:33/10:05: a quest stage silently went via Maps,
    # its card wasn't found and the latest stage was replayed instead, Vitality not on the quest)
    if not city:
        return _no_direct(log, stage, "no learned city")
    if refused and time.time() - refused < 6 * 3600:
        return _no_direct(log, stage, "refused < 6 h ago")
    if not direct.available("__nwEnterStage"):
        return _no_direct(log, stage, "no sender in this game load")
    vit = vitalityplan.spendable("daily" if _FOR_DAILY[0] else "stages")   # Keshav 10-28 order
    if vit is not None and vit < 1:
        return _no_direct(log, stage, f"spendable Vitality {vit}")
    if not ui.to_town(bot):
        return _no_direct(log, stage, "not in town")
    time.sleep(random.uniform(2.0, 4.0))
    t = time.time()
    rc = direct.call("__nwEnterStage", city, stage)
    if rc == 2:                                   # a battle (or a scene the game counts as one) still
        time.sleep(3)                             # winding down, e.g. just out of Yggdrasil: once more
        t = time.time()
        rc = direct.call("__nwEnterStage", city, stage)
    if rc != 0:
        return _no_direct(log, stage, f"sender returned {rc}")   # 2 = a battle is running
    r = statehook.wait_for("SC_Enter_Hurdle", t, timeout=5)
    if not r or r.get("error") or r.get("stage") != stage:
        log.append(f"direct entry of {stage} refused ({r}): clicks for it for 6 h")
        _direct_refused[stage] = time.time()
        return None                               # the click flow enters it this lap
    s, img = wait_state(bot, ("stage",), 20)
    if s == "stage":
        log.append(f"entered {stage} directly")
    else:                                         # never a silent stop (12-03: "stuck: ...; " twice)
        snapshot(bot, img, "direct-entry-no-stage", log)
    return s == "stage"


def _no_direct(log, stage, why):
    log.append(f"direct entry of {stage} not used: {why}")
    return None


def enter_stage(bot, log):
    t_enter = time.time()
    ok = _enter_stage(bot, log)
    if ok:
        _learn_city(t_enter)
    return ok


def _enter_stage(bot, log):
    """Into the next stage worth its Vitality, in this order:
    1. a new (never cleared) stage: the picker's Current Stage tag (unless lost today);
    2. an accepted quest's stage short of its count (quests.stage_wanted(): main first, then the
       side quest closest to done); the same entry pays the stage and counts toward the quest;
    3. the newest 1-army stage (ONE_ARMY; same EXP per entry as a 3-army one, half the time),
       else the latest card.
    2 and 3 are replays: only while data/vitality_policy.json allows them."""
    from modules import quests, sellstale
    import progression
    _entry.update(new=False, quest=None, stage=None)
    level = _tap_level()
    new_ok, why = progression.can_try("story", f"lv{level}", retry="daily")
    passed = all_passed(level)
    quest = quests.stage_wanted() if replays_allowed() else None
    if quest and level:
        unlocked_stages = _story_stages_up_to(level)
        if unlocked_stages and int(quest["stage"]) not in set(unlocked_stages):
            quest = None                        # accepted quest stage locked at current level (e.g. 1RI Lv.20)
    # 1. Uncleared story stage: settle prerequisite quests first (TBlockPoint.FTaskId), then enter via __nwEnterStage
    nxt_stage = _next_uncleared_stage(level, skip_refused=True) if (new_ok and passed is False) else None
    if nxt_stage:
        if quests.todo():
            _settle_quests(bot, log)
        got = _enter_direct(bot, nxt_stage, log)
        if got is not None:
            if got:
                _entry["new"] = True
                _entry["stage"] = nxt_stage
                log.append(f"new story stage {nxt_stage}")
            return got
    # 2. A replay of a cleared stage goes straight in when its city is known (direct sends)
    if passed is not None and replays_allowed():
        wm_stars = _worldmap_stars() or {}
        cleared_set = _load_cleared()
        quest_cleared = bool(quest and (wm_stars.get(quest["stage"], 0) > 0 or quest["stage"] in cleared_set))
        nxt_unblocked = _next_uncleared_stage(level, skip_refused=True) if (new_ok and passed is False) else None
        replay_ok = passed or not new_ok or nxt_unblocked is None
        target = quest["stage"] if quest and (replay_ok or quest_cleared) else (
            (one_army_stage(level) or _highest_cleared_stage(level)) if replay_ok else None)
        if target:
            got = _enter_direct(bot, target, log)
            if got is not None:
                if got:
                    _entry["stage"] = target
                if got and quest and target == quest["stage"]:
                    _entry["quest"] = quest
                    log.append(f"quest stage {quest['stage']} for '{quest['name']}' ({quest['progress']}/{quest['need']})")
                return got
    s = to_stage_picker(bot, log, quest["stage"] if quest and (passed or not new_ok) else None)
    if s == "stage":
        return True
    if s != "choose":
        snapshot(bot, bot.shot(), "no-stage-picker", log)
        ui.to_town(bot)
        return False
    if not level:
        level = _known_level() or sellstale.char_level(bot.shot())
        new_ok, why = progression.can_try("story", f"lv{level}", retry="daily")
    if passed is None:                          # the world map's stage stars came as it opened
        passed = all_passed(level)              # (10-22 23:06: first lap after a reload replayed
        if replays_allowed():                   # the tagged 3-army stage instead of the quest's)
            quest = quests.stage_wanted()
    tag = None
    if not new_ok:
        log.append(f"new stage: {why}")          # lost at this level today: replay meanwhile
    if new_ok and not passed:                   # a new stage to clear: follow the game's tag or page to nxt_stage
        for _ in range(10):
            tag = find(bot.shot(), "current_stage_tag", None, 0.8)
            if tag:
                break
            time.sleep(POLL)
        if not tag:
            nxt_stage = _next_uncleared_stage(level)
            if nxt_stage and area_of_stage(nxt_stage) in (None, area_for_level(level)):
                card, _turns = goto_chapter(bot, nxt_stage % 1000)
                if card:
                    log.append(f"new story stage {nxt_stage} (paged)")
                    bot.g.click(*card)
                    _entry["new"] = True
                    _entry["stage"] = nxt_stage
                    s, _ = wait_state(bot, ("stage",), 30)
                    return s == "stage"
            else:
                for _pg in range(3):
                    bot.g.click(*PICKER_RIGHT)
                    time.sleep(0.8)
                    tag = find(bot.shot(), "current_stage_tag", None, 0.8)
                    if tag:
                        break
    if tag:
        bot.g.click(tag[0], tag[1] + 140)
        _entry["new"] = True
        s, _ = wait_state(bot, ("stage",), 30)
        return s == "stage"
    if quest and (passed or not new_ok or area_of_stage(quest["stage"]) in (None, area_for_level(level))):
        card, turns = goto_chapter(bot, quest["stage"] % 1000)
        if card:
            log.append(f"quest stage {quest['stage']} for '{quest['name']}' ({quest['progress']}/{quest['need']})")
            bot.g.click(*card)                  # the card's picture (never its Auto-battle button)
            _entry["quest"] = quest
            s, _ = wait_state(bot, ("stage",), 30)
            return s == "stage"
        quests.stage_missing(quest)
        log.append(f"quest stage {quest['stage']} ('{quest['name']}'): card not found")
        for _ in range(abs(turns)):              # back to the page it opened on
            bot.g.click(*(PICKER_RIGHT if turns < 0 else PICKER_LEFT))
            time.sleep(0.8)
    for _ in range(10):                         # the cards draw a moment after the picker opens
        img = bot.shot()
        latest = latest_passed_card(img)
        if latest:
            break
        time.sleep(POLL)
    if not latest:
        if new_ok:
            tag = find(bot.shot(), "current_stage_tag", None, 0.75)
            if tag:
                bot.g.click(tag[0], tag[1] + 140)
                _entry["new"] = True
                s, _ = wait_state(bot, ("stage",), 30)
                if s == "stage":
                    return True
        log.append("no CurrentStage card")
        ui.to_town(bot)
        return False
    target = one_army_stage(level)
    card, turns = goto_chapter(bot, target % 1000, pages=3) if target else (None, 0)
    if card:
        log.append(f"all open stages passed: replaying the 1-army stage {target}")
        bot.g.click(*card)                      # the card's picture (never its Auto-battle button)
    else:
        for _ in range(abs(turns)):
            bot.g.click(*(PICKER_RIGHT if turns < 0 else PICKER_LEFT))
            time.sleep(0.8)
        log.append("all open stages passed: replaying the latest")
        bot.g.click(*(latest_passed_card(bot.shot()) or latest))
    s, _ = wait_state(bot, ("stage",), 30)
    return s == "stage"


SKIP_TEXT = (490, 245, 765, 300)   # "Consume one skip card to skip battle(You owned 1382 skil card now)"
SKIP_CONFIRM_BOX = (520, 365, 620, 405)
SKIP_CANCEL_BOX = (640, 365, 750, 405)


def skip_with_card(bot, img, log):
    """Press SKIP and pay one Skip Card (Keshav 2026-10-22: in Trials, "skip trials only when
    fights are getting long"; he has ~1,380 cards). The card dialog is confirmed only if it asks
    for a skip card, shows how many are owned (more than 0) and says nothing of gold; anything
    else is cancelled. Returns True if the fight was skipped."""
    import ocr
    import safety
    hit = find(img, "skip", R_SKIP)
    if not hit:
        return False
    with safety.allowing("skip"):
        bot.g.click(hit[0], hit[1])
    time.sleep(0.8)
    after = bot.shot()
    text = ocr.read(after, SKIP_TEXT).lower()
    owned = re.search(r"owned[\s|]*(\d+)", text)   # OCR joins the lines with " | "
    conf = ui.find_text(after, SKIP_CONFIRM_BOX, "confirm")
    if "skip card" in text and "gold" not in text and owned and int(owned.group(1)) > 0 and conf:
        with safety.allowing("skipcard_confirm"):
            bot.g.click(*conf)
        log.append(f"long fight: skipped with a skip card ({int(owned.group(1)) - 1} left)")
        return True
    if conf or vision.find(after, "skipcard_dialog", 0.8):
        snapshot(bot, after, "skip-dialog-unclear", log)
        cancel = vision.find(after, "skipcard_cancel", 0.85) or ui.find_text(after, SKIP_CANCEL_BOX, "cancel")
        if cancel:
            bot.g.click(cancel[0], cancel[1])
        return False
    log.append("long fight: SKIP needed no card")
    return True


def fight_once(bot, log, skip_context=None, card_skip_after=None):
    """Engage the next group and win. Returns 'won', 'cleared', 'post-stage' or 'stop'.

    skip_context: press SKIP in the fight (e.g. "realm", where Keshav says it's free).
    card_skip_after: seconds after which a fight still going is skipped with a Skip Card
    (Trials only, Keshav 2026-10-22). Story stages pass neither: never SKIP there."""
    probes = (ENEMY, ENEMY, ENEMY, ENEMY, (1120, 440), (980, 460), (1160, 440), (1050, 470))
    for target_xy in probes:
        bot.g.move(*SAFE_MOUSE)
        bot.g.click(*target_xy)
        # 1.8 s, not 3: when the click doesn't reach a group the party just stands there (10-25
        # timing pass: ENEMY -> WALK took a median 4.0 s over 764 groups; screenshots show the
        # party idle until WALK); a battle that does start shows its screen within ~1 s
        s, img = wait_state(bot, ("battle", "victory", "town", "unknown"), 1.8)
        if s in ("battle", "victory"):
            break
        if s == "town":
            return "cleared"
        bot.g.click(*WALK)
        time.sleep(1.2)
    else:
        snapshot(bot, bot.shot(), "no-enemy", log)
        return "stop"
    t0 = time.time()
    if skip_context:
        end = time.time() + FIGHT_TIMEOUT
        s, img = None, None
        while time.time() < end:
            img = bot.shot()
            s = state(img)
            if s in ("victory", "town", "failure"):
                break
            if s == "battle":
                ui.battle_step(bot, skip_context, img)
            time.sleep(1.2 if s == "battle" else POLL)
    else:
        # wait for the end; a skill animation (full-screen flash) reads as "unknown" for a few
        # seconds, so only an unknown screen lasting 8 s counts as the end (2026-10-21)
        end = time.time() + FIGHT_TIMEOUT
        s, img, unknown_since, card_tried = None, None, None, False
        while time.time() < end:
            img = bot.shot()
            s = state(img)
            if s in ("victory", "town", "failure"):
                break
            if card_skip_after and not card_tried and s == "battle" and time.time() - t0 > card_skip_after:
                card_tried = True                 # one try per fight: a cancelled dialog isn't retried
                if skip_with_card(bot, img, log):
                    end = time.time() + 30
                continue
            if s == "unknown":
                unknown_since = unknown_since or time.time()
                if time.time() - unknown_since > 8:
                    break
            else:
                unknown_since = None
            time.sleep(1.8 if s == "battle" else POLL)
    if s == "failure":
        snapshot(bot, img, "lost", log)
        close_result(bot, img)
        return "lost"
    if s != "victory":
        snapshot(bot, img, f"fight-{s or 'timeout'}", log)
        return "stop"
    hit = (find(img, "victory_confirm") or find(img, "confirm_text")
           or ui.find_text(img, (440, 220, 820, 400), "Confirm"))   # templates can miss at another scale
    if not hit:
        bot.g.move(1250, 645)
        time.sleep(0.4)
        img = bot.shot()
        hit = (find(img, "victory_confirm") or find(img, "confirm_text")
               or ui.find_text(img, (440, 220, 820, 400), "Confirm"))
    if not hit:
        snapshot(bot, img, "no-victory-confirm", log)
        return "stop"
    bot.g.click(hit[0], hit[1])
    time.sleep(1.2)
    close_result(bot)                      # a click while the panel slides in is ignored
    log.append(f"won in {time.time() - t0:.0f}s")
    s, img = wait_state(bot, ("stage", "town", "unknown"), 10)
    if s == "town":
        return "cleared"
    if s == "unknown":
        return "post-stage"
    return "won"


def ultimate_completion(bot, img, log=None):
    """The "Ultimate Completion" screen after a stage: open ONE card (EXP, silver, sometimes
    vitality) - only while all three are still closed, so a second (maybe paid) card is
    never opened - then "Click anywhere to Return to the City". True if it was showing.
    Found by templates: OCR sometimes reads nothing on this screen."""
    if not vision.find(img, "ultimate_evaluation", 0.85):
        return False
    import statehook
    cards = vision.find_all(img, "ultimate_open", 0.8, region=(430, 480, 830, 540))
    end = time.time() + 2.5
    while 0 < len(cards) < 3 and time.time() < end:
        # the cards are still dealing in: wait for all three instead of returning to the city
        # and coming back (10-25 timing pass: 124 stages lost 4.9 s each that way, and the card)
        time.sleep(0.25)
        cards = vision.find_all(bot.shot(), "ultimate_open", 0.8, region=(430, 480, 830, 540))
    if len(cards) == 3:
        opened_card = False
        for idx, card in enumerate(sorted(cards)[:2]):
            if idx and statehook.latest("SC_LOBBY_Hurdle_ReceiveChestRet", since=t):
                opened_card = True
                break
            x, y, _ = card
            t = time.time()
            bot.g.click(x, y)
            if statehook.wait_for("SC_LOBBY_Hurdle_ReceiveChestRet", t, timeout=2.5):
                opened_card = True
                time.sleep(0.6)                      # the card's flip
                break
            time.sleep(1.0)
            if len(vision.find_all(bot.shot(), "ultimate_open", 0.8, region=(430, 480, 830, 540))) < 3:
                opened_card = True
                break
        if opened_card and log is not None:
            log.append("ultimate completion card opened")
    bot.g.click(640, 610)                        # "Click anywhere to Return to the City"
    end = time.time() + 3
    while time.time() < end and not vision.find(bot.shot(), "town_bar", 0.8, region=(0, 560, 1259, 650)):
        time.sleep(0.3)
    return True


def post_stage(bot, log):
    """After the last fight of a stage: the cloud transition, then "Ultimate Completion" with
    three cards. Open ONE card (EXP, silver, sometimes vitality; the others are never opened),
    then "Click anywhere to Return to the City". Keeps looking for ~25 s, because the cards
    only appear once the transition ends."""
    opened = False
    end = time.time() + 25
    img = bot.shot()
    while time.time() < end:
        img = bot.shot()
        if state(img) in ("town", "quest_dialog", "choose", "stage", "battle"):
            return True
        if os.path.exists(os.path.join(vision.TPL_DIR, "ultimate_claim.png")):
            hit = find(img, "ultimate_claim")
            if hit:
                bot.g.click(hit[0], hit[1])
                log.append("ultimate ability claimed")
                time.sleep(1.5)
                continue
        if ultimate_completion(bot, img, log):
            opened = True
            continue
        if ui.find_text(img, (470, 255, 790, 310), "event has started", exact=False):
            return True                          # back in town; an event invite popup covers it
        if ui.find_text(img, (300, 330, 960, 385), "anywhere", exact=False):
            bot.g.click(640, 610)
            time.sleep(3)
            continue
        if vision.find(img, "town_bar", 0.8, region=(0, 560, 1259, 650)):     # town under a toast (10-22: "Now you have enough
            ui.to_town(bot)                        # S. Abilities to light S. Points" with an X)
            return True
        time.sleep(1.5)
    snapshot(bot, img, "post-stage-popup", log)
    return False


VITALITY_POLICY = os.path.join(HERE, "data", "vitality_policy.json")


def ready(bot):
    """Something to fight: replays allowed, Vitality left beyond the Jinchuriki Battle reserve
    (unknown counts as yes) and no trial left today (they go first). With nothing
    to fight the bot's idle time goes to Yggdrasil (Keshav 10-26), not to fights runs that do
    nothing."""
    vit = vitalityplan.spendable("daily" if _FOR_DAILY[0] else "stages")   # Keshav 10-28 order
    from modules import timed, trials
    now = timed._now()
    if any(n == "konoha_conquest_battle" and timed._in_window(s, e, now) for n, _y, s, e in timed.EVENTS):
        return False                            # the bot sits in the Conquest map: 3 'no-enemy' stops a night (11-06/07)
    if trials.blocks_fights(bot):
        return False                            # Keshav 10-27: trials first, for their resources
    return (replays_allowed() or all_passed(_tap_level()) is False) and (vit is None or vit >= 1)


def replays_allowed():
    """Keshav's switch for replaying cleared stages (data/vitality_policy.json "replays"; default
    on). Off while he decides whether to save Vitality for the monthly pet event (Discord, 10-22)."""
    try:
        return bool(json.load(open(VITALITY_POLICY, encoding="utf-8")).get("replays", True))
    except (OSError, ValueError):
        return True


def _settle_quests(bot, log):
    """Hand in / accept quests the server says are ready (free: no Vitality) when fights won't
    enter a stage this lap (replays paused, no Vitality)."""
    from modules import quests
    if quests.todo():
        quests.settle(bot, log)
        ui.to_town(bot)


_FOR_DAILY = [False]        # the Daily Task's Clear Stage work: its reserve is for this


def run(bot, stages=1, budget_min=6, daily=False):
    _FOR_DAILY[0] = daily
    try:
        return _run(bot, stages, budget_min)
    finally:
        _FOR_DAILY[0] = False
        try:
            ui.to_town(bot)
        except Exception:
            pass


def _run(bot, stages=1, budget_min=6):
    import progression
    log, cleared, fights = [], 0, 0
    if not replays_allowed() and all_passed(_tap_level()):
        _settle_quests(bot, log)
        return "replays paused: saving Vitality (data/vitality_policy.json)" + "".join("; " + x for x in log[-4:])
    end = time.time() + budget_min * 60
    while cleared < stages and time.time() < end:
        vit = vitalityplan.spendable("daily" if _FOR_DAILY[0] else "stages")   # Keshav 10-28 order
        if vit is not None and vit < 1:           # at 0 the game refuses and offers a gold purchase
            _settle_quests(bot, log)
            log.append("no vitality left" + ("" if _FOR_DAILY[0] else f" ({vitalityplan.summary()})")
                       + ": waiting for regen (+1/30 min below 80) or 12:00/18:00")
            break
        if state(bot.shot()) != "stage" and not enter_stage(bot, log):
            break
        result = "won"
        step_cap = 0
        while result == "won" and step_cap < 15:
            step_cap += 1
            result = fight_once(bot, log)
            fights += result in ("won", "cleared", "post-stage")
        if step_cap >= 15 and result == "won":
            log.append("safety cap: 15 consecutive fights in one stage")
            break
        if result == "stop":
            break
        quest = _entry.get("quest")
        if result == "lost":
            # was counted as cleared, so a lost new stage was entered again every lap at 1 Vitality:
            # record it (progression: tomorrow or +5% power) and replay the 1-army stage meanwhile.
            # A lost quest stage is the same: its quest waits, the 1-army stage is replayed.
            if _entry["new"]:
                progression.record("story", f"lv{_tap_level()}", "loss", note="newest story stage")
            if quest:
                progression.record("story", f"quest-{quest['stage']}", "loss", note=f"quest stage ({quest['name']})")
            log.append("stage lost" + (" (new stage: retried tomorrow or at +5% power)" if _entry["new"] else "")
                       + (f" (quest '{quest['name']}' waits: tomorrow or +5% power)" if quest else ""))
            break
        if result == "post-stage" and not post_stage(bot, log):
            break
        if _entry["new"]:
            progression.record("story", f"lv{_tap_level()}", "win", note="newest story stage")
        if quest:
            r = progression.last("story", f"quest-{quest['stage']}")
            if r and r.get("result") == "loss":   # only a wall falling is worth a line
                progression.record("story", f"quest-{quest['stage']}", "win", note=f"quest stage ({quest['name']})")
            from modules import quests
            now = next((e for e in (quests.state() or {}).get("accepted", []) if e["id"] == quest["id"]), None)
            if now:
                log.append(f"'{quest['name']}' {min(now['progress'], now['need'])}/{now['need']}")
        cleared += 1
        st_id = _entry.get("stage") or (quest or {}).get("stage")
        if st_id:
            _record_cleared(int(st_id))
        log.append(f"stage {cleared} cleared")
    out = f"{cleared} stages cleared, {fights} fights; " + "; ".join(log[-12:])
    if log and log[-1].startswith("no vitality left"):
        return out                                # waiting, not stuck: no back-off, no alert
    return ("stuck: " + out) if cleared == 0 and fights == 0 else out   # back off instead of retrying every lap
