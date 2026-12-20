"""Map Ninja Training (Weekboss / ChallengeCamp), 2026-10-21: open it and capture the stage view
and each tab. Look only: never presses Fight, Add (gold) or Get. Watchdog 4 min."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ui  # noqa: E402
from experiments import probekit as P  # noqa: E402

b = B.Bot()                                            # waits for the bot's lock
P.watchdog(240)
if not P.town(b):
    sys.exit("not in town: left alone")
print("open:", ui.open_function(b, "Ninja Training"), flush=True)
time.sleep(4)
b.g.move(1150, 630)
P.dump(b, "n1-ninjatraining")
P.town(b)
print("done", flush=True)
