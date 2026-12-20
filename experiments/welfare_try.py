"""Try ONE harmless free claim: the Daily Benefit window's third reward box (idx 2) whose server
status is 0 = can receive. GET_TYPE_Free (0) is the free claim path the client itself uses when
the free radio is selected (TProcessorWindowDailyWelfare.OnGetRewardBtnClick -> GetReward(idx, 0)
-> CS_DailyWelfare_GetReward_Req). If the box is VIP-locked the server just returns an error code;
nothing is spent either way. Gold is read before/after from the state hook.

The window is opened by clicks (the daily module's own path), then ONE click on the box 3 button,
then the reply is read. Run: .venv/Scripts/python.exe experiments/welfare_try.py
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook as S  # noqa
import direct  # noqa

b = B.Bot()
ui.to_town(b)
w0 = S.wallet()
print("gold before:", w0.get("gold"), "silver:", w0.get("silver"))

if not ui.open_panel_item(b, "functions", "functions_panel", "fn_daily_benefit"):
    print("window didn't open")
    sys.exit(1)
time.sleep(1.5)
b.g.click(524, 190)          # the Daily Benefit tab (same as daily.py)
time.sleep(1.5)
img = b.shot()
img.save(os.path.join("shots", "welfare_before.png"))

t = time.time()
# The third box's Get button (boxes at y ~465; the third box is the right one at x ~618+)
b.g.click(618, 465)
r = S.wait_for("SC_DailyWelfare_GetReward_Ret", t, timeout=6)
time.sleep(1.5)
img = b.shot()
img.save(os.path.join("shots", "welfare_after.png"))
print("reply:", r)
print("screen:", ocr.read(img, (300, 150, 960, 540))[:400])
w1 = S.wallet()
print("gold after:", w1.get("gold"), "silver:", w1.get("silver"))
d = S.latest("SC_DailyWelfare_LoadInfo_Ret")
print("statuses now:", d)
ui.to_town(b)
