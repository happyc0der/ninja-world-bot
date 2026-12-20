import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/claims"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
def dump(name):
    img = b.shot(); img.save(f"{OUT}/{name}.png")
    print("==", name, [t for t, _ in ocr.groups(img, (0, 30, 1259, 640))][:60])
ui.to_town(b)
b.g.click(60, 82); time.sleep(2.5); dump("avatar")
ui.to_town(b)
b.g.click(55, 168); time.sleep(2.5); dump("svip")
ui.to_town(b)
ui.open_icon(b, "arena", "title_arena"); time.sleep(1.5); dump("arena")
print("chest label:", ocr.read(b.shot(), (430, 145, 560, 168)))
ui.to_town(b)
