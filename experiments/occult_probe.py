"""Occult Techniques, views only: hover Activate/Practice, then open Acquire Material."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
print("opened", ui.open_function(b, "Occult Techniques"), flush=True); time.sleep(3)
for name, (x, y) in {"activate1": (771, 436), "practice1": (848, 436), "icon1": (771, 375)}.items():
    b.g.move(x, y); time.sleep(1.5)
    img = b.shot(); img.save(f"{OUT}/occult_hover_{name}.png")
    print("==", name, [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (300, 100, 1080, 600))
                        if not t.strip().isdigit()][:40], flush=True)
b.g.click(380, 543); time.sleep(3); b.g.move(1230, 620); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/occult_acquire.png")
print("== acquire", [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (0, 0, 1259, 650))][:60], flush=True)
ui.to_town(b)
