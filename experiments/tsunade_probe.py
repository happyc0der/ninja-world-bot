"""Why does accepting 'Collect Pearl' at Tsunade press Continue instead of the quest's option line
(10-25 11:21, the second time)? Click the quest's NPC link exactly as quests.act() does, then only
LOOK: save the dialog and print every OCR group of the dialog area and what _wait_quest() decides.
Nothing in the dialog is pressed; the dialog is closed with to_town. 2026-10-25.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import ui
from modules import quests as Q

b = B.Bot()
print("town:", ui.to_town(b), flush=True)
q = Q.state()
names = [e["name"] for e in (q or {}).get("available", [])]
print("available:", names, flush=True)
img = Q.open_tab(b, "available")
spot, what = Q.find_accept_link(b, img, q)
print("link:", spot, what, flush=True)
if spot:
    b.g.click(*spot)
    for i in range(8):
        time.sleep(1.5)
        img = b.shot()
        img.save(f"shots/tsunade-{i}.png")
        groups = ocr.groups(img, (300, 250, 1050, 560), gap=6)
        print(f"== {i}:", [(t, box) for t, box in groups], flush=True)
        btn = Q.dialog_button(img, ["Accept Quest", "Accept", "Continue"])
        opts = [(t, round(max(Q._name_score(n, t) for n in names), 2)) for t, _ in ocr.groups(img, Q.OPTIONS_BOX, gap=6)] if names else []
        print("   button:", btn, "options in OPTIONS_BOX:", opts, flush=True)
        if btn or opts:
            break
ui.to_town(b)
print("done", flush=True)
