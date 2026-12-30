"""Fortify gear with silver, top to bottom (Keshav, 2026-10-20).

Bottom bar Fortify -> Fortify tab. Characters in the left list top to bottom (main
character first; the number of rows is read from where "Bag" sits), and for each its
6 weapons top to bottom. A weapon is fortified until it can't be ("Equipment
fortified!" stops appearing: e.g. "cannot surpass character level", cooldown, silver),
then the next weapon, then the next character.

Never: the "2x Fortify" / "Discount" checkboxes (10 gold each; checked unticked before
every click) or the cooldown skip (>>). Every click is preceded by a check that the
Fortify window is on screen (a missed window once sent clicks into Naruto Rank).
"""
import json
import os
import threading
import time

import numpy as np

import ui
import vision


def _known_level():
    """The server's level, or the last one it gave (progression keeps it; levels never go down):
    the town OCR of the level corner reads nothing at times (10-25 09:59 sellstale was "stuck")."""
    import progression
    try:
        return progression.level()
    except Exception:
        return None

NAME = "fortify"
EVERY = 120   # checked every 2 min; runs only when the sidebar says 'Able to fortify'
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIL = os.path.join(HERE, "logs", "fortify")

NINJA_X, NINJA_Y0, NINJA_DY = 319, 177, 32.3   # left list rows (Pajeet, then team; "Bag" after)
GEAR_X, GEAR_Y0, GEAR_DY = 480, 190, 58         # middle list rows (6 gear slots)
FORTIFY_BTN = (898, 466, 976, 494)
GOLD_BOXES = [(614, 362), (614, 401)]           # 2x Fortify, Discount checkboxes
CD_REGION = (670, 466, 756, 498)
TITLE_REGION = (520, 55, 720, 115)
NINJAS, GEARS = 7, 6
MAX_CLICKS = 60
CD_TEXT = (676, 472, 750, 492)                  # the "00:00:00" cooldown digits
MAXED_FOR = 12 * 3600                           # a capped piece stays capped until the character levels up
STATE = os.path.join(HERE, "data", "fortify_state.json")


def ticked(img, cx, cy, r=7):
    a = np.asarray(img.crop((cx - r, cy - r, cx + r, cy + r)).convert("L")).astype(int)
    return float((a > 200).mean())


def in_fortify(img):
    return bool(vision.find(img, "title_fortify", 0.85, region=TITLE_REGION))


def locked(img):
    """At the 20-minute cap the cooldown digits turn red; below it (00:00:00 included) they're
    white. A colour test, so it works on any monitor scale (the 00:00:00 template, cut at 175%,
    missed at 150% and made the bot quit at the first maxed pieces, 2026-10-20 17:42)."""
    a = np.asarray(img.crop(CD_TEXT).convert("RGB")).astype(int)
    return int(((a[..., 0] > 180) & (a[..., 1] > 180)).sum()) < 30


def fortify_levels(img):
    """{gear index: "Fortify Level: N"} for the six pieces in the middle list (OCR)."""
    import re
    import ocr
    out = {}
    for t, (x1, y1, x2, y2) in ocr.groups(img, (430, 160, 570, 520)):
        m = re.search(r"Level\s*:?\s*(\d+)", t)
        if m:
            g = round(((y1 + y2) / 2 - (GEAR_Y0 + 19)) / GEAR_DY)
            if 0 <= g < GEARS:
                out[g] = int(m.group(1))
    return out


def at_cap(img, g):
    """A refused piece is at its cap only if no other piece of this character is fortified
    higher (the cap is the character's level, shared by all six). 2026-10-21: Madara's coat at
    82 was remembered as capped next to pieces at 93 after one slow click (Keshav noticed)."""
    lv = fortify_levels(img)
    return g in lv and lv[g] >= max(lv.values())      # unreadable: not capped (one extra click at worst)


def load_maxed():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    now = time.time()
    return {k: t for k, t in st.get("maxed", {}).items() if now - t < MAXED_FOR}


