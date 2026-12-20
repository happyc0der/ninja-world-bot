"""Accessory enhance window, views only: Team -> Accessories tab -> the green up-arrow on the main
character's first accessory (TProcessorWindowHeros.SlotsAdvancedEquipOnClick opens the Accessory
window, TYPE_Additional_Accessory). Saves and OCRs it, then leaves. Clicks only the Team icon,
the Accessories tab, that arrow and the way out; the Team window's title is checked before each
click inside it. Never Enhance, A.Forge, Convert or any "Adv" button."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/accessory"
os.makedirs(OUT, exist_ok=True)
TEAM_TITLE = (560, 50, 750, 90)
ACC_TAB, FIRST_ARROW = (512, 96), (428, 191)
b = B.Bot()


def team_up():
    return "team" in ocr.read(b.shot(), TEAM_TITLE).lower()


def grab(name, box=(0, 40, 1259, 640)):
    b.g.move(1250, 645)
    time.sleep(0.6)
    img = b.shot()
    img.save(f"{OUT}/{name}.png")
    print(name, [(t, round((x[0] + x[2]) / 2), round((x[1] + x[3]) / 2)) for t, x in ocr.groups(img, box)], flush=True)
    return img


print("open", ui.open_icon(b, "team"), flush=True)
time.sleep(2)
for name, xy in (("1-acc-tab", ACC_TAB), ("2-window", FIRST_ARROW)):
    if not team_up():
        print("Team window not on screen: stopping", flush=True)
        grab("stopped")
        ui.to_town(b)
        sys.exit(1)
    b.g.click(*xy)
    time.sleep(2.5)
    grab(name)
print("ways out", ui.ways_out(b.shot())[:3], flush=True)
print("town", ui.to_town(b), flush=True)
