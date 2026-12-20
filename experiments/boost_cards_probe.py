"""Upgrade -> Ninja Training -> Become Stronger: page through the "Ways to Boost Combat Power"
cards and save each page (views only). The game code's "Additional" shortcuts (Tavern = Bar
Recruitment, Jade, MakeEquip, Accessory intensify...) are expected among them.
Clicks only Upgrade, the Become Stronger tab, the right arrow and the window's close; the
"Ninja Training" title is checked before every click and the probe stops if it's gone."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/boost_cards"
os.makedirs(OUT, exist_ok=True)
TITLE = (530, 140, 730, 190)
UPGRADE, TAB, RIGHT, CLOSE = (40, 200), (356, 214), (947, 357), (980, 180)
b = B.Bot()


def window_up():
    return "training" in ocr.read(b.shot(), TITLE).lower()


def grab(name):
    b.g.move(1250, 645)
    time.sleep(0.6)
    img = b.shot()
    img.save(f"{OUT}/{name}.png")
    print(name, [(t, round((x[0] + x[2]) / 2), round((x[1] + x[3]) / 2))
                 for t, x in ocr.groups(img, (280, 190, 1000, 480))], flush=True)


print("town", ui.to_town(b), flush=True)
b.g.click(*UPGRADE)
time.sleep(2)
if not window_up():
    print("Ninja Training didn't open", flush=True)
    b.shot().save(f"{OUT}/fail.png")
    sys.exit(1)
b.g.click(*TAB)
time.sleep(1.5)
grab("page0")
for i in range(1, 6):
    if not window_up():
        print("window gone: stopping", flush=True)
        sys.exit(1)
    b.g.click(*RIGHT)
    time.sleep(1.2)
    grab(f"page{i}")
if window_up():
    b.g.click(*CLOSE)
    time.sleep(1)
print("town", ui.to_town(b), flush=True)
