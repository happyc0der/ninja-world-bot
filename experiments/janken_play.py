"""Play GoldSoul Janken games with random throws and log every throw.

janken_play.py [GAMES]
Start in the Bar (or at the janken table). Each new game costs 300K silver
(180K back if round 1 is lost). Never clicks WIN, AutoWin or Raging Janken.
Logs to data/janken.csv: game, throw, opponent portrait file, mine, result.
Frames are kept only for rounds whose banner wasn't recognised.
"""
import csv
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vision  # noqa: E402
from game import Game  # noqa: E402

THROWS = {"rock": (476, 504), "scissors": (584, 504), "paper": (692, 504)}
GOLDSOUL = (957, 455)
OPPONENT_BOX = (930, 230, 1120, 470)  # big figure on the right of the table
BANNERS = [b for b in ("draw", "win", "lose") if os.path.exists(f"tpl/janken_{b}.png")]


def record(g, secs, click):
    x, y, w, h, dpr = g.frame()
    out = []
    for img, meta in g.s.screencast(secs, lambda: g.click(*click)):
        k = img.width / meta["deviceWidth"]
        out.append(img.crop(tuple(round(v * k) for v in (x, y, x + w, y + h))).resize((round(w), round(h))))
    return out


def classify(frames):
    for f in frames:
        for b in BANNERS:
            if vision.find(f, f"janken_{b}", 0.75):
                return b
    return ""


def at_table(g, wait=0):
    end = time.time() + wait
    while True:
        if vision.find(g.shot(), "janken_rock", 0.85):
            return True
        if time.time() >= end:
            return False
        time.sleep(1)


games = int(sys.argv[1]) if len(sys.argv) > 1 else 1
g = Game()
os.makedirs("data/janken_opp", exist_ok=True)
new = not os.path.exists("data/janken.csv")
log = open("data/janken.csv", "a", newline="")
w = csv.writer(log)
if new:
    w.writerow(["game", "throw_no", "opponent_img", "mine", "result"])
for _ in range(games):
    if not at_table(g):
        g.click(*GOLDSOUL)
        if not at_table(g, wait=10):
            print("couldn't start a game (limit reached?)")
            g.shot().save("shots/jk-cant-start.png")
            break
    game_id = time.strftime("%m%d-%H%M%S")
    for n in range(1, 30):
        shot = g.shot()
        if not vision.find(shot, "janken_rock", 0.85):
            break
        opp = f"data/janken_opp/{game_id}-{n:02d}.jpg"
        shot.crop(OPPONENT_BOX).save(opp, quality=80)
        mine = random.choice(list(THROWS))
        frames = record(g, 6, THROWS[mine])
        res = classify(frames)
        if not res:
            d = f"shots/jk/{game_id}-{n:02d}"
            os.makedirs(d, exist_ok=True)
            for i, f in enumerate(frames):
                f.save(f"{d}/{i:03d}.jpg", quality=80)
        w.writerow([game_id, n, opp, mine, res])
        log.flush()
        print(f"{game_id} throw {n}: {mine} -> {res or '? (frames kept)'}")
        time.sleep(1.5)
    g.shot().save(f"shots/jk-{game_id}-end.png")
log.close()
