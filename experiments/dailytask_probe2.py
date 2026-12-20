import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, bagread  # noqa
from modules import dailytask as D  # noqa
b = B.Bot()
print("open", D._open(b))
for i, (cx, cy) in enumerate(D.CARDS):
    img, d = D._select(b, cx, cy)
    print(i, d["name"], d["points"], "| desc:", ocr.read(img, (300, 435, 600, 520))[:120], "| rewards:", ocr.read(img, (308, 389, 545, 412)))
# hover Refresh for its tooltip
b.g.move(900, 600); time.sleep(0.4); before = b.shot()
bagread.hover(b, 646, 320); after = b.shot(); after.save("shots/map/dt_refresh_tip.png")
box = bagread.tooltip_box(before, after, 646, 320)
print("refresh tooltip:", box, ocr.read(after, box) if box else ocr.read(after, (560, 220, 900, 320)))
# target slots
for j, (tx, ty) in enumerate(D.TARGETS):
    b.g.move(900, 600); time.sleep(0.3); before = b.shot()
    bagread.hover(b, tx, ty); after = b.shot()
    box = bagread.tooltip_box(before, after, tx, ty)
    print("target", j, ocr.read(after, box) if box else None)
ui.to_town(b)
