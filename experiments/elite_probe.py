"""Elite Match on match day, views only: the screen, OCR, hover the challenge area."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/elite"; os.makedirs(OUT, exist_ok=True)
import datetime
while datetime.datetime.now().strftime("%H:%M:%S") < "12:00:30":
    time.sleep(5)
b = B.Bot()
print("opened", ui.open_function(b, "Elite Match"), flush=True); time.sleep(3)
b.g.move(1230, 630); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/match.png")
for t, bx in ocr.groups(img, (0, 60, 1259, 640)): print(round(bx[0]), round(bx[1]), round(bx[2]), round(bx[3]), t)
ui.to_town(b)
