"""Yggdrasil's Doll adventure, views only: open Yggdrasil (idle), click the doll picture (it
only asks the server for the adventure state: CS_RISK_TOY_GET_USER_INFO), read the panel that
opens, hover the mode tiles for their tips, then close it and leave through Main Scene.
Never: Begin / Begin adventure, a doll, Sure, Rain, Water, Buy."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
from modules import yggdrasil as Y  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/ygg"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()


def look(tag):
    b.g.move(1250, 645); time.sleep(0.8)
    img = b.shot(); img.save(f"{OUT}/doll_{tag}.png")
    g = [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (0, 40, 1259, 650))]
    print("==", tag, g, flush=True)
    return img, g


print("open", ui.open_function(b, "Yggdrasil"), flush=True)
for _ in range(10):                       # the first open after a restart loads the scene's art
    time.sleep(2)
    kind, g, img = Y.look(b)
    if kind:
        break
print("scene", kind, flush=True)
if kind != "idle":
    print("not idle: leaving", Y.leave(b, Y.load(), []), flush=True)
    sys.exit()
b.g.click(1125, 410)                      # the doll picture (GoToMaoXianPanel -> GET_USER_INFO)
time.sleep(3)
img, g = look("panel")
for name, (x, y) in {"tile1": (420, 300), "tile2": (630, 300), "tile3": (840, 300)}.items():
    b.g.move(x, y); time.sleep(1.5)
    h = b.shot(); h.save(f"{OUT}/doll_hover_{name}.png")
    print("== hover", name, [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(h, (0, 40, 1259, 650))][:40], flush=True)
print("ways out", ui.ways_out(b.shot()), flush=True)
print("to_town", ui.to_town(b), flush=True)
look("after")
