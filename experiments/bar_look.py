"""Look only: open the Bar (janken.open_bar), save it and its text, then page the tavern with the
right arrow (if one is found by OCR position) saving each page. Presses no janken/WIN/Auto button.
Usage: bar_look.py OUTDIR [RIGHT_X RIGHT_Y]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, ocr  # noqa
import game
from modules import janken
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
game._take_lock(wait=2400)
b = B.Bot()
print("bar:", janken.open_bar(b))
img = b.shot(); img.save(os.path.join(out, "bar0.png"))
for t, box in ocr.groups(img, (0, 0, 1259, 650)):
    print(repr(t), [int(v) for v in box])
if len(sys.argv) > 3:
    right = (int(sys.argv[2]), int(sys.argv[3]))
    for i in range(1, 6):
        b.g.click(*right); time.sleep(1.5)
        img = b.shot(); img.save(os.path.join(out, f"bar{i}.png"))
        print("page", i, [t for t, _ in ocr.groups(img, (200, 80, 1100, 600))])
ui.to_town(b)
