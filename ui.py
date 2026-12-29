"""Shared UI helpers for modules: getting back to town, opening windows, button state.

All coordinates are game coordinates (see game.py). Clicks go through Game.click,
which screens them against safety.FORBIDDEN.
"""
import json
import os
import time

import numpy as np

import vision

# every tpl/close_x*.png, read at start (10-30: round X variants of Giveaways = close_x_round3, Money
# Tree = close_x_round4, Witch's Trial = close_x_round5 and Five Kages' faded one = close_x_round6
# were missing, so to_town gave up on them)
CLOSE_TPLS = sorted(t[:-4] for t in os.listdir(vision.TPL_DIR)
                    if t.startswith("close_x") and t.endswith(".png"))
FUNCTIONS_ICON = "icon_functions"
EVENTS_ICON = "icon_more_events"


_WAYS = [None, None]                 # (the screenshot object, its answer): in_town then ways_out on one shot


def ways_out(img):
    if _WAYS[0] is img:
        return list(_WAYS[1])
    out = _ways_out(img)
    _WAYS[0], _WAYS[1] = img, out
    return list(out)


def _ways_out(img):
    """Ways to back out, innermost first: a dialog's "cancel" (never its confirm), close
    buttons (the full-screen scene's corner X last), Return, map exit."""
    # find_all_fast: a half-size pass, then the normal check around each candidate; on 400 saved
    # screens x every template here it gave the same answers 3.6x faster (11-29: this function was
    # 77% of the bot's CPU, through in_town / to_town)
    cancels = vision.find_all_fast(img, "skipcard_cancel", 0.8)
    if cancels:
        return cancels
    hits = [h for t in CLOSE_TPLS for h in vision.find_all_fast(img, t, 0.85)]
    online = vision.find(img, "title_online_reward", 0.8, region=(400, 40, 860, 180))
    if online and not any(abs(h[0] - online[0] - 281) < 25 and abs(h[1] - online[1] + 91) < 25 for h in hits):
        hits.append((online[0] + 281, online[1] - 91, 0.9))   # the Online Pack's round X
    hits += vision.find_all_fast(img, "return_btn", 0.86) + vision.find_all_fast(img, "map_exit", 0.85)
    return sorted(hits, key=lambda h: (h[0] > 1200 and h[1] < 50, -h[1]))


def has_town_bar(img):
    """True when the bottom town bar shows (even if a feature window is open over town)."""
    return bool(vision.find(img, "town_bar", 0.8, region=(0, 560, 1259, 650)))


def in_town(img):
    return has_town_bar(img) and not ways_out(img)


def _flash_splash(img):
    """The start splash: "The browser does not support Flash now..." with a PLAY button."""
    import ocr
    t = ocr.read(img, (650, 465, 1259, 535)).lower()
    return "flash" in t and ("support" in t or "maxthon" in t)


RESULT_BOX = (540, 280, 720, 560)    # a result panel's Confirm, from its banner down
CONFIRM_X = (600, 660)               # the panel's Confirm is centred under it (629-631 in every
                                     # saved panel); a gold-cost dialog's own Confirm is at 569-570


def result_confirm(img):
    """The centre of a fight result panel's Confirm, or None. The panel's height varies with its
    content (Confirm at y=337 over a duel with an empty reward box, y=445 with three reward rows),
    so the box runs from the banner down. Both templates are crops of the word "Confirm" itself,
    and a hit counts only near the panel's centre: that is what separates this button from a cost
    dialog's. The old arena_result_confirm template was a slice of the panel's gold border and
    matched at 0.96 anywhere along the edge, so the click landed on the frame below the button and
    Top Kages' FAILURE panel ignored five clicks in 20 s (10-24 01:14)."""
    for name, score in (("failure_confirm", 0.75), ("result_confirm_text", 0.72)):
        c = vision.find(img, name, score, region=RESULT_BOX)
        if c and CONFIRM_X[0] <= c[0] <= CONFIRM_X[1]:
            return c[:2]
    # "Confirm(16)": the Tournament's panel counts down to closing itself (10-25 the bot read it as
    # a battle and pressed the SKIP under it instead); still only a centred hit
    c = find_text(img, RESULT_BOX, "Confirm", exact=False)
    if c and CONFIRM_X[0] <= c[0] <= CONFIRM_X[1]:
        return c
    return None


