"""Map a Mount Myoboku stage, 2026-10-21: open Mount Myoboku, click Wood Fairyland's
"Enter Challenge" (navigation), capture the stage view and hover its buttons. Never presses
Challenge / a fight / gold. Watchdog 4 min (started once the game lock is held)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402
from experiments import probekit as P  # noqa: E402
from experiments.probe_senjutsu import open_myoboku  # noqa: E402

b = B.Bot()                                            # waits for the bot's lock
P.watchdog(240)
if not P.town(b):
    sys.exit("not in town: left alone")
print("open:", open_myoboku(b), flush=True)
time.sleep(4)
b.g.move(1150, 630)
img = b.shot()
hit = ui.find_text(img, (600, 400, 760, 450), "Enter Challenge", exact=False) or (690, 430)
print("enter:", hit, flush=True)
b.g.click(*hit)
time.sleep(3)
b.g.move(1150, 630)
img = P.dump(b, "s1-stage")
for t, (x1, y1, x2, y2) in ocr.groups(img, (250, 80, 1010, 600)):
    if any(w in t.lower() for w in ("challenge", "times", "left", "sweep", "reward")):
        b.g.move((x1 + x2) / 2, (y1 + y2) / 2)
        time.sleep(1.2)
        P.dump(b, f"s2-hover-{int(x1)}-{int(y1)}", (150, 60, 1100, 620))
P.town(b)
print("done", flush=True)
