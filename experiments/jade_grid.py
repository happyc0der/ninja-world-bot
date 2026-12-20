"""Jade window, views only: read the bag-jade grid page by page (jades.read_grid) and print it
with each page counter read."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui, statehook  # noqa
from modules import jades
game._take_lock(wait=1800)
b = B.Bot()
print("open", jades.open_window(b), flush=True)
print("page", jades._page(b), repr(ocr.read(b.shot(), jades.PAGE_TEXT)), flush=True)
b.shot().save("shots/map/jade/grid-p1.png")
g = jades.read_grid(b)
names = statehook.items()
print(len(g), [names.get(t, {}).get("name") if t else None for t in g], flush=True)
print("page now", jades._page(b), repr(ocr.read(b.shot(), jades.PAGE_TEXT)), flush=True)
b.shot().save("shots/map/jade/grid-last.png")
print("town", ui.to_town(b), flush=True)
