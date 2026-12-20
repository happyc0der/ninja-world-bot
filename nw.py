"""Interactive helper for mapping the game UI.

  nw.py shot NAME                  save shots/NAME.png (game only; NAME may contain /)
  nw.py click X Y [NAME] [WAIT]    click game coords, then optionally screenshot
  nw.py open NAME X Y [WAIT]       click a menu button and save shots/map/NAME.png
  nw.py close [NAME]               click the topmost red X; report whether a window is still open
  nw.py key Escape|Enter [NAME]    press a key, then optionally screenshot
  nw.py type TEXT                  type text into the focused field
  nw.py crop NAME X1 Y1 X2 Y2 OUT  cut a template out of shots/NAME.png into tpl/OUT.png
  nw.py find NAME TPL              where template TPL matches in shots/NAME.png
"""
import os
import sys
import time

from PIL import Image

import vision
from game import Game

KEYS = {"Escape": ("Escape", 27), "Enter": ("Enter", 13), "Space": (" ", 32)}
CLOSE_TPLS = [t[:-4] for t in sorted(os.listdir(vision.TPL_DIR)) if t.startswith("close_x") and t.endswith(".png")]


def save(img, name):
    path = f"shots/{name}.png"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    print("saved", path)


def close_hits(img):
    hits = []
    for t in CLOSE_TPLS:
        hits += [(x, y, s, t) for x, y, s in vision.find_all(img, t, 0.85)]
    return sorted(hits, key=lambda h: (h[0] > 1200 and h[1] < 50, h[1], -h[0]))  # topmost first


cmd, args = sys.argv[1], sys.argv[2:]
if cmd == "crop":
    name, x1, y1, x2, y2, out = args
    Image.open(f"shots/{name}.png").crop(tuple(map(int, (x1, y1, x2, y2)))).save(f"tpl/{out}.png")
    sys.exit()
if cmd == "find":
    print(vision.find_all(Image.open(f"shots/{args[0]}.png").convert("RGB"), args[1], 0.8))
    sys.exit()

g = Game()
name = None
if cmd == "shot":
    name = args[0]
elif cmd == "click":
    g.click(float(args[0]), float(args[1]))
    name = args[2] if len(args) > 2 else None
    time.sleep(float(args[3]) if len(args) > 3 else 1.5)
elif cmd == "open":
    g.click(float(args[1]), float(args[2]))
    time.sleep(float(args[3]) if len(args) > 3 else 2.5)
    name = f"map/{args[0]}"
elif cmd == "close":
    hits = close_hits(g.shot())
    if not hits:
        print("no close button found")
    else:
        x, y, s, t = hits[0]
        g.click(x, y)
        time.sleep(1.2)
        left = close_hits(g.shot())
        print(f"closed via {t} at ({x:.0f},{y:.0f}); still open: {len(left)}")
    name = args[0] if args else None
elif cmd == "key":
    k, vk = KEYS[args[0]]
    g.key(k, args[0] if args[0] != "Space" else "Space", vk)
    name = args[1] if len(args) > 1 else None
    time.sleep(1.0)
elif cmd == "type":
    g.type_text(args[0])
if name:
    save(g.shot(), name)
g.close()
