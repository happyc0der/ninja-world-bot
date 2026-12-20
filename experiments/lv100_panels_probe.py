"""Lv100, second look: the sub-panels of each new window. Clicks only navigation tiles/tabs (a
panel's own name), never a challenge, practice, claim, explore, spin or upgrade button. Saves a
screenshot per step and prints the server messages that arrived. 2026-10-25."""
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

b = B.Bot()
SKIP = ("SC_Account", "SC_Backpack", "SC_Chat", "SC_Lobby_Heart", "SC_Counter", "SC_Friend", "SC_Mail")


def dump(tag, t):
    img = b.shot()
    img.save(f"shots/lv100p-{tag}.png")
    seen = set()
    for _t, name, d, payload in statehook.messages(t) or []:
        if name.startswith(SKIP) or name in seen:
            continue
        seen.add(name)
        print(f"  {name}: {payload[:120].hex()}", flush=True)
    print("  ocr:", [x for x, _ in ocr.groups(img, (150, 40, 1259, 640))][:60], flush=True)


def step(tag, click=None, wait=3):
    t = time.time()
    if click:
        b.g.click(*click)
    time.sleep(wait)
    print("==", tag, flush=True)
    dump(tag, t)


# Samsara Land: the three areas
for name, pos in (("reincpath", (770, 435)), ("sixpaths", (585, 256)), ("eternal", (425, 443))):
    ui.to_town(b)
    t = time.time()
    if not ui.open_function(b, "Samsara Land"):
        print("Samsara Land not opened"); break
    time.sleep(2)
    step("samsara-" + name, pos)

# Six Paths Arcanum
ui.to_town(b)
t = time.time()
print("six paths opened:", ui.open_function(b, "Six Paths Arcanum"), flush=True)
time.sleep(2)
print("==", "sixpaths-main"); dump("sixpaths-main", t)

# Forbidden Jutsu Lab: the Blood stage map, then the practice panel
ui.to_town(b)
t = time.time()
if ui.open_function(b, "Forbidden Jutsu Lab"):
    time.sleep(2)
    step("lab-blood", (491, 245))
    ui.to_town(b)
    if ui.open_function(b, "Forbidden Jutsu Lab"):
        time.sleep(2)
        step("lab-jutsu", (713, 538))

# Jinchuriki Battle
ui.to_town(b)
t = time.time()
print("jinchuriki battle opened:", ui.open_function(b, "Jinchuriki Battle"), flush=True)
time.sleep(2)
print("==", "jbattle-main"); dump("jbattle-main", t)
ui.to_town(b)
print("done", flush=True)
