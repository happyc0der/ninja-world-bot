"""Lv100: which entries does the Functions panel show now (Forbidden Jutsu Lab, Six Paths Arcanum,
Samsara Land, Jinchuriki Awakening, Gacha)? Open the panel, save it, print every OCR label with its
position; press nothing in it. 2026-10-25."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui

b = B.Bot()
print("town:", ui.to_town(b), flush=True)
b.g.click(571, 38)                       # Functions
time.sleep(2.5)
img = b.shot()
img.save("shots/functions-lv100.png")
for t, (x1, y1, x2, y2) in ocr.groups(img, (250, 60, 1100, 640)):
    print(f"{t!r} at ({(x1 + x2) / 2:.0f}, {(y1 + y2) / 2:.0f})", flush=True)
img2 = b.shot()
ui.to_town(b)
print("done", flush=True)
