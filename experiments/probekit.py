"""Shared bits for live probes (2026-10-21, after a stuck probe held the game lock for minutes):
a hard watchdog, a bounded back-to-town that never reloads the page, and a screen + OCR dump."""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "probe")
os.makedirs(OUT, exist_ok=True)


def watchdog(seconds):
    """Kill this process (and so release the game lock) after `seconds`, whatever it's doing.
    `timeout` in the shell only kills uv, not its python child."""
    def die():
        print(f"watchdog: {seconds} s up, exiting", flush=True)
        os._exit(3)
    t = threading.Timer(seconds, die)
    t.daemon = True
    t.start()


def wait_away(seconds=60, limit=3600):
    """Block until Keshav hasn't clicked in the game for `seconds` (watching for at least that
    long first: the click watcher only sees clicks after it starts). False after `limit`."""
    import safety
    safety.since_game_click()                      # starts the watcher
    t0 = time.time()
    while time.time() - t0 < limit:
        if time.time() - t0 >= seconds and safety.since_game_click() >= seconds:
            return True
        time.sleep(2)
    return False


def take(seconds=60):
    """The game lock once Keshav is away, with the bot's yield-to-clicks behaviour on."""
    import bot as B
    for _ in range(6):
        if not wait_away(seconds):
            sys.exit("Keshav kept playing: no probe")
        try:
            b = B.Bot()
        except RuntimeError as e:
            print("lock:", e, flush=True)
            continue
        b.g.yield_to_user = True
        return b
    sys.exit("never got the game lock")


def town(bot, tries=8):
    """ui.to_town without its page-reload fallback: gives up (False) instead."""
    ui._last_reload = time.time()
    return ui.to_town(bot, tries=tries)


def dump(bot, label, box=(0, 0, 1259, 650)):
    img = bot.shot()
    img.save(os.path.join(OUT, f"{label}.png"))
    print(f"--- {label}", flush=True)
    for text, (x1, y1, x2, y2) in ocr.groups(img, box):
        print(f"  ({x1:.0f},{y1:.0f})-({x2:.0f},{y2:.0f}) {text}", flush=True)
    return img