EVENT_OVER_BOX = (470, 230, 800, 440)        # the centred "... is over. Click Ok to back to the city" box


def _event_over(bot, img):
    """An event's end dialog drawn over the town (Konoha Conquest, 11-23 20:2x): the town shows behind
    it, so in_town() passed while every click went into the dialog and the bot looped for minutes.
    Its only button is "confirm" (back to the city), so it is pressed when the text says so."""
    import ocr
    groups = [(t.strip().lower(), b) for t, b in ocr.groups(img, EVENT_OVER_BOX) if t.strip()]
    text = " ".join(t for t, _ in groups)
    if "back to the city" not in text and "is over" not in text:
        return False
    btn = next((b for t, b in groups if t.strip(" .") in ("confirm", "ok")), None)
    if not btn:
        return False
    bot.g.click((btn[0] + btn[2]) / 2, (btn[1] + btn[3]) / 2)
    time.sleep(2)
    return True


class NeedsUI(BaseException):
    """Raised if a ygg-direct module tries to touch UI helpers or input while in Yggdrasil."""


def to_town(bot, tries=8):
    """Close everything until the town is showing. Falls back to a page reload."""
    if getattr(bot, "direct_only", False):
        raise NeedsUI("to_town")
    for i in range(tries):
        img = bot.shot()
        play = vision.find(img, "play_btn", 0.85, region=(400, 480, 1259, 645))
        if not play and not vision.find(img, "town_bar", 0.8, region=(0, 560, 1259, 650)) and _flash_splash(img):
            play = vision.find(img, "play_btn", 0.7) or (630, 575)
        if play:  # page was reloaded: the "PLAY" splash
            bot.g.click(play[0], play[1])
            from modules import health
            return health.wait_for_town(bot)
        if vision.find(img, "disconnected", 0.85):
            hit = vision.find(img, "disconnect_confirm", 0.85)
            if hit:
                bot.g.click(hit[0], hit[1])  # "Please click Ok to refresh the page"
            from modules import health
            return health.wait_for_town(bot)
        from modules import fights
        if fights.ultimate_completion(bot, img):      # a stage's reward screen left open
            continue
        # a fight's VICTORY / FAILURE result panel left open (e.g. after an Arena fight)
        c = result_confirm(img)
        if c:
            bot.g.click(c[0], c[1])
            time.sleep(1.5)
            continue
        if _event_over(bot, img):                    # "Today's Konoha Conquest is over. Click Ok to
            continue                                 # back to the city" over the town (11-23 20:2x)
        if in_town(img):
            if _dimmed(img) and not ways_out(img):   # an invisible modal over the town (10-22
                time.sleep(3)                         # 05:31): every click is swallowed, so modules
                again = bot.shot()                    # only report "not found"; reload. A real
                if _dimmed(again) and not ways_out(again):   # dialog has a way out instead.
                    break
            return True
        if _yggdrasil_out(bot, img):
            continue
        if _stage_out(bot, img):
            continue
        if vision.find(img, "autoplay_time_label", 0.85):   # stage auto-play window (Keshav's own run)
            m = vision.find(img, "autoplay_minimum", 0.85)   # "minimum" hides it and keeps it running;
            if m:                                            # its X asks to STOP the battle
                bot.g.click(m[0], m[1])
                time.sleep(1.5)
                continue
        outs = ways_out(img)
        if not outs:
            # full-screen windows (Top Kages, Eight Gates) close with an X tucked half off the top-right
            # corner that no other close template matches: 11-29 56 "to-town failed" screens, about 10
            # minutes after midnight with every module failing to get out of Top Kages
            # the same for the Forbidden Jutsu Lab's small X (60 failures since 11-20), the World Map's
            # big X (13) and the "Back" of full-screen scenes whose X sits off the top (Elite Match);
            # together with the corner X: 377 of the 388 saved "to-town failed" screens, none in town
            corner = (vision.find(img, "xcorner_close", 0.85, region=(1190, 10, 1259, 60))
                      or vision.find(img, "xlab_close", 0.85, region=(930, 60, 990, 110))
                      or vision.find(img, "xmap_close", 0.85, region=(1180, 0, 1259, 70))
                      or vision.find(img, "scene_back", 0.85, region=(1040, 560, 1180, 645)))
            if corner:
                bot.g.click(corner[0], corner[1])
                time.sleep(1.5)
                continue
            # a round X drawn a little differently (faded, another size) than every template: the
            # round family at 0.7 in the windows' top-right band (10-30 13:55 Five Kages' faded X
            # read 0.71 against round3/round4 and every module after it failed behind the window)
            loose = [h for t in CLOSE_TPLS if t.startswith("close_x_round")
                     for h in vision.find_all(img, t, 0.7, region=(560, 40, 1259, 330))]
            if loose:
                x, y, _s = max(loose, key=lambda h: h[2])
                bot.g.click(x, y)
                time.sleep(1.5)
                continue
            if i >= 1:
                try:
                    bot.g.move(5, 5)
                    time.sleep(0.15)
                    bot.g.move(1250, 645)
                except Exception:
                    pass
            time.sleep(1.5)  # loading or animating
            continue
        n = len(outs)
        for x, y, _s in outs:
            bot.g.click(x, y)
            # poll for the town instead of a flat 1.5 s, and run the costly ways_out (0.5-1.6 s)
            # only when it isn't back (10-25 timing pass: a close click took 5.9 s to settle)
            end, home = time.time() + 1.5, False
            while time.time() < end and not home:
                time.sleep(0.3)
                home = in_town(bot.shot())
            if home or len(ways_out(bot.shot())) < n:
                break
    if in_town(bot.shot()):
        return True
    global _last_reload
    if time.time() - _last_reload < 900:      # one reload per 15 min at most; then give up and report
        try:
            bot.shot().save(os.path.join("logs", f"{time.strftime('%m%d-%H%M%S')}-to-town-failed.jpg"), quality=75)
        except Exception:
            pass
        return False
    _last_reload = time.time()
    import logging
    import perf
    from modules import health
    prev_reload = health._last_reload
    health._last_reload = _last_reload
    snap = perf.client_snapshot(1)
    if snap and (time.time() - prev_reload >= 180) and (
            snap.get("gpu_private_mb", 0) >= health.GPU_FRESHEN_MB
            or snap.get("total_private_mb", 0) >= health.TOTAL_FRESHEN_MB):
        logging.getLogger("bot").warning("ui.to_town failed (gpu %s MB, total %s MB) -> full client restart",
                                         snap.get("gpu_private_mb"), snap.get("total_private_mb"))
        ok, secs = health.restart_full_client(bot, f"ui.to_town fallback (gpu {snap.get('gpu_private_mb')} MB)")
        after = perf.client_snapshot(1) or {}
        health.log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
                    f"ui.to_town restart ({'ok' if ok else 'failed'}, {secs:.0f}s)",
                    after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
        return ok
    logging.getLogger("bot").warning("ui.to_town failed -> reloading game")
    ok, killed = health.recover(bot)
    after = perf.client_snapshot(1) or {}
    health.log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
                f"ui.to_town reload ({'ok' if ok else 'failed'}, killed={killed})",
                after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
    if not ok:
        logging.getLogger("bot").warning("ui.to_town reload failed -> escalating to full client restart")
        ok, secs = health.restart_full_client(bot, "ui.to_town recover failed")
        after2 = perf.client_snapshot(1) or {}
        health.log([time.strftime("%Y-%m-%d %H:%M:%S"), after2.get("flash_private_mb"), after2.get("flash_cpu_pct"),
                    f"ui.to_town escalated restart ({'ok' if ok else 'failed'}, {secs:.0f}s)",
                    after2.get("gpu_private_mb"), after2.get("total_private_mb"), after2.get("flash_gdi")])
    return ok


