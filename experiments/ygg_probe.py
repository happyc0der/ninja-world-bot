"""Yggdrasil, views only: open it from the Functions panel, read every text, then leave.
Clicks nothing inside the scene except its close button (via ui.to_town)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/ygg"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("opened", ui.open_function(b, "Yggdrasil"), flush=True)
time.sleep(3)
b.g.move(1250, 645); time.sleep(1)
img = b.shot(); img.save(f"{OUT}/ygg_open.png")
print("== text", [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (0, 40, 1259, 650))], flush=True)
print("ways out", ui.ways_out(img), flush=True)
print("to_town", ui.to_town(b), flush=True)
b.shot().save(f"{OUT}/ygg_after.png")
