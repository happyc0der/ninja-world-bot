import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, bagread  # noqa
OUT = "shots/map/treasure"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
ui.to_town(b)
print("open:", ui.open_icon(b, "treasure_map")); time.sleep(3)
img = b.shot(); img.save(f"{OUT}/map.png")
print("record:", ocr.read(img, (750, 560, 960, 640)))
hit = ui.find_text(img, (950, 580, 1020, 630), "Treasure Hunt", exact=False) or (984, 607)
b.g.click(*hit); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/hunt.png")
for t, bx in ocr.groups(img, (150, 40, 1250, 640)):
    print(round(bx[0]), round(bx[1]), t)
