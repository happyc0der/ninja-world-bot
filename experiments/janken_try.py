"""Live check of janken's soul-colour flow: N games of the colour ninjagoals asks for (silver only;
janken never presses WIN/AutoWin/AutoJanken/Raging). Usage: janken_try.py [GAMES]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, statehook, ninjagoals  # noqa
from modules import janken
b = B.Bot()
w0 = statehook.wallet() or {}
print("farming:", ninjagoals.soul_need())
print(janken.run(b, games=int(sys.argv[1]) if len(sys.argv) > 1 else 3))
w1 = statehook.wallet() or {}
for k in ("silver", "gold", "blue_soul", "purple_soul", "gold_soul"):
    print(k, w0.get(k), "->", w1.get(k))
