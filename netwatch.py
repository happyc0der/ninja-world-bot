"""Internet loss and laptop sleep / shutdown (Keshav 10-25: "sometimes i lose internet or my laptop
is off so we need a fix for that").

Before this, a dropped connection showed the client's "Sorry, you disconnected... Please click Ok
to refresh the page." box, every module then failed to find its window, and only the loop's error
escalation (a game reopen at 3/9/15/21 failed laps, a fresh process at 30) got it back - and while
the internet was still down it spun through those reopens for nothing.

bot.py now calls check() at the top of every lap:
- **No internet** (neither the game's web host nor two public DNS servers accept a TCP connection
  within 3 s): wait, clicking nothing and counting no errors, until it is back; then reopen the
  game. A toast after OFFLINE_NOTIFY minutes.
- **The laptop slept**: a background clock ticks every 10 s, and a jump of more than SLEEP_GAP
  between two ticks means the process was suspended (a lap of modules can take half an hour, so
  laps can't tell). The game socket died with it, so reopen the game.
- **The disconnect box** on screen: reopen the game (the box's Ok does the same page refresh).
And at start-up, startup_gap() reports how long the bot was off (the last line of logs/bot.log),
so a day the laptop was off is visible in the log; the daily modules then run as usual (each one
remembers whether it ran this server day).
"""
import socket
import time

import ocr

HOSTS = (("www.plaync100.net", 443), ("1.1.1.1", 53), ("8.8.8.8", 53))
SLEEP_GAP = 2 * 60            # seconds between two 10-s clock ticks that mean the machine slept
OFFLINE_NOTIFY = 10           # minutes offline before a toast
DIALOG_BOX = (330, 200, 930, 450)

_slept = []                   # minutes of each suspension the clock saw, until check() takes them
_ticker = [None]


def start():
    """Start the sleep clock (once per process)."""
    import threading
    if _ticker[0]:
        return

    def tick():
        last = time.time()
        while True:
            time.sleep(10)
            now = time.time()
            if now - last > SLEEP_GAP:
                _slept.append((now - last) / 60)
            last = now
    _ticker[0] = threading.Thread(target=tick, name="netwatch-clock", daemon=True)
    _ticker[0].start()


def online(timeout=3.0):
    for host, port in HOSTS:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def disconnected(img):
    """The client's own "Sorry, you disconnected... Please click Ok to refresh the page." box."""
    try:
        text = ocr.read(img, DIALOG_BOX).lower()
    except Exception:
        return False
    return "disconnected" in text or ("refresh" in text and "page" in text and "sorry" in text)


def wait_online(log, should_stop=lambda: False):
    """Block until the internet is back; minutes waited (0 if it never dropped)."""
    if online():
        return 0
    t0, told = time.time(), False
    log.warning("internet down: waiting, no clicks until it is back")
    while not online():
        if should_stop():
            break
        mins = (time.time() - t0) / 60
        if mins >= OFFLINE_NOTIFY and not told:
            import notify
            notify.send("Ninja World bot", f"No internet for {mins:.0f} min: the bot is waiting and will "
                        "reconnect the game by itself.", key="offline", every=3600)
            told = True
        time.sleep(30)
    mins = (time.time() - t0) / 60
    log.info("internet back after %.1f min", mins)
    return mins


SHORT_BLIP_MIN = 1.0      # internet drops shorter than this keep the game unless it shows it lost the server


def check(bot, log, should_stop=lambda: False):
    """Once per lap. Returns why the game needs reopening ('' when it doesn't)."""
    why = []
    if _slept:
        mins = sum(_slept)
        del _slept[:]
        why.append(f"the laptop slept for {mins:.0f} min")
    mins = wait_online(log, should_stop)
    if mins and mins < SHORT_BLIP_MIN and not why:
        # a short blip (12-03: 0.7, 0.2 and 0.2 min, each followed by a full reopen of 35 s - 2.5 min,
        # and one reopened the page under a running module): the game's connection usually lives
        # through it, and when it doesn't the client puts up its own disconnect box. Reopen only then.
        time.sleep(8)
        try:
            dead = bot.g.frame() is None or disconnected(bot.shot())
        except Exception:
            dead = True
        if dead:
            why.append(f"the internet was down for {mins:.1f} min and the game lost its connection")
        else:
            log.info("the internet was down for %.1f min; the game stayed connected: not reopened", mins)
    elif mins:
        why.append(f"the internet was down for {mins:.1f} min")
    if not why:
        try:
            import statehook
            tap = statehook._get_tap()
            if tap is not None:
                last_ms = tap.eval("(() => { const w = window.__nwlast || {}; let m = 0; for (const k in w) { if (w[k] && w[k][1] > m) m = w[k][1]; } return m; })()") or 0
                if last_ms and time.time() - last_ms / 1000 < 60:
                    return ""
        except Exception:
            pass
        try:
            if disconnected(bot.shot()):
                why.append("the client's disconnect box is up")
        except Exception:
            pass
    return "; ".join(why)


def startup_gap(log_path):
    """Minutes since the last line of the previous bot.log run, or None."""
    import datetime as dt
    import os
    try:
        with open(log_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 4096))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for ln in reversed(lines):
        try:
            t = dt.datetime.strptime(ln[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        return (dt.datetime.now() - t).total_seconds() / 60
    return None
