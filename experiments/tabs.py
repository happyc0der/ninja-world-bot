"""Map every tab of one window.

tabs.py NAME OPEN TAB:X:Y [TAB:X:Y ...]
  OPEN = clicks that open the window, "x,y" or "x,y;x,y" (e.g. Functions, then the item)
Saves shots/map/NAME/tab-TAB.png for each tab, then closes the window and checks
that the town is back.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vision  # noqa: E402
from game import Game  # noqa: E402

CLOSE = [t[:-4] for t in sorted(os.listdir(vision.TPL_DIR)) if t.startswith("close_x") and t.endswith(".png")]


def in_town(img):
    return vision.find(img, "town_bar", 0.8) and not any(vision.find(img, t, 0.85) for t in CLOSE)


def way_out(img):
    hits = sorted((h for t in CLOSE for h in vision.find_all(img, t, 0.85)), key=lambda h: (h[0] > 1200 and h[1] < 50, h[1], -h[0]))
    if not hits:
        hits = vision.find_all(img, "return_btn", 0.86) or vision.find_all(img, "map_exit", 0.85)
    return hits[0] if hits else None


name, opener, specs = sys.argv[1], sys.argv[2], sys.argv[3:]
g = Game()
for _ in range(3):
    if in_town(g.shot()):
        break
    time.sleep(2)
else:
    sys.exit(f"{name}: not in town; not starting")
for step in opener.split(";"):
    x, y = map(float, step.split(","))
    g.click(x, y)
    time.sleep(1.5)
for _ in range(10):
    if way_out(g.shot()):
        break
    time.sleep(1)
os.makedirs(f"shots/map/{name}", exist_ok=True)
for spec in specs:
    tab, x, y = spec.split(":")
    g.click(float(x), float(y))
    time.sleep(2)
    g.shot().save(f"shots/map/{name}/tab-{tab}.png")
def all_outs(img):
    hits = [h for t in CLOSE for h in vision.find_all(img, t, 0.85)]
    hits += vision.find_all(img, "return_btn", 0.86) + vision.find_all(img, "map_exit", 0.85)
    # innermost first: lower on screen first, the full-screen scene's corner X last
    return sorted(hits, key=lambda h: (h[0] > 1200 and h[1] < 50, -h[1]))


for _ in range(6):  # nested windows: try each X until one actually closes something
    img = g.shot()
    if in_town(img):
        break
    outs = all_outs(img)
    if not outs:
        break
    for x, y, _s in outs:
        g.click(x, y)
        time.sleep(2)
        if len(all_outs(g.shot())) < len(outs):
            break
time.sleep(1)
print(f"{name}: {len(specs)} tabs saved; back in town: {bool(in_town(g.shot()))}")
