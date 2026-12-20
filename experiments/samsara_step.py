"""Samsara Land, one stage step by step (2026-10-25): open, Eternal Path, Normal's Challenge (picks
Normal for today: our power is under Scary's), then the stage list's Challenge; screenshots and the
replies after each click."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import lv100
import ocr
import statehook
import ui
from modules import samsara

b = B.Bot()


def show(tag, t):
    img = b.shot(); img.save(f"shots/sam-{tag}.png")
    print("==", tag, [g for g, _ in ocr.groups(img, (250, 100, 1010, 560))][:30], flush=True)
    for _t, n, d, p in statehook.messages(t) or []:
        if "Rebirth" in n or "Battle" in n or "Fight" in n:
            print("   ", n, str(d)[:200], flush=True)
    return img


print("open", samsara._open(b), "realm", samsara._realm(b), flush=True)
img = b.shot()
hit = lv100.button(img, (356, 400, 496, 435), "Challenge")
print("normal tile button", hit, flush=True)
t = time.time()
b.g.click(*hit)
time.sleep(3)
img = show("after-tile", t)
hit = lv100.button(img, (250, 100, 1010, 560), "Challenge")
print("stage button", hit, flush=True)
if hit:
    t = time.time()
    b.g.click(*hit)
    for k in range(4):
        time.sleep(2.5)
        show(f"after-stage{k}", t)
print("done", flush=True)
