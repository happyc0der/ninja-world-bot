"""Contact sheet with a coordinate grid, for reading button positions off screenshots.

gridsheet.py OUT.png NAME [NAME ...]   (NAME = shots/map/NAME/0-main.png, or a path)
Grid lines every 50 game px, labelled every 100.
"""
import os
import sys

from PIL import Image, ImageDraw

CROP = (100, 20, 1160, 640)
SCALE = 0.6
COLS = 2

out_path, names = sys.argv[1], sys.argv[2:]
w, h = round((CROP[2] - CROP[0]) * SCALE), round((CROP[3] - CROP[1]) * SCALE)
rows = (len(names) + COLS - 1) // COLS
sheet = Image.new("RGB", (COLS * w, rows * (h + 16)), "white")
d = ImageDraw.Draw(sheet)
for i, n in enumerate(names):
    p = n if n.endswith(".png") else f"shots/map/{n}/0-main.png"
    im = Image.open(p).convert("RGB").crop(CROP).resize((w, h), Image.LANCZOS)
    g = ImageDraw.Draw(im)
    for gx in range(150, CROP[2], 50):
        x = (gx - CROP[0]) * SCALE
        g.line([(x, 0), (x, h)], fill=(0, 255, 255) if gx % 100 == 0 else (0, 140, 140), width=1)
        if gx % 100 == 0:
            g.text((x + 2, 2), str(gx), fill=(255, 255, 0))
    for gy in range(50, CROP[3], 50):
        y = (gy - CROP[1]) * SCALE
        if y < 0:
            continue
        g.line([(0, y), (w, y)], fill=(0, 255, 255) if gy % 100 == 0 else (0, 140, 140), width=1)
        if gy % 100 == 0:
            g.text((2, y + 2), str(gy), fill=(255, 255, 0))
    x0, y0 = (i % COLS) * w, (i // COLS) * (h + 16)
    sheet.paste(im, (x0, y0 + 16))
    d.text((x0 + 4, y0 + 2), os.path.basename(os.path.dirname(p)) if not n.endswith(".png") else n, fill="black")
sheet.save(out_path)
print(sheet.size)
