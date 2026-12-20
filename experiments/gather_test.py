"""Run modules/gatherspirits.py once live and show its day state before and after:
    uv run python experiments/gather_test.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game  # noqa
from modules import gatherspirits as G  # noqa
game._take_lock(wait=1800)
print("state before", G.load(), flush=True)
print("gatherspirits ->", G.run(B.Bot()), flush=True)
print("state after", json.load(open(G.STATE, encoding="utf-8")), flush=True)
