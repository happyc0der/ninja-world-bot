"""Jade window (Upgrade -> Ninja Training -> Become Stronger -> page 2 -> Inlay Jade), views
only. Step 1: open it, save and OCR the whole screen, leave. Clicks only Upgrade, the Become
Stronger tab, the right arrow, the "Inlay Jade" card and the way out; every click inside the
Ninja Training window is preceded by a check that it is still on screen."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/jade"
os.makedirs(OUT, exist_ok=True)
TITLE = (530, 140, 730, 190)
UPGRADE, TAB, RIGHT = (40, 200), (356, 214), (947, 357)
b = B.Bot()


def training_up():
    return "training" in ocr.read(b.shot(), TITLE).lower()


def grab(name, box=(0, 40, 1259, 640)):
    b.g.move(1250, 645)
    time.sleep(0.6)
    img = b.shot()
    img.save(f"{OUT}/{name}.png")
    print(name, [(t, round((x[0] + x[2]) / 2), round((x[1] + x[3]) / 2)) for t, x in ocr.groups(img, box)], flush=True)
    return img


print("town", ui.to_town(b), flush=True)
b.g.click(*UPGRADE)
time.sleep(2)
for step in (TAB, RIGHT):
    if not training_up():
        print("Ninja Training not on screen: stopping", flush=True)
        ui.to_town(b)
        sys.exit(1)
    b.g.click(*step)
    time.sleep(1.5)
img = b.shot()
label = ocr.read(img, (480, 365, 630, 415)).lower()
print("card label", repr(label), flush=True)
if not ("inlay" in label or "jade" in label) or not training_up():
    img.save(f"{OUT}/no-card.png")
    print("no Inlay Jade card: stopping", flush=True)
    ui.to_town(b)
    sys.exit(1)
b.g.click(553, 350)
time.sleep(3)
grab("0-open")
JADE_TITLE = (590, 75, 750, 110)


def jade_up():
    return "jade" in ocr.read(b.shot(), JADE_TITLE).lower()


# step 2: select gear pieces (the middle list) and the Synth tab; never a jade, socket or button
for name, xy in (("kunai", (530, 185)), ("belt", (530, 475)), ("headband", (530, 243))):
    if not jade_up():
        print("Jade window gone: stopping", flush=True)
        break
    b.g.click(*xy)
    time.sleep(1.2)
    grab(f"1-{name}", (620, 160, 1030, 520))
if jade_up():
    b.g.click(980, 142)                        # Synth tab
    time.sleep(1.5)
    grab("2-synth")
print("ways out", ui.ways_out(b.shot())[:3], flush=True)
print("town", ui.to_town(b), flush=True)
