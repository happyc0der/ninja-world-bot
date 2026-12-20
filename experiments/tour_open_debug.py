"""Debug: open the Functions panel and look for the Tournament entry (2026-10-25); no presses inside."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ui
import vision

b = B.Bot()
ui.to_town(b)
pos = ui.find_icon(b.shot(), "functions")
print("functions icon", pos, flush=True)
b.g.click(*pos)
time.sleep(1.5)
img = b.shot(); img.save("shots/fn-panel-now.png")
print("panel", vision.find(img, "functions_panel", 0.85), "fn_tournament", vision.find(img, "fn_tournament", 0.7),
      "label", ui.panel_label(img, "Tournament"), flush=True)
ui.to_town(b)
