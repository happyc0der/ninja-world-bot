"""Jinchuriki Battle look-only 2: "My Jinchuriki" (a page request), print the page, open our
beast's Info panel (client-only) and screenshot it; close. No Occupy / Release / Snatch."""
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

SLOT_CELL = {1: (624, 322), 2: (273, 333), 3: (483, 480), 4: (317, 583), 5: (941, 329), 6: (71, 400),
             7: (798, 480), 8: (985, 583), 9: (1170, 467)}
b = B.Bot()
ui.to_town(b)
t = time.time()
print("opened:", ui.open_function(b, "Jinchuriki Battle"), flush=True)
d = statehook.wait_for("SC_SummonBattle_Field_Ret", t, timeout=8)
print("page 1 my_page", (d or {}).get("my_page"), "points", (d or {}).get("points"), flush=True)
me = (statehook.wallet() or {}).get("name")
print("me:", me, flush=True)
t = time.time()
b.g.click(225, 80)
d = statehook.wait_for("SC_SummonBattle_Field_Ret", t, timeout=8)
print({k: v for k, v in (d or {}).items() if k != "beasts"}, flush=True)
mine = None
for x in (d or {}).get("beasts", []):
    print("  ", x["page"], x["slot"], x["name"], x["uid"], x["level"], "EMPTY" if x["empty"] else "",
          time.strftime("%m-%d %H:%M", time.localtime(x["end"])) if x["end"] else "", flush=True)
    if me and x["name"] == me:
        mine = x
time.sleep(1)
img = b.shot(); img.save("shots/jb-mypage.png")
if mine:
    b.g.click(*SLOT_CELL[mine["slot"]])
    time.sleep(1.5)
    img = b.shot(); img.save("shots/jb-mine.png")
    print("panel:", [g for g, _ in ocr.groups(img, (440, 60, 820, 570))], flush=True)
    b.g.click(796, 95)
    time.sleep(1)
ui.to_town(b)
print("done", flush=True)
