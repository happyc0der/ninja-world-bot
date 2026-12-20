"""Forbidden Jutsu Lab look (2026-10-25): open, screenshot the island, open the Blood line, screenshot
and OCR it. No Fight / research / claim press."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui
from modules import jutsulab

b = B.Bot()
print("open", jutsulab._open(b), flush=True)
img = b.shot(); img.save("shots/lab-island2.png")
b.g.click(491, 245)
time.sleep(2.5)
img = b.shot(); img.save("shots/lab-blood2.png")
print([g for g, _ in ocr.groups(img, (320, 100, 980, 560))], flush=True)
ui.to_town(b)
