import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("open", ui.open_function(b, "Master Slave")); time.sleep(3)
img = b.shot(); img.save(f"{OUT}/main.png")
for t, bx in ocr.groups(img, (180, 40, 1100, 620)): print(round(bx[0]), round(bx[1]), t)
