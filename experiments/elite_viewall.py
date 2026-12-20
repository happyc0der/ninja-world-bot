"""Elite Match: View All (rival groups), views only."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/elite"
b = B.Bot()
ui.open_function(b, "Elite Match"); time.sleep(3)
b.g.click(1093, 75); time.sleep(2.5); b.g.move(1230, 630); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/viewall.png")
for t, bx in ocr.groups(img, (0, 40, 1259, 640)): print(round(bx[0]), round(bx[1]), t)
ui.to_town(b)
