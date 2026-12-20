"""Open the main windows and make sure their title templates match at the current scale;
cut a tpl/dpr<scale>/ copy where they don't (blurred match locates it)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, vision  # noqa
import numpy as np, cv2  # noqa
WINDOWS = [("icon", "fortify", "title_fortify"), ("icon", "arena", "title_arena"), ("icon", "realm", "title_realms"),
           ("icon", "guild", "title_guild"), ("icon", "checkin", "title_daily_signin"),
           ("panel", "fn_ramen_shop", "title_ramen_shop"), ("panel", "fn_daily_benefit", "title_daily_benefit"),
           ("panel", "fn_ninja_crusade", "title_ninja_crusade"), ("panel", "fn_tournament", "title_tournament")]
b = B.Bot()
for kind, what, title in WINDOWS:
    ok = ui.open_icon(b, what) if kind == "icon" else ui.open_panel_item(b, "functions", "functions_panel", what)
    time.sleep(2.5)
    img = b.shot(); dpr = img.info.get("dpr")
    hit = vision.find(img, title, 0.85)
    status = "ok" if hit else "MISS"
    if not hit:
        a = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        t = cv2.imread(f"tpl/{title}.png"); h, w = t.shape[:2]
        res = cv2.matchTemplate(cv2.GaussianBlur(a, (3, 3), 0), cv2.GaussianBlur(t, (3, 3), 0), cv2.TM_CCOEFF_NORMED)
        _, sc, _, (mx, my) = cv2.minMaxLoc(res)
        if sc > 0.6 and ok:
            os.makedirs(f"tpl/dpr{dpr}", exist_ok=True)
            cv2.imwrite(f"tpl/dpr{dpr}/{title}.png", a[my:my + h, mx:mx + w])
            status = f"cut dpr{dpr} copy (blurred {sc:.2f})"
        else:
            status = f"MISS (opened {ok}, best {sc:.2f})"
            img.save(f"shots/map/audit-{title}.png")
    print(f"{title:22} {status}", flush=True)
    ui.to_town(b)
vision.template.cache_clear()
