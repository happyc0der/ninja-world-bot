"""Cut exact templates for the current monitor scale from a same-layout reference.

learn_scale.py REF.png   (REF = a 150% screenshot of the screen that's showing now)
Every template that matches REF at >= 0.9 is re-cut from the live screen at the same
game coordinates and saved to tpl/dpr<scale>/.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2, numpy as np
from PIL import Image
import vision
from game import Game

ref = Image.open(sys.argv[1]).convert("RGB"); ref.info["dpr"] = 150
live = Game().shot()
dpr = vision.dpr_of(live)
if dpr == vision.BASE_DPR:
    sys.exit("live screen is already at 150%")
os.makedirs(os.path.join(vision.TPL_DIR, f"dpr{dpr}"), exist_ok=True)
live_cv = vision.to_cv(live)
n = 0
for f in sorted(os.listdir(vision.TPL_DIR)):
    if not f.endswith(".png"):
        continue
    name = f[:-4]
    t = vision.template(name)
    r = cv2.matchTemplate(vision.to_cv(ref), t, cv2.TM_CCOEFF_NORMED)
    _, s, _, (x, y) = cv2.minMaxLoc(r)
    if s < 0.9:
        continue
    crop = live_cv[y:y + t.shape[0], x:x + t.shape[1]]
    # sanity: the live crop must still resemble the template
    sim = cv2.matchTemplate(cv2.GaussianBlur(crop, (3, 3), 0), cv2.GaussianBlur(t, (3, 3), 0), cv2.TM_CCOEFF_NORMED)[0][0]
    if sim < 0.7:
        print(f"skip {name}: live crop differs ({sim:.2f})")
        continue
    cv2.imwrite(os.path.join(vision.TPL_DIR, f"dpr{dpr}", f), crop)
    n += 1
print(f"saved {n} templates for {dpr}%")
