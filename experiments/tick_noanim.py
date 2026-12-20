"""Open Chakra Practice, tick 'Do not play the animation' once, save the ticked checkbox template."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ui  # noqa: E402
import vision  # noqa: E402
from modules import chakra  # noqa: E402

b = B.Bot()
ui.to_town(b)
y = chakra._row(b.shot())
b.g.click(60, y)
print("opened", ui.wait_tpl(b, "title_chakra_practice", 8))
time.sleep(1)
img = b.shot()
print("unticked match", vision.find(img, "chakra_noanim", 0.85, region=chakra.NOANIM_BOX))
b.g.click(*chakra.NOANIM)
time.sleep(1)
img = b.shot()
img.save("shots/map/chakra2.png")
print("after click, unticked match", vision.find(img, "chakra_noanim", 0.85, region=chakra.NOANIM_BOX))
vision.save_template(img, (316, 354, 336, 374), "chakra_noanim_on")
ui.to_town(b)
