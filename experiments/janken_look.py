"""Look only: Bar -> the PurpleSoul Janken button, click it once, save the next screens and their
text. If a dialog shows, it is cancelled (nothing confirmed). Usage: janken_look.py OUTDIR [soul]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr  # noqa
from modules import janken
out = sys.argv[1]
soul = sys.argv[2] if len(sys.argv) > 2 else "purple_soul"
os.makedirs(out, exist_ok=True)
b = B.Bot()
print("bar:", janken.open_bar(b))
btn = janken._soul_button(b, soul)
print("button:", btn)
if btn:
    b.shot().save(os.path.join(out, "j_before.png"))
    b.g.click(*btn)
    for i, wait in enumerate((1.5, 3)):
        time.sleep(wait)
        img = b.shot(); img.save(os.path.join(out, f"j_after{i}.png"))
        texts = ocr.groups(img, (200, 60, 1100, 600))
        print(i, [t for t, _ in texts])
    for t, box in ocr.groups(b.shot(), (200, 60, 1100, 600)):
        if "cancel" in t.lower():
            b.g.click(int(box[0] + box[2]) // 2, int(box[1] + box[3]) // 2); print("cancelled"); break
ui.to_town(b)
