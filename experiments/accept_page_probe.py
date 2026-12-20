"""Why does quests not see the Accept Quest button that its own snapshot shows (10-25 11:56 and
12:00)? Walk to the quest NPC, click the green option line as act() does (it only opens the quest's
page), then print the raw OCR of the button row from live frames for 12 s. Accept Quest is never
pressed; back to town at the end. 2026-10-25.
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
img = Q.open_tab(b, "available")
spot, what = Q.find_accept_link(b, img, q)
print("link:", spot, what, flush=True)
b.g.click(*spot)
t0 = time.time()
clicked = False
while time.time() - t0 < 30:
    img = b.shot()
    g = Q.green_options(img)
    if g and not clicked:
        print(f"{time.time() - t0:5.1f}s green rows {g}: clicking the first", flush=True)
        b.g.click(*g[0])
        clicked, t1 = True, time.time()
        continue
    if clicked:
        print(f"{time.time() - t1:5.1f}s after: groups {ocr.groups(img, Q.DIALOG_BOX)} button "
              f"{Q.dialog_button(img, ['Accept Quest', 'Accept', 'Continue'])}", flush=True)
        if time.time() - t1 > 12:
            img.save("shots/accept-page-live.png")
            break
    time.sleep(0.5)
ui.to_town(b)
print("done", flush=True)
