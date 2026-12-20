import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, bagread  # noqa
b = B.Bot(); ui.to_town(b); ui.open_icon(b, "summon"); time.sleep(2)
for name, (x, y) in {"boost": (577, 535), "bulk": (650, 535), "adv": (730, 535)}.items():
    b.g.move(900, 300); time.sleep(0.4)
    before = b.shot()
    bagread.hover(b, x, y)
    after = b.shot(); after.save(f"shots/map/summon-tip-{name}.png")
    box = bagread.tooltip_box(before, after, x, y)
    print(name, box, ocr.read(after, box) if box else ocr.read(after, (x - 200, y - 200, x + 250, y + 40)))
ui.to_town(b)
