"""A/B rendering modes on fresh reloads: render_ab.py MODE [MODE ...]
MODE = default | direct | gpu | direct:medium (wmode[:quality]).
Each mode: reload with that embed patch, wait for town + 20 s, then 3 x (5 s trace fps + 5 s CPU).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import perf  # noqa: E402
import render  # noqa: E402

results = []
for mode in sys.argv[1:]:
    b = B.Bot()
    if mode != "default":
        wmode, _, quality = mode.partition(":")
        extra = {"wmode": wmode}
        if quality:
            extra["quality"] = quality
        render.register(b.g.s, **extra)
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
    time.sleep(20)
    fps, cpu = [], []
    for _ in range(3):
        fps.append(perf.drawn_fps(b.g, 5)[0])
        cpu.append(perf.sample(5)["cpu_pct"])
    seen = bool(b.find("town_bar", 0.8))
    params = render.embed_params(b.g.s)
    results.append((mode, sum(fps) / 3, sum(cpu) / 3, seen, params.get("wmode"), params.get("quality")))
    print(f"{mode:14} fps {sum(fps)/3:5.1f} {fps}  cpu {sum(cpu)/3:5.1f}% {cpu}  bot sees town: {seen}  "
          f"embed wmode={params.get('wmode')} quality={params.get('quality')}", flush=True)
    b.g.s.close()
    import game
    game._lock_handle.close() if game._lock_handle else None
    game._lock_handle = None
