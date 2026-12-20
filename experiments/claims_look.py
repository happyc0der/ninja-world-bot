"""Look-only (2026-10-26): the Forbidden Jutsu Lab island and Six Paths Arcanum with today's claims
waiting: screenshots + OCR of their claim buttons. Presses nothing."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui
from modules import jutsulab, sixpaths

b = B.Bot()
print("lab", jutsulab._open(b), flush=True)
img = b.shot(); img.save("shots/lab-claim.png")
for box in (jutsulab.MATERIALS_BOX, jutsulab.JUTSU_BOX, (650, 510, 960, 560)):
    print(box, [(t, [round(v) for v in bb]) for t, bb in ocr.groups(img, box)], repr(ocr.read(img, box)), flush=True)
ui.to_town(b)
print("sixpaths", sixpaths._open(b), flush=True)
img = b.shot(); img.save("shots/sixpaths-claim.png")
for box in (sixpaths.CLAIM, (740, 460, 930, 530)):
    print(box, [(t, [round(v) for v in bb]) for t, bb in ocr.groups(img, box)], repr(ocr.read(img, box)), flush=True)
ui.to_town(b)
