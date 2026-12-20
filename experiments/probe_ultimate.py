"""Map Ultimate Challenge, 2026-10-21: open it from the Functions panel and capture the window.
Navigation only: never presses Fight, Add (+), a box or a hero."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "probe")
os.makedirs(OUT, exist_ok=True)


def dump(bot, label, box=(0, 0, 1259, 650)):
    img = bot.shot()
    img.save(os.path.join(OUT, f"{label}.png"))
    print(f"--- {label}", flush=True)
    for text, (x1, y1, x2, y2) in ocr.groups(img, box):
        print(f"  ({x1:.0f},{y1:.0f})-({x2:.0f},{y2:.0f}) {text}", flush=True)
    return img


b = B.Bot()
ui.to_town(b)
print("open:", ui.open_function(b, "Ultimate Challenge"), flush=True)
time.sleep(4)
b.g.move(1150, 600)
dump(b, "u1-ultimate")
ui.to_town(b)
print("done", flush=True)
