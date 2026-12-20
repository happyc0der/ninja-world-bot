"""A/B test a rendering tweak: render_test.py [wmode] [quality]

Measures Flash CPU and painted frames/s for 20 s in town, applies the tweak via
a page reload, measures again, and checks that screenshots still show the game.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import perf  # noqa: E402
import render  # noqa: E402
from modules import health  # noqa: E402


def measure(b, label, n=3):
    cpu, fps = [], []
    for _ in range(n):
        cpu.append(perf.sample(4)["cpu_pct"])
        fps.append(perf.fps(b.g, 3))
    img = b.shot()
    ok = bool(b.find("town_bar", 0.8, screen=img))
    img.save(f"shots/render-{label}.png")
    print(f"{label:10} cpu {sum(cpu)/n:5.1f}%  fps {sum(fps)/n:4.1f}  town visible: {ok}  "
          f"mem {perf.sample(1)['private_mb']} MB  params {render.embed_params(b.g.s)}")


wmode = sys.argv[1] if len(sys.argv) > 1 else "direct"
quality = sys.argv[2] if len(sys.argv) > 2 else None
b = B.Bot()
measure(b, "before")
extra = {"wmode": wmode}
if quality:
    extra["quality"] = quality
render.register(b.g.s, **extra)
s_keep = b.g.s  # keep the registering session open across the reload
b.g.s.send("Page.reload", ignoreCache=False)
time.sleep(8)
end = time.time() + 120
while time.time() < end:
    img = b.shot()
    if b.find("town_bar", 0.8, screen=img):
        break
    hit = b.find("play_btn", 0.8, screen=img)
    if hit:
        b.g.click(hit[0], hit[1])
    time.sleep(3)
time.sleep(15)
measure(b, f"{wmode}-{quality or 'high'}")
