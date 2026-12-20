"""Ninja Stars: open, click each formation card, print the name-box OCR (look-only, 2026-10-25)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui
from modules import ninjastars as N

b = B.Bot()
print("open", N._open(b), flush=True)
for i, (x, y) in enumerate(N.CARDS):
    b.g.click(980, 450)          # empty background: closes an open name panel
    time.sleep(0.8)
    b.g.click(x, y)
    time.sleep(1.2)
    img = b.shot()
    if i == 1:
        img.save("shots/stars-card1.png")
    print(i, repr(ocr.read(img, N.NAME_BOX)), [g for g, _ in ocr.groups(img, (90, 130, 400, 200))], flush=True)
ui.to_town(b)