_last_reload = 0.0


def _stage_out(bot, img):
    """A story/realm stage scene (its round Back top right; 10-25 20:2x-20:4x the realm module left
    the game in the Water Realm's stage and every module failed "not in town"): press Back, and
    confirm a plain "leave?" question if one comes, never one that mentions gold or coupons.
    True if Back was pressed."""
    from modules import fights
    hit = (vision.find(img, "stage_back", 0.8, region=fights.R_BACK)
           # a stage entered straight from town shows "Back To City" (12-03 06:25/08:35: no way
           # out of one, so Yggdrasil idle couldn't start)
           or vision.find(img, "stage_back_city", 0.75, region=fights.R_BACK))
    if not hit:
        return False
    bot.g.click(hit[0], hit[1])
    time.sleep(2)
    import ocr
    groups = [(t.strip().lower(), b) for t, b in ocr.groups(bot.shot(), (380, 180, 880, 460)) if t.strip()]
    words = " ".join(t for t, _ in groups)
    if groups and not any(w in words for w in ("gold", "coupon", "recharge", "spend")):
        ok = next((b for t, b in groups if t.startswith(("confirm", "ok", "yes"))), None)
        if ok and any(t.startswith("cancel") for t, _ in groups):
            bot.g.click((ok[0] + ok[2]) / 2, (ok[1] + ok[3]) / 2)
            time.sleep(2)
    return True


