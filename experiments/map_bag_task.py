"""One pass, views only: a bag item's popup and a daily task's details (waits for the bot's lock)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = "shots/map/bagtask"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
ui.to_town(b)
print("bag open:", ui.open_icon(b, "bag"))
time.sleep(1.5)
img = b.shot(); img.save(f"{OUT}/bag.png")
b.g.click(412, 158)            # first item slot
time.sleep(1.0)
img = b.shot(); img.save(f"{OUT}/bag-item1.png")
print("item1:", ocr.read(img, (240, 60, 1000, 600)))
ui.to_town(b)
print("task open:", ui.open_icon(b, "daily_task"))
time.sleep(1.5)
img = b.shot(); img.save(f"{OUT}/task.png")
print("task window:", ocr.read(img, (220, 90, 1020, 540)))
for i, x in enumerate((280, 372, 464, 556, 648)):
    b.g.click(x, 252)
    time.sleep(0.8)
    img = b.shot(); img.save(f"{OUT}/task-{i + 1}.png")
    print(f"task {i + 1}:", ocr.read(img, (240, 360, 700, 520)))
ui.to_town(b)
