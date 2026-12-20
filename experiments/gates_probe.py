"""Eight Gates, views only: vigor, requirement label, Lee's Guide."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
print("opened", ui.open_function(b, "Eight Gates")); time.sleep(3)
b.g.move(1230, 600); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/gates_now.png")
print("vigor box:", repr(ocr.read(img, (520, 183, 650, 205), scale=3)))
for t, bx in ocr.groups(img, (495, 130, 1150, 530)): print(round(bx[0]), round(bx[1]), round(bx[2]), round(bx[3]), t)
b.g.click(91, 105); time.sleep(2.5); b.g.move(1230, 600); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/gates_guide.png")
print("== guide")
for t, bx in ocr.groups(img, (0, 0, 1259, 650)): print(round(bx[0]), round(bx[1]), t)
ui.to_town(b)
