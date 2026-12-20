"""Map Ninja World War, 2026-10-22 (registration closed: Register is greyed out).
Read only: opens the window, dumps it, prints where Register is and how grey it looks, then back
to town. Clicks nothing in the window. Screens + OCR go to logs/probe/."""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ui  # noqa: E402
from experiments import probekit  # noqa: E402
from modules import worldwar  # noqa: E402

b = B.Bot()
probekit.watchdog(150)
print("period now:", worldwar._period(), flush=True)
print("town:", probekit.town(b), flush=True)
print("open:", worldwar._open(b), flush=True)
img = probekit.dump(b, "w0-worldwar")
for word in ("Mass Audition", "Register", "Enter", "Shop"):
    hit = ui.find_text(img, worldwar.WINDOW_BOX, word)
    grey = None
    if hit:
        x, y = int(hit[0]), int(hit[1])
        a = np.asarray(img.convert("RGB").crop((x - 30, y - 10, x + 30, y + 10))).astype(int)
        grey = round(float(((a.max(2) - a.min(2)) <= 8).mean()), 2)
    print(f"{word}: {hit} grey share {grey}", flush=True)
print("town:", probekit.town(b), flush=True)
print("done", flush=True)
