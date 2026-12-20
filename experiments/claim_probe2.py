import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
ui.to_town(b)
pos = ui.find_icon(b.shot(), "spiritual_beast"); b.g.click(*pos); time.sleep(3)
b.g.click(522, 98); time.sleep(2.5)
for x in (537, 836):
    b.g.click(x, 209); time.sleep(2.5)
    img = b.shot(); img.save(f"{OUT}/raise_claim_{x}.png")
    print("after claim", x, "|", [t for t, _ in ocr.groups(img, (310, 180, 930, 480))][:20])
    for o in ui.ways_out(img)[:1]:
        if 300 < o[0] < 940 and 150 < o[1] < 520: b.g.click(o[0], o[1]); time.sleep(1)
ui.to_town(b)
ui.open_function(b, "Road to Hokage"); time.sleep(3)
img = b.shot(); img.save(f"{OUT}/hokage_now.png")
print("hokage tags:", [(t, round(bx[1])) for t, bx in ocr.groups(img, (380, 210, 480, 560))])
ui.to_town(b)