def _dimmed(img):
    """The town drawn under a dark veil with no window on it: mean brightness ~65 against ~120
    for the open town (2026-10-22 05:31, cleared only by a page reload)."""
    return float(np.asarray(img.convert("L")).mean()) < 85


def _yggdrasil_out(bot, img):
    """Yggdrasil is a scene, not a window: its X does nothing and a page reload puts the
    character back in it (2026-10-21 every script looped here). The way out is "Main Scene";
    a "Comprehension finished" dialog in front of it is answered with its free "Rewards"."""
    import ocr
    hdr = ocr.read(img, (540, 8, 720, 66)).lower()
    if not ("yggdrasil" in hdr or "settle rewards" in hdr or "doll adventure" in hdr):
        return False
    if "settle rewards" in hdr or "settle rewards" in ocr.read(img, (380, 150, 900, 260)).lower():
        cf = find_text(img, (560, 505, 700, 555), "Confirm")
        if cf:
            bot.g.click(*cf)
            time.sleep(2)
            return True
        from modules import yggdrasil
        kind, g, shot = yggdrasil.look(bot)
        if kind == "settle" and yggdrasil._press(bot, g, shot, "Confirm", yggdrasil.POPUP):
            return True
        return False
    hit = find_text(img, (560, 365, 700, 405), "Rewards")
    if "comprehension" in ocr.read(img, (500, 250, 760, 285)).lower():
        if not hit:
            try:
                bot.g.move(5, 5)
                time.sleep(0.15)
                bot.g.move(1250, 645)
                time.sleep(0.2)
            except Exception:
                pass
            fresh = bot.shot()
            hit = find_text(fresh, (560, 365, 700, 405), "Rewards")
            if not hit:
                fresh_popup = ocr.read(fresh, (380, 150, 900, 560)).lower()
                if "comprehension" in ocr.read(fresh, (500, 250, 760, 285)).lower() and not any(
                        w in fresh_popup for w in ("gold", "coupon", "buy", "spend", "recharge")):
                    hit = (632, 385)
        if not hit:
            return False
        bot.g.click(*hit)
        time.sleep(2)
        return True
    inner = [o for o in ways_out(img) if not (o[0] > 1200 and o[1] < 60)]
    if inner:                       # an inner panel first (the Doll "Adventure Type" panel, the
        bot.g.click(inner[0][0], inner[0][1])   # drop List): Main Scene can't be reached under it
        time.sleep(1.5)
        return True
    # comprehension running: no Main Scene yet, only Stop (free: the rewards settle; 11-03 12:19-12:24
    # to_town clicked the empty spot where Main Scene sits until it gave up, time after time)
    stop = find_text(img, (570, 555, 700, 600), "Stop")
    if not stop:
        # the small crop often can't read the red button's font (12-04 05:34-05:39: Stop unread, the
        # empty Main Scene spot clicked for 5 min while dailytask/elite/jutsulab failed): the
        # Yggdrasil module's own full-screen read, and its Stop / Rewards / Confirm presses
        from modules import yggdrasil
        kind, g, shot = yggdrasil.look(bot)
        label, box = {"running": ("Stop", yggdrasil.BOTTOM), "finished": ("Rewards", yggdrasil.POPUP),
                      "settle": ("Confirm", yggdrasil.POPUP)}.get(kind, (None, None))
        if label and yggdrasil._press(bot, g, shot, label, box):
            return True
    hit = stop or find_text(img, (940, 555, 1070, 597), "Main Scene") or (1004, 576)
    bot.g.click(*hit)
    time.sleep(3)
    return True


