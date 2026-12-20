"""Realms, views only: open it and save/read the current page; leave."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
b = B.Bot()
print("open", ui.open_icon(b, "realm", "title_realms"), flush=True)
time.sleep(2)
b.g.move(1250, 645); time.sleep(0.8)
img = b.shot(); img.save("shots/map/realm/look.png")
print([(t, round((x[0] + x[2]) / 2), round((x[1] + x[3]) / 2)) for t, x in ocr.groups(img, (0, 40, 1259, 640))
       if 230 < (x[0] + x[2]) / 2 < 1050 and 100 < (x[1] + x[3]) / 2 < 580], flush=True)
print("vitality", ocr.read(img, (100, 82, 260, 102)), flush=True)
print("to_town", ui.to_town(b), flush=True)
