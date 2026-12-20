"""Hokage Path, views only: both tabs, OCR of the quest list and tags."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
print("opened", ui.open_function(b, "Road to Hokage")); time.sleep(3)
b.g.move(1150, 470); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/hokage_growth.png")
print("title", ocr.read(img, (540, 50, 710, 85)))
for t, bx in ocr.groups(img, (280, 200, 960, 560)): print(round(bx[0]), round(bx[1]), t)
b.g.click(435, 113); time.sleep(2.5); b.g.move(1150, 470); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/hokage_daily.png")
print("== daily course")
for t, bx in ocr.groups(img, (250, 100, 1000, 580)): print(round(bx[0]), round(bx[1]), t)
ui.to_town(b)
