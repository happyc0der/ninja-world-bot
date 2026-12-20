"""Accessory window, views only: click each ninja row, scroll the list up, print the level
lines OCR reads (for accessories.select)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
from modules import accessories as acc
game._take_lock(wait=1800)
b = B.Bot()
print("open", acc.open_window(b), flush=True)
for i in range(5):
    if not acc._window_up(b):
        print("window gone", flush=True); break
    y = round(acc.HERO_Y0 + acc.HERO_DY * i)
    b.g.click(acc.HERO_X, y); time.sleep(1.0)
    acc._scroll(b, down=False)
    img = b.shot()
    print(i, "name", repr(ocr.read(img, (acc.HERO_X - 55, y - 13, acc.HERO_X + 55, y + 13))), "levels", acc._levels(b),
          [t for t, _ in ocr.groups(img, acc.LEVEL_TEXTS)], flush=True)
print("town", ui.to_town(b), flush=True)
