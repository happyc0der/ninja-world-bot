"""Client health: reload the game page when Flash bloats and the client slows down.

Measured 2026-10-20: after ~5.5 h the Flash (ppapi) process held 996 MB and used
108% of a CPU core (6.8 frames/s); a page reload brought it back to 338 MB and
~55% CPU (10 frames/s). Same process, so a reload is enough; no client restart.
Every check is logged to logs/health.csv.
"""
import csv
import os
import time

import perf
import perfboost

import config
NAME = "health"
EVERY = 600
RELOAD_MB = int(config.get("resources.health_reload_mb", 900))  # 10-29: under the bot, Flash levels off near 600 MB and holds 30 fps to 834 MB
                       # (logs/flash_hold_ab.csv); 10-20 it was down to 6.8 fps at ~1 GB
PEGGED_CPU = 115       # % of one core calibrated for 15 FPS default (was 135 at 30 FPS); requires >= FRESHEN_MB too
MAX_AGE_H = 4          # reload at least this often anyway
BLANK_MEAN = 12        # mean brightness under this = the plugin stopped drawing (town ~120, dark popups ~17)
DEAD_CPU = 1           # % of one core: the game renders at 40-100% even between fights, so ~0 = frozen
CSV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "health.csv")
# a temporary override for the lag measurements (10-29: let one game load grow to find what slows the
# client): {"reload_mb": N, "no_pegged": true, "until": epoch}; ignored once `until` has passed
OVERRIDE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "health_override.json")


def _override():
    import json
    try:
        o = json.load(open(OVERRIDE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return o if time.time() < o.get("until", 0) else {}

_pegged_checks = 0
_last_reload = time.time()   # the bot's start counts as fresh: no reload the moment it starts


def log(row):
    os.makedirs(os.path.dirname(CSV), exist_ok=True)
    new = not os.path.exists(CSV)
    with open(CSV, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "flash_private_mb", "flash_cpu_pct", "action"])
        w.writerow(row)


def blank(img):
    """True when the frame is the plugin's black nothing. The game is never this dark (the town
    reads ~120, the darkest real popup ~17): 10-22 06:19-07:31 every frame was black, the plugin
    sat at 135-138 MB and 0.0% CPU, and the bot spent 72 minutes with every module "not found"
    while health saw nothing wrong (memory low, CPU low, age fine)."""
    import numpy as np
    return float(np.asarray(img.convert("L")).mean()) < BLANK_MEAN


def recover(bot):
    """Get the game drawing again. A page reload alone did NOT bring the frozen plugin back on
    10-22, so when Flash is dead-idle its process is killed first and Chromium starts a fresh one
    on the reload. Returns (ok, killed)."""
    killed = False
    s = perf.sample(2)
    if s is not None and s["cpu_pct"] < DEAD_CPU:
        p = perf.flash_process()
        try:
            p.kill()
            killed = True
            time.sleep(3)
        except Exception:
            killed = False
    return reload_game(bot), killed


def run(bot):
    global _pegged_checks, _last_reload
    perfboost.apply()  # priority, no power throttling, GPU priority (new processes after a client restart)
    s = perf.sample(2)            # 2 s of CPU time is enough to see a pegged core (was 5)
    if not s:
        log([time.strftime("%Y-%m-%d %H:%M:%S"), "", "", "no flash process"])
        if blank(bot.shot()):
            # the plugin process died and the page is black (10-25 12:38: every module then read
            # "not found" while health only reported it): a reload starts a fresh plugin
            ok = reload_game(bot)
            _pegged_checks, _last_reload = 0, time.time()
            return f"Flash process gone, black page -> reloaded ({'ok' if ok else 'town not back'})"
        return "Flash process not found"
    if blank(bot.shot()):
        ok, killed = recover(bot)
        after = perf.sample(2) or {}             # only for the log line (was 10 s + 5 s)
        _pegged_checks, _last_reload = 0, time.time()
        why = f"black frames, plugin {'restarted' if killed else 'kept'}"
        log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("private_mb"), after.get("cpu_pct"), f"reloaded: {why}"])
        return (f"{why} -> reloaded ({'ok' if ok else 'town not back'}); now "
                f"{after.get('private_mb')} MB, {after.get('cpu_pct')}% CPU")
    o = _override()
    _pegged_checks = _pegged_checks + 1 if (s["cpu_pct"] >= PEGGED_CPU and s["private_mb"] >= FRESHEN_MB and not o.get("no_pegged")) else 0
    why = None
    if s["private_mb"] >= o.get("reload_mb", RELOAD_MB):
        if _try_gc(o.get("reload_mb", RELOAD_MB)):
            return f"GC freed Flash {s['private_mb']} MB -> below {o.get('reload_mb', RELOAD_MB)} MB (no reload)"
        why = f"memory {s['private_mb']} MB"
    elif _pegged_checks >= 3:    # 2 misfired on busy screens (10-29 02:49: 172% CPU right after the restart)
        why = f"CPU pegged ({s['cpu_pct']}%)"
    elif time.time() - _last_reload > MAX_AGE_H * 3600:
        why = f"{MAX_AGE_H} h since last reload"
    if not why:
        log([time.strftime("%Y-%m-%d %H:%M:%S"), s["private_mb"], s["cpu_pct"], ""])
        return f"flash {s['private_mb']} MB, {s['cpu_pct']}% CPU"
    from modules import crusade
    for _ in range(60):  # never in the middle of a fight or a Crusade run
        img = bot.shot()
        if not bot.find("skip", screen=img) and crusade.state(img) not in ("battle", "prep", "victory"):
            break
        time.sleep(5)
    else:
        return f"{why}; still fighting, reload postponed"
    # a fresh plugin process too: since 10-28 02:00 a page reload alone left Flash at ~800 MB (it
    # was ~340 MB before), so every 10-min check reloaded again: 71 reloads that day, each followed
    # by modules working without the server's state. A reload with a fresh plugin came back at 334 MB.
    killed = kill_plugin()
    ok = reload_game(bot)
    time.sleep(10)                               # the old process's memory is still being freed
    after = perf.sample(2) or {}
    _pegged_checks, _last_reload = 0, time.time()
    log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("private_mb"), after.get("cpu_pct"),
         f"reloaded{' + plugin restart' if killed else ''}: {why}"])
    return (f"{why} -> {'plugin restarted + ' if killed else ''}reloaded ({'ok' if ok else 'town not back'}); "
            f"now {after.get('private_mb')} MB, {after.get('cpu_pct')}% CPU")


