"""S.Ability (General Star) window, views only: open it from the bottom bar, save and read it,
leave. Clicks only the S.Ability icon and the window's close."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/sability"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("open", ui.open_icon(b, "sability"), flush=True)
time.sleep(2.5)
b.g.move(1250, 645); time.sleep(0.6)
img = b.shot(); img.save(f"{OUT}/window.png")
print([(t, round((x[0] + x[2]) / 2), round((x[1] + x[3]) / 2)) for t, x in ocr.groups(img, (0, 40, 1259, 640))], flush=True)
print("ways out", ui.ways_out(img)[:3], flush=True)
print("to_town", ui.to_town(b), flush=True)
