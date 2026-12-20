"""Pass 2: hover every bag slot (tooltip names via OCR); accept the Fortify x2 daily task."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = "shots/map/bagtask"
SLOTS = [(412 + 60 * c, 158 + 60 * r) for r in range(6) for c in range(6)]
b = B.Bot()
ui.to_town(b)
ui.open_icon(b, "bag")
time.sleep(1.5)
names = {}
for page in (1, 2):
    if page == 2:
        b.g.click(537, 529)
        time.sleep(1.2)
    for i, (x, y) in enumerate(SLOTS):
        b.g.move(x, y)
        time.sleep(0.45)
        img = b.shot()
        if i < 2 or (page == 2 and i < 2):
            img.save(f"{OUT}/tip-p{page}-{i}.png")
        names[f"{page}-{i}"] = ocr.read(img, (x + 10, max(0, y - 160), min(1259, x + 330), min(650, y + 200)))
    b.g.move(900, 600)
json.dump(names, open(f"{OUT}/bag_tooltips.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("tooltips saved", len(names))
ui.to_town(b)
ui.open_icon(b, "daily_task")
time.sleep(1.5)
for i, x in enumerate((280, 372, 464, 556, 648)):
    b.g.click(x, 252)
    time.sleep(0.8)
    t = ocr.read(b.shot(), (300, 360, 600, 470))
    if "Fortify" in t and "0/2" in t:
        b.g.click(647, 495)      # Accept
        time.sleep(1.2)
        img = b.shot(); img.save(f"{OUT}/task-accepted.png")
        print("accepted card", i + 1, "->", ocr.read(img, (220, 90, 720, 540)))
        break
img = b.shot(); img.save(f"{OUT}/task-after.png")
b.g.click(250, 132)              # first Target Task slot
time.sleep(0.8)
img = b.shot(); img.save(f"{OUT}/task-target1.png")
print("target slot 1:", ocr.read(img, (220, 90, 720, 540)))
ui.to_town(b)
