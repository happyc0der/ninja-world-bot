"""Look only: Potency Advance -> select formation row 3 (Naruto on 10-23) -> Clear -> click the
first pill cell the server grid lists, then save the view; presses no Use. Clear again after.
Usage: potency_cell.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook  # noqa
from modules import potency as P
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
b = B.Bot()
ui.to_town(b)
b.g.click(*P.ICON); time.sleep(2.5)
b.g.click(P.ROW_X, P.ROW_Y0 + P.ROW_DY * 3); time.sleep(1)
b.g.click(*P.CLEAR); time.sleep(0.6)
cell = next(c for c in statehook.potency_grid() if c.get("pill"))
print("cell", cell["name"], cell["quantity"], "page", cell["page"], "slot", cell["slot"])
print("page ok", P._page(b, cell["page"]))
b.shot().save(os.path.join(out, "pc_before.png"))
b.g.click(P.CELLS_X[cell["slot"] % 5], P.CELLS_Y[cell["slot"] // 5]); time.sleep(1.2)
img = b.shot(); img.save(os.path.join(out, "pc_after.png"))
print([t for t, _ in ocr.groups(img, (300, 330, 860, 560))])
b.g.click(*P.CLEAR); time.sleep(0.6)
ui.to_town(b)
