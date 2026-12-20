import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
b = B.Bot()
ui.to_town(b)
pos = ui.find_icon(b.shot(), "functions"); b.g.click(*pos); time.sleep(1.5)
img = b.shot(); img.save("shots/map/functions_panel_now.png")
print([t for t, _ in ocr.groups(img, (380, 60, 1100, 420))])
ui.to_town(b)
print("open:", ui.open_function(b, "Elite Match"))
img = b.shot(); img.save("shots/map/elite_now.png")
print(ocr.read(img, (640, 455, 960, 505)))
hit = ui.find_text(img, (840, 465, 945, 500), "Join")
print("join:", hit)
if hit:
    b.g.click(*hit); time.sleep(2)
    img = b.shot(); img.save("shots/map/elite_after.png")
    print("after:", ocr.read(img, (300, 150, 960, 520))[:300])
ui.to_town(b)
