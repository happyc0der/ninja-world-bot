"""Map the event entry points at 150% scale, 2026-10-22: the town's event row labels and the
More Events panel labels (OCR). Clicks only the More Events icon and the way back to town.
Yields to Keshav's clicks (yield_to_user)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ui  # noqa: E402
import vision  # noqa: E402
from experiments import probekit  # noqa: E402

b = probekit.take(60)
probekit.watchdog(120)
print("town:", probekit.town(b), flush=True)
b.g.move(640, 520)
time.sleep(0.5)
probekit.dump(b, "ev0-town-row", (330, 0, 1259, 240))
img = b.shot()
pos = ui.find_icon(img, "more_events")
print("more_events icon:", pos, "panel tpl now:", vision.find(img, "events_panel", 0.85), flush=True)
if pos:
    b.g.click(*pos)
    time.sleep(2)
    b.g.move(640, 600)
    img = probekit.dump(b, "ev1-more-events", (150, 40, 1259, 560))
    print("panel tpl:", vision.find(img, "events_panel", 0.85), flush=True)
print("town:", probekit.town(b), flush=True)
