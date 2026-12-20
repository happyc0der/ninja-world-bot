import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
img = b.shot()
ign = ui.find_text(img, (830, 460, 940, 495), "Ignore")
print("ignore", ign)
if ign: b.g.click(*ign); time.sleep(1.5)
print("after ignore:", [t for t, _ in ocr.groups(b.shot(), (600, 270, 990, 495))])
ui.to_town(b)
# Hokage Path: receive the "Receivable" quests
ui.open_function(b, "Road to Hokage"); time.sleep(3)
for i in range(8):
    img = b.shot()
    rec = [(t, bx) for t, bx in ocr.groups(img, (380, 210, 480, 560)) if "receiv" in t.lower()]
    print("receivable tags:", [(t, round(bx[1])) for t, bx in rec])
    if not rec: break
    t, (x1, y1, x2, y2) = rec[0]
    b.g.click(380, (y1 + y2) / 2 - 25); time.sleep(1.5)
    img = b.shot(); r = ui.find_text(img, (520, 495, 610, 525), "Receive")
    print(" quest:", ocr.read(img, (520, 220, 860, 245)), "| receive btn", r)
    if not r: break
    b.g.click(*r); time.sleep(2)
    img = b.shot(); print(" after:", ocr.read(img, (300, 150, 960, 520))[:120])
    for o in ui.ways_out(img)[:1]:
        if 300 < o[0] < 940 and 150 < o[1] < 520 and o[1] > 200: b.g.click(o[0], o[1]); time.sleep(1)
img = b.shot(); img.save(f"{OUT}/hokage_after.png")
ui.to_town(b)
# Spiritual beast raise: claim finished raises
pos = ui.find_icon(b.shot(), "spiritual_beast"); b.g.click(*pos); time.sleep(3)
b.g.click(522, 98); time.sleep(2.5)
for x in (537, 836):
    img = b.shot()
    if "00:00:00" in ocr.read(img, (x - 80, 228, x + 80, 245), scale=3).replace(" ", ""):
        b.g.click(x, 209); time.sleep(2)
        print("claimed raise at", x, "|", ocr.read(b.shot(), (300, 150, 960, 520))[:120])
        for o in ui.ways_out(b.shot())[:1]:
            if 300 < o[0] < 940 and 150 < o[1] < 520: b.g.click(o[0], o[1]); time.sleep(1)
img = b.shot(); img.save(f"{OUT}/raise_after_claim.png")
print("raise tab now:", [t for t, _ in ocr.groups(img, (310, 180, 930, 480))])
