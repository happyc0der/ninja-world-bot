"""One supervised press of the Kaguya Power window's free-trial button (docs/vip.md 3):

- the window opens by its event-row label ("Kaguya Power"), state must be 0 (not activated);
- the pressed button is the one whose OCR text contains "free trial" -- TPFreeCell.BtnClick ->
  FreeBackFun -> CS_Dark_Bright_Get_Free, a no-argument packet with no confirm dialog;
- the paid activation ("Price Now: 500 Gold" / 688-6,688 gold) is never touched;
- gold is read before/after from the state hook and the reply SC_Dark_Bright_Get_Free
  (u32 error, 0 = trial started) plus the refreshed SC_Dark_Bright_Get_Info are printed.

Run: .venv/Scripts/python.exe experiments/kaguya_free.py
"""
import os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook as S  # noqa

b = B.Bot()
ui.to_town(b)
w0 = S.wallet()
gold0 = w0.get("gold")
print("gold before:", gold0, "coupons:", w0.get("coupons"))
info0 = S.latest("SC_Dark_Bright_Get_Info")
print("kaguya before:", info0)

# open the window from its event-row label (icons animate; labels don't)
img = b.shot()
hit = next((h for box in ((150, 0, 1259, 60), (150, 0, 1259, 120))
            for h in [ui.find_label(img, box, "Kaguya")] if h), None)
if not hit:
    img.save(os.path.join("shots", "kaguya_no_icon.png"))
    print("kaguya power label not found; screenshot saved")
    sys.exit(1)
b.g.click(hit[0], hit[1] - 22)
time.sleep(2.5)
img = b.shot()
title = ocr.read(img, (400, 20, 900, 70))
header = ocr.read(img, (380, 90, 1000, 120)).lower()   # "Current Kaguya Power Level: ..."
print("window title:", title, "| header:", header)
if "kaguya" not in title.lower() and "kaguya power level" not in header:
    img.save(os.path.join("shots", "kaguya_no_window.png"))
    print("window didn't open; screenshot saved")
    ui.to_town(b)
    sys.exit(1)

# the free-trial button: OCR text containing "trial" (the paid side says "price now" / gold sums)
groups = ocr.groups(img, (200, 60, 700, 500))
target = next(((x1 + x2) / 2, (y1 + y2) / 2, t) for t, (x1, y1, x2, y2) in groups
              if "trial" in t.lower())
print("free-trial button:", target)
assert not re.search(r"\d[\d,]*\s*gold", target[2].lower()), "button text mentions gold: abort"

t = time.time()
b.g.click(target[0], target[1])
reply = S.wait_for("SC_Dark_Bright_Get_Free", t, timeout=6)
time.sleep(2)
img = b.shot()
img.save(os.path.join("shots", "kaguya_after.png"))
print("screen after:", ocr.read(img, (200, 60, 1050, 540))[:500])
w1 = S.wallet()
print("gold after:", w1.get("gold"), "(was", gold0, ")")
info1 = S.wait_for("SC_Dark_Bright_Get_Info", t, timeout=6) or S.latest("SC_Dark_Bright_Get_Info")
print("kaguya after:", info1)
if reply:
    import struct
    err = struct.unpack_from(">i", reply.get("_raw", b"\x00\x00\x00\x00"))[0]
    print("SC_Dark_Bright_Get_Free error code:", err)
ui.to_town(b)
