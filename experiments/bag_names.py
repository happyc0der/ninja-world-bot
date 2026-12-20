"""Hover every bag slot (moving hover makes Flash show the tooltip) and OCR the item names."""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

SLOTS = [(412 + 60 * c, 158 + 60 * r) for r in range(6) for c in range(6)]
LABELS = ("Use Level", "Description", "Sale Price", "Level", "Quality")


def tip_name(img, x, y):
    for text, _ in ocr.lines(img, (x + 10, max(0, y - 220), min(1259, x + 330), min(650, y + 220))):
        t = text.strip()
        if t.endswith(":") and not t.startswith(LABELS) and len(t) > 3:
            return t[:-1].strip()
    return None


def hover(b, x, y):
    for dx in range(0, 12, 3):
        b.g.move(x - 6 + dx, y - 3 + dx // 2)
        time.sleep(0.12)
    time.sleep(0.9)


b = B.Bot()
ui.to_town(b)
ui.open_icon(b, "bag")
time.sleep(1.5)
names = {}
for page in (1, 2):
    if page == 2:
        b.g.move(900, 600)
        b.g.click(537, 529)
        time.sleep(1.2)
    for i, (x, y) in enumerate(SLOTS):
        hover(b, x, y)
        img = b.shot()
        names[f"{page}-{i}"] = tip_name(img, x, y) or ocr.read(img, (x + 10, max(0, y - 220), min(1259, x + 330), min(650, y + 220)))[:80]
        print(page, i, names[f"{page}-{i}"], flush=True)
json.dump(names, open("shots/map/bagtask/bag_names.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
b.g.move(900, 600)
ui.to_town(b)
