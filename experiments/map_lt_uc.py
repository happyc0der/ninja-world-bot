"""Views only: Lost Tower and Ultimate Challenge."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/lt_uc"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
for label, name in (("Lost Tower", "lt"), ("Ultimate Challenge", "uc")):
    print(label, "open:", ui.open_function(b, label)); time.sleep(2.5)
    img = b.shot(); img.save(f"{OUT}/{name}.png")
    print("==", name, [t for t, _ in ocr.groups(img, (150, 30, 1250, 640))][:70])
    ui.to_town(b)
