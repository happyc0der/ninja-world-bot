"""Map one Ninja Training fight, 2026-10-21 (uses 1 of the free weekly attempts): Stage 1 ->
Challenge -> capture whatever opens (dialog / fight) -> wait the fight out pressing nothing ->
confirm the result. Aborts on any dialog that mentions gold/coupons/cost. Never presses "+",
SKIP or a dialog's OK. Watchdog 6 min (started once the game lock is held)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402
from experiments import probekit as P  # noqa: E402
from modules import arena  # noqa: E402

b = B.Bot()                                            # waits for the bot's lock
P.watchdog(360)
if not P.town(b):
    sys.exit("not in town: left alone")
print("open:", ui.open_function(b, "Ninja Training"), flush=True)
time.sleep(4)
b.g.move(1150, 630)
img = b.shot()
print("attempts:", ocr.read(img, (800, 175, 935, 193), scale=3), flush=True)
b.g.click(312, 164)                                    # Stage 1 tab
time.sleep(1.5)
b.g.click(661, 521)                                    # Challenge
time.sleep(2.5)
img = P.dump(b, "t1-after-challenge", (250, 100, 1010, 560))
words = " ".join(t.lower() for t, _ in ocr.groups(img, (250, 100, 1010, 560)))
if any(w in words for w in ("gold", "coupon", "spend", "cost")):
    P.town(b)
    sys.exit("a cost dialog appeared: aborted")
t0, res = time.time(), None
while time.time() - t0 < 240:
    img = b.shot()
    res = arena.result_screen(img)
    if res:
        P.dump(b, "t3-result")
        b.g.click(*arena.result_confirm(img))
        break
    if int(time.time() - t0) % 20 < 3:
        img.save(os.path.join(P.OUT, f"t2-fight-{int(time.time() - t0):03d}.png"))
    time.sleep(3)
print("result:", res, "after", round(time.time() - t0), "s", flush=True)
time.sleep(3)
b.g.move(1150, 630)
P.dump(b, "t4-after", (250, 100, 1010, 560))
P.town(b)
print("done", flush=True)
