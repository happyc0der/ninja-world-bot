"""Run modules/realm.py once live (waits for the game lock like any script)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game  # noqa
from modules import realm as R  # noqa
game._take_lock(wait=1800)
print("realm ->", R.run(B.Bot()), flush=True)
print("state", R.load(), flush=True)
