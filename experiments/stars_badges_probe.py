"""Look-only (2026-10-25): the Top Kages map's buttons (NinjaStars), the Ninja Star window it opens,
and the Tournament window (its badge shop button). Opens windows only; no star, buy or match press."""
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


def show(tag, t, box=(0, 40, 1259, 640)):
    img = b.shot(); img.save(f"shots/sb-{tag}.png")
    print("==", tag, [(g, [round(v) for v in bb]) for g, bb in ocr.groups(img, box)][:45], flush=True)
    for _t, n, d, p in statehook.messages(t) or []:
        if any(k in n for k in ("NijiaStar", "SevenKing", "TopTeam")):
            print("   ", n, p[:80].hex(), flush=True)
    return img


t = time.time()
print("topkages open", topkages._open(b), flush=True)
img = show("topkages", t)
hit = ui.find_text(img, (0, 40, 1259, 640), "NinjaStars", exact=False) or ui.find_text(img, (0, 40, 1259, 640), "Ninja Star", exact=False)
print("ninja star button", hit, flush=True)
if hit:
    t = time.time()
    b.g.click(*hit)
    time.sleep(3)
    show("ninjastar", t)
ui.to_town(b)
t = time.time()
print("tournament open", ui.open_panel_item(b, "functions", "functions_panel", "fn_tournament"), flush=True)
time.sleep(3)
show("tournament", t)
ui.to_town(b)
print("done", flush=True)
