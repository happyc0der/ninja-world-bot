"""A/B of statehook nwHold within game loads (10-29, Keshav: "the game gets slower, in fact more
menus you open worse the lag ... fix the problem permanently"): every PERIOD minutes the hold is
switched on or off (off resumes every held clip), and every 30 s the game's own frame rate
(nwHoldInfo frames / ms), the Flash process CPU and memory, the clips held and the module the bot
is running go to logs/flash_hold_ab.csv. A new game load (the frame count drops) gets the current
state again. Doesn't hold the game lock: the bot keeps playing.

    uv run python experiments/flash_hold_ab.py [hours] [period_min]   (period 0: hold stays off, fps log only)
    uv run python experiments/flash_hold_ab.py report
"""
import collections
import csv
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import direct  # noqa: E402
import perf  # noqa: E402
from experiments.flash_mem_log import current_module  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "logs", "flash_hold_ab.csv")


def info():
    """(on, held, frames, ms) or None without nwHold in this game load."""
    try:
        r = direct.call("__nwHoldInfo")
    except Exception:
        return None
    parts = r.split(",") if isinstance(r, str) else []
    return tuple(int(x) for x in parts) if len(parts) == 4 and all(x.lstrip("-").isdigit() for x in parts) else None


def run(hours, period):
    end, state, switched, prev = time.time() + hours * 3600, 0, 0.0, None
    new = not os.path.exists(OUT)
    with open(OUT, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["t", "module", "hold", "held", "fps", "cpu", "process_mb"])
        while time.time() < end:
            try:
                i = info()
                if i is None:
                    prev = None
                    time.sleep(30)
                    continue
                if period > 0 and time.time() - switched >= period * 60:
                    state, switched = 1 - state, time.time()
                    direct.call("__nwHoldSet", state)
                    prev = None                     # the switch itself: start a fresh interval
                    time.sleep(5)
                    continue
                if i[0] != state:                   # a new game load starts off
                    direct.call("__nwHoldSet", state)
                    prev = None
                    time.sleep(5)
                    continue
                s = perf.sample(1) or {}
                if prev and i[2] >= prev[2] and i[3] > prev[3]:
                    fps = (i[2] - prev[2]) * 1000 / (i[3] - prev[3])
                    w.writerow([int(time.time()), current_module(), state, i[1], round(fps, 1),
                                s.get("cpu_pct", ""), s.get("private_mb", "")])
                    f.flush()
                prev = i
            except Exception:                       # the Flash process went away mid-sample
                prev = None
            time.sleep(29)


def report():
    rows = list(csv.DictReader(open(OUT, encoding="utf-8")))
    by = collections.defaultdict(list)
    for r in rows:
        if r["fps"] and r["cpu"]:
            by[r["hold"]].append(r)
            by[(r["module"], r["hold"])].append(r)

    def line(name, rs):
        fps = sum(float(r["fps"]) for r in rs) / len(rs)
        cpu = sum(float(r["cpu"]) for r in rs) / len(rs)
        held = max(int(r["held"]) for r in rs)
        return f"{name:28s} n={len(rs):4d}  {fps:5.1f} fps  {cpu:6.1f}% CPU  held up to {held}"
    for st in ("0", "1"):
        print(line("hold " + ("on" if st == "1" else "off"), by[st]))
    mods = sorted({m for m, _ in (k for k in by if isinstance(k, tuple))})
    for m in mods:
        if len(by[(m, "0")]) >= 3 and len(by[(m, "1")]) >= 3:
            print(line(f"  {m} off", by[(m, "0")]))
            print(line(f"  {m} on", by[(m, "1")]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["report"]:
        report()
    else:
        run(float(sys.argv[1]) if len(sys.argv) > 1 else 4, float(sys.argv[2]) if len(sys.argv) > 2 else 10)
