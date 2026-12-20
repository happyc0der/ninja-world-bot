"""Realms: press Challenge once (if lit) and screenshot + read every second for 12 s, to see
what a challenge of the selected round gives (the skip choice is remembered, so the result
shows directly). Reads vitality and EXP before and after. Never: Reset, Cont. CHL."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui, vision  # noqa
OUT = "shots/map/realm"
b = B.Bot(lock=False)                     # watch without the lock; take it once auto-play is over


def stats(img):
    return ocr.read(img, (100, 80, 300, 104)), ocr.read(img, (760, 636, 940, 650), scale=4)


for _ in range(40):                       # Keshav's story auto-play blocks realm fights
    if "auto-play" not in ocr.read(b.shot(), (130, 104, 300, 124)).lower().replace(" ", "-"):
        break
    time.sleep(30)
game._take_lock(wait=1800)
print("open", ui.open_icon(b, "realm", "title_realms"), flush=True)
time.sleep(2)
b.g.move(1250, 645); time.sleep(0.6)
img = b.shot()
print("before: vitality/exp", stats(img), flush=True)
hit = vision.find(img, "realm_challenge", 0.85)
if not hit or not ui.active(img, (int(hit[0]) - 35, int(hit[1]) - 10, int(hit[0]) + 35, int(hit[1]) + 10), 60):
    ui.to_town(b); sys.exit("Challenge not lit")
b.g.click(hit[0], hit[1])
for k in range(12):
    time.sleep(1)
    img = b.shot(); img.save(f"{OUT}/watch{k:02d}.png")
    g = [t for t, x in ocr.groups(img, (200, 60, 1060, 600))]
    print(k, g[:25], flush=True)
    q = vision.find(img, "arena_skip_dialog", 0.85)
    if q:
        print("   skip dialog again:", repr(ocr.read(img, (int(q[0]) - 260, int(q[1]) - 60, int(q[0]) + 260, int(q[1]) + 100))), flush=True)
        break
print("after: vitality/exp", stats(b.shot()), flush=True)
print("to_town", ui.to_town(b), flush=True)
