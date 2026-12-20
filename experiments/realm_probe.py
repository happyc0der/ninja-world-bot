"""Realms, views only: open it, read the page (realm name, the 5 rounds, buttons), page left with
the arrow until the pages stop changing, hover Reset for its tooltip, leave. Clicks only the
Realm icon and the page arrow. Never: Challenge, Cont. CHL, Reset, a round."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/realm"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()


def look(tag):
    b.g.move(1250, 645); time.sleep(0.8)
    img = b.shot(); img.save(f"{OUT}/{tag}.png")
    g = [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (240, 100, 1040, 580))]
    print("==", tag, g, flush=True)
    return img, g


print("open", ui.open_icon(b, "realm", "title_realms"), flush=True)
time.sleep(2)
img, g = look("page0")
b.g.move(633, 392); time.sleep(1.5)
h = b.shot(); h.save(f"{OUT}/reset_hover.png")
print("== reset hover", [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(h, (0, 60, 1259, 640))
                         if any(k in t.lower() for k in ("gold", "reset", "free", "spend", "attempt", "time"))], flush=True)
prev = None
for k in range(1, 9):
    b.g.click(298, 492)                      # the left page arrow
    time.sleep(2)
    img, g = look(f"page-{k}")
    names = [t for t, x, y in g if "realm" in t.lower()]
    if names and names == prev:
        print("pages stop changing", flush=True)
        break
    prev = names
print("to_town", ui.to_town(b), flush=True)