def wait_tpl(bot, name, timeout=10, threshold=0.85, region=None):
    end = time.time() + timeout
    while time.time() < end:
        hit = vision.find(bot.shot(), name, threshold, region)
        if hit:
            return hit
        time.sleep(0.5)
    return None


with open(os.path.join(vision.TPL_DIR, "icons.json"), encoding="utf-8") as _f:
    ICONS = json.load(_f)  # town icon name -> {"label": label template, "dy": label-to-icon offset}


def find_icon(img, name):
    """Town icon position, found by its text label (icons animate; labels don't).

    Accepts an icon name from tpl/icons.json, or a raw template name.
    """
    if name in ICONS:
        best = None
        for t in [ICONS[name]["label"]] + ICONS[name].get("alt", []):
            hit = vision.find(img, t, 0.72)  # next-best elsewhere on screen is ~0.4-0.5
            if hit and (not best or hit[2] > best[2]):
                best = hit
        return (best[0], best[1] + ICONS[name]["dy"]) if best else None
    hit = vision.find(img, name, 0.82)
    return (hit[0], hit[1]) if hit else None


def open_icon(bot, icon, title=None, wait=8):
    """Click a town icon (icons move as you level up, so it's found every time).

    Returns True once `title` (a template inside the window) shows, or after a
    short wait when no title template is given.
    """
    if getattr(bot, "direct_only", False):
        raise NeedsUI(f"open_icon({icon})")
    if not to_town(bot):
        return False
    pos = find_icon(bot.shot(), icon)
    if not pos:
        return False
    bot.g.click(*pos)
    if title:
        return bool(wait_tpl(bot, title, wait))
    time.sleep(2.5)
    return True


def open_panel_item(bot, panel_icon, panel_check, item, title=None):
    """Open a dropdown panel (Functions / More Events) and click an item in it by template."""
    if getattr(bot, "direct_only", False):
        raise NeedsUI(f"open_panel_item({item})")
    if not to_town(bot):
        return False
    for _ in range(3):
        if vision.find(bot.shot(), panel_check, 0.85):
            break
        pos = find_icon(bot.shot(), panel_icon)
        if not pos:
            return False
        bot.g.click(*pos)
        time.sleep(1.5)
    pos = find_icon(bot.shot(), item)  # item: icons.json name (by label) or a raw template
    if not pos:
        return False
    bot.g.click(*pos)
    if title:
        return bool(wait_tpl(bot, title, 8))
    time.sleep(2.5)
    return True


def saturation(img, box):
    """Mean HSV saturation (0-255) of a box: active red/orange buttons ~>110, greyed ones low."""
    a = np.asarray(img.crop(box).convert("HSV"))
    return float(a[..., 1].mean())


def active(img, box, min_sat=95):
    return saturation(img, box) >= min_sat


def ticked(img, x, y):
    """White check-mark pixels in the checkbox centred at (x, y): ~20 ticked, 0 empty
    (Raise Mode's Extra EXP boxes, Refine's Normal / Advanced)."""
    return sum(1 for dx in range(-8, 9) for dy in range(-8, 9) if min(img.getpixel((x + dx, y + dy))[:3]) > 150)


def click_if_active(bot, box, label, log, min_sat=95, wait=1.5):
    """Click the centre of `box` if the button there is active (coloured). Returns True if clicked."""
    img = bot.shot()
    sat = saturation(img, box)
    if sat < min_sat:
        log.append(f"{label}: inactive (sat {sat:.0f})")
        return False
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    bot.g.click(cx, cy)
    time.sleep(wait)
    log.append(f"{label}: clicked")
    return True


EVENT_LABELS = {"ev_happy_scratch": "Happy Scratch", "ev_gold_ferris_wheel": "Gold Ferris Wheel",
                "ev_ancient_treasure": "Ancient Treasure", "ev_wheel_of_fate": "Wheel of Fate",
                "ev_egg_smash": "Crazy Egg Smash", "ev_stamp_spree": "Stamp Spree",
                "ev_daily_bargain": "Daily Bargain", "ev_treasure": "Treasure"}


