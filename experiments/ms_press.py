import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
b = B.Bot()
def title(): return ocr.read(b.shot(), (510, 85, 750, 118)).lower()
if "contract" not in title():
    ui.open_function(b, "Master&Slave"); time.sleep(3)
if "contract" not in title(): sys.exit("no window")
img = b.shot()
print("cooldown/time/exp:", ocr.read(img, (330, 340, 420, 420), scale=4), "| interactions:", ocr.read(img, (690, 143, 830, 166)))
b.g.click(382, 438); time.sleep(2)
img = b.shot(); img.save(f"{OUT}/p-press.png")
print("after Press:", ocr.read(img, (330, 340, 420, 420), scale=4), "| interactions:", ocr.read(img, (690, 143, 830, 166)), "| log:", ocr.read(img, (760, 420, 975, 490)))
print("popup:", ocr.read(img, (300, 150, 960, 520))[:200])
