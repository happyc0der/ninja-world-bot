import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/refine"
b = B.Bot()
img = b.shot()
if "refine" not in ocr.read(img, (380, 125, 480, 152)).lower():
    ui.open_icon(b, "fortify", "title_fortify"); time.sleep(1.5); b.g.click(428, 140); time.sleep(1.5)
b.g.click(319, 177); time.sleep(1.5)                 # Pajeet
b.g.click(470, 192); time.sleep(1.5)                 # first gear piece
img = b.shot(); img.save(f"{OUT}/pajeet-before.png")
print("current:", ocr.read(img, (598, 270, 780, 378)), "| next:", ocr.read(img, (805, 270, 985, 378)))
print("cost:", ocr.read(img, (795, 388, 965, 440)))
