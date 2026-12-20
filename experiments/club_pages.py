"""Look only: in Ninja Club, select every card on pages 1-3 (selecting just shows its details) and
print its name, recruited/locked tag and the lower panel's text (Recruit cost). Presses no Recruit,
Upgrade, Transform or top-up."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr  # noqa
out = sys.argv[1]
b = B.Bot()
ui.to_town(b)
hit = ui.find_text(b.shot(), (820, 50, 960, 80), "Club", exact=False)
b.g.click(*((hit[0], hit[1] - 25) if hit else (889, 40)))
time.sleep(2.5)
assert "club" in ocr.read(b.shot(), (520, 5, 740, 50)).lower(), "Ninja Club not open"
CARD_X, CARD_YS = 80, (95, 205, 312, 420, 530)
for page in range(3):
    for i, y in enumerate(CARD_YS):
        b.g.click(CARD_X, y)
        time.sleep(1.0)
        img = b.shot()
        img.save(os.path.join(out, f"p{page + 1}c{i + 1}.png"))
        name = ocr.read(img, (240, 505, 600, 555))
        tag = ocr.read(img, (30, 110 + 108 * i, 135, 135 + 108 * i))
        lower = ocr.read(img, (665, 440, 1015, 560))
        grade = ocr.read(img, (520, 80, 610, 115))
        print(f"p{page + 1} c{i + 1}: name={name!r} tag={tag!r} grade={grade!r} lower={lower!r}", flush=True)
    b.g.click(122, 608)                       # next page
    time.sleep(1.5)
ui.to_town(b)
