"""Lv100, third look (2026-10-25): Six Paths practice panel, Samsara's Wheel of Fate and Rinne Six
Paths panels, the Lab's per-bar research popups (hover only), Jinchuriki Battle's My Jinchuriki
and one beast's Info. Opens panels only; presses nothing that acts."""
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


def dump(tag, t, box=(150, 40, 1259, 640)):
    img = b.shot()
    img.save(f"shots/lv100q-{tag}.png")
    seen = set()
    for _t, name, d, payload in statehook.messages(t) or []:
        if name.startswith(SKIP) or name in seen:
            continue
        seen.add(name)
        print(f"  {name}: {payload[:120].hex()}", flush=True)
    print("  ocr:", [x for x, _ in ocr.groups(img, box)][:60], flush=True)


def step(tag, click=None, wait=3, hover=None):
    t = time.time()
    if click:
        b.g.click(*click)
    if hover:
        b.g.move(*hover)
    time.sleep(wait)
    print("==", tag, flush=True)
    dump(tag, t)


ui.to_town(b)
if ui.open_function(b, "Six Paths Arcanum"):
    time.sleep(2)
    step("sixpaths-practice", (836, 517))
ui.to_town(b)
if ui.open_function(b, "Samsara Land"):
    time.sleep(2)
    step("samsara-page1", (425, 443))
    step("samsara-wheel", (804, 538))
    ui.to_town(b)
    if ui.open_function(b, "Samsara Land"):
        time.sleep(2)
        step("samsara-page1b", (425, 443), wait=2)
        step("samsara-rinne", (897, 538))
ui.to_town(b)
if ui.open_function(b, "Forbidden Jutsu Lab"):
    time.sleep(2)
    step("lab-jutsu", (713, 538))
    for i, x in enumerate((392, 552, 712, 872)):
        step(f"lab-bar{i + 1}", hover=(x, 320), wait=1.5)
ui.to_town(b)
if ui.open_function(b, "Jinchuriki Battle"):
    time.sleep(2)
    step("jbattle-my", (225, 80))
    ui.to_town(b)
    if ui.open_function(b, "Jinchuriki Battle"):
        time.sleep(2)
        step("jbattle-info", (624, 322))
ui.to_town(b)
print("done", flush=True)
