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
_gpu_high_checks = 0
_dead_cpu_checks = 0
_last_reload = time.time()   # the bot's start counts as fresh: no reload the moment it starts
_need_restart_why = None
_last_passive_check = 0.0
REATTACH_HOOK = None         # set by bot.py to re-attach FpsBoost before navigating after client restart

GPU_FRESHEN_MB = int(config.get("resources.gpu_freshen_mb", 400))
TOTAL_FRESHEN_MB = int(config.get("resources.total_freshen_mb", 1100))
GPU_HIGH_MB = int(config.get("resources.gpu_high_mb", 900))
TOTAL_HIGH_MB = int(config.get("resources.total_high_mb", 1800))
GPU_OOM_MB = int(config.get("resources.gpu_oom_mb", 1150))
GPU_MAX_AGE_H = float(config.get("resources.gpu_max_age_h", 12.0))
GDI_FRESHEN = 7000
GDI_OOM = 8500


def _tap_silent_s():
    """Seconds since the newest packet arrived in window.__nwq, or None if unreadable."""
    try:
        import statehook
        tap = statehook._get_tap()
        if tap is None:
            return None
        val = tap.eval("(function(){var q=window.__nwq;return q&&q.length?(Date.now()-q[q.length-1][1])/1000:null})()")
        return float(val) if val is not None else None
    except Exception:
        return None


def _flash_responsive():
    """True if Flash's AS3 runtime answers a lightweight ExternalInterface probe (__nwMem)."""
    try:
        import direct
        if direct.available("__nwMem"):
            val = direct.call("__nwMem")
            if isinstance(val, str):
                parts = val.split(",")
                return len(parts) == 3 and float(parts[0]) > 0
    except Exception:
        pass
    return False


def ensure_flash_lean(high_fps=False):
    """Self-heal __nwHoldSet(1) and 15 FPS default after external reloads or disconnects."""
    try:
        import direct
        if direct.available("__nwHoldInfo") and direct.available("__nwHoldSet"):
            info = str(direct.call("__nwHoldInfo") or "")
            if info.startswith("0,"):
                direct.call("__nwHoldSet", 1)
        if not high_fps:
            if direct.available("__nwSetFps"):
                direct.call("__nwSetFps", 15)
            if direct.available("__nwSetQuality"):
                direct.call("__nwSetQuality", "medium")
    except Exception:
        pass


def restart_full_client(bot, why):
    """Zero-downtime clean Electron/GPU/Flash restart with FpsBoost attached BEFORE navigation."""
    global _pegged_checks, _gpu_high_checks, _dead_cpu_checks, _last_reload, _need_restart_why, _last_passive_check
    import client, cdp, logging, statehook, window
    _log = logging.getLogger("bot").info
    t = time.time()
    ok = client.restart_client(log=_log, navigate=False)
    if not ok:
        _need_restart_why = None
        _dead_cpu_checks = 0
        _last_passive_check = time.time()
        return False, time.time() - t
    # Wait for Electron's initial page target so FpsBoost attaches BEFORE navigating to the game
    pages = []
    end = time.time() + 15
    while time.time() < end:
        try:
            pages = [tg for tg in cdp.targets() if tg.get("type") == "page"]
            if pages:
                break
        except Exception:
            pass
        time.sleep(0.5)
    if pages and REATTACH_HOOK is not None:
        try:
            REATTACH_HOOK(pages[0])
        except Exception:
            pass
    try:
        client.ensure_running(log=_log)
    except Exception:
        pass
    try:
        statehook.reset_tap()
    except Exception:
        pass
    town = wait_for_town(bot, timeout=120)
    try:
        statehook.reset_tap()
    except Exception:
        pass
    ensure_flash_lean()
    try:
        perfboost.apply()
    except Exception:
        pass
    try:
        window.compact()
    except Exception:
        pass
    _pegged_checks = 0
    _gpu_high_checks = 0
    _dead_cpu_checks = 0
    _need_restart_why = None
    _last_reload = time.time()
    _last_passive_check = _last_reload
    return town, time.time() - t


def needs_restart():
    """Reason string if check_passive() flagged a needed reload/restart, else None."""
    return _need_restart_why