def save_maxed(maxed):
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st["maxed"] = maxed
    json.dump(st, open(STATE, "w", encoding="utf-8"))


def trail(img, label):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{label}.jpg"), quality=75)


class Lost(Exception):
    pass


def click_in_window(bot, x, y, wait=0.8):
    img = bot.shot()
    if not in_fortify(img):
        trail(img, "not-fortify")
        raise Lost()
    bot.g.click(x, y)
    time.sleep(wait)


OK_REGION = (470, 262, 690, 306)       # "Equipment fortified!"
NINJA_REGION = (270, 160, 370, 560)


def count_ninjas(img):
    """Rows above "Bag" in the left list (the team changes over time)."""
    hit = vision.find(img, "fortify_bag", 0.85, region=NINJA_REGION)
    return max(1, round((hit[1] - NINJA_Y0) / NINJA_DY)) if hit else NINJAS


COST_BOX = (822, 240, 982, 258)


def fortify_once(bot):
    """Press Fortify; True if it worked. The "Equipment fortified!" text animates and
    matches unreliably, so success = the Cost / Effect numbers changed."""
    def numbers(img):
        return np.asarray(img.crop((822, 174, 982, 258)).convert("L")).astype(int)
    before = numbers(bot.shot())
    bot.g.click((FORTIFY_BTN[0] + FORTIFY_BTN[2]) / 2, (FORTIFY_BTN[1] + FORTIFY_BTN[3]) / 2)
    end = time.time() + 2.5
    while time.time() < end:
        time.sleep(0.3)
        img = bot.shot()
        if (np.abs(numbers(img) - before) > 40).sum() > 25:  # digits changed (success ~120 px, no change 0)
            return True
        if vision.find(img, "fortify_maxed", 0.85):
            return False
    return False


def _all_capped():
    """True when every formation piece is at its cap by the server's gear list (the main
    character's level, or a cap a ninja's refusal taught), None when the tap doesn't know yet."""
    import statehook
    team, gear, w = statehook.team(), statehook.equipment(), statehook.wallet() or {}
    if not team or not gear or not w.get("level"):
        return None
    caps = _load_caps()
    logic_lv = statehook.logic_level(w["level"])
    for h in team:
        learned = caps.get(str(h["row"]), [None])[0]
        cap = min(c for c in (logic_lv, 220, learned) if c)
        if any(it["kind"] == "equipment" and it["level"] < cap
               for it in (gear.get(h["hero"]) or {}).get("items", [])):
            return False
    return True


_SILVER_WAIT = {"silver": None, "at": 0.0, "loaded": False}
_SILVER_WAIT_MAX_S = 3600
_SILVER_LOCK = threading.Lock()
COSTS_PATH = os.path.join(HERE, "data", "fortify_costs.json")
_COSTS_CACHE = None


def _fortify_costs():
    global _COSTS_CACHE
    if _COSTS_CACHE is None:
        try:
            _COSTS_CACHE = json.load(open(COSTS_PATH, encoding="utf-8")).get("costs") or {}
        except (OSError, ValueError):
            _COSTS_CACHE = {}
    return _COSTS_CACHE


def _piece_cost(quality, level):
    """Exact silver cost from 01000000.bin TBuildConsume[quality, level], or None if unmapped."""
    if not quality or level is None:
        return None
    row = _fortify_costs().get(str(int(quality)))
    return row.get(str(int(level))) if row else None


def _fortify_quest_remaining():
    """Remaining presses needed if Daily Task currently holds an active 'fortify ninja tool' quest."""
    try:
        from modules import dailytask
        q = (dailytask._server_state() or {}).get("quest") or {}
        if q.get("name") == "fortify ninja tool":
            return max(0, int(q.get("need") or 0) - int(q.get("have") or 0))
    except Exception:
        pass
    return 0


def _base_silver_floor():
    import config
    return int(config.get("resources.fortify_silver_floor", 5_000_000))


