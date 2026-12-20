"""Jade window, views only: click each ninja row on the left and read the name label above the
sockets (for jades.select_hero)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
from modules import jades
game._take_lock(wait=600)
b = B.Bot()
print("open", jades.open_window(b), flush=True)
for i in range(9):
    if not jades._jade_up(b):
        print("window gone", flush=True)
        break
    b.g.click(jades.HERO_X, jades.HERO_Y0 + jades.HERO_DY * i)
    time.sleep(1.0)
    img = b.shot()
    img.save(f"shots/map/jade/hero{i}.png")
    print(i, [(box, repr(ocr.read(img, box))) for box in ((630, 176, 724, 198), (630, 174, 760, 200), (625, 172, 800, 202))], flush=True)
print("town", ui.to_town(b), flush=True)
