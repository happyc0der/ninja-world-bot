import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
b = B.Bot()
ui.to_town(b)
ui.open_function(b, "Master&Slave"); time.sleep(4)
img = b.shot(); print("title:", ocr.read(img, (510, 85, 750, 118)), "| slot btn:", ocr.read(img, (300, 340, 400, 362)), "| interactions", ocr.read(img, (690, 143, 830, 166)))
hit = ui.find_text(img, (300, 340, 400, 362), "Interact")
print("interact", hit)
if hit:
    b.g.click(*hit); time.sleep(2.5)
    img = b.shot(); img.save(f"{OUT}/q3-interact.png")
    print("after:", ocr.read(img, (250, 100, 1000, 560))[:600])
ui.to_town(b)
