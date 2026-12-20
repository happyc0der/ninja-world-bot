"""Map Transform's confirm window, 2026-10-21: open Kakashi's Copy Academy (Hokage Path ->
Daily Course -> Transform -> Attack), click the first ninja card, capture what opens, then back
out WITHOUT pressing OK (the free transformation stays unused)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "probe")


def dump(bot, label, box=(0, 0, 1259, 650)):
    img = bot.shot()
    img.save(os.path.join(OUT, f"{label}.png"))
    print(f"--- {label}", flush=True)
    for text, (x1, y1, x2, y2) in ocr.groups(img, box):
        print(f"  ({x1:.0f},{y1:.0f})-({x2:.0f},{y2:.0f}) {text}", flush=True)
    return img


b = B.Bot()
ui.to_town(b)
ui.open_function(b, "Hokage")
time.sleep(1.5)
b.g.move(1150, 470)
tab = ui.find_text(b.shot(), (150, 40, 1110, 620), "Daily Course", exact=False)
b.g.click(*tab)
time.sleep(2)
b.g.move(1150, 470)
img = b.shot()
row = ui.find_text(img, (150, 40, 1110, 620), "Transform", exact=False)
att = [((x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in ocr.groups(img, (800, 100, 950, 620))
       if "attack" in t.lower() and abs((y1 + y2) / 2 - row[1]) < 25]
b.g.click(*att[0])
time.sleep(3)
b.g.move(1150, 600)
dump(b, "t4-academy", (470, 190, 1040, 500))
b.g.click(548, 340)                   # first ninja card
time.sleep(2.5)
b.g.move(1150, 600)
dump(b, "t5-after-card")
print("ways out:", ui.ways_out(b.shot()), flush=True)
ui.to_town(b)
print("done", flush=True)
