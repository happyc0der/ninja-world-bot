"""Why does losttower say "Ghostdom not found" (10-25 11:18, Battle Points past its 635,263 wait)?
Open Lost Tower, save the map, click Ghostdom's picture as _open_tower() does, save what opens and
print its OCR. Nothing else is pressed (no Explore / Challenge); back to town at the end. 2026-10-25.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui
from modules import losttower as L

b = B.Bot()
print("town:", ui.to_town(b), flush=True)
print("open:", ui.open_function(b, "Lost Tower"), flush=True)
time.sleep(3)
img = b.shot()
img.save("shots/ghostdom-map.png")
print("map:", [t for t, _ in ocr.groups(img, (250, 60, 1010, 600))], flush=True)
tower = next(t for t in L.TOWERS if t[1] == "Ghostdom")
b.g.click(*tower[2])
time.sleep(3)
img = b.shot()
img.save("shots/ghostdom-click.png")
print("title box:", repr(ocr.read(img, L.TITLE_BOX)), flush=True)
print("after click:", [(t, tuple(round(v) for v in bx)) for t, bx in ocr.groups(img, (250, 30, 1010, 600))], flush=True)
ui.to_town(b)
print("done", flush=True)
