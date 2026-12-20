import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import dailytask as D  # noqa
b = B.Bot()
print("open", D._open(b))
img = b.shot(); img.save("shots/map/dt_now.png")
for i, (cx, cy) in enumerate(D.CARDS):
    _, d = D._select(b, cx, cy)
    print(i, d)
img = b.shot()
print("right panel:", ocr.read(img, (725, 75, 1020, 200)))
hit = ui.find_text(img, (600, 305, 690, 335), "Refresh")
print("refresh btn", hit)
b.g.click(*(hit or (646, 320))); time.sleep(1.5)
img = b.shot(); img.save("shots/map/dt_refresh_dialog.png")
text = ocr.read(img, (300, 150, 960, 520))
print("after refresh click:", text[:300])
c = ui.find_text(img, (300, 150, 960, 520), "Cancel") or ui.find_text(img, (300, 150, 960, 520), "cancel")
if c:
    b.g.click(*c); print("cancelled")
ui.to_town(b)
