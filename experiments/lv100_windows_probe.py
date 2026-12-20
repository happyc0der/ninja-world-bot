"""Lv100: open each new window from Functions (opening only sends its own info requests), save a
screenshot, print every server message that arrived (name + raw hex) and the window's OCR; press
nothing inside. 2026-10-25."""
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
for label in ("Samsara Land", "Six Paths Arcanum", "Forbidden Jutsu Lab", "Jinchuriki"):
    print("=====", label, flush=True)
    ui.to_town(b)
    t = time.time()
    ok = ui.open_function(b, label)
    time.sleep(4)
    img = b.shot()
    img.save(f"shots/lv100-{label.split()[0].lower()}.png")
    print("opened:", ok, flush=True)
    seen = set()
    for _t, name, d, payload in statehook.messages(t) or []:
        if name.startswith(("SC_Account", "SC_Backpack", "SC_Chat", "SC_Lobby_Heart", "SC_Counter")) or name in seen:
            continue
        seen.add(name)
        print(f"  {name}: {payload[:80].hex()}", flush=True)
    print("  ocr:", [t for t, _ in ocr.groups(img, (200, 60, 1100, 600))][:40], flush=True)
ui.to_town(b)
print("done", flush=True)
