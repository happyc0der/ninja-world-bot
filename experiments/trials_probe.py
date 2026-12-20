import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import trials as T  # noqa
b = B.Bot()
print("open:", T._open(b))
for trial, y in T.ROWS.items():
    for mode, pos in T.MODES.items():
        b.g.click(T.ROW_X, y); time.sleep(1.0); b.g.click(*pos); time.sleep(1.0)
        img = b.shot()
        print(trial, mode, "| challenged:", repr(ocr.read(img, T.CHALLENGED_BOX)), "| buttons:", [t for t, _ in ocr.groups(img, (870, 195, 980, 310))])
img.save("shots/map/trials_probe.png")
print("list:", [t for t, _ in ocr.groups(img, (235, 140, 455, 270))])
ui.to_town(b)
