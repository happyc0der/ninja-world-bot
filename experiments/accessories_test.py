"""Live test of modules/accessories.py. `dry`: open the window and select each planned piece,
press nothing. `n N`: the real thing, at most N presses."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, statehook  # noqa
from modules import accessories as acc
mode = sys.argv[1] if len(sys.argv) > 1 else "dry"
acc.DRY = mode == "dry"
if mode == "n":
    acc.MAX_PRESSES = int(sys.argv[2])
game._take_lock(wait=3000)
b = B.Bot()
print("gold/coupons before", acc._currency(), "spar", acc.jades.bag_templates().get(acc.SPAR), flush=True)
t = time.time()
print(acc.run(b), flush=True)
print("took", round(time.time() - t), "s; gold/coupons after", acc._currency(), "spar", acc.jades.bag_templates().get(acc.SPAR), flush=True)
