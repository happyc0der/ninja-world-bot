"""Badge window, views only: every tab, OCR of each."""
import datetime, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
while datetime.datetime.now().strftime("%H:%M:%S") < "13:30:40":
    time.sleep(5)
import bot as B, ocr, ui  # noqa
OUT = "shots/map/badge"; os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("opened", ui.open_function(b, "Badge"), flush=True); time.sleep(3)
b.g.move(1230, 630); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/0.png")
groups = ocr.groups(img, (150, 40, 1150, 620))
for t, x in groups: print(round(x[0]), round(x[1]), t)
ui.to_town(b)