def open_event(bot, name, title=None):
    """Open a More Events item by its icon template, else by its label text (the templates
    miss on the 175% monitor; 2026-10-21 every freebie read "not running"). A missing event
    returns False."""
    if getattr(bot, "direct_only", False):
        raise NeedsUI(f"open_event({name})")
    if open_panel_item(bot, "more_events", "events_panel", name, title):
        return True
    label = EVENT_LABELS.get(name)
    if not label or not open_function(bot, label, "more_events", "events_panel"):
        return False
    return bool(wait_tpl(bot, title, 8)) if title else True


SKIP_POLICY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "skip_policy.json")
SKIP_POLICY_LOCAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "skip_policy.local.json")


def _load_skip_policy():
    out = {}
    for p in (SKIP_POLICY, SKIP_POLICY_LOCAL):
        try:
            with open(p, encoding="utf-8-sig") as f:
                out.update(json.load(f))
        except (OSError, ValueError):
            pass
    return out


def skip_free(context):
    return _load_skip_policy().get(context, "free") == "free"


def battle_step(bot, context, img=None):
    """One step of an ongoing fight: press SKIP while it's lit (unless it proved to cost
    something in this context), confirm a result screen. Returns what it did or None.

    A dialog right after SKIP means a skip card or gold is wanted: it's closed, never
    accepted, and SKIP is marked as costing for `context` in data/skip_policy.json.
    """
    import safety
    img = img or bot.shot()
    if not skip_free(context):
        for name in ("victory_confirm", "crusade_confirm", "confirm_text"):
            hit = vision.find(img, name, 0.85)
            if hit and (vision.find(img, "victory", 0.85) or vision.find(img, "crusade_victory", 0.85)
                        or name != "confirm_text"):
                bot.g.click(hit[0], hit[1])
                return "confirm"
        return None
    q = vision.find(img, "arena_skip_dialog", 0.85)  # "Whether to skip battles and display results directly?"
    if q and skip_free(context):                      # (Arena, Realms; free per Keshav)
        box = np.asarray(img.crop((int(q[0]) - 40, int(q[1]) + 64, int(q[0]) - 24, int(q[1]) + 80)).convert("L")).astype(int)
        if (box > 150).sum() < 8:                     # tick "Don't remind me again" (Keshav)
            bot.g.click(q[0] - 32, q[1] + 72)
            time.sleep(0.5)
        bot.g.click(q[0] - 20, q[1] + 118)            # confirm: fixed offset from the question
        return "skip"
    hit = vision.find(img, "crusade_skip", 0.85) or vision.find(img, "skip", 0.85)
    if hit:
        box = (int(hit[0]) - 55, int(hit[1]) - 15, int(hit[0]) + 55, int(hit[1]) + 15)
        a = img.crop(box).convert("L")
        lit = sum(a.get_flattened_data()) / (a.width * a.height) > 55
        if not lit or not skip_free(context):
            return None
        n_before = len([o for o in ways_out(img) if not (o[0] > 1200 and o[1] < 50)])
        with safety.allowing("skip"):
            bot.g.click(hit[0], hit[1])
        time.sleep(0.8)
        after = bot.shot()
        outs = [o for o in ways_out(after) if not (o[0] > 1200 and o[1] < 50)]
        card = vision.find(after, "skipcard_dialog", 0.8)
        if card or len(outs) > n_before:
            os.makedirs("logs", exist_ok=True)
            after.save(os.path.join("logs", f"{time.strftime('%m%d-%H%M%S')}-skip-dialog-{context}.png"))
            cancel = vision.find(after, "skipcard_cancel", 0.85)
            target = cancel or (outs[0] if outs else None)
            if target:
                bot.g.click(target[0], target[1])
            try:
                with open(SKIP_POLICY_LOCAL, encoding="utf-8-sig") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {}
            d[context] = "costs"
            with open(SKIP_POLICY_LOCAL, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
            return "skip costs here: stopped"
        return "skip"
    for name in ("victory_confirm", "crusade_confirm", "confirm_text"):
        hit = vision.find(img, name, 0.85)
        if hit and (vision.find(img, "victory", 0.85) or vision.find(img, "crusade_victory", 0.85)
                    or name != "confirm_text"):
            bot.g.click(hit[0], hit[1])
            return "confirm"
    return None


SIDE_ICONS = {"fortify": "side_fortify_icon", "arena": "side_arena_icon"}


def sidebar_ready(img, what):
    """Town sidebar timers ("Fortify Equi 00:02:54" / "Arena Fight Able to chal...").
    True = says "Able to", False = a countdown is running, None = row not visible."""
    icon = vision.find(img, SIDE_ICONS[what], 0.8, region=(0, 200, 40, 380))
    if not icon:
        return None
    y = int(icon[1])
    return bool(vision.find(img, "side_able", 0.8, region=(80, y - 10, 170, y + 10)))


def find_text(img, box, wanted, exact=True):
    """Centre of the OCR'd line in `box` that reads `wanted` (exactly, ignoring case and
    stray punctuation), or None. Lets modules click buttons by their words."""
    import ocr
    norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum() or ch == " ").strip()
    w = norm(wanted)
    for text, (x1, y1, x2, y2) in ocr.groups(img, box):
        t = norm(text)
        if (t == w) if exact else (w in t):
            return (x1 + x2) / 2, (y1 + y2) / 2
    return None


