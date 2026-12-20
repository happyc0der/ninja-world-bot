"""Save game frames (no clicks) while a fight result panel with a Confirm countdown is showing:
python experiments/tour_watch.py <seconds> (2026-10-25, Tournament FAILURE panel)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B
import ocr

b = B.Bot(lock=False)
end, n = time.time() + float(sys.argv[1]), 0
while time.time() < end and n < 3:
    try:
        img = b.shot()
    except TypeError:
        time.sleep(2)
        continue
    words = " ".join(t for t, _ in ocr.groups(img, (380, 160, 880, 560))).lower()
    if "confirm" in words:
        n += 1
        img.save(f"shots/tour-result{n}.png")
        print("saved", n, words[:120], flush=True)
        time.sleep(2)
    time.sleep(1)
print("done", flush=True)
