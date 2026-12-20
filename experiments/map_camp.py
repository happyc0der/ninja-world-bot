"""Cut Chakra Practice templates (window already open), then look at Guild Camp (views only)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ui  # noqa: E402
import vision  # noqa: E402

b = B.Bot()
img = b.shot()
print("dpr", img.info.get("dpr"))
for name, box in {"title_chakra_practice": (560, 52, 690, 78),
                  "chakra_free_zero": (368, 322, 418, 342),
                  "chakra_go": (342, 430, 400, 486),
                  "chakra_noanim": (316, 354, 336, 374)}.items():
    vision.save_template(img, box, name)
vision.template.cache_clear()
ui.to_town(b)
if not ui.open_icon(b, "guild", "title_guild"):
    sys.exit("guild window not found")
time.sleep(1.5)
b.g.click(476, 347)          # Barracks -> Guild Camp "Enter"
time.sleep(2.5)
os.makedirs("shots/map/guild", exist_ok=True)
b.shot().save("shots/map/guild/camp.png")
print("saved camp")
