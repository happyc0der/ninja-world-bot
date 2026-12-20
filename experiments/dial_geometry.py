"""Read-only check of dial._Reader: maps the dial area of a screencast frame back to game pixels
and compares it with bot.shot() (they must line up for the pointer angles to mean anything).
Also reports the screencast's frame rate, capture->arrival lag and read time. No clicks."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import base64, io  # noqa
import numpy as np  # noqa
from PIL import Image  # noqa
import bot as B, game, dial  # noqa
game._take_lock(wait=1800)
b = B.Bot()
shot = b.shot()
r = dial._Reader(b)
s = b.g.s
s.events.clear()
s.send("Page.startScreencast", format="jpeg", quality=70, everyNthFrame=1)
got, end = [], time.time() + 3
while time.time() < end:
    m = s.next_event(0.2)
    if m and m.get("method") == "Page.screencastFrame":
        p = m["params"]
        s.send("Page.screencastFrameAck", sessionId=p["sessionId"])
        t0 = time.time()
        pa = r.read(p["data"])
        got.append((p["metadata"].get("timestamp"), t0, time.time() - t0, p["data"]))
s.send("Page.stopScreencast")
s.events.clear()
print(f"{len(got)} frames in 3 s; lag capture->arrival {[round(g[1] - g[0], 3) for g in got[:8]]}; "
      f"read ms {[round(g[2] * 1000) for g in got[:8]]}", flush=True)
if got:
    im = Image.open(io.BytesIO(base64.b64decode(got[-1][3])))
    im.draft("RGB", (im.width // 2, im.height // 2))
    im = im.convert("RGB")
    k = im.width / r.vw
    sx = r.w / 1259 * k
    cx, cy = (r.x + dial.CENTER[0] * r.w / 1259) * k, (r.y + dial.CENTER[1] * r.h / 650) * k
    a = im.crop((round(cx - 95 * sx), round(cy - 95 * sx), round(cx + 95 * sx), round(cy + 95 * sx))).resize((190, 190))
    bshot = shot.crop((dial.CENTER[0] - 95, dial.CENTER[1] - 95, dial.CENTER[0] + 95, dial.CENTER[1] + 95))
    x, y = np.asarray(a.convert("L")).astype(float), np.asarray(bshot.convert("L")).astype(float)
    print("frame", im.size, "scale", round(sx, 3), "centre", round(cx, 1), round(cy, 1),
          "| corr with shot", round(float(np.corrcoef(x.ravel(), y.ravel())[0, 1]), 3), flush=True)
    for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
        a2 = im.crop((round(cx - 95 * sx + dx), round(cy - 95 * sx + dy), round(cx + 95 * sx + dx), round(cy + 95 * sx + dy))).resize((190, 190))
        x2 = np.asarray(a2.convert("L")).astype(float)
        print("  shifted", dx, dy, "corr", round(float(np.corrcoef(x2.ravel(), y.ravel())[0, 1]), 3), flush=True)