def check_passive():
    """Lightweight health check safe to call inside Yggdrasil idle (no ensure_flash_lean so 5 FPS
    stays active). Returns a status string when healthy/GC-freed, or None when not yet due or
    when a restart/reload is needed (setting _need_restart_why)."""
    global _pegged_checks, _gpu_high_checks, _dead_cpu_checks, _need_restart_why, _last_passive_check
    if _need_restart_why:
        return None
    now = time.time()
    if now - _last_passive_check < EVERY:
        return None
    _last_passive_check = now
    perfboost.apply()
    try:
        import state
        state.checkpoint()
    except Exception:
        pass
    snap = perf.client_snapshot(1)
    s = ({"pid": snap["flash_pid"], "private_mb": snap["flash_private_mb"], "cpu_pct": snap["flash_cpu_pct"]}
         if snap and snap.get("flash_pid") else None)
    if not s:
        # Don't spam-wake Yggdrasil every 10 min when perf.client_snapshot() misses flash_pid
        # while the Flash tap is still live and responsive (12-28/29: 19 wasted wakeups over 6.5h).
        import statehook as _sh
        gpu_mb = (snap or {}).get("gpu_private_mb") or 0
        tot_mb = (snap or {}).get("total_private_mb") or 0
        _gpu_high_checks = _gpu_high_checks + 1 if (gpu_mb >= GPU_HIGH_MB or tot_mb >= TOTAL_HIGH_MB) else 0
        why_nf = None
        if gpu_mb >= GPU_OOM_MB and (gpu_mb >= 2200 or time.time() - _last_reload >= 180):
            why_nf = f"OOM guard (gpu {gpu_mb} MB, no flash pid)"
        elif _gpu_high_checks >= 2:
            why_nf = f"sustained client bloat (gpu {gpu_mb} MB, total {tot_mb} MB, no flash pid)"
        elif time.time() - _last_reload > MAX_AGE_H * 3600:
            why_nf = f"{MAX_AGE_H} h since last reload (no flash pid)"
        elif not (_sh.live() and _flash_responsive()):
            silent = _tap_silent_s()
            if not _sh.live() or silent is None or silent > 180:
                why_nf = "no flash process"
        if why_nf:
            import logging
            logging.getLogger("bot").info("   health passive flagged: %s", why_nf)
            _need_restart_why = why_nf
            return None
        log([time.strftime("%Y-%m-%d %H:%M:%S"), "", "", "passive (no flash pid, tap live)", gpu_mb, tot_mb, ""])
        return f"flash pid unseen (tap live), gpu {gpu_mb} MB, total {tot_mb} MB (passive)"
    gpu_mb = snap["gpu_private_mb"]
    tot_mb = snap["total_private_mb"]
    gdi = snap["flash_gdi"]
    o = _override()
    _pegged_checks = _pegged_checks + 1 if (s["cpu_pct"] >= PEGGED_CPU and s["private_mb"] >= FRESHEN_MB and not o.get("no_pegged")) else 0
    _gpu_high_checks = _gpu_high_checks + 1 if (gpu_mb >= GPU_HIGH_MB or tot_mb >= TOTAL_HIGH_MB) else 0
    _dead_cpu_checks = _dead_cpu_checks + 1 if s["cpu_pct"] < DEAD_CPU else 0
    why = None
    if (gpu_mb >= GPU_OOM_MB and (gpu_mb >= 2200 or time.time() - _last_reload >= 180)) or gdi >= GDI_OOM:
        why = f"OOM guard (gpu {gpu_mb} MB, gdi {gdi})"
    elif s["cpu_pct"] < DEAD_CPU:
        import statehook as _sh
        if _sh.live() and _flash_responsive():
            _dead_cpu_checks = 0
        else:
            silent = _tap_silent_s()
            if not _sh.live() or (_dead_cpu_checks >= 2 and silent is not None and silent > 180):
                why = f"frozen Flash ({s['cpu_pct']}% CPU x{_dead_cpu_checks}, tap silent {int(silent) if silent is not None else 'n/a'}s)"
    if why:
        pass
    elif _gpu_high_checks >= 2:
        why = f"sustained client bloat (gpu {gpu_mb} MB, total {tot_mb} MB)"
    elif s["private_mb"] >= o.get("reload_mb", RELOAD_MB):
        if _try_gc(o.get("reload_mb", RELOAD_MB)):
            after_gc = perf.client_snapshot(1) or {}
            log([time.strftime("%Y-%m-%d %H:%M:%S"), after_gc.get("flash_private_mb"), after_gc.get("flash_cpu_pct"),
                 f"gc freed from {s['private_mb']} MB (passive)", after_gc.get("gpu_private_mb"),
                 after_gc.get("total_private_mb"), after_gc.get("flash_gdi")])
            _need_restart_why = None
            return f"GC freed Flash {s['private_mb']} -> {after_gc.get('flash_private_mb')} MB (no reload)"
        why = f"memory {s['private_mb']} MB"
    elif _pegged_checks >= 3:
        why = f"CPU pegged ({s['cpu_pct']}%)"
    elif time.time() - _last_reload > MAX_AGE_H * 3600:
        why = f"{MAX_AGE_H} h since last reload"
    if why:
        import logging
        logging.getLogger("bot").info("   health passive flagged: %s", why)
        _need_restart_why = why
        return None
    _need_restart_why = None
    log([time.strftime("%Y-%m-%d %H:%M:%S"), s["private_mb"], s["cpu_pct"], "passive", gpu_mb, tot_mb, gdi])
    return f"flash {s['private_mb']} MB ({s['cpu_pct']}% CPU), gpu {gpu_mb} MB, total {tot_mb} MB, gdi {gdi} (passive)"


