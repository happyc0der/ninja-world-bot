"""Why does the salary claim never get a server reply? Opens Character Info under the game lock,
reads the row, presses Receive exactly like modules/claims.py does, then asks the tap what the
server answered. Leaves a screenshot in shots/map/claims/."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game  # noqa: E402

game._take_lock(wait=2400)
import bot as B  # noqa: E402
import ocr  # noqa: E402
import statehook as S  # noqa: E402
import ui  # noqa: E402
from modules import claims  # noqa: E402

OUT = os.path.join("shots", "map", "claims")
os.makedirs(OUT, exist_ok=True)
b = B.Bot()


def rank_msgs():
    out = []
    for name in ("SC_MilitaryRank_MilitaryRankInfoRet", "SC_MilitaryRank_ReceiveSalaryRet"):
        d = S.latest(name)
        out.append((name, None if d is None else {k: v for k, v in d.items() if not k.startswith("_")}))
    return out


print("before:", rank_msgs())
print("due:", claims._due())
print("town:", ui.to_town(b))
b.g.click(*claims.AVATAR)
time.sleep(2.5)
img = b.shot()
img.save(os.path.join(OUT, "charinfo-before.png"))
print("title:", repr(ocr.read(img, (540, 92, 730, 130))))
print("row 740-830:", repr(ocr.read(img, (740, 228, 830, 262))))
print("box text:", repr(ocr.read(img, claims.SALARY_BOX)))
print("active:", ui.active(img, claims.SALARY_BOX, min_sat=60))
hit = ui.find_text(img, claims.SALARY_BOX, "Receive")
print("hit:", hit)
t0 = time.time()
if hit:
    b.g.click(*hit)
    time.sleep(2.5)
    after = b.shot()
    after.save(os.path.join(OUT, "charinfo-after.png"))
    print("popup text:", repr(ocr.read(after, (300, 150, 960, 520))[:300]))
    print("after click:", rank_msgs())
    print("reply since t0:", S.latest("SC_MilitaryRank_ReceiveSalaryRet", since=t0))
ui.to_town(b)
