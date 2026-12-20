"""Lee's Guide: ONE Gentle Guide press (silver, <= 1M) and the box screen after it.
From the game code (hook session): the press asks "Would you like to spend <N>Silver to guide
Gentle Guide?" (OK only if it reads Silver; never tick "don't ask again"); then the box shows a
free take button and "Double" (100 gold) / "100% chance to double" (200 gold): never those."""
import os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/gates"; os.makedirs(OUT, exist_ok=True)
b = B.Bot()
ui.open_function(b, "Eight Gates"); time.sleep(3)
b.g.click(91, 105); time.sleep(2.5); b.g.move(1230, 630); time.sleep(0.5)
b.shot().save(f"{OUT}/0-guide.png")
b.g.click(395, 500); time.sleep(2)
img = b.shot(); img.save(f"{OUT}/1-dialog.png")
groups = ocr.groups(img, (300, 150, 960, 500))
print("dialog:", [(t, round(x[0]), round(x[1])) for t, x in groups], flush=True)
text = " ".join(t for t, _ in groups).lower().replace(",", "")
m = re.search(r"spend\s*(\d+)\s*silver", text)
if not m or int(m.group(1)) > 1_000_000 or "gold" in text or "coupon" in text:
    print("NOT confirming:", m and m.group(1))
    c = next(((x[0] + x[2]) / 2 for t, x in groups if t.strip().lower() == "cancel"), None)
    ui.to_town(b); sys.exit()
ok = next((((x[0] + x[2]) / 2, (x[1] + x[3]) / 2) for t, x in groups if t.strip().lower() in ("ok", "confirm")), None)
print("cost", m.group(1), "ok at", ok, flush=True)
if not ok:
    ui.to_town(b); sys.exit()
b.g.click(*ok); time.sleep(3)
for i in range(4):
    img = b.shot(); img.save(f"{OUT}/2-box-{i}.png")
    groups = ocr.groups(img, (0, 60, 1259, 640))
    print(f"box {i}:", [(t, round(x[0]), round(x[1])) for t, x in groups][:50], flush=True)
    low = [t.lower() for t, _ in groups]
    take = [((x[0] + x[2]) / 2, (x[1] + x[3]) / 2, t) for t, x in groups
            if any(w in t.lower() for w in ("take", "receive", "collect", "claim", "quit", "accept", "get"))
            and not any(w in t.lower() for w in ("double", "gold", "coupon"))]
    if take:
        print("taking via", take[0], flush=True)
        b.g.click(take[0][0], take[0][1]); time.sleep(2.5)
        img = b.shot(); img.save(f"{OUT}/3-after-take.png")
        print("after:", [(t, round(x[0]), round(x[1])) for t, x in ocr.groups(img, (0, 60, 1259, 640))][:40])
        break
    time.sleep(1.5)
ui.to_town(b)
