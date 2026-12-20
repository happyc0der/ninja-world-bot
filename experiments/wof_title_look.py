"""Read-only look at the Wheel of Fate window near its 10/24 end: does Pajeet's collection score
(My Diamonds / shop_points) reach the 50-title milestone, and is the title claimable in the
"Reward Display" / Title Display? Prints the decoded SC_FateRoulette_LoadInfoRet, the window's
right-side labels and the Title Display tab. No presses beyond opening windows.

Run: experiments/wof_title_look.py
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook as S  # noqa
from modules import freebies

b = B.Bot()
info = S.latest("SC_FateRoulette_LoadInfoRet")
print("fate state:", info)

if not freebies._open(b, "ev_wheel_of_fate", "title_wheel_of_fate",
                      ("lucky stars", "remaining chances", "wheel of fate")):
    print("wheel of fate: not running")
    ui.to_town(b)
    sys.exit(1)
time.sleep(1.5)
img = b.shot()
img.save(os.path.join("shots", "wof_title_look.png"))
print("right side:", ocr.read(img, (930, 180, 1259, 580))[:400])
# Title Display tab (right, under Wheel Shop)
hit = ui.find_text(img, (1000, 330, 1200, 420), "title", exact=False)
if hit:
    t = time.time()
    b.g.click(*hit)
    time.sleep(2)
    img = b.shot()
    img.save(os.path.join("shots", "wof_title_display.png"))
    print("title display:", ocr.read(img, (300, 100, 1259, 600))[:600])
ui.to_town(b)
