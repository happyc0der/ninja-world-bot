"""Flash memory next to what the bot is doing (10-28, the reload-free fix; doesn't hold the game lock,
so the bot keeps playing): every 30 s, Flash's own counters (statehook nwMem: AS3 heap, player) and the
process's private memory, with the module the bot is running (the last "== name" line of
logs/bot.log), appended to logs/flash_mem.csv. Afterwards: growth per module = memory deltas summed by
the module running during each step (a plugin restart shows as a big drop and is skipped).

With a game load that has statehook nwRes (10-29), each row also gets the size of every client
resource cache (statehook.RES_REPOS) in logs/flash_res.csv; `report res` says which cache's growth
goes with Flash's (MB per resource added, over the steps where only that cache grew).

With statehook nwDisp (10-29, Keshav: "the game gets slower, in fact more menus you open worse the
lag"), every DISP_EVERY-th row also walks the display tree (logs/flash_disp.csv: objects, hidden
ones, MovieClips, clips still playing and those under a hidden ancestor, enterFrame listeners); the
walk costs Flash a few ms, hence not every row. `report disp` prints that series with the CPU.

    uv run python experiments/flash_mem_log.py [hours]
    uv run python experiments/flash_mem_log.py report [res|disp]
"""
import collections
import csv
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import perf  # noqa: E402
from experiments.flash_mem import counters  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "logs", "flash_mem.csv")
RES = os.path.join(HERE, "logs", "flash_res.csv")
DISP = os.path.join(HERE, "logs", "flash_disp.csv")
DISP_COLS = ["objects", "hidden", "clips", "playing", "playing_hidden", "enterframe", "enterframe_hidden",
             "walk_ms"]
DISP_EVERY = 10                 # rows (30 s each)


def caches():
    """[count per statehook.RES_REPOS repository], or None without nwRes in this game load."""
    import direct
    try:
        r = direct.call("__nwRes")
    except Exception:
        return None
    return [int(x) for x in r.split(",")] if isinstance(r, str) else None


def display():
    """[statehook nwDisp counts (DISP_COLS)], or None without it in this game load."""
    import direct
    try:
        r = direct.call("__nwDisp")
    except Exception:
        return None
    parts = r.split(",") if isinstance(r, str) else []
    return [int(x) for x in parts] if len(parts) == len(DISP_COLS) and all(x.isdigit() for x in parts) else None


def current_module():
    with open(os.path.join(HERE, "logs", "bot.log"), "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 20000))
        lines = f.read().decode("utf-8", "replace").splitlines()
    for ln in reversed(lines):
        if " INFO == " in ln:
            return ln.split(" INFO == ")[1].split(":")[0].strip()
    return ""


def record(hours):
    new = not os.path.exists(OUT)
    end = time.time() + hours * 3600
    with open(OUT, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["t", "module", "as3_mb", "player_mb", "process_mb", "cpu"])
        rows = 0
        while time.time() < end:
            try:
                c, s, n, now = counters(), perf.sample(1) or {}, caches(), int(time.time())
            except Exception:           # 10-29 02:49: the Flash process died mid-sample (a plugin restart)
                time.sleep(29)
                continue
            w.writerow([now, current_module(), round(c[0]) if c else "", round(c[1]) if c else "",
                        s.get("private_mb", ""), s.get("cpu_pct", "")])
            f.flush()
            if n:
                import statehook
                fresh = not os.path.exists(RES)
                with open(RES, "a", newline="", encoding="utf-8") as g:
                    if fresh:
                        csv.writer(g).writerow(["t", "player_mb"] + statehook.RES_REPOS)
                    csv.writer(g).writerow([now, round(c[1]) if c else ""] + n)
            rows += 1
            d = display() if rows % DISP_EVERY == 1 else None
            if d:
                fresh = not os.path.exists(DISP)
                with open(DISP, "a", newline="", encoding="utf-8") as g:
                    if fresh:
                        csv.writer(g).writerow(["t", "module", "player_mb", "cpu"] + DISP_COLS)
                    csv.writer(g).writerow([now, current_module(), round(c[1]) if c else "",
                                            s.get("cpu_pct", "")] + d)
            time.sleep(29)


def report():
    rows = list(csv.DictReader(open(OUT, encoding="utf-8")))
    grow, secs = collections.Counter(), collections.Counter()
    for a, b in zip(rows, rows[1:]):
        if not a["player_mb"] or not b["player_mb"]:
            continue
        d = float(b["player_mb"]) - float(a["player_mb"])
        if d < -150:
            continue                                    # a reload / plugin restart
        grow[a["module"]] += d
        secs[a["module"]] += int(b["t"]) - int(a["t"])
    for m, g in grow.most_common():
        print(f"{m:18s} {g:+8.0f} MB over {secs[m] / 60:6.1f} min = {g / max(secs[m] / 60, 0.5):+6.1f} MB/min")


def report_res():
    rows = list(csv.DictReader(open(RES, encoding="utf-8")))
    repos = [k for k in rows[0] if k not in ("t", "player_mb")]
    mb, added = collections.Counter(), collections.Counter()
    for a, b in zip(rows, rows[1:]):
        if not a["player_mb"] or not b["player_mb"]:
            continue
        d = float(b["player_mb"]) - float(a["player_mb"])
        grew = [k for k in repos if int(b[k]) > int(a[k])]
        if d < -150 or any(int(b[k]) < int(a[k]) for k in repos):
            continue                                    # a reload / plugin restart
        if len(grew) == 1:
            mb[grew[0]] += d
            added[grew[0]] += int(b[grew[0]]) - int(a[grew[0]])
    first, last = rows[0], rows[-1]
    for k in repos:
        print(f"{k:22s} {first[k]:>5} -> {last[k]:>5}   alone: {added[k]:4d} added, {mb[k]:+7.0f} MB"
              + (f" = {mb[k] / added[k]:+.1f} MB each" if added[k] else ""))


def report_disp():
    for r in csv.DictReader(open(DISP, encoding="utf-8")):
        print(time.strftime("%H:%M", time.localtime(int(r["t"]))), f"{r['module']:14s}",
              f"{r['player_mb']:>5} MB {r['cpu']:>6}% CPU", " ".join(f"{k}={r[k]}" for k in DISP_COLS))


if __name__ == "__main__":
    if sys.argv[1:2] == ["report"]:
        {"res": report_res, "disp": report_disp}.get(sys.argv[2] if len(sys.argv) > 2 else "", report)()
    else:
        record(float(sys.argv[1]) if len(sys.argv) > 1 else 6)
