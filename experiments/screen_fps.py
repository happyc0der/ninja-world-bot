"""Frames per second actually shown on screen in the game window (desktop duplication).

screen_fps.py [SECONDS]  - counts how often the middle of the game view changes.
Read-only: captures the screen, sends nothing to the game.
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

ctypes.windll.shcore.SetProcessDpiAwareness(2)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dxcam  # noqa: E402
import numpy as np  # noqa: E402
from window import client_window, user32  # noqa: E402

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 5
h = client_window()
r = wt.RECT()
user32.GetWindowRect(h, ctypes.byref(r))
cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
# which output holds the window centre
MONITORINFO = ctypes.c_byte * 72
outputs = []
cb = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
user32.EnumDisplayMonitors(None, None, cb(lambda hm, hdc, rc, lp: outputs.append(
    (rc.contents.left, rc.contents.top, rc.contents.right, rc.contents.bottom)) or True), 0)
primary_first = sorted(outputs, key=lambda o: (o[0], o[1]) != (0, 0))
idx, mon = next((i, o) for i, o in enumerate(primary_first) if o[0] <= cx < o[2] and o[1] <= cy < o[3])
cam = dxcam.create(output_idx=idx, output_color="GRAY")
region = (cx - mon[0] - 400, cy - mon[1] - 200, cx - mon[0] + 400, cy - mon[1] + 200)
last, changes, polls = None, 0, 0
t0 = time.perf_counter()
while time.perf_counter() - t0 < secs:
    f = cam.grab(region=region)
    polls += 1
    if f is None:  # no new desktop frame since last grab
        continue
    if last is None or np.any(f.astype(np.int16) != last):
        changes += 1
    last = f.astype(np.int16)
del cam
print(f"screen changes: {changes / secs:.1f}/s over {secs:.0f}s (output {idx}, polls {polls})")
