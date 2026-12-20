"""Live check of fortify's direct path: up to N presses (default 1) via modules.fortify._run_direct,
with the before/after wallet. Usage: fortify_direct_try.py [N]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, statehook  # noqa
from modules import fortify as F
F.MAX_CLICKS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1
b = B.Bot()
import ui, direct
if "--open" in sys.argv:                  # build the Fortify UI once in this game load (rc 4 otherwise)
    print("fortify window:", ui.open_icon(b, "fortify", "title_fortify")); time.sleep(1); ui.to_town(b)
w0 = statehook.wallet() or {}
print("cooldown before:", F._cooldown())
t = time.time()
print("result:", F._run_direct(b), f"({time.time() - t:.1f} s)")
w1 = statehook.wallet() or {}
print("silver", w0.get("silver"), "->", w1.get("silver"), "| gold", w0.get("gold"), "->", w1.get("gold"))
for _t, _n, d, _p in statehook.messages(t, {"SC_SmithyStrengthenResponse"}) or []:
    print("reply", d)
