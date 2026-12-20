"""Auto progression, view-only live probe (no fight is started): our power from the tap, the
Trials window's camp stars, the Crusade lobby with the next plan selected (no team created), the
Top Kages Challenge window (closed again without Fight), Mount Myoboku's map, the Lost Tower's
newest tower. Screens go to shots/progression/.
    uv run python experiments/progression_probe.py [trials] [crusade] [kages] [myoboku] [tower]"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ocr  # noqa: E402
import progression  # noqa: E402
import statehook  # noqa: E402
import ui  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shots", "progression")
os.makedirs(OUT, exist_ok=True)
want = set(sys.argv[1:]) or {"trials", "crusade", "kages", "myoboku", "tower"}


def save(img, name):
    path = os.path.join(OUT, f"{time.strftime('%m%d-%H%M%S')}-{name}.png")
    img.save(path)
    return path


def words(img, box=(0, 0, 1259, 650)):
    return [(t, round(b[0]), round(b[1])) for t, b in ocr.groups(img, box) if t.strip()]


b = B.Bot()
print("power", progression.power(b), "level", progression.level(), flush=True)
ui.to_town(b)

if "trials" in want:
    from modules import trials
    ok = trials._open(b)
    d = statehook.latest("SC_Enter_WorldMap") or {}
    print("trials window", ok, "camp_stars", d.get("camp_stars"), flush=True)
    print("trials today", [(t["name"], t["difficulty"], t["layer"], t["entered"]) for t in d.get("trials", [])])
    stars = trials._camp_stars()
    for t in trials.TRIAL_IDS:
        log = []
        print("  ", t, trials._modes(t, stars, log), log)
    save(b.shot(), "trials")
    ui.to_town(b)

if "crusade" in want:
    from modules import crusade
    plan, name = crusade.plan_for("normal")
    print("crusade normal plan:", plan, name, " hard:", crusade.plan_for("hard"), flush=True)
    if ui.open_panel_item(b, "functions", "functions_panel", "fn_ninja_crusade"):
        ui.wait_tpl(b, "title_ninja_crusade", 8)
        time.sleep(1)
        img = b.shot()
        row = ui.find_label(img, crusade.PLAN_LIST, name)
        print("  plan row", name, row)
        if row:
            b.g.click(row[0], row[1])
            time.sleep(1)
            b.g.click(*crusade.MODES["normal"])
            time.sleep(1)
        img = b.shot()
        print("  after select:", words(img, (520, 90, 790, 220)), flush=True)
        print("  saved", save(img, "crusade-lobby"))
    ui.to_town(b)

if "kages" in want:
    opened = ui.open_function(b, "Top Kages")
    print("kages opened", opened, flush=True)
    if opened:
        for _ in range(10):
            time.sleep(1)
            if "soul" in ocr.read(b.shot(), (15, 75, 130, 95)).lower():
                break
        b.g.move(640, 620)
        time.sleep(0.5)
        img = b.shot()
        save(img, "kages-map")
        print("kages server:", statehook.latest("SC_Enter_SevenKing"), flush=True)
        from modules import topkages
        ch = topkages.challenge_label(img)
        print("kages map Challenge at", ch, flush=True)
        if ch:
            b.g.click(ch[0], ch[1] - 30)                # the portrait above the label
            time.sleep(3)
            img = b.shot()
            print("  after Challenge:", words(img), flush=True)
            print("  saved", save(img, "kages-challenge"))
            outs = ui.ways_out(img)
            print("  ways out", outs)
    ui.to_town(b)

if "myoboku" in want:
    from modules import myoboku
    if myoboku._open(b):
        img = b.shot()
        print("myoboku map Enter Challenge:", ui.find_text(img, myoboku.MAP_BOX, "Enter Chall", exact=False),
              words(img, myoboku.MAP_BOX), flush=True)
        save(img, "myoboku-map")
    ui.to_town(b)

if "tower" in want:
    from modules import losttower
    t = losttower._tower(progression.level())
    print("lost tower pick", t, flush=True)
    if t and losttower._open_tower(b, t):
        img = b.shot()
        print("  HP", losttower._hp(img), "Challenge", ui.find_text(img, (500, 540, 610, 572), "Challenge", exact=False),
              words(img, (250, 60, 1010, 600)), flush=True)
        save(img, "tower")
    ui.to_town(b)
print("done", flush=True)
