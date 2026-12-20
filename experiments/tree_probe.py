import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision  # noqa
OUT = "shots/map/tree"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()
print("guild:", ui.open_icon(b, "guild", "title_guild")); time.sleep(1.5)
img = b.shot(); img.save(f"{OUT}/guild.png")
print("info:", ocr.read(img, (195, 140, 390, 350)))
tabs = [(t, [round(v) for v in bx]) for t, bx in ocr.groups(img, (440, 105, 990, 140))]
print("tabs:", tabs)
tt = vision.find(img, "guild_treasure_tree_tab", 0.8)
hit = next(((bx[0] + bx[2]) / 2 for t, bx in tabs if "tree" in t.lower()), None)
x = hit or (tt[0] if tt else 920)
b.g.click(x, 122); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/tree.png")
for t, bx in ocr.groups(img, (180, 100, 1000, 600)): print(round(bx[0]), round(bx[1]), t)
