"""Claim the Kaguya Power Daily Benefit Pack (free while a subscription/trial is active).

The window is already open from kaguya_free.py (or opened here by its label). The Claim
button sits right of the "Daily Benefit Pack" chest; the press sends the client's own
CS_Dark_Bright_Get_Reward and the reply SC_Dark_Bright_Get_Reward (u32 error) is read.
Gold/silver/bag are printed before and after. Run: experiments/kaguya_claim.py
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, vision, statehook as S  # noqa

b = B.Bot()
w0 = S.wallet()
bag0 = S.bag() or {}
print("before: gold", w0.get("gold"), "silver", w0.get("silver"), "bag", len(bag0))

# find the open Kaguya window, else open it from the event-row label
img = b.shot()
if "kaguya" not in ocr.read(img, (380, 90, 1000, 120)).lower():
    ui.to_town(b)
    hit = ui.find_label(b.shot(), (150, 0, 1259, 120), "Kaguya")
    if not hit:
        print("kaguya label not found")
        sys.exit(1)
    b.g.click(hit[0], hit[1] - 22)
    time.sleep(2.5)

img = b.shot()
img.save(os.path.join("shots", "kaguya_claim_before.png"))
# the Claim button: OCR "Claim" in the upper-right area near the Daily Benefit Pack chest
hit = ui.find_text(img, (850, 150, 1080, 230), "claim")
if not hit:
    print("no Claim button (already claimed today?)")
    print(ocr.read(img, (700, 130, 1100, 250)))
    sys.exit(0)
t = time.time()
b.g.click(*hit)
r = S.wait_for("SC_Dark_Bright_Get_Reward", t, timeout=6)
time.sleep(2)
img = b.shot()
img.save(os.path.join("shots", "kaguya_claim_after.png"))
print("reply:", r and r.get("_raw", b"").hex())
print("screen:", ocr.read(img, (200, 60, 1100, 400))[:400])
w1 = S.wallet()
bag1 = S.bag() or {}
new = {uid: it for uid, it in bag1.items() if uid not in bag0}
print("after: gold", w1.get("gold"), "silver", w1.get("silver"))
print("new bag items:", [(it.get("name"), it.get("quantity")) for it in new.values()])
ui.to_town(b)
