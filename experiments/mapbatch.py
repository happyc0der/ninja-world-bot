"""Open a list of town buttons one by one: screenshot each, close it, stop if the town doesn't come back.

mapbatch.py NAME:X:Y [NAME:X:Y ...]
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


g = Game()
specs = sys.argv[1:]
via = None
if specs and specs[0].startswith("--via="):
    parts = specs.pop(0)[6:].split(",")  # x,y[,panel_template]: open a dropdown panel first
    via = (float(parts[0]), float(parts[1]))
    via_tpl = parts[2] if len(parts) > 2 else "functions_panel"
for spec in specs:
    name, x, y = spec.split(":")
    if not in_town(g.shot()):
        time.sleep(2)
        if not in_town(g.shot()):
            print(f"not in town before {name}; stopping")
            break
    if via:
        for _ in range(3):  # the panel toggles; make sure it's actually open
            if vision.find(g.shot(), via_tpl, 0.85):
                break
            g.click(*via)
            time.sleep(1.5)
        else:
            print(f"panel didn't open before {name}; stopping")
            break
    g.click(float(x), float(y))
    time.sleep(1.5)
    for _ in range(12):  # wait until the window/scene has loaded (a way out is visible)
        img = g.shot()
        if any(vision.find(img, t, 0.85) for t in CLOSE + ["return_btn", "map_exit"]):
            break
        time.sleep(1)
    time.sleep(1)
    img = g.shot()
    path = f"shots/map/{name}/0-main.png"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    hits = sorted((h + (t,) for t in CLOSE for h in vision.find_all(img, t, 0.85)), key=lambda h: (h[0] > 1200 and h[1] < 50, h[1], -h[0]))
    if not hits:
        hits = [h + ("return_btn",) for h in vision.find_all(img, "return_btn", 0.86)]
    if hits:
        g.click(hits[0][0], hits[0][1])
        time.sleep(1.2)
    exit_hit = vision.find(g.shot(), "map_exit", 0.85)  # some windows open over the world map
    if exit_hit:
        g.click(exit_hit[0], exit_hit[1])
        time.sleep(2.5)
    ok = False
    for _ in range(5):  # full-screen scenes take a few seconds to fade back to town
        ok = in_town(g.shot())
        if ok:
            break
        time.sleep(1.5)
    print(f"{name:16} saved; close button {'found' if hits else 'NOT found'}; back in town: {bool(ok)}")
    if not ok:
        break
g.close()
