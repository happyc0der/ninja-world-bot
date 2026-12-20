"""Look only: open Wheel of Fate and Smash Egg the way freebies does, save each window and its
text; press nothing inside. Usage: events_look.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr  # noqa
from modules import freebies as F
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
b = B.Bot()
for name, args in (("wheel", ("ev_wheel_of_fate", "title_wheel_of_fate", ("lucky stars", "remaining chances", "wheel of fate"))),
                   ("egg", ("ev_egg_smash", "title_egg_smash", ("smashing eggs", "free egg", "smash egg")))):
    ui.to_town(b)
    ok = F._open(b, *args)
    time.sleep(1.5)
    img = b.shot(); img.save(os.path.join(out, f"{name}.png"))
    print(name, "opened:", ok)
    print([t for t, _ in ocr.groups(img, (150, 40, 1259, 640))])
ui.to_town(b)