def log(row):
    os.makedirs(os.path.dirname(CSV), exist_ok=True)
    new = not os.path.exists(CSV)
    with open(CSV, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "flash_private_mb", "flash_cpu_pct", "action", "gpu_private_mb", "total_private_mb", "flash_gdi"])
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
    global _pegged_checks, _gpu_high_checks, _dead_cpu_checks, _last_reload, _need_restart_why, _last_passive_check
    _need_restart_why = None
    _last_passive_check = time.time()
    perfboost.apply()  # priority, no power throttling, GPU priority (new processes after a client restart)
    ensure_flash_lean()
    try:
        import state
        state.checkpoint()
    except Exception:
        pass
    snap = perf.client_snapshot(2)
    s = ({"pid": snap["flash_pid"], "private_mb": snap["flash_private_mb"], "cpu_pct": snap["flash_cpu_pct"]}
         if snap and snap.get("flash_pid") else None)
    if not s:
        gpu_mb = (snap or {}).get("gpu_private_mb") or 0
        tot_mb = (snap or {}).get("total_private_mb") or 0
        _gpu_high_checks = _gpu_high_checks + 1 if (gpu_mb >= GPU_HIGH_MB or tot_mb >= TOTAL_HIGH_MB) else 0
        if blank(bot.shot()):
            ok = reload_game(bot)
            _pegged_checks, _gpu_high_checks, _dead_cpu_checks, _last_reload = 0, 0, 0, time.time()
            return f"Flash process gone, black page -> reloaded ({'ok' if ok else 'town not back'})"
        import statehook as _sh
        why_nf = None
        if gpu_mb >= GPU_OOM_MB and (gpu_mb >= 2200 or time.time() - _last_reload >= 180):
            why_nf = f"OOM guard (gpu {gpu_mb} MB, no flash pid)"
        elif _gpu_high_checks >= 2:
            why_nf = f"sustained client bloat (gpu {gpu_mb} MB, total {tot_mb} MB, no flash pid)"
        elif time.time() - _last_reload > MAX_AGE_H * 3600:
            why_nf = f"{MAX_AGE_H} h since last reload (no flash pid)"
        elif not (_sh.live() and _flash_responsive()):
            silent = _tap_silent_s()
            if not _sh.live() or silent is None or silent > 180:
                why_nf = "Flash unresponsive & process not found"
        if why_nf:
            ok, took = restart_full_client(bot, why_nf)
            after = perf.client_snapshot(2) or {}
            log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
                 f"client restarted: {why_nf}", after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
            return (f"{why_nf} -> client restarted ({'ok' if ok else 'town not back'}, {took:.0f}s); now "
                    f"flash {after.get('flash_private_mb')} MB, gpu {after.get('gpu_private_mb')} MB, total {after.get('total_private_mb')} MB")
        log([time.strftime("%Y-%m-%d %H:%M:%S"), "", "", "no flash pid (tap live)", gpu_mb, tot_mb, ""])
        return f"flash pid unseen (tap live), gpu {gpu_mb} MB, total {tot_mb} MB"
    gpu_mb = snap["gpu_private_mb"]
    tot_mb = snap["total_private_mb"]
    gdi = snap["flash_gdi"]
    if blank(bot.shot()):
        ok, killed = recover(bot)
        after = perf.client_snapshot(2) or {}
        _pegged_checks, _gpu_high_checks, _dead_cpu_checks, _last_reload = 0, 0, 0, time.time()
        why = f"black frames, plugin {'restarted' if killed else 'kept'}"
        log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
             f"reloaded: {why}", after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
        return (f"{why} -> reloaded ({'ok' if ok else 'town not back'}); now "
                f"{after.get('flash_private_mb')} MB, {after.get('flash_cpu_pct')}% CPU")
    o = _override()
    _pegged_checks = _pegged_checks + 1 if (s["cpu_pct"] >= PEGGED_CPU and s["private_mb"] >= FRESHEN_MB and not o.get("no_pegged")) else 0
    _gpu_high_checks = _gpu_high_checks + 1 if (gpu_mb >= GPU_HIGH_MB or tot_mb >= TOTAL_HIGH_MB) else 0
    _dead_cpu_checks = _dead_cpu_checks + 1 if s["cpu_pct"] < DEAD_CPU else 0
    why = None
    if (gpu_mb >= GPU_OOM_MB and (gpu_mb >= 2200 or time.time() - _last_reload >= 180)) or gdi >= GDI_OOM:
        why = f"OOM guard (gpu {gpu_mb} MB, gdi {gdi})"
    elif s["cpu_pct"] < DEAD_CPU:
        import statehook as _sh
        if _sh.live() and _flash_responsive():
            _dead_cpu_checks = 0
        else:
            silent = _tap_silent_s()
            if not _sh.live() or (_dead_cpu_checks >= 2 and silent is not None and silent > 180):
                why = f"frozen Flash ({s['cpu_pct']}% CPU x{_dead_cpu_checks}, tap silent {int(silent) if silent is not None else 'n/a'}s)"
    if why:
        pass
    elif _gpu_high_checks >= 2:
        why = f"sustained client bloat (gpu {gpu_mb} MB, total {tot_mb} MB)"
    elif s["private_mb"] >= o.get("reload_mb", RELOAD_MB):
        if _try_gc(o.get("reload_mb", RELOAD_MB)):
            after_gc = perf.client_snapshot(1) or {}
            log([time.strftime("%Y-%m-%d %H:%M:%S"), after_gc.get("flash_private_mb"), after_gc.get("flash_cpu_pct"),
                 f"gc freed from {s['private_mb']} MB", after_gc.get("gpu_private_mb"), after_gc.get("total_private_mb"), after_gc.get("flash_gdi")])
            _need_restart_why = None
            return f"GC freed Flash {s['private_mb']} -> {after_gc.get('flash_private_mb')} MB (no reload)"
        why = f"memory {s['private_mb']} MB"
    elif _pegged_checks >= 3:
        why = f"CPU pegged ({s['cpu_pct']}%)"
    elif time.time() - _last_reload > MAX_AGE_H * 3600:
        why = f"{MAX_AGE_H} h since last reload"
    if not why:
        _need_restart_why = None
        log([time.strftime("%Y-%m-%d %H:%M:%S"), s["private_mb"], s["cpu_pct"], "", gpu_mb, tot_mb, gdi])
        return f"flash {s['private_mb']} MB ({s['cpu_pct']}% CPU), gpu {gpu_mb} MB, total {tot_mb} MB, gdi {gdi}"
    from modules import crusade
    for _ in range(60):  # never in the middle of a fight or a Crusade run
        img = bot.shot()
        if not bot.find("skip", screen=img) and crusade.state(img) not in ("battle", "prep", "victory"):
            break
        time.sleep(5)
    else:
        return f"{why}; still fighting, reload postponed"
    ok, took = restart_full_client(bot, why)
    after = perf.client_snapshot(2) or {}
    log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
         f"client restarted: {why}", after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
    return (f"{why} -> client restarted ({'ok' if ok else 'town not back'}, {took:.0f}s); now "
            f"flash {after.get('flash_private_mb')} MB ({after.get('flash_cpu_pct')}% CPU), "
            f"gpu {after.get('gpu_private_mb')} MB, total {after.get('total_private_mb')} MB")


