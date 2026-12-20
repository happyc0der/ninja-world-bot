"""Ninja Stars look-only 2 (2026-10-25): Top Kages -> NinjaStars, pick Reanimated Madara, open the
Kazekage node (the lit Wind one); screenshot + OCR the star panel. Never clicks a star."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import statehook
import ui
from modules import topkages

b = B.Bot()


def show(tag, t):
    img = b.shot(); img.save(f"shots/sb-{tag}.png")
    print("==", tag, [(g, [round(v) for v in bb]) for g, bb in ocr.groups(img, (0, 40, 1259, 640))][:50], flush=True)
    for _t, n, d, p in statehook.messages(t) or []:
        if "NijiaStar" in n or "SevenKing" in n:
            print("   ", n, p[:120].hex(), flush=True)


print("topkages open", topkages._open(b), flush=True)
b.g.click(70, 346)
time.sleep(3)
t = time.time()
b.g.click(439, 515)            # Pajeet (Kazekage star 2)
time.sleep(1.5)
show("star-pajeet", t)
t = time.time()
b.g.click(398, 312)            # the Kazekage (Wind) node
time.sleep(2.5)
show("star-kaze-pajeet", t)
b.g.move(1150, 620)
time.sleep(1)
ui.to_town(b)
print("done", flush=True)
