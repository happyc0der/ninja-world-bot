"""Look only: Smash Egg -> Shop (candy shop): save it, hover each item for its tooltip; buys
nothing. Usage: egg_shop_look.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, bagread  # noqa
from modules import freebies as F
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
b = B.Bot()
ui.to_town(b)
print("egg:", F._open(b, "ev_egg_smash", "title_egg_smash", ("smashing eggs", "free egg", "smash egg")))
time.sleep(1)
b.g.click(808, 563); time.sleep(2.5)                  # Shop
img = b.shot(); img.save(os.path.join(out, "shop.png"))
groups = ocr.groups(img, (150, 40, 1259, 640))
print([(t, [int(v) for v in bx]) for t, bx in groups])
ui.to_town(b)
