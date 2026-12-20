"""Lee's Guide: hover each guide and Attempts, views only (no clicks inside the guide screen)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
ui.open_function(b, "Eight Gates"); time.sleep(3)
b.g.click(91, 105); time.sleep(2.5)
for name, (x, y) in {"gentle": (395, 500), "nightmare": (628, 500), "hellish": (862, 500), "attempts": (560, 90)}.items():
    b.g.move(x, y); time.sleep(1.5)
    img = b.shot(); img.save(f"{OUT}/gates_hover_{name}.png")
    print("==", name, [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (0, 0, 1259, 650))
                         if not any(k in t for k in ("Randomly", "Ability", "Vigor", "points"))][:30])
ui.to_town(b)
