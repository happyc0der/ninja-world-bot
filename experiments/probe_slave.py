"""Map Master/Slave catching, 2026-10-21: open the empty slot's Catch list (Defeated tab) and its
Stealer tab, screenshots only. Never presses a player's button, Release, Press or Buy."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "probe")


def dump(bot, label, box=(250, 100, 1010, 560)):
    img = bot.shot()
    img.save(os.path.join(OUT, f"{label}.png"))
    print(f"--- {label}", flush=True)
    for text, (x1, y1, x2, y2) in ocr.groups(img, box):
        print(f"  ({x1:.0f},{y1:.0f})-({x2:.0f},{y2:.0f}) {text}", flush=True)
    return img


b = B.Bot()
ui.to_town(b)
print("open:", ui.open_function(b, "Master Slave"), flush=True)
time.sleep(3)
img = dump(b, "s1-masterslave")
hit = ui.find_text(img, (300, 430, 720, 470), "Catch")
print("catch:", hit, flush=True)
if hit:
    b.g.click(*hit)
    time.sleep(2.5)
    img = dump(b, "s2-defeated")
    tab = ui.find_text(img, (440, 120, 560, 150), "Stealer")
    print("stealer tab:", tab, flush=True)
    b.g.click(*(tab or (506, 138)))
    time.sleep(2.5)
    dump(b, "s3-stealer")
ui.to_town(b)
print("done", flush=True)
