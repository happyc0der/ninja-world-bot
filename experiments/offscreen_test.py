"""Check screenshots and clicks with the client window moved off every monitor.

Clicks the chat tabs World -> All (no effect on the game), then moves the window back.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ctypes
import ctypes.wintypes as wt
import time

import cdp
from window import client_window, user32

WORLD_TAB, ALL_TAB = (88, 987), (35, 987)  # screenshot pixels
SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x4, 0x10


def shot(s, name):
    t = time.time()
    try:
        s.screenshot().save(f"shots/{name}.png")
        print(f"  {name}: ok in {time.time() - t:.1f}s")
    except Exception as e:
        print(f"  {name}: FAILED after {time.time() - t:.1f}s: {type(e).__name__}")


hwnd = client_window()
rect = wt.RECT()
user32.GetWindowRect(hwnd, ctypes.byref(rect))
vx = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
w = rect.right - rect.left
s = cdp.Session(cdp.game_page())
s.ws.settimeout(6)
dpr = s.eval("devicePixelRatio")
flags = SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
try:
    user32.SetWindowPos(hwnd, 0, vx - w - 200, rect.top, 0, 0, flags)
    time.sleep(2)
    print("off-screen; visibilityState =", s.eval("document.visibilityState"))
    shot(s, "14-off")
    s.click(WORLD_TAB[0] / dpr, WORLD_TAB[1] / dpr)
    time.sleep(1.5)
    shot(s, "15-off-world-tab")
    s.click(ALL_TAB[0] / dpr, ALL_TAB[1] / dpr)
    time.sleep(1.5)
    shot(s, "16-off-all-tab")
finally:
    user32.SetWindowPos(hwnd, 0, rect.left, rect.top, 0, 0, flags)
    time.sleep(1)
    print("moved back to", (rect.left, rect.top))
    s.close()