FRESHEN_MB = int(config.get("resources.health_freshen_mb", 600))  # 12-03: Flash grows ~300 MB/h even idle (~700 MB/h in battles) and its CPU with
FRESHEN_GAP = 45 * 60  # it (50-70% of a core fresh, 100-147% past 600 MB); the 900 MB / pegged-CPU
                       # reloads then land mid-work (7 on 12-02/03). freshen() reloads before an idle
                       # session instead, so the ~41 s comes out of idle time, not work


def freshen(bot):
    """Before Yggdrasil idle: a reload with a fresh plugin when Flash holds FRESHEN_MB or more (at
    most every FRESHEN_GAP). Returns a log fragment, or None when nothing was done."""
    global _pegged_checks, _last_reload
    if time.time() - _last_reload < FRESHEN_GAP:
        return None
    p = perf.flash_process()
    try:
        mb = round(p.memory_info().private / 2**20) if p else 0
    except Exception:
        return None
    if mb < FRESHEN_MB:
        return None
    if _try_gc(FRESHEN_MB):
        return f"freshened via GC (no reload): Flash {mb} MB -> below {FRESHEN_MB} MB"
    t = time.time()
    killed = kill_plugin()
    ok = reload_game(bot)
    after = perf.sample(2) or {}
    _pegged_checks, _last_reload = 0, time.time()
    log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("private_mb"), after.get("cpu_pct"),
         f"freshened before idle: {mb} MB"])
    return (f"freshened before idle: Flash {mb} -> {after.get('private_mb')} MB, "
            f"{after.get('cpu_pct')}% CPU ({time.time() - t:.0f} s, {'ok' if ok else 'town not back'})")


def kill_plugin():
    """End the Flash plugin process; Chromium starts a fresh one on the next page load."""
    p = perf.flash_process()
    if p is None:
        return False
    try:
        p.kill()
        time.sleep(3)
        return True
    except Exception:
        return False


def _try_gc(limit_mb):
    """Run __nwGC first; return True if Flash private memory dropped below `limit_mb`."""
    import direct
    if not direct.available("__nwGC"):
        return False
    try:
        direct.call("__nwGC")
        time.sleep(2.0)
        p = perf.flash_process()
        mb = round(p.memory_info().private / 2**20) if p else 0
        return 0 < mb < limit_mb
    except Exception:
        return False


def reload_game(bot, timeout=120):
    """Reload the game page and get back to town (clicks the PLAY splash if shown)."""
    _keep_state()
    bot.g.s.send("Page.reload", ignoreCache=False)
    ok = wait_for_town(bot, timeout)
    if ok:
        try:
            import direct
            if direct.available("__nwHoldSet"):
                direct.call("__nwHoldSet", 1)
            if direct.available("__nwSetFps"):
                direct.call("__nwSetFps", 15)
        except Exception:
            pass
    return ok


def _keep_state():
    """Copy the page's last messages into data/state.db before a reload empties it."""
    try:
        import state
        state.sync()
    except Exception:
        pass


def wait_for_town(bot, timeout=120):
    """After a reload/disconnect: reconnect, click PLAY when shown, return True once in town."""
    time.sleep(8)
    end = time.time() + timeout
    while time.time() < end:
        try:
            try:
                img = bot.shot()
            except Exception:
                old_g = getattr(bot, "g", None)
                new_g = type(bot.g)(lock=False)
                new_g.yield_to_user = getattr(old_g, "yield_to_user", False)
                if old_g is not None and getattr(old_g, "s", None) is not None:
                    try:
                        old_g.s.close()
                    except Exception:
                        pass
                bot.g = new_g
                img = bot.shot()
            if bot.find("town_bar", 0.8, region=(0, 560, 1259, 650), screen=img):
                return True
            hit = bot.find("play_btn", 0.85, region=(400, 480, 1259, 645), screen=img)
            if not hit:
                import ui
                if ui._flash_splash(img):
                    hit = bot.find("play_btn", 0.7, screen=img) or (630, 575)
            if hit:
                bot.g.click(hit[0], hit[1])
        except Exception:
            pass
        time.sleep(4)
    return False
