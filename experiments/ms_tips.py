import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, bagread  # noqa
b = B.Bot()
if "slave" not in ocr.read(b.shot(), (510, 85, 750, 118)).lower():
    ui.open_function(b, "Master Slave"); time.sleep(3)
for name, (x, y) in {"extract": (308, 438), "press": (382, 438), "draining": (309, 466), "portrait": (345, 262),
                     "catch": (504, 451), "rescue": (907, 168), "exp": (372, 409)}.items():
    b.g.move(1100, 590); time.sleep(0.4); before = b.shot()
    bagread.hover(b, x, y); after = b.shot()
    box = bagread.tooltip_box(before, after, x, y)
    print(name, "->", ocr.read(after, box) if box else None, flush=True)
