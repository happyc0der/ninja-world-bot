"""Gacha look-only (2026-10-25): open Functions -> Gacha (the client sends its two read-only info
requests), print the replies raw, screenshot; then the Archive button if found by OCR. No draws."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import ocr
import statehook
import ui

b = B.Bot()
ui.to_town(b)
t = time.time()
print("opened:", ui.open_function(b, "Gacha"), flush=True)
time.sleep(3)
img = b.shot(); img.save("shots/gacha-main.png")
for _t, name, d, payload in statehook.messages(t) or []:
    if "Recruit" in name:
        print(f"  {name}: {len(payload)} bytes {payload[:400].hex()}", flush=True)
print("  ocr:", [(x, bb) for x, bb in ocr.groups(img, (100, 40, 1259, 640))][:50], flush=True)
if not any("Recruit_Info" in n for _t, n, _d, _p in statehook.messages(t) or []):
    # first open of a game load only builds the windows: open again
    ui.to_town(b)
    t = time.time()
    print("reopened:", ui.open_function(b, "Gacha"), flush=True)
    time.sleep(3)
    img = b.shot(); img.save("shots/gacha-main2.png")
    for _t, name, d, payload in statehook.messages(t) or []:
        if "Recruit" in name:
            print(f"  {name}: {len(payload)} bytes {payload[:400].hex()}", flush=True)
    print("  ocr:", [(x, bb) for x, bb in ocr.groups(img, (100, 40, 1259, 640))][:50], flush=True)
ui.to_town(b)
print("done", flush=True)
