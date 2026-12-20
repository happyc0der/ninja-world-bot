import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ocr, ui  # noqa
OUT = "shots/map/ms"
b = B.Bot()
ui.to_town(b)
ui.open_function(b, "Master&Slave"); time.sleep(4)
img = b.shot(); img.save(f"{OUT}/q1.png"); print("title:", ocr.read(img, (510, 85, 750, 118)))
b.g.click(382, 438); time.sleep(2.5)
img = b.shot(); img.save(f"{OUT}/q2-press.png"); print("after press title:", ocr.read(img, (510, 85, 750, 118)))
