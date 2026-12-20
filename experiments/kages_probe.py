"""Top Kages, views only: hover Practice / Auto / Challenge / Mystical Shadow / NinjaStars."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
print("opened", ui.open_function(b, "Top Kages")); time.sleep(3)
for name, (x, y) in {"practice": (347, 465), "auto": (415, 465), "challenge": (650, 500),
                     "shadow": (68, 398), "stars": (70, 344), "x1": (490, 500)}.items():
    b.g.move(x, y); time.sleep(1.5)
    img = b.shot(); img.save(f"{OUT}/kages_hover_{name}.png")
    print("==", name, [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (0, 0, 1259, 600))][:40], flush=True)
ui.to_town(b)
