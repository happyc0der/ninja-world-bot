import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
b = B.Bot()
if "slave" not in ocr.read(b.shot(), (510, 85, 750, 118)).lower():
    ui.open_function(b, "Master Slave"); time.sleep(3)
def slot(img): return ocr.read(img, (275, 340, 420, 420))
img = b.shot(); print("before:", slot(img))
b.g.click(308, 438); time.sleep(2)
img = b.shot(); img.save(f"{OUT}/after_extract.png"); print("after extract:", slot(img), "|", ocr.read(img, (300, 150, 960, 520))[:200])
for o in ui.ways_out(img)[:1]:
    if 250 < o[0] < 1000 and 120 < o[1] < 560: b.g.click(o[0], o[1]); time.sleep(1)
b.g.click(345, 262); time.sleep(2)
img = b.shot(); img.save(f"{OUT}/after_portrait.png")
for t, bx in ocr.groups(img, (180, 40, 1100, 620)): print(round(bx[0]), round(bx[1]), t)
