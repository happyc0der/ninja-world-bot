"""Save a screenshot of the game now (no clicks): python experiments/shot.py name"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B
import ui

b = B.Bot(lock=False)
img = b.shot()
img.save(f"shots/{sys.argv[1]}.png")
print("in town", ui.in_town(img), "ways out", ui.ways_out(img)[:3])
