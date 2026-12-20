"""Click at a screenshot-pixel position and save a screenshot after it.

usage: click_test.py X Y out.png [wait_seconds]
X, Y are pixels in a screenshot from probe.py (device pixels); they are
converted to the page's CSS pixels for the click.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys
import time

import cdp

x, y, out = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
wait = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5
s = cdp.Session(cdp.game_page())
dpr = s.eval("devicePixelRatio")
s.click(x / dpr, y / dpr)
time.sleep(wait)
s.screenshot().save(out)
print("clicked", (x, y), "css", (round(x / dpr), round(y / dpr)), "->", out)
s.close()
