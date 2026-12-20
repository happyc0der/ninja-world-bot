"""Fortify -> MakeEquip, views only: open the tab, then for each slot type on the left save the
list (filter off: every recipe with its "*N" count), and leave. Clicks only the Fortify icon,
the MakeEquip tab, the slot icons and the close; never a list row or CreateEquipment.

Every click is preceded by a check that the Fortify window is still on screen; the probe stops
the moment it isn't. 2026-10-22 19:18: the first version clicked an empty recipe row after
ticking "Be able to be forged" (nothing forgeable), the window closed, and the blind clicks
that followed wandered into the Arena (its 5-gold "add a challenge chance" dialog showed; not
confirmed, nothing spent) before to_town reloaded the page."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
from modules.fortify import in_fortify
game._take_lock(wait=1800)
OUT = "shots/map/makeequip"
os.makedirs(OUT, exist_ok=True)
SLOTS = [(300, 181), (300, 225), (300, 268), (300, 311), (300, 355), (300, 398), (300, 441), (300, 484)]
b = B.Bot()


def grab(name):
    b.g.move(1250, 645)
    time.sleep(0.6)
    img = b.shot()
    img.save(f"{OUT}/{name}.png")
    print(name, [(t, round((x[0] + x[2]) / 2), round((x[1] + x[3]) / 2))
                 for t, x in ocr.groups(img, (260, 150, 1000, 520))], flush=True)
    return img


def click(x, y):
    if not in_fortify(b.shot()):
        print("Fortify window gone: stopping", flush=True)
        ui.to_town(b)
        sys.exit(1)
    b.g.click(x, y)


print("open", ui.open_icon(b, "fortify", "title_fortify"), flush=True)
time.sleep(2)
img = b.shot()
tab = ui.find_text(img, (580, 120, 690, 160), "MakeEquip") or (636, 139)
click(*tab)
time.sleep(1.5)
grab("0-tab")
for i, (x, y) in enumerate(SLOTS):
    click(x, y)
    time.sleep(1.2)
    grab(f"slot{i}")
print("to_town", ui.to_town(b), flush=True)
