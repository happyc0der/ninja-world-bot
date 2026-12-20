"""Map Mount Myoboku / Senjutsu, 2026-10-21: open it from the Functions panel (label, else a
neighbour's label, else the panel template offset), "To Practice Senjutsu", then hover the
buttons for their tooltips (costs, trainings left). Look only: never clicks a training,
Challenge or anything gold. Watchdog 4 min."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import ui  # noqa: E402
import vision  # noqa: E402
from experiments import probekit as P  # noqa: E402


def open_myoboku(bot):
    if ui.open_function(bot, "Mount Myoboku"):
        return "label"
    img = bot.shot()
    if not vision.find(img, "functions_panel", 0.85):
        pos = ui.find_icon(img, "functions")
        if not pos:
            return None
        bot.g.click(*pos)
        time.sleep(1.5)
        img = bot.shot()
    for ref, dx in (("Elite Match", 61), ("Lost Tower", -70)):
        r = ui.find_label(img, (250, 60, 1100, 420), ref)
        if r:
            bot.g.click(r[0] + dx, r[1] - 26)
            return "neighbour " + ref
    t = vision.find(img, "functions_panel", 0.85)
    if t:
        bot.g.click(t[0] + 268, t[1] - 6)
        return "template"
    return None


if __name__ == "__main__":
    b = B.Bot()                                            # waits for the bot's lock
    P.watchdog(240)
    if not P.town(b):
        sys.exit("not in town: left alone")
    print("open:", open_myoboku(b), flush=True)
    time.sleep(4)
    b.g.move(1150, 630)
    img = P.dump(b, "m1-myoboku", (300, 90, 960, 550))
    if "myoboku" not in ocr.read(img, (520, 95, 740, 120)).lower():
        P.town(b)
        sys.exit("Mount Myoboku didn't open")
    hit = ui.find_text(img, (330, 450, 470, 510), "To Practice", exact=False) or (395, 476)
    b.g.click(*hit)                                        # "To Practice Senjutsu" (navigation)
    time.sleep(3)
    b.g.move(1150, 630)
    img = P.dump(b, "m2-senjutsu")
    for t, (x1, y1, x2, y2) in ocr.groups(img, (250, 80, 1010, 600)):
        if any(w in t.lower() for w in ("train", "practice", "fairy", "deity", "advanced", "silver")):
            b.g.move((x1 + x2) / 2, (y1 + y2) / 2)
            time.sleep(1.2)
            P.dump(b, f"m3-hover-{int(x1)}-{int(y1)}", (150, 60, 1100, 620))
    P.town(b)
    print("done", flush=True)
