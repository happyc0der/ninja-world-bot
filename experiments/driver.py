"""Hold the game lock and run commands from a file, one batch at a time, for step-by-step
mapping (the bot can't move the screen between steps):
    uv run python experiments/driver.py <dir>
Write <dir>/cmd.txt (lines: "look TAG" | "click X Y" | "move X Y" | "fn LABEL" | "sleep S" | "quit");
results land in <dir>/out.txt (OCR groups with centres) and <dir>/<TAG>.png, then cmd.txt is
removed. Idle for 10 minutes, or "quit": close inner windows, leave Yggdrasil through Main
Scene, back to town. Every click still goes through Game.click's safety screen."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, game, ocr, ui  # noqa
D = sys.argv[1]
os.makedirs(D, exist_ok=True)
game._take_lock(wait=1800)
b = B.Bot()
open(os.path.join(D, "ready.txt"), "w").write(time.strftime("%H:%M:%S"))


def look(tag):
    b.g.move(1250, 645); time.sleep(0.8)
    img = b.shot(); img.save(os.path.join(D, f"{tag}.png"))
    g = [(t, round((bx[0] + bx[2]) / 2), round((bx[1] + bx[3]) / 2)) for t, bx in ocr.groups(img, (0, 40, 1259, 650))]
    return f"== {tag} {g}"


def leave():
    for _ in range(4):                        # inner windows first (their X), never the scene's
        outs = [o for o in ui.ways_out(b.shot()) if not (o[0] > 1200 and o[1] < 50)]
        if not outs:
            break
        b.g.click(outs[0][0], outs[0][1]); time.sleep(1.5)
    return ui.to_town(b)


last = time.time()
while True:
    p = os.path.join(D, "cmd.txt")
    if not os.path.exists(p):
        if time.time() - last > 600:
            print("idle: leaving", leave(), flush=True)
            break
        time.sleep(0.5)
        continue
    time.sleep(0.2)
    lines = [l.split() for l in open(p, encoding="utf-8").read().splitlines() if l.strip()]
    os.remove(p)
    out, stop = [], False
    for c in lines:
        try:
            if c[0] == "look":
                out.append(look(c[1]))
            elif c[0] == "click":
                b.g.click(float(c[1]), float(c[2])); out.append(f"clicked {c[1]} {c[2]}")
            elif c[0] == "move":
                b.g.move(float(c[1]), float(c[2])); out.append(f"moved {c[1]} {c[2]}")
            elif c[0] == "fn":                    # open a Functions-panel item by its label
                out.append(f"opened {' '.join(c[1:])}: {ui.open_function(b, ' '.join(c[1:]))}")
            elif c[0] == "sleep":
                time.sleep(float(c[1]))
            elif c[0] == "quit":
                out.append(f"left: {leave()}"); stop = True
        except Exception as e:
            out.append(f"error {c}: {e!r}")
    open(os.path.join(D, "out.txt"), "w", encoding="utf-8").write("\n".join(out) + f"\n@{time.strftime('%H:%M:%S')}\n")
    last = time.time()
    if stop:
        break
