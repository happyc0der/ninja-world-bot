"""Keep the game client running: after a crash or a closed window, relaunch it in bot mode
(through Explorer, so it starts un-elevated) and open the game page.

The fresh client lands on plaync100.net's home page; the game page then shows a
"does not support Flash" splash whose PLAY ui.to_town presses.
"""
import json
import os
import subprocess
import time
import urllib.request

import cdp
import config

GAME_URL = config.game_url()
SERVER_PATH = config.server_path()
CREDS_PATH = config.creds_path()
SHORTCUT = config.shortcut_path()


MUTE = "--mute-audio"   # Keshav 10-22: "always start the game muted"
LEAN_FLAGS = (
    "--mute-audio", "--disable-audio-output", "--num-raster-threads=1",
    "--disable-spell-checking", "--disable-extensions", "--js-flags=--max-old-space-size=256",
    # Chromium 87 binary-verified GPU/cache caps (keep D3D11 GPU compositing ON for low CPU PPAPI)
    "--force-gpu-mem-available-mb=256", "--disable-oop-rasterization", "--disable-gpu-rasterization",
    "--disable-accelerated-2d-canvas", "--disable-accelerated-video-decode", "--disable-webgl",
    "--disable-gpu-shader-disk-cache", "--gpu-program-cache-size-kb=2048", "--disk-cache-size=104857600",
)


_remembered_url = [None]


def _target_url():
    """Configured game URL, else last observed /game/ninjaworld/play/... URL when server_id is null."""
    if config.server_id():
        return GAME_URL
    return _remembered_url[0] or GAME_URL


def _active_flags():
    if config.get("client.mute_audio", True):
        return LEAN_FLAGS
    return tuple(f for f in LEAN_FLAGS if f not in ("--mute-audio", "--disable-audio-output"))


def ensure_muted_shortcut(log=print):
    """Ensure lean CPU/RAM (and optional mute) flags are on an existing bot-mode shortcut.
    Must run in the bot's own process (MSIX AppData redirection)."""
    checks = " ".join(
        f"if ($l.Arguments -notmatch '{f.split('=')[0]}') {{ $l.Arguments = ($l.Arguments + ' {f}').Trim(); $changed = $true }}"
        for f in _active_flags()
    )
    ps = (f"if (-not (Test-Path $env:NW_LNK)) {{ 'missing'; exit 0 }}; "
          f"$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:NW_LNK); $changed = $false; "
          f"{checks}; if ($changed) {{ $l.Save(); 'added' }} else {{ 'present' }}")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
                           env=dict(os.environ, NW_LNK=SHORTCUT), capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if "added" in r.stdout:
            log(f"bot-mode shortcut: lean flags updated (take effect on next client launch)")
    except Exception as e:
        log(f"couldn't set {MUTE} on the shortcut: {e}")


def port_up():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{cdp.PORT}/json/version", timeout=3):
            return True
    except Exception:
        return False


def _live_url(page):
    """The page's document URL as the renderer sees it, or "" when it doesn't answer."""
    try:
        s = cdp.Session(page)
        try:
            u = s.eval("location.href") or ""
            if "/game/ninjaworld/play/" in u:
                _remembered_url[0] = u
            return u
        finally:
            s.close()
    except Exception:
        return ""


LOGIN = "/user/login"
_told_login = [0.0]
_login_retry_after = [0.0]


def _on_target_server(live):
    if not config.server_id():
        return "/game/ninjaworld/play/" in (live or "")
    return SERVER_PATH in (live or "")


def wrong_server():
    """True when the client is signed in on plaync100 but NOT on the configured target server."""
    if not port_up():
        return False
    try:
        pages = [t for t in cdp.targets() if t["type"] == "page"]
    except Exception:
        return False
    if not pages:
        return False
    page = next((t for t in pages if "/game/ninjaworld/play/" in t["url"]), pages[0])
    live = _live_url(page)
    if not live or LOGIN in live or live.startswith(("chrome-error://", "about:", "file://")):
        return False
    return not _on_target_server(live)


