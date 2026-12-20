import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
def drag(x1, y1, x2, y2):
    g = b.g; s = g.s
    px, py = g._page_xy(x1, y1); qx, qy = g._page_xy(x2, y2)
    s.send("Input.dispatchMouseEvent", type="mouseMoved", x=px, y=py); time.sleep(0.1)
    s.send("Input.dispatchMouseEvent", type="mousePressed", x=px, y=py, button="left", clickCount=1); time.sleep(0.2)
    for k in range(1, 11):
        s.send("Input.dispatchMouseEvent", type="mouseMoved", x=px + (qx - px) * k / 10, y=py + (qy - py) * k / 10, button="left", buttons=1); time.sleep(0.04)
    time.sleep(0.2)
    s.send("Input.dispatchMouseEvent", type="mouseReleased", x=qx, y=qy, button="left", clickCount=1)
img = b.shot()
if "raise" not in ocr.read(img, (310, 115, 930, 145)).lower():
    ui.to_town(b); pos = ui.find_icon(b.shot(), "spiritual_beast"); b.g.click(*pos); time.sleep(3); b.g.click(522, 98); time.sleep(2.5)
drag(395, 543, 455, 400); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/raise_dialog.png")
for t, bx in ocr.groups(img, (250, 100, 1000, 600)): print(round(bx[0]), round(bx[1]), t)
