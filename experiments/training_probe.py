import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
from modules import fights, arena  # noqa
OUT = "shots/map/training"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("open", ui.open_function(b, "Ninja Training")); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/main.png")
print("attempts", ocr.read(img, (800, 175, 930, 195)), "| stage title", ocr.read(img, (380, 150, 540, 180)))
hit = ui.find_text(img, (600, 505, 720, 540), "Challenge")
print("challenge", hit)
if hit:
    b.g.click(*hit)
    t = time.time(); last = None
    while time.time() - t < 150:
        img = b.shot(); s = fights.state(img)
        if s != last:
            img.save(f"{OUT}/{int(time.time()-t):03d}-{s}.png"); print(round(time.time()-t), s); last = s
        c = arena.result_confirm(img)
        if c:
            img.save(f"{OUT}/result.png"); print("result", arena.result_screen(img)); b.g.click(*c); break
        time.sleep(1)
    time.sleep(2)
    img = b.shot(); img.save(f"{OUT}/after.png")
    print("after:", ocr.read(img, (800, 175, 930, 195)), [t for t, _ in ocr.groups(img, (250, 140, 400, 480))][:12])
ui.to_town(b)