def auto_login(log=print):
    """Sign in via plaync100's own /user/login POST endpoint (remember=1) using credentials stored
    outside the repo (~/.ninjaworldbot/login.json). Never logs or returns credentials."""
    if time.time() < _login_retry_after[0]:
        return False
    try:
        with open(CREDS_PATH, encoding="utf-8") as f:
            creds = json.load(f)
        email = creds.get("email") or ""
        password = creds.get("password") or ""
    except (OSError, ValueError):
        return False
    if not email or not password:
        return False
    if not port_up():
        return False
    try:
        pages = [t for t in cdp.targets() if t["type"] == "page"]
    except Exception:
        return False
    page = next((t for t in pages if LOGIN in _live_url(t)), None)
    if not page:
        return False
    _login_retry_after[0] = time.time() + 120
    js = (
        "(async () => {"
        f"  const body = new URLSearchParams({{email: {json.dumps(email)}, password: {json.dumps(password)}, remember: '1'}});"
        "  const r = await fetch('/user/login', {"
        "    method: 'POST',"
        "    credentials: 'same-origin',"
        "    headers: {'Content-Type': 'application/x-www-form-urlencoded'},"
        "    body: body.toString()"
        "  });"
        "  const d = await r.json();"
        "  return {error_code: d.error_code, error_msg: d.error_msg || ''};"
        "})()"
    )
    s = None
    try:
        s = cdp.Session(page)
        resp = s.send("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
        res = (resp.get("result") or {}).get("value") or {}
        if res.get("error_code") == 0:
            log(f"auto-login succeeded: opening {config.server_label()}")
            s.send("Page.navigate", url=_target_url())
            s.close()
            s = None
            time.sleep(15)
            _login_retry_after[0] = 0.0
            return _on_target_server(_live_url(page))
        _login_retry_after[0] = time.time() + 1800
        log(f"auto-login failed: {res}")
        try:
            import notify
            notify.send("Ninja World bot", f"Auto-login failed ({res}). Please check login.",
                        key="nw-autologin-fail", every=1800)
        except Exception:
            pass
        return False
    except Exception as e:
        _login_retry_after[0] = time.time() + 1800
        log(f"auto-login failed: {type(e).__name__}: {e}")
        return False
    finally:
        if s is not None:
            try:
                s.close()
            except Exception:
                pass


def _logged_out(live, log):
    """The site's sign-in page (11-19: the session ended and every reopen landed on
    /user/login?referer=.../play/527). Calls auto_login when credentials exist in
    ~/.ninjaworldbot/login.json; otherwise notifies once an hour and waits."""
    if LOGIN not in (live or ""):
        return False
    if time.time() - _told_login[0] > 3600:
        _told_login[0] = time.time()
        log("logged out of plaync100")
        try:
            import notify
            notify.send("Ninja World bot", "Logged out of Ninja World. Attempting auto-login if configured.",
                        key="nw-logged-out", every=3600)
        except Exception:
            pass
    return True


def logged_out(log=print):
    """True while the client's page is the site's sign-in page (see _logged_out)."""
    if not port_up():
        return False
    try:
        pages = [t for t in cdp.targets() if t["type"] == "page"]
    except Exception:
        return False
    return any(_logged_out(_live_url(t), log) for t in pages[:2])


_restarted = [0.0]


def ensure_running(log=print):
    """True once the client is up with the game page open. Relaunches/navigates as needed.

    The target keeps the game URL even when the document itself is Chromium's error page
    (chrome-error://chromewebdata/), so the URL in `cdp.targets()` is not proof that the game is
    there. On 10-24 21:43 the page failed to load, `game.frame()` then returned None for every
    shot and the bot crash-looped for eleven hours while this function said "all fine". The live
    document is checked now, and an error page is navigated again.
    """
    if not port_up():
        log("client not running: relaunching it in bot mode")
        subprocess.Popen(["explorer.exe", SHORTCUT])
        end = time.time() + 90
        while time.time() < end and not port_up():
            time.sleep(3)
        if not port_up():
            log("client didn't come up")
            return False
        time.sleep(5)
    pages = [t for t in cdp.targets() if t["type"] == "page"]
    if not pages:
        # the client runs but has no window (12-10 19:2x: its frozen renderer was ended and the window
        # went with it; every lap then failed "Game page not found"): end it and start it again
        if _restarted[0] and time.time() - _restarted[0] < 300:
            return False
        _restarted[0] = time.time()
        log("the client has no window: restarting it")
        subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'plaync100' } | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(5)
        return ensure_running(log)
    page = next((t for t in pages if "/game/ninjaworld/play/" in t["url"]), pages[0])
    for attempt in (1, 2):
        live = _live_url(page)
        if _on_target_server(live):
            return True
        if _logged_out(live, log):
            if auto_login(log):
                return _on_target_server(_live_url(page))
            return False
        log(f"client page is not the game ({live[:70] or 'no reply'}): opening {config.server_label()}")
        try:
            s = cdp.Session(page)
            s.send("Page.navigate", url=_target_url())
            s.close()
        except Exception as e:
            log(f"navigate failed: {e}")
            return False
        time.sleep(15 if attempt == 1 else 20)
    return _on_target_server(_live_url(page))


