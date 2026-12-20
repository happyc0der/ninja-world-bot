"""Gather Spirits probe: checks modules/gatherspirits.py's reads. Presses Harvest once (free, no
dialog) if it's showing, then reads the Reset state; hovers Occult Techniques' card buttons for
their cost tips. Never clicks Reset, any Training, Activate or Practice."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
from modules import gatherspirits as G  # noqa
game._take_lock(wait=3600)                    # the Tournament module holds the game for 30 min
OUT = "shots/map/glow"
os.makedirs(OUT, exist_ok=True)


def show(img, tag):
    img.save(f"{OUT}/gather_probe_{tag}.png")
    print("==", tag, "centre", G.centre(img), "orbs", G.orbs(img), "free_resets", G.free_resets(img),
          "| raw", [repr(ocr.read(img, G.CENTRE_BOX, scale=s)) for s in (2, 3, 4, 5)],
          [repr(ocr.read(img, G.RESETS_BOX, scale=s)) for s in (2, 5)], flush=True)
    print("   window", [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (330, 60, 960, 570))], flush=True)


b = B.Bot()
print("open", G._open(b), flush=True)
img = b.shot(); show(img, "open")
if G.centre(img)[0] == "harvest":
    print("harvest pressed", G._press(b, "Harvest"), flush=True)
    img = G._wait(b, "reset") or b.shot(); show(img, "harvested")
kind, pos = G.centre(img)
if kind == "reset":
    b.g.move(*G.NEUTRAL); time.sleep(0.6); b.g.move(*pos); time.sleep(2)
    hov = b.shot(); hov.save(f"{OUT}/gather_probe_reset_hover.png")
    print("== reset hover", [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(hov, (0, 60, 1259, 640))
                             if any(k in t.lower() for k in ("spend", "gold", "coupon", "free", "cost", "reset", "silver"))], flush=True)
ui.to_town(b)
print("ot", G._open_ot(b), flush=True)
img = b.shot(); img.save(f"{OUT}/gather_probe_ot.png")
print("spirits", G.spirits(img), flush=True)
for y in G.CARD_YS:
    for x in G.CARD_XS:
        print("card", x, y, repr(ocr.read(img, (x - 38, y - 12, x + 38, y + 12))),
              repr(ocr.read(img, (x - 8, y - 32, x + 40, y - 11), scale=4)), flush=True)
for x, y in [(771, 436), (848, 436), (771, 552)]:
    print("tip", x, y, G.card_tip(b, x, y), repr(ocr.read(b.shot(), G.TIP_BOX))[:160], flush=True)
    b.shot().save(f"{OUT}/gather_probe_tip_{x}_{y}.png")
ui.to_town(b)
