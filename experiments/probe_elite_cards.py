"""Map the Elite Match rival cards, 2026-10-22 (needs a match on, 12:00-22:00 US Eastern).
Hover only: opens Elite Match, hovers each portrait in the right column, saves the screen and
OCR of the card, prints what modules/elite.py reads from it. Clicks nothing but the Functions
panel and the way back to town. Screens + OCR go to logs/probe/."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ui  # noqa: E402
from experiments import probekit  # noqa: E402
from modules import elite  # noqa: E402

b = probekit.take(60)                                   # yields to Keshav's clicks
probekit.watchdog(240)
if not probekit.town(b):
    sys.exit("not in town (a fight or window is up): no probe")
print("open:", ui.open_function(b, "Elite Match"), flush=True)
time.sleep(2.5)
img = probekit.dump(b, "e0-match")
print("challenge button:", ui.find_text(img, elite.CHALLENGE_BOX, "Challenge"), flush=True)
print("our power:", elite._num(img, elite.POWER_BOX), "left:", elite._num(img, elite.LEFT_BOX), flush=True)
print("KO:", [bool(elite._ko(img, 75 + 83 * i)) for i in range(6)], flush=True)
for f, y in enumerate(elite.FLOOR_PROBE):
    print(f"floor probe {f} (y={y}):", elite._card(b, y), flush=True)
for i in range(6):
    y = 75 + 83 * i
    b.g.move(*elite.PARK)
    time.sleep(0.2)
    b.g.move(elite.RIVAL_X, y)
    time.sleep(0.8)
    probekit.dump(b, f"e1-card{i}", elite.CARD_BOX)
    print(f"slot {i} (y={y}):", elite._card(b, y), flush=True)
b.g.move(*elite.PARK)
seen = {}
print("choice:", elite._choose(b, img, seen), flush=True)
print("town:", probekit.town(b), flush=True)
print("done", flush=True)
