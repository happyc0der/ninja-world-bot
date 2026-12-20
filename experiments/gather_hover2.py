"""Gather Spirits, views only: each hover from a neutral spot, tooltip text near the mouse."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
print("opened", ui.open_function(b, "Occult Techniques"), flush=True); time.sleep(3)
b.g.click(380, 543); time.sleep(3)
for name, (x, y) in {"harvest": (682, 310), "training": (397, 522), "fine": (520, 522), "epic": (645, 522),
                     "resets": (846, 143), "practice": (815, 521)}.items():
    b.g.move(1230, 630); time.sleep(1.5)
    b.g.move(x, y); time.sleep(2.5)
    img = b.shot(); img.save(f"{OUT}/gather_hover2_{name}.png")
    tip = [t for t, bx in ocr.groups(img, (max(0, x - 250), max(0, y - 120), min(1259, x + 300), min(650, y + 80)))
           if any(k in t.lower() for k in ("spend", "silver", "gold", "coupon", "free", "cost", "reset", "harvest"))]
    print("==", name, tip, flush=True)
ui.to_town(b)
