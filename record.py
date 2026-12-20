"""Passively record game screenshots (no input is sent).

Saves a JPEG to rec/ whenever the screen changed noticeably since the last
saved frame. Stops after --minutes or when the game page goes away.
"""
import argparse
import os
import time

import numpy as np

from game import Game

ap = argparse.ArgumentParser()
ap.add_argument("--minutes", type=float, default=30)
ap.add_argument("--every", type=float, default=2.0)
a = ap.parse_args()

os.makedirs("rec", exist_ok=True)
g = Game()
last = None
end = time.time() + a.minutes * 60
saved = 0
while time.time() < end:
    try:
        img = g.shot()
    except Exception as e:
        print("capture failed:", type(e).__name__)
        time.sleep(5)
        try:
            g = Game()
        except Exception:
            break
        continue
    small = np.asarray(img.resize((160, 82))).astype(np.int16)
    if last is None or np.abs(small - last).mean() > 6:
        img.save(f"rec/{time.strftime('%H%M%S')}.jpg", quality=85)
        last = small
        saved += 1
    time.sleep(a.every)
print("saved", saved, "frames")
