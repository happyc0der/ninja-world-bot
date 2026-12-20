"""Run one bot module once under the game lock and print its result. Usage: module_try.py NAME"""
import importlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B  # noqa
m = importlib.import_module(f"modules.{sys.argv[1]}")
b = B.Bot()
print(m.NAME, "->", m.run(b))
