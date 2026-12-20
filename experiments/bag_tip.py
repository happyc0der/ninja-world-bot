import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
b = B.Bot()
ui.to_town(b); ui.open_icon(b, "bag"); time.sleep(1.5)
for (x, y) in [(472, 158), (592, 158)]:
    for dx in range(0, 12, 2):
        b.g.move(x - 6 + dx, y - 3 + dx // 2); time.sleep(0.15)
    time.sleep(1.2)
    img = b.shot(); img.save(f"shots/map/bagtask/tip2-{x}.png")
    print(x, ocr.read(img, (x + 5, 40, min(1259, x + 360), 620)))
b.g.click(472, 158); time.sleep(0.8)
img = b.shot(); img.save("shots/map/bagtask/menu.png")
print("menu:", ocr.read(img, (420, 120, 560, 230)))
ui.to_town(b)