FRESHEN_MB = int(config.get("resources.health_freshen_mb", 600))
FRESHEN_GAP = 45 * 60


def freshen(bot):
    """Before Yggdrasil idle: recycle full client when GPU/total/GDI/uptime grows, else GC."""
    snap = perf.client_snapshot(1)
    if not snap or not snap.get("flash_pid"):
        return None
    mb = snap["flash_private_mb"]
    gpu_mb = snap["gpu_private_mb"]
    tot_mb = snap["total_private_mb"]
    gdi = snap["flash_gdi"]
    if (gpu_mb >= GPU_HIGH_MB or tot_mb >= TOTAL_HIGH_MB or gdi >= GDI_OOM) and time.time() - _last_reload >= 300:
        why = f"urgent gpu {gpu_mb} MB, total {tot_mb} MB, gdi {gdi}"
        ok, took = restart_full_client(bot, why)
        after = perf.client_snapshot(2) or {}
        log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
             f"client freshened before idle: {why}", after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
        return (f"client freshened before idle ({why} -> flash {after.get('flash_private_mb')} MB, "
                f"gpu {after.get('gpu_private_mb')} MB, total {after.get('total_private_mb')} MB, {took:.0f}s, {'ok' if ok else 'town not back'})")
    if time.time() - _last_reload < FRESHEN_GAP:
        return None
    if gpu_mb >= GPU_FRESHEN_MB or tot_mb >= TOTAL_FRESHEN_MB or snap["gpu_uptime_h"] >= GPU_MAX_AGE_H or gdi >= GDI_FRESHEN:
        why = f"gpu {gpu_mb} MB, total {tot_mb} MB, up {snap['gpu_uptime_h']}h, gdi {gdi}"
        ok, took = restart_full_client(bot, why)
        after = perf.client_snapshot(2) or {}
        log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
             f"client freshened before idle: {why}", after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
        return (f"client freshened before idle ({why} -> flash {after.get('flash_private_mb')} MB, "
                f"gpu {after.get('gpu_private_mb')} MB, total {after.get('total_private_mb')} MB, {took:.0f}s, {'ok' if ok else 'town not back'})")
    if mb < FRESHEN_MB:
        return None
    if _try_gc(FRESHEN_MB):
        after_gc = perf.client_snapshot(1) or {}
        log([time.strftime("%Y-%m-%d %H:%M:%S"), after_gc.get("flash_private_mb"), after_gc.get("flash_cpu_pct"),
             f"freshened via GC from {mb} MB", after_gc.get("gpu_private_mb"), after_gc.get("total_private_mb"), after_gc.get("flash_gdi")])
        return f"freshened via GC (no reload): Flash {mb} -> {after_gc.get('flash_private_mb')} MB"
    t = time.time()
    ok, _took = restart_full_client(bot, f"freshen before idle: {mb} MB")
    after = perf.client_snapshot(2) or {}
    log([time.strftime("%Y-%m-%d %H:%M:%S"), after.get("flash_private_mb"), after.get("flash_cpu_pct"),
         f"freshened before idle: {mb} MB", after.get("gpu_private_mb"), after.get("total_private_mb"), after.get("flash_gdi")])
    return (f"freshened before idle: Flash {mb} -> {after.get('flash_private_mb')} MB, "
            f"gpu {after.get('gpu_private_mb')} MB, {after.get('flash_cpu_pct')}% CPU ({time.time() - t:.0f} s, {'ok' if ok else 'town not back'})")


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
    global _need_restart_why, _dead_cpu_checks, _last_reload
    _keep_state()
    bot.g.s.send("Page.reload", ignoreCache=False)
    try:
        import statehook
        statehook.reset_tap()
    except Exception:
        pass
    ok = wait_for_town(bot, timeout)
    if ok:
        _need_restart_why = None
        _dead_cpu_checks = 0
        _last_reload = time.time()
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
                ensure_flash_lean()
                return True
            if bot.find("disconnected", 0.85, screen=img):
                dhit = bot.find("disconnect_confirm", 0.85, screen=img)
                if dhit:
                    bot.g.click(dhit[0], dhit[1])
                time.sleep(3)
                continue
            from modules import yggdrasil
            import ui
            if yggdrasil.in_scene(img) and ui._yggdrasil_out(bot, img):
                continue
            hit = bot.find("play_btn", 0.85, region=(400, 480, 1259, 645), screen=img)
            if not hit:
                if ui._flash_splash(img):
                    hit = bot.find("play_btn", 0.7, screen=img) or (630, 575)
            if hit:
                bot.g.click(hit[0], hit[1])
        except Exception:
            pass
        time.sleep(4)
    return False
