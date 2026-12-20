"""Map Transform, 2026-10-21: Hokage Path -> Daily Course -> the Transform row's "Attack" jump.
Navigation only: never presses a ninja box, OK or Buy inside the Transform window.
Screens + OCR go to logs/probe/."""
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
print("town:", ui.to_town(b), flush=True)
print("open:", ui.open_function(b, "Hokage"), flush=True)
time.sleep(1.5)
b.g.move(1150, 470)
img = dump(b, "t1-hokage", (150, 40, 1110, 620))
tab = ui.find_text(img, (150, 40, 1110, 620), "Daily Course", exact=False)
print("daily course tab:", tab, flush=True)
if tab:
    b.g.click(*tab)
    time.sleep(2)
    b.g.move(1150, 470)
    img = dump(b, "t2-daily-course", (150, 40, 1110, 620))
    row = ui.find_text(img, (150, 40, 1110, 620), "Transform", exact=False)
    print("transform row:", row, flush=True)
    if row:
        # the row's "Attack" button: the nearest "Attack" on the same line
        att = [(t, (x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in ocr.groups(img, (150, 40, 1110, 620))
               if "attack" in t.lower() and abs((y1 + y2) / 2 - row[1]) < 25]
        print("attack on the row:", att, flush=True)
        if att:
            b.g.click(att[0][1], att[0][2])
            time.sleep(3)
            b.g.move(1150, 600)
            dump(b, "t3-transform-window")
ui.to_town(b)
print("done", flush=True)
