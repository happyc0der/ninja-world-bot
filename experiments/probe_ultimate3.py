"""Ultimate Challenge, 2026-10-21: why the fight request is refused (screens right after the
skip dialog's Cancel, to catch the floating error text), then the Formation view (look only)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402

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
ui.open_function(b, "Ultimate Challenge")
time.sleep(4)
b.g.move(1150, 600)
b.g.click(647, 577)                                   # Challenge
time.sleep(2)
img = b.shot()
cancel = ui.find_text(img, (250, 100, 1010, 560), "Cancel")
print("cancel:", cancel, flush=True)
if cancel:
    b.g.click(*cancel)
    for k in range(4):
        time.sleep(0.6)
        dump(b, f"u6-after-cancel-{k}", (250, 150, 1010, 560))
print("challenges:", ocr.read(b.shot(), (478, 572, 522, 592), scale=4), flush=True)
b.g.click(862, 70)                                    # Formation (look only)
time.sleep(2.5)
b.g.move(1150, 630)
dump(b, "u7-formation")
ui.to_town(b)
print("done", flush=True)
