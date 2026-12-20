"""Lee's Guide: the "?" help text, views only."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
ui.open_function(b, "Eight Gates"); time.sleep(3)
b.g.click(91, 105); time.sleep(2.5)
b.g.click(1213, 33); time.sleep(2); b.g.move(1230, 620); time.sleep(0.5)
img = b.shot(); img.save(f"{OUT}/gates_help.png")
for t, bx in ocr.groups(img, (150, 60, 1150, 600)): print(round(bx[0]), round(bx[1]), t)
ui.to_town(b)
