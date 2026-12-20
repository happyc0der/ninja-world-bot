import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import fights, arena  # noqa
b = B.Bot()
ui.open_function(b, "Lost Tower"); time.sleep(3); b.g.click(655, 440); time.sleep(3)
img = b.shot(); print("hp before", ocr.read(img, (300, 90, 460, 110)))
b.g.click(407, 500); time.sleep(2)                     # the green Stage 1 chest on the progress bar
img = b.shot(); img.save("shots/map/lost_tower/chest.png"); print("after chest:", ocr.read(img, (300, 150, 960, 520))[:200])
ui.ways_out(img) and None
b.g.click(553, 557)                                    # Challenge
t = time.time(); states = []
while time.time() - t < 240:
    img = b.shot(); s = fights.state(img)
    title = ocr.read(img, (540, 35, 720, 62)).lower()
    if not states or states[-1] != s:
        states.append(s); img.save(f"shots/map/lost_tower/p2-{len(states):02d}-{s}.png")
    c = arena.result_confirm(img)
    if c:
        print("result panel", arena.result_screen(img)); b.g.click(*c); time.sleep(2)
    if s == "victory":
        h = fights.find(img, "victory_confirm") or ui.find_text(img, (440, 220, 820, 400), "Confirm")
        if h: b.g.click(h[0], h[1])
    if (s == "town" or "ice mirage" in title) and time.time() - t > 15:
        break
    time.sleep(1)
print("states", states, round(time.time() - t))
img = b.shot(); img.save("shots/map/lost_tower/p2-end.png")
print("end title", ocr.read(img, (540, 35, 720, 62)), "| hp", ocr.read(img, (300, 90, 460, 110)))
