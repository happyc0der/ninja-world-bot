"""Yggdrasil: finish a stopped comprehension. Presses "Rewards" on "Comprehension finished"
(free: requests the settlement), then the settlement window's confirm, then leaves the scene.
Clicks only allowlisted labels with no Gold/Coupon/Buy/Spend text around them."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/ygg"
NEVER = ("gold", "coupon", "buy", "spend", "recharge", "vip")
ALLOW = ["rewards", "confirm", "ok", "sure", "receive", "claim", "close"]
b = B.Bot()


def look(tag):
    b.g.move(1250, 645); time.sleep(0.8)
    img = b.shot(); img.save(f"{OUT}/ygg_{tag}.png")
    g = [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (0, 40, 1259, 650))]
    print("==", tag, g, flush=True)
    return img, g


for step in range(4):
    img, g = look(f"settle{step}")
    if not any("yggdrasil" in t.lower() for t, _, _ in g) and not any("comprehen" in t.lower() for t, _, _ in g):
        break
    # popup buttons sit in the middle of the screen (not the scene's own Start / Main Scene / List)
    hits = [(t, x, y) for t, x, y in g if t.strip().lower().rstrip(".!") in ALLOW and 380 < x < 900 and 150 < y < 560]
    print("   candidates", hits, flush=True)
    if not hits:
        break
    t, x, y = hits[0]
    near = ocr.read(img, (max(0, x - 150), max(0, y - 40), min(1259, x + 150), min(650, y + 40))).lower()
    if any(w in near for w in NEVER):
        print("   refused", repr(near), flush=True)
        break
    print("   click", t, x, y, flush=True)
    b.g.click(x, y); time.sleep(3)
print("to_town", ui.to_town(b), flush=True)
look("settled_town")
