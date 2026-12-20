"""Contact sheet of recorded frames: recsheet.py OUT.png [FIRST_HHMMSS] [LAST_HHMMSS] [COLS] [STEP]"""
import os
import sys

from PIL import Image, ImageDraw

out = sys.argv[1]
first = sys.argv[2] if len(sys.argv) > 2 else "000000"
last = sys.argv[3] if len(sys.argv) > 3 else "999999"
cols = int(sys.argv[4]) if len(sys.argv) > 4 else 6
step = int(sys.argv[5]) if len(sys.argv) > 5 else 1
fs = [f for f in sorted(os.listdir("rec")) if first <= f.split("-")[-1][:6] <= last][::step]
w, h = 315, 163
rows = (len(fs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * w, max(1, rows) * (h + 12)), "white")
d = ImageDraw.Draw(sheet)
for i, f in enumerate(fs):
    x, y = (i % cols) * w, (i // cols) * (h + 12)
    sheet.paste(Image.open("rec/" + f).resize((w, h)), (x, y + 12))
    d.text((x + 2, y), f, fill="black")
sheet.save(out)
print(len(fs), "frames", sheet.size)
