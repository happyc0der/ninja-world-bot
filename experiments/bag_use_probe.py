import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, bagread, ocr  # noqa
b = B.Bot(); ui.to_town(b); ui.open_icon(b, "bag"); time.sleep(1.5)
for i, (x, y) in enumerate(bagread.SLOTS):
    if bagread.item_name(b, x, y) == "Skip Card":
        b.g.click(x, y); time.sleep(0.8)
        img = b.shot(); print("menu:", ocr.lines(img, (x - 40, y - 40, x + 120, y + 80)))
        b.g.click(x + 25, y + 8); time.sleep(1.2)          # "Use" (first menu line)
        img = b.shot(); img.save("shots/map/bagtask/use-dialog.png")
        print("after Use:", ocr.lines(img, (250, 60, 1050, 600)))
        break
ui.to_town(b)
ui.open_icon(b, "daily_task"); time.sleep(1.5)
b.g.click(250, 132); time.sleep(0.8)
img = b.shot(); img.save("shots/map/bagtask/task-target-now.png")
print("target:", ocr.read(img, (220, 90, 720, 540)))
ui.to_town(b)