# Functions-panel items whose label OCR misses, located from a neighbour's label (dx, dy are
# from the neighbour's label centre to this item's label centre; measured 2026-10-21)
NEIGHBOURS = {"Ninja Training": ("Endless Trial", -62, -4), "Road to Hokage": ("Top Kages", -144, -7),
              "Six Paths Arcanum": ("Samsara Land", -67, -6), "Jinchuriki Battle": ("Global Arena", 70, 0),
              # two lines under its glow ring: OCR missed it all of 10-26 ("Gather Spirits not found")
              "Occult Techniques": ("Samsara Land", 59, -6)}   # two "Master&Slave" labels: one is cross-server


def panel_label(img, label):
    """Centre of a Functions-panel label. The panel (it sits at different x) is read in strips,
    top down: OCR of the whole box can drop entire rows (2026-10-21: no Top Kages; "Trials" then
    matched "Endless Trial" and "Master Slave" the cross-server one at the bottom). Returns
    immediately on an exact standalone match (topmost wins on duplicates like Master&Slave),
    otherwise scans all strips so an exact match lower down always beats a fuzzy/town false hit
    (12-29: "Witch's Trial" at y=227 outside Functions hijacked "Trials" 45x)."""
    # down to the panel's fifth row (y ~475): Gacha moved there on 11-09 when Ninja Wings joined
    # the panel, and "Gacha not found in Functions" came back 17 times
    best = None
    for y in range(100, 560, 25):
        hit = _find_label_scored(img, (250, y, 1100, y + 45), label)
        if hit:
            if hit[0] == 3 and hit[1] >= 1.0:
                return hit[2], hit[3]
            if best is None or (hit[0], hit[1]) > (best[0], best[1]):
                best = hit
    if best:
        return best[2], best[3]
    hit = _find_label_scored(img, (250, 60, 1100, 580), label)
    return (hit[2], hit[3]) if hit else None


def open_function(bot, label, panel_icon="functions", panel_check="functions_panel"):
    """Open a Functions-panel item by the words under its icon (OCR), e.g. "Elite Match".
    No template per item, so new items work as soon as they appear."""
    if getattr(bot, "direct_only", False):
        raise NeedsUI(f"open_function({label})")
    if not to_town(bot):
        return False
    bot.g.move(640, 520)                                  # a hover tooltip can cover the panel
    time.sleep(0.4)
    for _ in range(3):
        if vision.find(bot.shot(), panel_check, 0.85):
            break
        pos = find_icon(bot.shot(), panel_icon)
        if not pos:
            return False
        bot.g.click(*pos)
        time.sleep(1.5)
    img = bot.shot()
    hit = panel_label(img, label)
    if not hit and label in NEIGHBOURS:                   # labels OCR can't read: from a neighbour
        ref, dx, dy = NEIGHBOURS[label]
        r = panel_label(img, ref)
        hit = (r[0] + dx, r[1] + dy) if r else None
    if not hit:
        return False
    bot.g.click(hit[0], hit[1] - 22)                  # the icon sits just above its label
    time.sleep(2.5)
    return True