def _silver_floor(quest_rem=None):
    """Keep a Silver reserve for higher-ROI sinks (Eight Gates, Wings, Beast Raise, Daily Task).
    Bypassed (0) ONLY for the exact remaining presses of an active Fortify Ninja Tool Daily Task."""
    rem = _fortify_quest_remaining() if quest_rem is None else int(quest_rem)
    return 0 if rem > 0 else _base_silver_floor()


def _min_uncapped_cost():
    """Minimum exact silver cost among all uncapped formation pieces, or None if unknown/all capped."""
    import statehook
    team, gear, w = statehook.team(), statehook.equipment(), statehook.wallet() or {}
    if not team or not gear or not w.get("level"):
        return None
    items_db = statehook.items()
    caps = _load_caps()
    logic_lv = statehook.logic_level(w["level"])
    best = None
    for h in team:
        learned = caps.get(str(h["row"]), [None])[0]
        cap = min(c for c in (logic_lv, 220, learned) if c)
        for it in (gear.get(h["hero"]) or {}).get("items", []):
            if it["kind"] != "equipment" or it["level"] >= cap:
                continue
            qual = (items_db.get(it["template"]) or {}).get("quality")
            c = _piece_cost(qual, it["level"])
            if c is None:
                return None
            if best is None or c < best:
                best = c
    return best


def _load_silver_wait():
    with _SILVER_LOCK:
        if _SILVER_WAIT["loaded"]:
            return
        _SILVER_WAIT["loaded"] = True
        try:
            sw = json.load(open(STATE, encoding="utf-8")).get("silver_wait") or {}
            if sw.get("silver") is not None and time.time() - float(sw.get("at") or 0) < _SILVER_WAIT_MAX_S:
                _SILVER_WAIT["silver"] = int(sw["silver"])
                _SILVER_WAIT["at"] = float(sw["at"])
        except (OSError, ValueError, TypeError):
            pass


