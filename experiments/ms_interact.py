import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
b = B.Bot()
img = b.shot()
if "spend 10 gold" in ocr.read(img, (490, 250, 760, 280)).lower():
    c = ui.find_text(img, (640, 370, 740, 400), "cancel"); b.g.click(*(c or (693, 385))); time.sleep(1.2)
img = b.shot(); print("title:", ocr.read(img, (510, 85, 750, 118)), "| slot btn:", ocr.read(img, (300, 340, 400, 362)))
hit = ui.find_text(img, (300, 340, 400, 362), "Interact")
print("interact", hit)
if hit:
    b.g.click(*hit); time.sleep(2.5)
    img = b.shot(); img.save(f"{OUT}/q3-interact.png")
    print("after:", ocr.read(img, (250, 100, 1000, 560))[:500])
