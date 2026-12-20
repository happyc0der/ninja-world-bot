"""Live test of modules/jades.py. `dry`: navigate and check every planned jade by its tooltip,
click no jade or socket. `one`: the real thing for one ninja (HEROES_PER_RUN = 1); `all`: for every fielded ninja."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, statehook  # noqa
from modules import jades
mode = sys.argv[1] if len(sys.argv) > 1 else "dry"
jades.DRY = mode == "dry"
jades.HEROES_PER_RUN = 5 if mode in ("dry", "all") else 1
game._take_lock(wait=3000)
b = B.Bot()
info = statehook.latest("SC_Account_CharInfoNtf")
print("gold/coupons/silver before", info.get("gold"), info.get("coupons"), info.get("silver"), flush=True)
t = time.time()
print(jades.run(b), flush=True)
print("took", round(time.time() - t), "s", flush=True)
for _t, name, d, _p in statehook.messages(t, {"SC_Account_CharBaseInfoUpdate"}) or []:
    if d and any(k in d for k in ("gold", "coupons", "silver")):
        print("currency change", d, flush=True)
