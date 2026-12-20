"""Views only: Crusade lobby -> Shadow Clone (read, cancel) -> Quick Join (see what happens, then leave)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision  # noqa
from modules import crusade as C  # noqa
OUT = "shots/map/crusade"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
ui.open_panel_item(b, "functions", "functions_panel", "fn_ninja_crusade"); time.sleep(2)
img = b.shot(); img.save(f"{OUT}/lobby.png"); print("state", C.state(img))
hit = vision.find(img, "crusade_shadow_clone", 0.8)
print("shadow clone btn", hit)
if hit:
    b.g.click(hit[0], hit[1]); time.sleep(2)
    img = b.shot(); img.save(f"{OUT}/shadow_clone.png")
    print("== shadow clone:", [t for t, _ in ocr.groups(img, (150, 40, 1250, 640))][:60])
    ui.to_town(b)
    ui.open_panel_item(b, "functions", "functions_panel", "fn_ninja_crusade"); time.sleep(2)
hit = vision.find(b.shot(), "crusade_quick_join", 0.8)
print("quick join btn", hit)
if hit:
    b.g.click(hit[0], hit[1]); time.sleep(3)
    img = b.shot(); img.save(f"{OUT}/quick_join.png")
    print("== quick join:", C.state(img), [t for t, _ in ocr.groups(img, (150, 40, 1250, 640))][:60])
