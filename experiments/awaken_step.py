"""One free explore on statue 2 (its timer is up per the server), screenshots after it (2026-10-25)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import statehook
from modules import awaken

b = B.Bot()
t0 = time.time()
print("open", awaken._open(b), flush=True)
st = (statehook.wait_for("S2C_Awaken_Get_Idolum_Info", t0, timeout=6) or {}).get("statues")
print(st, flush=True)
img = b.shot()
print("labels", [awaken._label(img, t) for t in (1, 2, 3)], flush=True)
if st and st[2]["next_free"] <= time.time() and awaken._label(img, 2).lower().replace(" ", "").startswith("freeexplore"):
    t = time.time()
    b.g.click(awaken.BUTTON_X[2], awaken.BUTTON_Y)
    for k, dt in enumerate((0.7, 1.5, 3, 5)):
        time.sleep(dt - (time.time() - t) if dt > time.time() - t else 0)
        im = b.shot(); im.save(f"shots/awaken-after{k}.png")
        print(k, round(time.time() - t, 1), [g for g, _ in ocr.groups(im, (150, 100, 1100, 620))][:25], flush=True)
    print(statehook.latest("S2C_Awaken_Search_Idolum_Info", t), flush=True)
    img = b.shot()
    print("labels", [awaken._label(img, t) for t in (1, 2, 3)], flush=True)
print("done", flush=True)
