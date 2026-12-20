"""Look-only probe: open the Daily Benefit window and read the server's own state for its three
reward boxes (SC_DailyWelfare_LoadInfo_Ret: status 0 = can receive, 1 = received, 255 = none)
and the Retrieve Resources tab (SC_DailyGetBackRecordRet). No claim is pressed.

Run: .venv/Scripts/python.exe experiments/welfare_look.py
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook as S  # noqa
from modules import daily  # for the window coordinates

b = B.Bot()
ui.to_town(b)
if not ui.open_panel_item(b, "functions", "functions_panel", "fn_daily_benefit"):
    print("daily benefit: window didn't open")
    sys.exit()
time.sleep(1.5)
img = b.shot()
img.save(os.path.join("shots", "welfare_look.png"))
print("title:", ocr.read(img, (500, 130, 900, 170)))

d = S.latest("SC_DailyWelfare_LoadInfo_Ret")
if d and "_raw" in d:
    import struct, io
    r = io.BytesIO(d["_raw"][4:])          # the leading i32 error word
    w = struct.unpack(">I", r.read(4))[0]
    n = struct.unpack(">H", r.read(2))[0]
    rows = []
    for _ in range(n):
        idx = struct.unpack(">I", r.read(4))[0] - 1
        st = struct.unpack(">i", r.read(4))[0]
        rows.append((idx, st))
    print("world level:", w)
    print("benefit boxes (idx, status):", rows, " (0 = can receive, 1 = received, 255 = VIP-locked)")

rec = S.latest("SC_DailyGetBackRecordRet")
if rec and "_raw" in rec:
    import struct, io
    r = io.BytesIO(rec["_raw"])
    n = struct.unpack(">h", r.read(2))[0]
    getback = []
    for _ in range(n):
        lost, model, st = struct.unpack(">III", r.read(12))
        getback.append((lost, model, st))
    print("get-back rows (lost, model, status):", getback, " (1 = can get free, 2 = got, 3 = nothing)")

# the Daily Benefit tab's own pixels: which boxes show a Get button vs a lock
img = b.shot()
print("tab text:", ocr.read(img, (300, 150, 960, 540))[:600])
ui.to_town(b)
