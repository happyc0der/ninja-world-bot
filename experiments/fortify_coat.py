import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import fortify as F  # noqa
b = B.Bot()
ui.open_icon(b, "fortify", "title_fortify"); time.sleep(1)
F.click_in_window(b, 322, 140, 1.2)
F.click_in_window(b, F.NINJA_X, F.NINJA_Y0 + 1 * F.NINJA_DY, 1.0)
img = b.shot(); print("gear list:", [t for t, _ in ocr.groups(img, (375, 160, 570, 520))])
F.click_in_window(b, F.GEAR_X, F.GEAR_Y0 + 3 * F.GEAR_DY, 1.0)
img = b.shot(); img.save("shots/map/fortify_coat.png")
print("locked?", F.locked(img), "| btn active?", ui.active(img, F.FORTIFY_BTN, min_sat=60))
print("panel:", ocr.read(img, (595, 160, 990, 520))[:400])
ok = F.fortify_once(b)
img = b.shot(); img.save("shots/map/fortify_coat_after.png")
print("fortified?", ok, "| msg:", ocr.read(img, (420, 240, 760, 320))[:200])
ui.to_town(b)
