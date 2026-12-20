import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import masterslave as M  # noqa
OUT = "shots/map/ms"
b = B.Bot()
M._open(b)
img = b.shot(); print("row:", ocr.read(img, M.SLOT_ROW), "| interactions:", ocr.read(img, (690, 143, 830, 166)))
b.g.click(*M.INTERACT); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/menu.png")
opts = [(t, [round(v) for v in bx]) for t, bx in ocr.groups(img, (380, 180, 900, 470))]
print("menu:", opts)
hit = ui.find_text(img, (590, 360, 720, 420), "Sweet Words")
print("sweet words", hit)
if hit:
    gold0 = ocr.read(img.crop((175, 8, 340, 32)).resize((825, 120)))
    b.g.click(*hit); time.sleep(2.5)
    img = b.shot(); img.save(f"{OUT}/after_sweet.png")
    print("after:", ocr.read(img, (300, 150, 960, 520))[:300], "| top", gold0, "->", ocr.read(img.crop((175, 8, 340, 32)).resize((825, 120))))
