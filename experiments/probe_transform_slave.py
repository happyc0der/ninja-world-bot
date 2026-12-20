"""Map Transform (Hokage Path -> Daily Course -> "Attack") and Master/Slave Catch, 2026-10-21.
Navigation only: opens windows and takes screenshots; never presses a ninja, Buy, or a player.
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

# 1. Hokage Path -> Daily Course
if ui.open_function(b, "Road to Hokage"):
    time.sleep(1.5)
    b.g.move(1150, 470)
    img = dump(b, "1-hokage")
    tab = ui.find_text(img, (0, 0, 1259, 650), "Daily Course")
    print("daily course tab:", tab, flush=True)
    if tab:
        b.g.click(*tab)
        time.sleep(2)
        img = dump(b, "2-daily-course")
        row = ui.find_text(img, (0, 0, 1259, 650), "Transform", exact=False)
        print("transform row:", row, flush=True)
ui.to_town(b)

# 2. Functions panel labels (is Transform / Classroom an item?)
b.g.move(640, 520)
time.sleep(0.4)
pos = ui.find_icon(b.shot(), "functions")
if pos:
    b.g.click(*pos)
    time.sleep(1.5)
    dump(b, "3-functions", (250, 60, 1100, 420))
ui.to_town(b)

# 3. Master & Slave window, then the empty slot's Catch -> Defeated list
if ui.open_function(b, "Master Slave"):
    time.sleep(3)
    img = dump(b, "4-masterslave")
    hit = ui.find_text(img, (0, 0, 1259, 650), "Catch")
    print("catch:", hit, flush=True)
    if hit:
        b.g.click(*hit)
        time.sleep(2.5)
        dump(b, "5-defeated-list")
ui.to_town(b)
print("done", flush=True)
