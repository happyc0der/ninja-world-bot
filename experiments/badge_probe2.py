"""Badge window, views only: Assaulter / Support lists, the "?" help, Upgrade + Refine tabs."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/badge"
b = B.Bot()
ui.open_function(b, "Badge"); time.sleep(3)
for name, pos in (("assaulter", (881, 184)), ("support", (961, 184))):
    b.g.click(*pos); time.sleep(1.5); b.g.move(1230, 630); time.sleep(0.4)
    img = b.shot(); img.save(f"{OUT}/{name}.png")
    print("==", name, [t for t, _ in ocr.groups(img, (755, 195, 1015, 510))])
for name, pos in (("upgrade", (654, 137)), ("refine", (759, 137))):
    b.g.click(*pos); time.sleep(1.5); b.g.move(1230, 630); time.sleep(0.4)
    img = b.shot(); img.save(f"{OUT}/{name}.png")
    print("==", name, [(t, round(x[0]), round(x[1])) for t, x in ocr.groups(img, (280, 150, 1030, 530))])
b.g.click(1009, 98); time.sleep(2); b.g.move(1230, 630); time.sleep(0.4)
img = b.shot(); img.save(f"{OUT}/help.png")
print("== help", " | ".join(t for t, _ in ocr.groups(img, (150, 60, 1150, 620))))
ui.to_town(b)
