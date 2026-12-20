"""One mapping pass, views only: the Functions items Keshav listed (glowing = something to
claim) plus Spiritual Beast and the Refine tab. Screens + OCR to shots/map/glow/."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

OUT = "shots/map/glow"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()


def dump(name):
    img = b.shot()
    img.save(f"{OUT}/{name}.png")
    groups = [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (150, 40, 1250, 640))]
    print(f"== {name}: {groups[:80]}", flush=True)


for label in ("Road to Hokage", "Top Kages", "Elite Match", "Occult Techniques", "Eight Gates"):
    ok = ui.open_function(b, label)
    time.sleep(3)
    print(label, "opened:", ok, flush=True)
    dump(label.replace(" ", "_").lower())
    ui.to_town(b)

pos = ui.find_icon(b.shot(), "spiritual_beast")
print("spiritual beast icon", pos)
if pos:
    b.g.click(*pos)
    time.sleep(3)
    dump("spiritual_beast")
    ui.to_town(b)

ui.open_icon(b, "fortify", "title_fortify")
time.sleep(1)
b.g.click(428, 140)                      # Refine tab
time.sleep(1.5)
b.g.click(319, 434)                      # the "Bag" row
time.sleep(1.5)
dump("refine_bag")
ui.to_town(b)