def _save_silver_wait():
    with _SILVER_LOCK:
        try:
            st = json.load(open(STATE, encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        if _SILVER_WAIT["silver"] is None:
            st.pop("silver_wait", None)
        else:
            st["silver_wait"] = {"silver": _SILVER_WAIT["silver"], "at": _SILVER_WAIT["at"]}
        tmp = STATE + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(st, f)
            os.replace(tmp, STATE)
        except OSError:
            pass


def _clear_silver_wait():
    changed = False
    with _SILVER_LOCK:
        if _SILVER_WAIT["silver"] is not None:
            _SILVER_WAIT["silver"] = None
            changed = True
    if changed:
        _save_silver_wait()


def _silver_blocked():
    import statehook
    cur = (statehook.wallet() or {}).get("silver")
    min_c = _min_uncapped_cost()
    if cur is not None and min_c is not None:
        if cur - min_c < _silver_floor():
            return True
        _clear_silver_wait()
        return False
    _load_silver_wait()
    with _SILVER_LOCK:
        s0, at = _SILVER_WAIT["silver"], _SILVER_WAIT["at"]
    if s0 is None:
        return False
    if time.time() - at >= _SILVER_WAIT_MAX_S:
        return False
    if cur is not None and cur > s0 + 1_000_000:
        _clear_silver_wait()
        return False
    return True


def ready(bot):
    """Direct mode: the server's cooldown alone (the sidebar says "Able to fortify" only at 0, ~22
    min after each burst: 10-23 11:42-12:13 nothing ran). Clicks: the town sidebar as before.
    Nothing to do when the whole formation is at its cap (Keshav 10-25: "its going through the
    fortify menu when everything is fortified already so its wasting time")."""
    if _silver_blocked():
        return False
    capped = _all_capped()
    if capped:
        import state
        import statehook
        lv = (statehook.wallet() or {}).get("level")
        state.need(NAME, "level", "character level (fortify cap = level; every formation piece is at it)", lv,
                   lv + 1 if lv else None)
        return False
    import statehook
    if capped is False:
        import state
        state.clear_need(NAME, "level")
    if capped is None:
        return False            # this load's gear list hasn't come yet (right after a reload, and
                                # 11-19 08:49 while the tap wasn't marked live): wait for it rather
                                # than walk the menu (10-28: 11 runs "fortified 0 times; went
                                # through all 8 characters", all at cap 102; again 11-18/19)
    cd = _cooldown()
    import direct
    if cd is not None and direct.available("__nwFortify"):
        return cd <= CD_LIMIT - 3 * 120     # room for 3+ presses (~every 6 min)
    if cd is not None and cd > CD_LIMIT:
        return False
    return True   # avoid bot.shot()/OCR in ready(); run() checks state directly


ORDER = os.path.join(HERE, "data", "fortify_order.json")


def _order(ninjas):
    """Rows to fortify: the current formation from the server (statehook.roster(): the game lists
    the main hero first, then the formation, then the bench), in list order. Without the tap,
    data/fortify_order.json (the last known formation); a different roster size: Pajeet only."""
    import statehook
    roster = statehook.roster()                # Keshav 10-22: only the formation, and it can change
    if roster and len(roster) == ninjas:
        return [h["row"] for h in sorted(roster, key=lambda h: h["row"]) if h["in_team"]]
    try:
        cfg = json.load(open(ORDER, encoding="utf-8"))
        if cfg.get("rows") == ninjas and set(cfg["order"]) <= set(range(ninjas)):
            return cfg["order"]                 # without the tap: the last known formation
    except (FileNotFoundError, ValueError, KeyError):
        pass
    # a different roster size: the rows can't be trusted to be the formation; only Pajeet (row 0,
    # always the main) is safe until the server-side team lookup replaces this file
    return [0]


CAPS = os.path.join(HERE, "data", "fortify_caps.json")
CAPS_FOR = 6 * 3600


def _load_caps():
    """{row: [learned cap, when]} younger than CAPS_FOR (ninjas level up over time)."""
    try:
        caps = json.load(open(CAPS, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return {k: v for k, v in caps.items() if time.time() - v[1] < CAPS_FOR}


def _save_caps(caps):
    json.dump(caps, open(CAPS, "w", encoding="utf-8"))


# ---- direct sends (Keshav 10-23: "optimize the whole bot module for speed with these new clicks";
# docs/speed-fortify.md). The free press through the client's own sender (statehook nwFortify:
# options always empty, so no gold option can be sent), formation gear only, the client's 1200 s
# rule checked here before every press, each press confirmed by the server. The server allows ~30
# presses an hour either way; what changes is the bot time (~155 s a run of clicks -> ~15 s).
CD_LIMIT = 1200          # the client presses only while the cooldown is <= 20 min
PACE = 1.2               # seconds between presses (the click flow's fastest was 1.6 s)


def _cooldown():
    """Fortify cooldown seconds left now, from the newest server value (CharBaseInfoUpdate
    strengthen_cd, or a strengthen reply's cooldown) minus the time since; None if unseen."""
    import statehook
    best = None
    for t, n, d, _p in statehook.messages(time.time() - 3 * 3600,
                                         {"SC_Account_CharBaseInfoUpdate", "SC_SmithyStrengthenResponse"}) or []:
        v = (d or {}).get("strengthen_cd") if n == "SC_Account_CharBaseInfoUpdate" else (d or {}).get("cooldown")
        if v is not None:
            best = (t, v)
    return None if best is None else max(0, best[1] - (time.time() - best[0]))


_busy = threading.Lock()                  # the bot loop's fortify and bot.DirectWorker never overlap


def _run_direct(bot, learn=True):
    """One direct run at a time ("busy" while the other thread has one): see _run_direct_locked."""
    if not _busy.acquire(blocking=False):
        return "busy"
    try:
        return _run_direct_locked(bot, learn)
    finally:
        _busy.release()


def _run_direct_locked(bot, learn=True):
    """The direct run, or None when this game load can't (no tap / no callback / UI not built:
    the click flow runs and builds it). learn=False (bot.DirectWorker, which may press while a
    module fights): a refusal ends the run instead of teaching the ninja a cap."""
    import direct
    import statehook
    if not direct.available("__nwFortify"):
        return None
    if _silver_blocked():
        return "direct: fortified 0 times (); silver backoff"
    t = time.time()
    direct.call("__nwSmithyCD")                    # what opening the window sends (read-only)
    for _ in range(15):
        if any("strengthen_cd" in (d or {}) for _t, _n, d, _p in
               statehook.messages(t, {"SC_Account_CharBaseInfoUpdate"}) or []):
            break
        time.sleep(0.1)
    cd = _cooldown()
    if cd is not None and cd > CD_LIMIT:
        return f"cooldown {int(cd)} s (server)"
    team, gear, w = statehook.team(), statehook.equipment(), statehook.wallet() or {}
    if not team or not gear or not w.get("level"):
        # the tap is live but this load's gear/team messages haven't come: wait for them rather
        # than walk the Fortify window ninja by ninja (10-25 20:59: 32 s of clicks, all at cap,
        # while the Konoha Defence event waited)
        return "no gear data from the server yet: next lap"
    gold0, main = w.get("gold"), statehook.logic_level(w["level"])
    caps = _load_caps()
    log, done, per = [], 0, {}
    items_db = statehook.items()
    quest_rem = _fortify_quest_remaining()
    base_floor = _base_silver_floor()
    init_floor = 0 if quest_rem > 0 else base_floor
    cur_silver = w.get("silver")
    avail = max(0, cur_silver - init_floor) if cur_silver is not None else None

    def _work_key(hp):
        h, it = hp
        meta = items_db.get(it["template"]) or {}
        qual = meta.get("quality") or 9
        minor = meta.get("minor") or 0
        c = _piece_cost(qual, it["level"])
        # Affordable pieces first; among them prioritize Boots/Belt (minor 5/6 = 4-5x higher BP/M),
        # then cheapest cost so lower-quality pieces aren't starved behind unaffordable high-quality tiers.
        unaff = 1 if (avail is not None and c is not None and c > avail) else 0
        return (unaff, 0 if minor in (5, 6) else 1, c if c is not None else 10**12, it["level"], h["row"])

    work = sorted(((h, it) for h in team for it in (gear.get(h["hero"]) or {}).get("items", [])
                   if it["kind"] == "equipment"), key=_work_key)
    silver_hit = None
    floor_skipped = False
    failed_tiers = set()
    for h, piece in work:
        learned = caps.get(str(h["row"]), [None])[0]
        # the cap is the main character's level, not the ninja's: Lv92 Hinata and Neji wear +98
        # pieces, and Hinata's inherited Thunder Armor went 90 -> 98 on her (10-25). A server
        # refusal still teaches a lower cap (learned). Keshav 10-25: make new equip, inherit the old
        # one's fortify, "continue to fortify till it reaches a cap".
        cap = min(c for c in (main, 220, learned) if c)
        level = piece["level"]
        qual = (items_db.get(piece["template"]) or {}).get("quality") or 9
        while level < cap and done < MAX_CLICKS:
            if (level, qual) in failed_tiers:
                break
            cur_silver = (statehook.wallet() or {}).get("silver")
            need_c = _piece_cost(qual, level)
            eff_floor = 0 if done < quest_rem else base_floor
            if cur_silver is not None and need_c is not None and cur_silver - need_c < eff_floor:
                floor_skipped = True
                break
            cd = _cooldown()
            if cd is not None and cd > CD_LIMIT:
                log.append(f"cooldown reached ({int(cd)} s)")
                return _direct_result(done, per, log)
            t = time.time()
            rc = direct.call("__nwFortify", piece["uid"][0], piece["uid"][1])
            if rc == 4:
                return "UI" if not done else _direct_result(done, per, log + ["Fortify UI not built"])
            if rc == 1:
                log.append(f"{h['name']}'s {piece['name']} isn't on a fielded ninja now: stopped")
                return _direct_result(done, per, log)
            if rc is not True and rc != 0:
                log.append(f"unexpected answer {rc!r}: stopped")
                return _direct_result(done, per, log)
            r = statehook.wait_for("SC_SmithyStrengthenResponse", t, timeout=3)
            if r is None:
                log.append("no server reply: stopped (clicks next run)")
                return _direct_result(done, per, log)
            if r.get("error"):
                if r["error"] == 13:                     # not enough silver: skip this (level, quality) tier only
                    silver_hit = r.get("error_text") or r["error"]
                    failed_tiers.add((level, qual))
                    break
                if r["error"] == 15:                     # cooldown
                    log.append(f"server: {r.get('error_text') or r['error']}")
                    return _direct_result(done, per, log)
                if not learn:
                    log.append(f"{h['name']}'s {piece['name']} refused at {level} ({r.get('error_text') or r['error']}): later")
                    return _direct_result(done, per, log)
                caps[str(h["row"])] = [level, time.time()]  # refused below cap: this ninja's cap
                _save_caps(caps)
                cap = level
                log.append(f"{h['name']} capped at {level} ({r.get('error_text') or r['error']})")
                break
            _clear_silver_wait()
            cur_gold = (statehook.wallet() or {}).get("gold")
            if cur_gold is not None and gold0 is not None and cur_gold < gold0:
                log.append(f"STOP: gold dropped during fortify ({gold0} -> {cur_gold})")
                import notify
                notify.send("Ninja World bot", f"Gold dropped {gold0} -> {cur_gold} during a direct fortify: fortify stopped. "
                            "Check the game.", key="fortify-gold", every=0)
                if not learn:
                    return _direct_result(done, per, log)
                raise StopIteration
            if cur_gold is not None and (gold0 is None or cur_gold > gold0):
                gold0 = cur_gold
            if r.get("level") != level + 1:
                log.append(f"{piece['name']}: level {level} -> {r.get('level')}")
            level = r.get("level") or level + 1
            done += 1
            per[(h["name"], piece["slot_name"])] = per.get((h["name"], piece["slot_name"]), 0) + 1
            time.sleep(PACE)
    if done == 0 and silver_hit is not None:
        with _SILVER_LOCK:
            _SILVER_WAIT["silver"] = (statehook.wallet() or {}).get("silver") or 0
            _SILVER_WAIT["at"] = time.time()
            _SILVER_WAIT["loaded"] = True
        _save_silver_wait()
        log.append(f"server: {silver_hit}")
    elif silver_hit is not None:
        log.append(f"server: {silver_hit}")
    elif floor_skipped:
        cur_silver = (statehook.wallet() or {}).get("silver") or 0
        min_c = _min_uncapped_cost()
        eff_fl = 0 if done < quest_rem else base_floor
        log.append(f"silver reserve ({cur_silver:,} vs min {min_c:,} + floor {eff_fl:,})"
                   if min_c is not None else f"silver reserve (floor {eff_fl:,})")
    else:
        log.append("press limit reached" if done >= MAX_CLICKS else f"formation at its caps (Lv{main})")
    return _direct_result(done, per, log)


def _direct_result(done, per, log):
    pieces = ", ".join(f"{n} {s} x{c}" for (n, s), c in per.items())
    return f"direct: fortified {done} times ({pieces}); " + "; ".join(log)


def run(bot):
    if _all_capped() is not False:      # capped or unknown: never walk the menu for nothing
        return "nothing to fortify (every formation piece at its cap, or the gear list not in yet)"
    try:
        out = _run_direct(bot)
        if out == "busy":
            return "the background worker is fortifying"
        if out == "UI":            # the Fortify UI isn't built in this game load (after a reload):
            if ui.open_icon(bot, "fortify", "title_fortify"):     # open it once, then go direct
                time.sleep(1)
                ui.to_town(bot)
                out = _run_direct(bot)
            out = None if out == "UI" else out
    except StopIteration:
        return "STOP: gold changed during fortify (see the notification)"
    if out is not None:
        return out
    capped = _all_capped()
    if capped:
        return "every formation piece is at its cap (server)"
    import statehook
    if capped is None and statehook.live():
        return "no gear data from the server yet: next lap"
    return _run_clicks(bot)


def _run_clicks(bot):
    """Keshav's rule (2026-10-20): fortify a piece until it can't be fortified, then the next
    weapon, then the next character; since 10-22 the formation goes first and maxed pieces cost
    no clicks: fortify can't surpass the ninja's own level, which is Pajeet's for the formation
    but lower on the bench (Warm Hinata Lv87 on 10-22). So each ninja's cap is learned: the
    level of a piece that's refused while the timer is unlocked, kept 6 h (data/fortify_caps.json)
    and never above Pajeet's level. 10-22 09:24 a run without it pressed every bench piece once
    (each refused) and took 17+ minutes."""
    from modules import sellstale
    if not ui.to_town(bot):
        return "town not found"
    import statehook
    level = statehook.logic_level(_known_level() or sellstale.char_level(bot.shot()))
    if not ui.open_icon(bot, "fortify", "title_fortify"):
        ui.to_town(bot)
        return "fortify window not found"
    log, done, per_piece = [], 0, {}
    caps = _load_caps()
    try:
        click_in_window(bot, 322, 140, 1.2)          # Fortify tab
        ninjas = count_ninjas(bot.shot())
        for n in _order(ninjas):
            known = [c for c in (level, caps.get(str(n), [None])[0]) if c]
            cap = min(known) if known else None
            click_in_window(bot, NINJA_X, NINJA_Y0 + n * NINJA_DY, 1.0)
            levels = fortify_levels(bot.shot())
            if cap and len(levels) == GEARS and min(levels.values()) >= cap:
                continue                            # all six at this ninja's cap
            for g in range(GEARS):
                if cap and levels.get(g, 0) >= cap:
                    continue                        # at the cap: no click
                click_in_window(bot, GEAR_X, GEAR_Y0 + g * GEAR_DY, 0.8)
                retried = False
                while done < MAX_CLICKS:
                    img = bot.shot()
                    if not in_fortify(img):
                        trail(img, "not-fortify")
                        raise Lost()
                    if any(ticked(img, x, y) > 0.02 for x, y in GOLD_BOXES):
                        trail(img, "gold-ticked")
                        log.append("STOP: a gold option is ticked")
                        raise StopIteration
                    if not ui.active(img, FORTIFY_BTN, min_sat=60) or not fortify_once(bot):
                        img = bot.shot()
                        if locked(img):
                            trail(img, "cooldown")
                            log.append(f"cooldown lock reached at char {n + 1} weapon {g + 1}")
                            raise StopIteration     # 20-minute cap: wait for the timer
                        if not retried:             # a press right after selecting the piece can
                            retried = True          # miss (10-22: Naruto's Lv.1 Spring Headband
                            time.sleep(1.0)         # "refused", taught a cap of 1, then fortified fine)
                            continue
                        mine = levels.get(g)
                        if mine is not None and mine + per_piece.get((n + 1, g + 1), 0) >= max(levels.values()):
                            # refused while unlocked at the ninja's highest piece: the cap (a lower
                            # piece refused says nothing: all six share the ninja's level)
                            cap = mine + per_piece.get((n + 1, g + 1), 0)
                            caps[str(n)] = [cap, time.time()]
                            _save_caps(caps)
                        break                       # can't fortify this piece: next weapon
                    done += 1
                    per_piece[(n + 1, g + 1)] = per_piece.get((n + 1, g + 1), 0) + 1
                    if done == 1 or done % 10 == 0:
                        trail(bot.shot(), f"n{n}g{g}-{done}")
                if done >= MAX_CLICKS:
                    raise StopIteration
        log.append(f"went through all {ninjas} characters (cap Lv{level})")
    except StopIteration:
        pass
    except Lost:
        log.append("STOP: Fortify window not on screen")
    ui.to_town(bot)
    pieces = ", ".join(f"char {n} gear {g} x{c}" for (n, g), c in per_piece.items())
    return f"fortified {done} times ({pieces}); " + "; ".join(log)
