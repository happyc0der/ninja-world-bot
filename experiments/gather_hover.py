"""Occult -> Gather Spirits, views only: hover Harvest, the trainings, the resets, an orb."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
print("opened", ui.open_function(b, "Occult Techniques"), flush=True); time.sleep(3)
b.g.click(380, 543); time.sleep(3)
base = {t for t, _ in ocr.groups(b.shot(), (300, 100, 1000, 600))}
for name, (x, y) in {"harvest": (682, 310), "training": (397, 522), "fine": (520, 522), "epic": (645, 522),
                     "resets": (846, 143), "orb_fire": (546, 352), "practice": (815, 521)}.items():
    b.g.move(x, y); time.sleep(1.5)
    img = b.shot(); img.save(f"{OUT}/gather_hover_{name}.png")
    new = [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (0, 100, 1259, 640)) if t not in base]
    print("==", name, new[:30], flush=True)
ui.to_town(b)
