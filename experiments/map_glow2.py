import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/glow"
b = B.Bot()
def dump(name):
    img = b.shot(); img.save(f"{OUT}/{name}.png")
    print(f"== {name}:", [(t, round(bx[0]), round(bx[1])) for t, bx in ocr.groups(img, (150, 40, 1250, 640))][:70], flush=True)
print("RtH", ui.open_function(b, "Road to Hokage")); time.sleep(3); dump("road_to_hokage2"); ui.to_town(b)
pos = ui.find_icon(b.shot(), "spiritual_beast"); b.g.click(*pos); time.sleep(3)
b.g.click(522, 98); time.sleep(2.5); dump("beast_raise"); ui.to_town(b)
ui.open_icon(b, "fortify", "title_fortify"); time.sleep(1)
b.g.click(428, 140); time.sleep(1.5); b.g.click(319, 177); time.sleep(1.5); b.g.click(470, 192); time.sleep(1.5)
dump("refine_pajeet_before")
b.g.click(714, 479); time.sleep(2.5)
dump("refine_pajeet_after")
