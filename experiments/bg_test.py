"""Check whether screenshots and clicks still work while the client is minimized.

Opens and closes the Bag with the window minimized, then restores the window.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ctypes
import ctypes.wintypes as wt
import time

import cdp

user32 = ctypes.windll.user32
SW_MINIMIZE, SW_RESTORE = 6, 9
BAG, BAG_CLOSE = (1560, 990), (1148, 208)  # screenshot pixels


def client_window():
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        if buf.value == "plaync100.net" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        raise RuntimeError("client window not found")
    return found[0]


def shot(s, name):
    t = time.time()
    try:
        s.screenshot().save(f"shots/{name}.png")
        print(f"  {name}: ok in {time.time() - t:.1f}s")
    except Exception as e:
        print(f"  {name}: FAILED after {time.time() - t:.1f}s: {e}")


hwnd = client_window()
s = cdp.Session(cdp.game_page())
dpr = s.eval("devicePixelRatio")
try:
    user32.ShowWindow(hwnd, SW_MINIMIZE)
    time.sleep(3)
    print("minimized; visibilityState =", s.eval("document.visibilityState"))
    shot(s, "07-min")
    s.click(BAG[0] / dpr, BAG[1] / dpr)
    time.sleep(3)
    shot(s, "08-min-bag")
    s.click(BAG_CLOSE[0] / dpr, BAG_CLOSE[1] / dpr)
    time.sleep(2)
    shot(s, "09-min-bag-closed")
finally:
    user32.ShowWindow(hwnd, SW_RESTORE)
    time.sleep(2)
    print("restored; visibilityState =", s.eval("document.visibilityState"))
    shot(s, "10-restored")
    s.close()
