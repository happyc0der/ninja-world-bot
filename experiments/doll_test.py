"""Live test of yggdrasil.dolls(): open Yggdrasil (idle), play the free Doll adventure (and any
tickets), leave through Main Scene.
    uv run python experiments/doll_test.py"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ui  # noqa
from modules import yggdrasil as Y  # noqa
game._take_lock(wait=1800)
b = B.Bot()
print("open", ui.open_function(b, "Yggdrasil"), flush=True)
kind = None
for _ in range(10):
    time.sleep(2)
    kind = Y.look(b)[0]
    if kind:
        break
print("scene", kind, flush=True)
st, log = Y.load(), []
if kind in ("idle", "board", "types"):
    print("dolls ->", Y.dolls(b, st, log), log, flush=True)
print("leave ->", Y.leave(b, st, log), "in town", ui.in_town(b.shot()), flush=True)
print("state", Y.load(), flush=True)
