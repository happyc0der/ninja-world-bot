"""Try Mount Myoboku Wood Stone stage 1 once, 2026-10-21 (clearing it unlocks Senjutsu Lv.1
training): open Mount Myoboku -> Wood Fairyland "Enter Challenge" -> the first stage portrait ->
capture -> a "Challenge"-type button if one shows (aborts on any gold/coupon/cost wording) ->
wait the fight out pressing nothing -> confirm. Never presses SKIP, "+" or gold. Watchdog 6 min."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402
from experiments import probekit as P  # noqa: E402
from experiments.probe_senjutsu import open_myoboku  # noqa: E402
from modules import arena  # noqa: E402

b = B.Bot()                                            # waits for the bot's lock
P.watchdog(360)
if not P.town(b):
    sys.exit("not in town: left alone")
print("open:", open_myoboku(b), flush=True)
time.sleep(4)
b.g.click(*(ui.find_text(b.shot(), (600, 400, 760, 450), "Enter Challenge", exact=False) or (690, 430)))
time.sleep(3)
b.g.click(408, 313)                                    # Wood Stone stage 1 portrait
time.sleep(2.5)
b.g.move(1150, 630)
img = P.dump(b, "w1-stage1", (250, 80, 1010, 600))
groups = ocr.groups(img, (250, 80, 1010, 600))
words = " ".join(t.lower() for t, _ in groups)
if any(w in words for w in ("gold", "coupon", "spend", "cost")):
    P.town(b)
    sys.exit("cost wording on screen: aborted")
btn = next((((x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in groups
            if t.strip().lower() in ("challenge", "fight", "start", "battle")), None)
print("button:", btn, flush=True)
if btn:
    b.g.click(*btn)
    time.sleep(2.5)
t0, res = time.time(), None
while time.time() - t0 < 240:
    img = b.shot()
    res = arena.result_screen(img)
    if res:
        P.dump(b, "w3-result")
        b.g.click(*arena.result_confirm(img))
        break
    if int(time.time() - t0) % 20 < 3:
        img.save(os.path.join(P.OUT, f"w2-fight-{int(time.time() - t0):03d}.png"))
    time.sleep(3)
print("result:", res, "after", round(time.time() - t0), "s", flush=True)
time.sleep(3)
b.g.move(1150, 630)
P.dump(b, "w4-after", (250, 80, 1010, 600))
P.town(b)
print("done", flush=True)
