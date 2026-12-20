"""Daily Task, views only: every card's name / condition / points / buttons, plus the Target slots."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import dailytask as D  # noqa
OUT = "shots/map/dt"; os.makedirs(OUT, exist_ok=True)
b = B.Bot()
ok = D._open(b) or D._open(b)
print("open", ok, flush=True)
if not ok:
    b.shot().save(f"{OUT}/not-open.png"); ui.to_town(b); sys.exit()
for i, (cx, cy) in enumerate(D.CARDS):
    img, d = D._select(b, cx, cy)
    img.save(f"{OUT}/card{i}.png")
    print(i, d, "| raw name:", repr(ocr.read(img, D.NAME_BOX)), "| btn groups:", [t for t, _ in ocr.groups(img, (500, 420, 1050, 530))], flush=True)
print("done box:", ocr.read(b.shot(), D.DONE_BOX))
print("targets:", D._target_names(b))
ui.to_town(b)
