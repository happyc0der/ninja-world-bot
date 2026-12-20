"""Functions panel, views only: screenshot + every OCR label."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision  # noqa
b = B.Bot()
ui.to_town(b); b.g.move(640, 520); time.sleep(0.4)
pos = ui.find_icon(b.shot(), "functions"); print("icon", pos)
b.g.click(*pos); time.sleep(1.5)
img = b.shot(); img.save("shots/map/glow/fn_panel.png")
print("panel tpl", vision.find(img, "functions_panel", 0.85))
for t, bx in ocr.groups(img, (250, 60, 1100, 420)): print(round(bx[0]), round(bx[1]), t)
ui.to_town(b)
