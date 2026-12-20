"""Check, 2026-10-22: the Mount Myoboku stage strip closes with its red X, after which the
window closes normally (a to_town with the strip open clicked the window's X 8 times and
reloaded the page). Navigation only: no stage portrait, no training is clicked. Then runs the
module's Senjutsu step, which only reads Times Left (0/5 while locked)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402
from experiments import probekit  # noqa: E402
from modules import myoboku as M  # noqa: E402

for attempt in range(4):
    try:
        b = B.Bot()
        break
    except RuntimeError as e:
        print("lock:", e, flush=True)
else:
    sys.exit("never got the game lock")
probekit.watchdog(240)
print("town:", probekit.town(b), flush=True)
print("open:", M._open(b), flush=True)
enter = ui.find_text(b.shot(), M.MAP_BOX, "Enter Chall", exact=False)
print("enter:", enter, flush=True)
b.g.click(*enter)
time.sleep(3)
b.g.move(1150, 630)
print("strip:", ocr.read(b.shot(), M.STAGE_NAME), flush=True)
M._close_strip(b)
b.g.move(1150, 630)
img = probekit.dump(b, "ms1-after-strip-x", (300, 90, 960, 550))
print("strip after X:", repr(ocr.read(img, M.STAGE_NAME)), "window open:", M._is_open(img), flush=True)
print("town (no reload):", probekit.town(b), flush=True)
print("open again:", M._open(b), flush=True)
log = []
M._train(b, log)
print("train:", log, flush=True)
print("town:", probekit.town(b), flush=True)
