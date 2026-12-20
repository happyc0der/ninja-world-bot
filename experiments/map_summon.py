"""Views only: the Summon (tailed beast) window and its text."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
b = B.Bot(); ui.to_town(b)
print("open:", ui.open_icon(b, "summon")); time.sleep(2)
img = b.shot(); img.save("shots/map/summon.png")
for t, box in ocr.groups(img, (180, 40, 1080, 600)):
    print(round(box[0]), round(box[1]), t)
ui.to_town(b)
