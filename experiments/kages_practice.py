"""Top Kages: press the free Practice once and log what happens (frames to shots/map/kages)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import fights  # noqa
OUT = "shots/map/kages"; os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("opened", ui.open_function(b, "Top Kages")); time.sleep(3)
img = b.shot(); img.save(f"{OUT}/00-before.png")
print("souls kaze row:", ocr.read(img, (20, 290, 125, 310)))
b.g.click(347, 465)
left = False
for i in range(60):
    time.sleep(1.5)
    img = b.shot()
    st = fights.state(img)
    mid = " | ".join(t for t, _ in ocr.groups(img, (300, 150, 960, 520)))[:200]
    print(f"{i:02d} {st:8s} {mid}", flush=True)
    if i % 3 == 0 or st in ("victory", "failure"):
        img.save(f"{OUT}/{i:02d}-{st}.png")
    low = mid.lower()
    if "gold" in low or "coupon" in low:
        print("COST DIALOG: stop"); img.save(f"{OUT}/{i:02d}-cost.png"); break
    if st == "victory":
        hit = fights.find(img, "victory_confirm") or ui.find_text(img, (440, 220, 820, 400), "Confirm")
        print("victory confirm", hit)
        if hit: b.g.click(*hit)
    if "kage's soul owned" in ocr.read(img, (15, 75, 130, 95)).lower():
        if left:
            print("back on Top Kages"); img.save(f"{OUT}/{i:02d}-back.png"); break
    else:
        left = True
print("souls kaze row after:", ocr.read(b.shot(), (20, 290, 125, 310)))
ui.to_town(b)