def _find_label_scored(img, box, label, min_ratio=0.8):
    """Return (tier, ratio, cx, cy) for the best match of `label` in `box`, or None.
    Tiers: 3 = exact standalone group, 2 = exact word/phrase inside merged line, 1 = fuzzy.
    For single-word labels inside multi-word OCR lines (e.g. "Witch's Trial" or "Endless Trial"
    when searching for "Trials"), require a whole-word match >= 0.95 so unrelated titles never
    hijack a single-word button."""
    import difflib
    import ocr
    norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())
    want = norm(label)
    if not want:
        return None
    single_word = " " not in label.strip()
    best = None
    groups = ocr.groups(img, box)
    for text, (x1, y1, x2, y2) in groups:
        t = norm(text)
        if not t:
            continue
        cy = (y1 + y2) / 2
        if t == want:
            cand = (3, 1.0, (x1 + x2) / 2, cy)
            if best is None or (cand[0], cand[1]) > (best[0], best[1]):
                best = cand
            continue
        words = [norm(w) for w in text.split() if norm(w)]
        if single_word and len(words) >= 2:
            # Check whole words (e.g. "Trials" in "Clan Badge Trials", "Kaguya" in "Kaguya Power")
            # and consecutive word joins (e.g. "Genin'sTrial" split as "Genin's Trial")
            tot = sum(len(w) for w in words) or 1
            pos = 0
            for wi, w in enumerate(words):
                r = difflib.SequenceMatcher(None, want, w).ratio()
                if r >= 0.95:
                    tier = 2 if r == 1.0 else 1
                    frac = (pos + len(w) / 2) / tot
                    cand = (tier, r, x1 + (x2 - x1) * frac, cy)
                    if best is None or (cand[0], cand[1]) > (best[0], best[1]):
                        best = cand
                if wi + 1 < len(words):
                    joined = w + words[wi + 1]
                    rj = difflib.SequenceMatcher(None, want, joined).ratio()
                    if rj >= min_ratio and len(want) >= 8:
                        tier = 2 if rj == 1.0 else 1
                        frac = (pos + len(joined) / 2) / tot
                        cand = (tier, rj, x1 + (x2 - x1) * frac, cy)
                        if best is None or (cand[0], cand[1]) > (best[0], best[1]):
                            best = cand
                pos += len(w)
            continue
        for i in range(max(1, len(t) - len(want) + 2)):
            part = t[i:i + len(want)]
            r = difflib.SequenceMatcher(None, want, part).ratio()
            if r >= min_ratio:
                tier = 2 if r == 1.0 else 1
                frac = (i + len(part) / 2) / len(t)
                cand = (tier, r, x1 + (x2 - x1) * frac, cy)
                if best is None or (cand[0], cand[1]) > (best[0], best[1]):
                    best = cand
    if best is None and " " in label.strip():
        # two-line labels ("Ultimate / Challenge", "Ninja / Training"): first word, then the
        # rest on the line just below it
        first, rest = label.strip().split(" ", 1)
        for text, (x1, y1, x2, y2) in groups:
            if difflib.SequenceMatcher(None, norm(first), norm(text)).ratio() < min_ratio:
                continue
            cx = (x1 + x2) / 2
            for t2, (a1, b1, a2, b2) in groups:
                if 4 < b1 - y1 < 22 and abs((a1 + a2) / 2 - cx) < 40 and \
                        difflib.SequenceMatcher(None, norm(rest), norm(t2)).ratio() >= min_ratio:
                    return (1, min_ratio, cx, (y1 + y2) / 2)
        # OCR often misses the first line of a two-line label (white text over the icon art):
        # the last word alone, a line lower than a one-line label would be
        last = label.strip().split()[-1]
        for text, (x1, y1, x2, y2) in groups:
            if norm(text) == norm(last):
                return (1, min_ratio, (x1 + x2) / 2, (y1 + y2) / 2 - 10)
    return best


def find_label(img, box, label, min_ratio=0.8):
    """Centre of `label` among OCR'd text in `box`, tolerating a garbled letter ("Elite?atch")
    and labels merged with a neighbour ("Clan Badge Global Arena")."""
    hit = _find_label_scored(img, box, label, min_ratio)
    return (hit[2], hit[3]) if hit else None
