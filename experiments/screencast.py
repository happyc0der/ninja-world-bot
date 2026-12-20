"""Record every painted frame for a few seconds around a click.

screencast.py OUTDIR SECONDS [X Y]   (X Y = game coords to click once recording starts)
Uses Page.startScreencast without size limits (resizing options might rescale the
real window, like clipped screenshots did). Frames are cropped to the game.
"""
import base64
import io
import json
import os
import sys
import time

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from game import Game  # noqa: E402

out, secs = sys.argv[1], float(sys.argv[2])
click = tuple(map(float, sys.argv[3:5])) if len(sys.argv) >= 5 else None
os.makedirs(out, exist_ok=True)
g = Game()
x, y, w, h, dpr = g.frame()
s = g.s
s.send("Page.startScreencast", format="jpeg", quality=80, everyNthFrame=1)
if click:
    g.click(*click)
end = time.time() + secs
n = 0
s.ws.settimeout(1)
while time.time() < end:
    try:
        msg = json.loads(s.ws.recv())
    except Exception:
        continue
    if msg.get("method") != "Page.screencastFrame":
        continue
    p = msg["params"]
    s.ws.send(json.dumps({"id": 900000 + n, "method": "Page.screencastFrameAck",
                          "params": {"sessionId": p["sessionId"]}}))
    img = Image.open(io.BytesIO(base64.b64decode(p["data"]))).convert("RGB")
    scale = img.width / (p["metadata"]["deviceWidth"])
    img = img.crop(tuple(round(v * scale) for v in (x, y, x + w, y + h))).resize((round(w), round(h)))
    img.save(f"{out}/{n:03d}-{p['metadata']['timestamp']:.2f}.jpg", quality=85)
    n += 1
s.ws.settimeout(10)
s.send("Page.stopScreencast")
print("frames:", n)
