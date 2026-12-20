"""Look only: Check In window, each of its tabs saved with its text; presses no claim/sign button.
Usage: checkin_look.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr  # noqa
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
b = B.Bot()
ui.to_town(b)
print("open:", ui.open_icon(b, "checkin")); time.sleep(2)
for name, tab in (("daily", (282, 120)), ("redeem", (388, 120)), ("cumulative", (492, 119))):
    b.g.click(*tab); time.sleep(2)
    img = b.shot(); img.save(os.path.join(out, f"checkin_{name}.png"))
    print(name, [t for t, _ in ocr.groups(img, (200, 60, 1060, 600))][:40])
ui.to_town(b)
