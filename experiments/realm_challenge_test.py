"""Realms: does Challenge work on a KO'd round? Opens Realms on its current page, reads it,
presses Challenge if lit, reads any skip dialog before answering (confirm only if it doesn't
mention a skip card / gold / coupons / spend / consume), plays the stage out with
realm.clear_stage, then reads the window again. Never: Reset, Cont. CHL."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui, vision  # noqa
from modules import realm as R  # noqa
game._take_lock(wait=1800)
OUT = "shots/map/realm"
os.makedirs(OUT, exist_ok=True)
b = B.Bot()


def look(tag):
    b.g.move(1250, 645); time.sleep(0.8)
    img = b.shot(); img.save(f"{OUT}/{tag}.png")
    g = [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (0, 40, 1259, 640))]
    print("==", tag, [x for x in g if 230 < x[1] < 1050 and 100 < x[2] < 580], flush=True)
    return img, g


print("open", ui.open_icon(b, "realm", "title_realms"), flush=True)
time.sleep(2)
img, g = look("test-before")
hit = vision.find(img, "realm_challenge", 0.85)
lit = bool(hit) and ui.active(img, (int(hit[0]) - 35, int(hit[1]) - 10, int(hit[0]) + 35, int(hit[1]) + 10), 60)
print("challenge", hit, "lit", lit, flush=True)
if not lit:
    ui.to_town(b); sys.exit("Challenge not lit")
b.g.click(hit[0], hit[1])
time.sleep(1.5)
img, g = look("test-after-challenge")
q = vision.find(img, "arena_skip_dialog", 0.85)
if q:
    text = ocr.read(img, (int(q[0]) - 260, int(q[1]) - 60, int(q[0]) + 260, int(q[1]) + 100)).lower()
    print("skip dialog:", repr(text), flush=True)
    if any(w in text for w in ("card", "gold", "coupon", "spend", "consume")):
        c = ui.find_text(img, (int(q[0]) - 260, int(q[1]) + 60, int(q[0]) + 260, int(q[1]) + 160), "Cancel")
        print("costs something: cancel", c, flush=True)
        if c:
            b.g.click(*c)
    else:
        print("battle_step ->", ui.battle_step(b, "realm"), flush=True)
log = []
print("clear_stage ->", R.clear_stage(b, log), log, flush=True)
time.sleep(2)
look("test-after-stage")
print("to_town", ui.to_town(b), flush=True)
