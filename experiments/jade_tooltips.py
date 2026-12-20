"""Jade window, views only: open it, select the main character's first piece, hover each
socket and the first grid slots, and print what the tooltips read (for jades.jade_by_name)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui, bagread  # noqa
from modules import jades
game._take_lock(wait=600)
b = B.Bot()
print("open", jades.open_window(b), flush=True)
rows = {}
jades.select_hero(b, "Pajeet", rows)
jades.select_piece(b, {"row": 0})
for i, (x, y) in enumerate(jades.SOCKETS[:6] + jades.GRID[:4]):
    b.g.move(900, 610); time.sleep(0.4)
    before = b.shot()
    bagread.hover(b, x, y)
    after = b.shot()
    box = bagread.tooltip_box(before, after, x, y)
    lines = [t for t, _ in ocr.lines(after, box)] if box else None
    print(i, (x, y), "name:", repr(bagread.item_name(b, x, y)), "box", box, "lines", lines[:4] if lines else None, flush=True)
    after.save(f"shots/map/jade/tip{i}.png")
print("town", ui.to_town(b), flush=True)
