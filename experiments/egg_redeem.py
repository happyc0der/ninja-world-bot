"""Smash Egg -> Shop -> page 3 -> redeem the Perfect Fruit Pack (18 candy; Keshav 10-23). The item
is confirmed by its tooltip first; a dialog that mentions gold is cancelled; success = a Perfect Fruit
Pack stack arriving in the bag. Usage: egg_redeem.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, bagread, statehook  # noqa
from modules import freebies as F
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
ITEM, REDEEM = (474, 238), (474, 293)
PACKS = {14100117, 14101107}
b = B.Bot()
ui.to_town(b)
if not F._open(b, "ev_egg_smash", "title_egg_smash", ("smashing eggs", "free egg", "smash egg")):
    sys.exit("egg window not found")
time.sleep(1)
b.g.click(808, 563); time.sleep(2.5)                  # Shop
for _ in range(2):
    b.g.click(686, 471); time.sleep(1.5)              # next page
img = b.shot(); img.save(os.path.join(out, "redeem_page.png"))
page = ocr.read(img, (600, 460, 670, 482)).replace(" ", "")
print("page:", page)
before = b.shot()
bagread.hover(b, *ITEM)
after = b.shot()
box = bagread.tooltip_box(before, after, *ITEM)
tip = " ".join(t for t, _ in ocr.groups(after, tuple(int(v) for v in box))) if box else ""
print("tooltip:", tip[:120])
if not page.startswith("3/3") or "perfect fruit pack" not in tip.lower():
    ui.to_town(b)
    sys.exit("not the Perfect Fruit Pack: nothing redeemed")
b.g.move(1200, 620); time.sleep(0.5)
t = time.time()
b.g.click(*REDEEM); time.sleep(2)
img = b.shot(); img.save(os.path.join(out, "redeem_after.png"))
words = " ".join(t2 for t2, _ in ocr.groups(img, (380, 180, 880, 460))).lower()
print("after Redeem:", words[:200])
if "gold" in words:
    for t2, bx in ocr.groups(img, (380, 180, 880, 460)):
        if "cancel" in t2.lower():
            b.g.click(int(bx[0] + bx[2]) // 2, int(bx[1] + bx[3]) // 2)
    ui.to_town(b)
    sys.exit("a gold dialog appeared: cancelled")
for word in ("Confirm", "OK", "Yes"):
    hit = ui.find_text(img, (380, 180, 880, 460), word)
    if hit:
        b.g.click(*hit); time.sleep(2); print("pressed", word); break
got = []
for _ in range(30):
    got = [it for _t, _n, d, _p in statehook.messages(t, {"SC_Backpack_SendThings", "SC_Backpack_InventoryNtf"}) or []
           for it in (d or {}).get("items", []) if it["template"] in PACKS]
    if got:
        break
    time.sleep(0.2)
print("pack in bag:", [(it.get("name"), it["quantity"]) for it in got])
print("server replies:", sorted({n for _t, n, d, _p in statehook.messages(t) or []})[:20])
b.shot().save(os.path.join(out, "redeem_done.png"))
ui.to_town(b)
