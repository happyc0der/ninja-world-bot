"""Spiritual Beast -> Raise tab, views only: screenshot + OCR of the slots."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
ui.to_town(b)
pos = ui.find_icon(b.shot(), "spiritual_beast")
print("icon", pos)
b.g.click(*pos); time.sleep(3)
b.g.click(522, 98); time.sleep(2.5)
b.g.move(1150, 470); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/raise_tab.png")
for t, bx in ocr.groups(img, (250, 100, 1000, 600)): print(round(bx[0]), round(bx[1]), round(bx[2]), round(bx[3]), t)
ui.to_town(b)
