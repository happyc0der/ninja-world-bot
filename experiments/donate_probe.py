import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision  # noqa
b = B.Bot()
print("guild:", ui.open_icon(b, "guild", "title_guild")); time.sleep(1.5)
img = b.shot()
d = vision.find(img, "guild_donate", 0.8)
print("donate btn", d)
import safety
if d:
    b.g.click(d[0], d[1]); time.sleep(2)
    img = b.shot(); img.save("shots/map/guild/donate.png")
    for t, bx in ocr.groups(img, (150, 40, 1250, 640)):
        print(round(bx[0]), round(bx[1]), t)
