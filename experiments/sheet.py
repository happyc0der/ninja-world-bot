"""Contact sheet of mapped screens: sheet.py OUT.png IMG [IMG ...] [--crop x1,y1,x2,y2] [--scale S]"""
import argparse
import os

from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("imgs", nargs="+")
ap.add_argument("--crop", default="170,40,1075,600")
ap.add_argument("--scale", type=float, default=0.8)
ap.add_argument("--cols", type=int, default=2)
a = ap.parse_args()
box = tuple(map(int, a.crop.split(",")))
w, h = round((box[2] - box[0]) * a.scale), round((box[3] - box[1]) * a.scale)
rows = (len(a.imgs) + a.cols - 1) // a.cols
sheet = Image.new("RGB", (a.cols * w, rows * (h + 16)), "white")
d = ImageDraw.Draw(sheet)
for i, p in enumerate(a.imgs):
    x, y = (i % a.cols) * w, (i // a.cols) * (h + 16)
    sheet.paste(Image.open(p).convert("RGB").crop(box).resize((w, h), Image.LANCZOS), (x, y + 16))
    d.text((x + 4, y + 2), os.path.basename(os.path.dirname(p)) + "/" + os.path.basename(p), fill="black")
sheet.save(a.out)
print(sheet.size)
