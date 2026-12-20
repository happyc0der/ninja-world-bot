"""Look only: Check In -> the Login Points "Redeem" tab. Hovers every item on both pages and saves
each tooltip view with its OCR text; presses no Exchange. Usage: redeem_look.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, ocr, bagread  # noqa
import game
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
REDEEM_TAB = (388, 120)
NEXT_PAGE = (685, 479)
XS = (336, 450, 564, 678, 792, 906)
YS = (232, 362)
game._take_lock(wait=2400)
b = B.Bot()
if not ui.to_town(b) or not ui.open_icon(b, "checkin"):
    sys.exit("check-in not opened")
time.sleep(2)
b.g.click(*REDEEM_TAB); time.sleep(2)
for page in (1, 2):
    if page == 2:
        b.g.click(*NEXT_PAGE); time.sleep(1.5)
    b.shot().save(os.path.join(out, f"redeem_p{page}.png"))
    for r, y in enumerate(YS):
        for c, x in enumerate(XS):
            if page == 2 and (r or c > 3):
                continue
            bagread.hover(b, x, y)
            img = b.shot(); img.save(os.path.join(out, f"p{page}r{r}c{c}.png"))
            texts = [t for t, box in ocr.groups(img, (200, 60, 1100, 560))
                     if not (box[1] > 262 and box[1] < 312 and "oint" in t)]
            print(page, r, c, texts)
    b.g.move(1200, 600); time.sleep(0.5)
ui.to_town(b)
