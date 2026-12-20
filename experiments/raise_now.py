"""Raise one beast (Common Training, silver only) with the tick checks the module will use."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
src = (int(sys.argv[1]), int(sys.argv[2])); dst = (int(sys.argv[3]), int(sys.argv[4]))

def drag(x1, y1, x2, y2):
    g = b.g; s = g.s
    px, py = g._page_xy(x1, y1); qx, qy = g._page_xy(x2, y2)
    s.send("Input.dispatchMouseEvent", type="mouseMoved", x=px, y=py); time.sleep(0.1)
    s.send("Input.dispatchMouseEvent", type="mousePressed", x=px, y=py, button="left", clickCount=1); time.sleep(0.2)
    for k in range(1, 11):
        s.send("Input.dispatchMouseEvent", type="mouseMoved", x=px + (qx - px) * k / 10, y=py + (qy - py) * k / 10, button="left", buttons=1); time.sleep(0.04)
    time.sleep(0.2)
    s.send("Input.dispatchMouseEvent", type="mouseReleased", x=qx, y=qy, button="left", clickCount=1)

def bright(img, x, y):
    return sum(1 for dx in range(-8, 9) for dy in range(-8, 9) if min(img.getpixel((x + dx, y + dy))[:3]) > 150)

ui.to_town(b)
b.g.click(*ui.find_icon(b.shot(), "spiritual_beast")); time.sleep(3)
b.g.click(522, 98); time.sleep(2.5)
b.g.move(1150, 470); time.sleep(0.5)
drag(*src, *dst); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/raise_mode.png")
title = ocr.read(img, (560, 125, 700, 152)).lower()
ticks = [bright(img, 424, y) for y in (368, 392, 414, 437)]
print("title:", title, "ticks:", ticks, flush=True)
if len(sys.argv) < 6 and "raise" in title and ticks[0] >= 8 and max(ticks[1:]) <= 2:
    b.g.click(481, 479); time.sleep(3)
    b.g.move(1150, 470); time.sleep(0.5)
    img = b.shot(); img.save(f"{OUT}/raise_after.png")
    for t, bx in ocr.groups(img, (250, 100, 1000, 600)): print(round(bx[0]), round(bx[1]), t)
else:
    print("NOT pressed")
ui.to_town(b)
