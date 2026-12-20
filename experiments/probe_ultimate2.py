"""Map one Ultimate Challenge fight, 2026-10-21 (uses 1 of the 3 free daily challenges):
Challenge -> the battle-skip dialog -> its Cancel (= fight without skipping; TProcessorChallenge.
OnWindowCancel) -> wait out the fight pressing nothing -> confirm the result. Aborts if the
dialog's Cancel can't be read. Never presses the "+" (gold), a box, SKIP or the dialog's OK."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402
from modules import arena  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "probe")


def dump(bot, label, box=(0, 0, 1259, 650)):
    img = bot.shot()
    img.save(os.path.join(OUT, f"{label}.png"))
    print(f"--- {label}", flush=True)
    for text, (x1, y1, x2, y2) in ocr.groups(img, box):
        print(f"  ({x1:.0f},{y1:.0f})-({x2:.0f},{y2:.0f}) {text}", flush=True)
    return img


b = B.Bot()
ui.to_town(b)
print("open:", ui.open_function(b, "Ultimate Challenge"), flush=True)
time.sleep(4)
b.g.move(1150, 600)
img = b.shot()
print("title:", ocr.read(img, (557, 15, 705, 38)), "| challenges:", ocr.read(img, (478, 572, 522, 592), scale=4), flush=True)
b.g.click(647, 577)                                   # Challenge
time.sleep(2.5)
img = dump(b, "u2-after-challenge", (250, 100, 1010, 560))
cancel = ui.find_text(img, (250, 100, 1010, 560), "Cancel")
print("cancel:", cancel, flush=True)
if not cancel:
    ui.to_town(b)
    sys.exit("no Cancel on the dialog: aborted")
b.g.click(*cancel)
t0 = time.time()
res = None
while time.time() - t0 < 240:
    time.sleep(5)
    img = b.shot()
    if int(time.time() - t0) % 15 < 5:
        img.save(os.path.join(OUT, f"u3-fight-{int(time.time() - t0):03d}.png"))
    res = arena.result_screen(img)
    if res:
        dump(b, "u4-result")
        b.g.click(*arena.result_confirm(img))
        break
print("result:", res, "after", round(time.time() - t0), "s", flush=True)
time.sleep(3)
b.g.move(1150, 600)
dump(b, "u5-after", (300, 540, 720, 600))
ui.to_town(b)
print("done", flush=True)
