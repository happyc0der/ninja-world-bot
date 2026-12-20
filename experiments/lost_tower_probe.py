import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import fights, arena  # noqa
OUT = "shots/map/lost_tower"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
img = b.shot()
if "ice mirage" not in ocr.read(img, (540, 35, 720, 62)).lower():
    ui.open_function(b, "Lost Tower"); time.sleep(3); b.g.click(655, 440); time.sleep(3)
hit = ui.find_text(b.shot(), (500, 540, 610, 570), "Challenge")
print("challenge", hit)
b.g.click(*(hit or (553, 557)))
t = time.time(); last = None
while time.time() - t < 120:
    img = b.shot(); s = fights.state(img)
    if s != last:
        img.save(f"{OUT}/{int(time.time()-t):03d}-{s}.png"); print(round(time.time()-t), s); last = s
    c = arena.result_confirm(img)
    if c:
        img.save(f"{OUT}/result.png"); print("result", arena.result_screen(img)); b.g.click(*c); break
    if s == "victory":
        h = fights.find(img, "victory_confirm") or ui.find_text(img, (440, 220, 820, 400), "Confirm")
        img.save(f"{OUT}/victory.png"); print("victory"); 
        if h: b.g.click(h[0], h[1])
        break
    time.sleep(1)
time.sleep(3)
img = b.shot(); img.save(f"{OUT}/after.png")
print("after:", [t for t, _ in ocr.groups(img, (300, 80, 960, 580))][:30])
