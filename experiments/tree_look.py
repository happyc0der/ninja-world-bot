"""Treasure Tree tab look-only (2026-10-25): open it, save the screen, OCR the inject area. No presses."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui
from modules import treasuretree as T

b = B.Bot()
print("open", T._open(b), flush=True)
img = b.shot(); img.save("shots/tree-tab.png")
for box in (T.INJECT_BOX, (380, 415, 640, 485), (412, 460, 610, 480)):
    print(box, [(t, [round(v) for v in bb]) for t, bb in ocr.groups(img, box)], flush=True)
ui.to_town(b)
