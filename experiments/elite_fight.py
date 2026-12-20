"""Elite Match: one Challenge against the selected rival, every frame logged to shots/map/elite."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision  # noqa
from modules import arena  # noqa
OUT = "shots/map/elite"
b = B.Bot()
ui.open_function(b, "Elite Match"); time.sleep(3)
img = b.shot()
print("before: challenges", ocr.read(img, (105, 225, 185, 245)), "| points", ocr.read(img, (105, 175, 185, 195)), flush=True)
b.g.click(822, 474)
res = None
for i in range(50):
    time.sleep(1.2)
    img = b.shot()
    mid = " | ".join(t for t, _ in ocr.groups(img, (330, 150, 960, 520)))[:160]
    print(f"{i:02d} {mid}", flush=True)
    if i % 4 == 0:
        img.save(f"{OUT}/fight-{i:02d}.png")
    if "gold" in mid.lower() or "coupon" in mid.lower():
        img.save(f"{OUT}/fight-{i:02d}-cost.png"); print("COST DIALOG")
        c = ui.find_text(img, (330, 150, 960, 520), "Cancel")
        if c: b.g.click(*c)
        break
    r = arena.result_screen(img)
    if r:
        img.save(f"{OUT}/fight-{i:02d}-result.png")
        res = r
        b.g.click(*arena.result_confirm(img)); time.sleep(2)
        break
    did = ui.battle_step(b, "elite", img)
    if did:
        print("   battle_step:", did, flush=True)
img = b.shot(); img.save(f"{OUT}/after.png")
print("result", res, "| after: challenges", ocr.read(img, (105, 225, 185, 245)), "| points", ocr.read(img, (105, 175, 185, 195)), flush=True)
ui.to_town(b)
