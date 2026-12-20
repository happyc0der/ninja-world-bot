"""One pass after the evening events: Global Arena (one free challenge) and Master/Slave (Catch list)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ga_ms"
os.makedirs(OUT, exist_ok=True)


def dump(img, name, box=(150, 30, 1250, 640)):
    img.save(f"{OUT}/{name}.png")
    print(f"== {name}:", [t for t, _ in ocr.groups(img, box)][:60])


b = B.Bot()
print("GA open:", ui.open_function(b, "Global Arena")); time.sleep(2)
img = b.shot(); dump(img, "ga-main")
# challenge the opponent ranked just above us: the figure over the "No.<n>" plate with the next-best rank
plates = [(t, bx) for t, bx in ocr.groups(img, (0, 200, 1259, 620)) if t.strip().startswith("No.")]
print("plates:", plates)
ui.to_town(b)
print("MS open:", ui.open_function(b, "Master Slave")); time.sleep(2)
img = b.shot(); dump(img, "ms-main")
hit = ui.find_text(img, (260, 430, 750, 470), "Catch")
print("catch:", hit)
if hit:
    b.g.click(*hit); time.sleep(2)
    dump(b.shot(), "ms-catch")
ui.to_town(b)
