import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision  # noqa
from modules import crusade as C  # noqa
OUT = "shots/map/crusade"
b = B.Bot()
ui.to_town(b)
ui.open_panel_item(b, "functions", "functions_panel", "fn_ninja_crusade"); time.sleep(2)
C.press(b, "crusade_create_team"); time.sleep(3)
img = b.shot(); print("state", C.state(img))
inv = ui.find_text(img, (1180, 280, 1259, 305), "Invite")
print("invite", inv)
b.g.click(*(inv or (1222, 292))); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/invite.png")
print("== invite:", [t for t, _ in ocr.groups(img, (150, 40, 1250, 640))][:70])
