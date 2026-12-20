import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, vision  # noqa
import numpy as np, cv2  # noqa
b = B.Bot()
for icon, title, panel in (("ev_stamp_spree", "title_stamp_spree", True), ("ev_daily_bargain", "title_daily_bargain", True),
                           ("cats_giveback", "title_cats_giveback", False)):
    ok = ui.open_panel_item(b, "more_events", "events_panel", icon) if panel else ui.open_icon(b, icon)
    time.sleep(2.5)
    img = b.shot(); dpr = img.info.get("dpr")
    a = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    t = cv2.imread(f"tpl/{title}.png"); h, w = t.shape[:2]
    res = cv2.matchTemplate(cv2.GaussianBlur(a, (3, 3), 0), cv2.GaussianBlur(t, (3, 3), 0), cv2.TM_CCOEFF_NORMED)
    _, sc, _, (mx, my) = cv2.minMaxLoc(res)
    print(icon, "opened", ok, "dpr", dpr, "title score", round(sc, 3), (mx, my))
    if ok and sc > 0.6:
        os.makedirs(f"tpl/dpr{dpr}", exist_ok=True)
        cv2.imwrite(f"tpl/dpr{dpr}/{title}.png", a[my:my + h, mx:mx + w])
    img.save(f"shots/map/title175-{icon}.png")
    ui.to_town(b)
