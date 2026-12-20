"""Run modules/yggdrasil.py live with a short window (now .. now+N minutes, default 3), then
check its recovery: open the scene outside the window and run it again (it should leave).
    uv run python experiments/ygg_test.py [minutes]"""
import datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ui  # noqa
from modules import yggdrasil as Y  # noqa
game._take_lock(wait=1800)
mins = int(sys.argv[1]) if len(sys.argv) > 1 else 3
now = dt.datetime.now(B.SERVER_TZ)
real = Y.WINDOW
Y.WINDOW = (now.strftime("%H:%M"), (now + dt.timedelta(minutes=mins + 1)).strftime("%H:%M"))
print("test window", Y.WINDOW, "state before", Y.load(), flush=True)
b = B.Bot()
print("yggdrasil ->", Y.run(b), flush=True)
print("state after", json.load(open(Y.STATE, encoding="utf-8")), flush=True)
Y.WINDOW = real
print("recovery: open", ui.open_function(b, "Yggdrasil"), flush=True)
time.sleep(3)
print("yggdrasil (outside window) ->", Y.run(b), flush=True)
print("in town", ui.in_town(b.shot()), flush=True)
