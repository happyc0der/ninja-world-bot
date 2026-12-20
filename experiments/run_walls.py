"""Live test, 2026-10-22: run modules/ninjatraining and modules/myoboku once each under a
15-minute watchdog (both fight once: a weekly Ninja Training attempt and a free Myoboku stage)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
from experiments import probekit  # noqa: E402
from modules import myoboku, ninjatraining  # noqa: E402

for attempt in range(4):                               # after midnight the bot holds the lock for long
    try:
        b = B.Bot()                                      # waits up to 10 min for the game lock
        break
    except RuntimeError as e:
        print("lock:", e, flush=True)
else:
    sys.exit("never got the game lock")
probekit.watchdog(900)
for m in (ninjatraining, myoboku):
    t0 = time.time()
    print(m.NAME, "->", m.run(b), f"({time.time() - t0:.0f} s)", flush=True)