def reopen_game(log=print):
    """Navigate the client's page to the game again, whatever its URL claims. For a page that has
    no game frame (an error page, a half-loaded or disconnected page): 10-24 21:42 - 10-25 09:0x the
    bot failed every lap for eleven hours on such a page while the URL still read as the game."""
    if not port_up():
        return ensure_running(log)
    pages = [t for t in cdp.targets() if t["type"] == "page"]
    if not pages:
        return False
    page = next((t for t in pages if "/game/ninjaworld/play/" in t["url"]), pages[0])
    if _logged_out(_live_url(page), log):
        if auto_login(log):
            return True
        return False
    log(f"no game frame in the page: opening {config.server_label()} again")
    try:
        import state                # keep what the page held before it's replaced
        state.sync()
    except Exception:
        pass
    try:
        s = cdp.Session(page)
        s.send("Page.navigate", url=_target_url())
        s.close()
    except Exception as e:
        log(f"navigate failed: {e}")
        if "timed out" not in str(e).lower():
            return False
        # The browser answers but the page doesn't: its renderer froze (12-10 19:05, after the laptop
        # slept 3 min: every navigate timed out for 12+ min until the renderer was ended by hand).
        # End the game's renderer and Flash plugin; the next navigate starts fresh ones.
        killed = kill_page_processes()
        log(f"the page's renderer didn't answer: ended {killed or 'nothing'}; navigating again")
        time.sleep(3)
        try:
            pages = [t for t in cdp.targets() if t["type"] == "page"]
            s = cdp.Session(next((t for t in pages if "/game/ninjaworld/play/" in t["url"]), pages[0]))
            s.send("Page.navigate", url=_target_url())
            s.close()
        except Exception as e2:
            log(f"navigate failed again: {e2}")
            return False
    time.sleep(15)
    return True


def kill_page_processes():
    """End the client's renderer and Flash (ppapi) processes, never the browser itself: the game page
    then needs a navigate, which starts new ones. Returns the ended process types."""
    out = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'plaync100' -and "
                          "$_.CommandLine -match '--type=(renderer|ppapi)' } | ForEach-Object { "
                          "$t = if ($_.CommandLine -match '--type=(renderer|ppapi)') { $matches[1] }; "
                          "Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $t }"],
                         capture_output=True, text=True, timeout=60,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return ", ".join(sorted(set(out.stdout.split())))


def restart_client(log=print, navigate=False):
    """Cleanly stop all www.plaync100.net.exe processes and relaunch un-elevated via Explorer.
    When `navigate=False`, caller attaches FpsBoost first before navigating to _target_url()."""
    try:
        import state
        state.sync()
    except Exception:
        pass
    ensure_muted_shortcut(log)
    log("restarting game client (clean Electron/GPU recycle)")
    subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'www.plaync100.net.exe' } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                   capture_output=True, text=True, timeout=60,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    end = time.time() + 15
    while time.time() < end and port_up():
        time.sleep(0.5)
    time.sleep(2.0)
    subprocess.Popen(["explorer.exe", SHORTCUT])
    end = time.time() + 90
    while time.time() < end and not port_up():
        time.sleep(2.0)
    if not port_up():
        log("client didn't come up after restart")
        return False
    time.sleep(3.0)
    if navigate:
        return ensure_running(log)
    return True
