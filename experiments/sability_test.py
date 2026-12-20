"""Run modules/sability.py once live (waits for the game lock like any script) and show the tap
balance before and after."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game  # noqa
from modules import sability as S  # noqa
game._take_lock(wait=1800)
print("before", S.balance(), flush=True)
print("sability ->", S.run(B.Bot()), flush=True)
print("after", S.balance(), flush=True)
