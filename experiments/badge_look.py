"""Badge shop look-only (2026-10-25): Tournament window, then its Badge Shop; screenshots + replies."""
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
from modules import badgeshop as M

b = B.Bot()
ui.to_town(b)
print("tournament", ui.open_panel_item(b, "functions", "functions_panel", "fn_tournament"), flush=True)
time.sleep(2)
img = b.shot(); img.save("shots/badge-1.png")
hit = ui.find_text(img, M.SHOP_BOX, "Badge Shop", exact=False)
print("badge shop text", hit, [g for g, _ in ocr.groups(img, (330, 395, 500, 445))], flush=True)
t = time.time()
b.g.click(*(hit or M.SHOP_BTN))
time.sleep(3)
img = b.shot(); img.save("shots/badge-2.png")
for _t, n, d, p in statehook.messages(t) or []:
    print("  ", n, str(d)[:120], flush=True)
print([g for g, _ in ocr.groups(img, (200, 60, 1100, 600))][:40], flush=True)
ui.to_town(b)
