"""Character EXP earned per bot module, from the tap recorder's log and bot.log (read-only).
    uv run python experiments/exp_by_module.py [TAP.jsonl[,TAP2.jsonl...]] [BOT.log] [-v]
Defaults: logs/tap/<today>.jsonl and logs/bot.log of this checkout. Every
SC_Account_CharBaseInfoUpdate "exp" value is one EXP gain (they sum to the change between
logins); each gain is charged to the module whose "== name" window in bot.log it fell in.
Prints EXP, runs, minutes inside the module and EXP per minute of it, best first. -v lists
every run that earned EXP."""
import collections
import datetime
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import statehook  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
TAP = args[0] if args else os.path.join(HERE, "logs", "tap", time.strftime("%Y-%m-%d") + ".jsonl")
LOG = args[1] if len(args) > 1 else os.path.join(HERE, "logs", "bot.log")

gains, seen = [], set()
lines = (line for path in TAP.split(",") for line in open(path, encoding="utf-8"))   # a.jsonl,b.jsonl
for line in lines:
    m = json.loads(line)
    key = (m["t"], m["name"], m["hex"])        # a restarted recorder re-writes its first minute
    if key in seen:
        continue
    seen.add(key)
    if m["name"] == "SC_Account_CharBaseInfoUpdate":
        d = statehook.decode(m["name"], bytes.fromhex(m["hex"]))
        if d and "exp" in d:
            gains.append((m["t"], d["exp"]))
if not gains:
    sys.exit("no EXP gains in " + TAP)
gains.sort()
t0, t1 = gains[0][0], gains[-1][0]

HEAD = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d+) INFO == (\S+?):?( another script.*)?$")
wins = []                                      # [start, module, first result line]
for line in open(LOG, encoding="utf-8", errors="replace"):
    m = HEAD.match(line.rstrip("\n"))
    if m:
        t = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp() + int(m.group(2)) / 1000
        wins.append([t, None if m.group(4) else m.group(3), ""])
    elif wins and " INFO    " in line and not wins[-1][2]:
        wins[-1][2] = line.split(" INFO    ", 1)[1].strip()[:150]

agg = collections.defaultdict(lambda: [0, 0, 0.0])      # EXP, runs, seconds
runs = []
for i, (t, name, first) in enumerate(wins):
    end = wins[i + 1][0] if i + 1 < len(wins) else t + 60
    if name is None or end < t0 or t > t1:
        continue
    exp = sum(e for te, e in gains if t <= te < end)
    a = agg[name]
    a[0] += exp
    a[1] += 1
    a[2] += end - t
    if exp:
        runs.append((time.strftime("%H:%M:%S", time.localtime(t)), name, exp, round(end - t), first))

total = sum(e for _, e in gains)
span = (t1 - t0) / 60
print(f"{len(gains)} EXP gains, {total:,} EXP in {span:.0f} min ({total / span:,.0f}/min overall), "
      f"{time.strftime('%H:%M', time.localtime(t0))}-{time.strftime('%H:%M', time.localtime(t1))}")
print(f"{'module':14s} {'EXP':>12s} {'runs':>5s} {'minutes':>8s} {'EXP/min':>9s} {'EXP/run':>9s}")
for name, (e, r, s) in sorted(agg.items(), key=lambda kv: -kv[1][0] / max(kv[1][2], 1)):
    if e:
        print(f"{name:14s} {e:12,d} {r:5d} {s / 60:8.1f} {e / (s / 60):9,.0f} {e / r:9,.0f}")
if "-v" in sys.argv:
    for r in runs:
        print(*r)
