"""Treasure Map -> Treasure Hunt (Select Map), views only: how the Start / refresh labels OCR.
Clicks only the Treasure Map icon, the Treasure Hunt button and Return."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
from modules import treasurehunt as T  # noqa
game._take_lock(wait=1800)
b = B.Bot()
print("open", ui.open_icon(b, "treasure_map"), flush=True)
time.sleep(3)
b.g.click(*T.HUNT_BTN)
time.sleep(2.5)
b.g.move(1250, 645); time.sleep(0.5)
img = b.shot()
os.makedirs("shots/map/treasure", exist_ok=True)
img.save("shots/map/treasure/select_map.png")
print("title", repr(ocr.read(img, (540, 82, 720, 108))), flush=True)
print("refresh", repr(ocr.read(img, T.REFRESH_BOX)), flush=True)
for box in [(860, 500, 990, 545), (840, 490, 1010, 555), (880, 505, 965, 535)]:
    print("start box", box, [repr(ocr.read(img, box, scale=s)) for s in (2, 3, 4, 5)], ui.find_text(img, box, "Start"), flush=True)
print("full", [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (300, 60, 1000, 600))
               if "start" in t.lower() or "refresh" in t.lower() or "map" in t.lower()], flush=True)
print("to_town", ui.to_town(b), flush=True)
