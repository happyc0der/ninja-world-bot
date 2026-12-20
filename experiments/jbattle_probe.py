"""Jinchuriki Battle look-only (2026-10-25): open the map, decode the page, then click each of the
9 cells' "Info" (opens the beast panel: client-only, nothing sent), screenshot + OCR the panel, and
close it with its X. Never presses Occupy / Grab / Release."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import statehook
import ui

CELLS = [(71, 400), (273, 333), (624, 322), (941, 329), (483, 480), (798, 480), (1170, 467), (317, 583), (985, 583)]
b = B.Bot()
ui.to_town(b)
t = time.time()
print("opened:", ui.open_function(b, "Jinchuriki Battle"), flush=True)
d = statehook.wait_for("SC_SummonBattle_Field_Ret", t, timeout=8)
print({k: v for k, v in (d or {}).items() if k != "beasts"}, flush=True)
for x in (d or {}).get("beasts", []):
    print("  ", x["slot"], x["name"], x["level"], "empty" if x["empty"] else "", time.strftime("%m-%d %H:%M", time.localtime(x["end"])), flush=True)
time.sleep(1)
for i, (x, y) in enumerate(CELLS):
    b.g.click(x, y)
    time.sleep(1.5)
    img = b.shot()
    img.save(f"shots/jb-cell{i + 1}.png")
    print(f"cell {i + 1} {(x, y)}:", [g for g, _ in ocr.groups(img, (300, 100, 960, 560))][:30], flush=True)
    outs = ui.ways_out(img)
    inner = [o for o in outs if not (o[0] > 1200 and o[1] < 50)]
    print("   ways out:", outs[:4], flush=True)
    if inner:
        b.g.click(inner[0][0], inner[0][1])
        time.sleep(1)
    else:
        print("   no panel close found: stopping", flush=True)
        break
ui.to_town(b)
print("done", flush=True)
