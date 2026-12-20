"""Look only: open Potency Advance, select each formation row in turn, save the view and print the
row brightness, the "Before Lv.N" header and the portrait name OCR. Presses no Use/Clear/Inherit.
Usage: potency_select.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook  # noqa
from modules import potency as P
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
b = B.Bot()
ui.to_town(b)
b.g.click(*P.ICON); time.sleep(2.5)
print("title:", ocr.read(b.shot(), P.TITLE_BOX))
pot = statehook.potency() or {}
for h in statehook.team() or []:
    b.g.click(P.ROW_X, P.ROW_Y0 + P.ROW_DY * h["row"]); time.sleep(1.0)
    img = b.shot(); img.save(os.path.join(out, f"row{h['row']}.png"))
    a = np.asarray(img.convert("L")).astype(float)
    bright = [round(a[P.ROW_Y0 + P.ROW_DY * r - 8:P.ROW_Y0 + P.ROW_DY * r + 8, 200:300].mean(), 1) for r in range(8)]
    p = pot.get(h["hero"]) or pot.get(str(h["hero"])) or {}
    print(h["row"], h["name"], "server potency", p.get("potency"), "| before", repr(ocr.read(img, (560, 148, 625, 168))),
          "| corner", repr(ocr.read(img, (330, 300, 380, 324))), "| portrait", repr(ocr.read(img, P.PORTRAIT_NAME)),
          "| rows", bright)
ui.to_town(b)
