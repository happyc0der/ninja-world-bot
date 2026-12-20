import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/refine"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
ui.open_icon(b, "fortify", "title_fortify"); time.sleep(1.5)
b.g.click(428, 140); time.sleep(1.5)                 # Refine tab
img = b.shot(); img.save(f"{OUT}/tab.png")
rows = [(t, bx) for t, bx in ocr.groups(img, (265, 160, 375, 420))]
print("chars:", [t for t, _ in rows])
iru = next((bx for t, bx in rows if "iruka" in t.lower()), None)
print("iruka row", iru)
if iru:
    b.g.click((iru[0] + iru[2]) / 2, (iru[1] + iru[3]) / 2); time.sleep(1.2)
    b.g.click(470, 192); time.sleep(1.2)            # first gear piece
    img = b.shot(); img.save(f"{OUT}/before.png")
    print("before:", ocr.read(img, (595, 240, 990, 380)))
    print("cost:", ocr.read(img, (650, 385, 990, 440)))
    b.g.click(714, 479); time.sleep(2)              # Refine (Normal = silver)
    img = b.shot(); img.save(f"{OUT}/after.png")
    print("after:", ocr.read(img, (595, 240, 990, 380)))
    print("buttons:", [t for t, _ in ocr.groups(img, (595, 380, 990, 520))])
