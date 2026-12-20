import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
b = B.Bot()
ui.to_town(b)
print("open", ui.open_function(b, "Master&Slave")); time.sleep(3)
def title(): return ocr.read(b.shot(), (510, 85, 750, 118)).lower()
img = b.shot(); img.save(f"{OUT}/p3-main.png"); print("title:", title())
if "contract" not in title():
    sys.exit("not the Master/Slave window")
print("slot:", ocr.read(img, (275, 340, 420, 420)), "| status:", ocr.read(img, (400, 140, 830, 195)))
b.g.click(308, 438); time.sleep(2)
img = b.shot(); img.save(f"{OUT}/p3-extract.png"); print("after Extract:", ocr.read(img, (275, 340, 420, 420)), "|", ocr.read(img, (760, 210, 975, 490))[:300])
for o in ui.ways_out(img)[:1]:
    if 250 < o[0] < 1000 and 120 < o[1] < 560 and "contract" not in title(): b.g.click(o[0], o[1]); time.sleep(1)
if "contract" in title():
    b.g.click(345, 262); time.sleep(2)
    img = b.shot(); img.save(f"{OUT}/p3-portrait.png"); print("after portrait:", ocr.read(img, (250, 100, 1000, 560))[:400])
