"""Check In -> Redeem: press Exchange under the Epic Recruit Proof once (1 Login Point -> 1 Epic
proof, toward Pain). Saves what follows; a dialog is read and cancelled, never confirmed.
Usage: redeem_exchange.py OUTDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, ocr, statehook, ninjagoals  # noqa
import game
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
game._take_lock(wait=2400)
b = B.Bot()
if not ui.to_town(b) or not ui.open_icon(b, "checkin"):
    sys.exit("check-in not opened")
time.sleep(2)
b.g.click(388, 120); time.sleep(2)
img = b.shot(); img.save(os.path.join(out, "x_before.png"))
print("points", repr(ocr.read(img, (370, 534, 425, 552))))
h0 = ninjagoals.holdings()
t = time.time()
b.g.click(336, 432)                     # Exchange under the Epic Recruit Proof (page 1, row 2, col 1)
r = statehook.wait_for("SC_Mall_Buy", t, timeout=4)
time.sleep(1.5)
img = b.shot(); img.save(os.path.join(out, "x_after.png"))
print("SC_Mall_Buy:", r)
texts = ocr.groups(img, (250, 150, 1010, 520))
print([tx for tx, _ in texts])
if not r:
    for tx, box in texts:
        if "cancel" in tx.lower():
            b.g.click(int(box[0] + box[2]) // 2, int(box[1] + box[3]) // 2); time.sleep(1)
            print("dialog cancelled")
            break
time.sleep(1)
h1 = ninjagoals.holdings()
print("epic", h0 and h0["epic"], "->", h1 and h1["epic"], "| general", h0 and h0["general"], "->", h1 and h1["general"])
print("points after", repr(ocr.read(b.shot(), (370, 534, 425, 552))))
ui.to_town(b)
