"""Views only: the Ramen Shop, its make button, cost and tooltip; the top-bar gold/coupons."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui, vision, bagread  # noqa
b = B.Bot(); ui.to_town(b)
img = b.shot()
print("top bar:", ocr.groups(img, (0, 6, 340, 32)))
print("open:", ui.open_panel_item(b, "functions", "functions_panel", "fn_ramen_shop", "title_ramen_shop"))
time.sleep(1.5)
img = b.shot(); img.save("shots/map/ramen_now.png")
for t, box in ocr.groups(img, (180, 40, 1080, 610)):
    print(round(box[0]), round(box[1]), t)
hit = vision.find(img, "ramen_make_gold", 0.8)
print("make button template:", hit)
if hit:
    b.g.move(900, 600); time.sleep(0.4); before = b.shot()
    bagread.hover(b, int(hit[0]), int(hit[1])); after = b.shot(); after.save("shots/map/ramen_tip.png")
    box = bagread.tooltip_box(before, after, int(hit[0]), int(hit[1]))
    print("tooltip:", box, ocr.read(after, box) if box else None)
ui.to_town(b)
