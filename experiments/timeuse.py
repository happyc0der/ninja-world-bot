"""Where the bot's time went, from logs/bot.log (12-03, Keshav: "how much time wasted in and outside").

    .venv/Scripts/python experiments/timeuse.py [since "YYYY-MM-DD HH:MM"] [until]

Every second of the window falls in one bucket:
  work     a module run whose result did something
  noop     a module run that found nothing to do ("not tournament time", "no mail ...")
  failed   a module run that failed (an exception, "not found", "stuck", "couldn't", ...)
  idle     Yggdrasil idle (nothing else due: comprehension EXP while waiting)
  between  time between module runs (the loop, waits for a due module, the user's turns)
  down     no bot process logging (restarts, the client relaunching, the laptop off)
Plus the slowest failing and no-op runs, and every exception by its last frame.
"""
import collections
import datetime as D
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (\w+) +(.*)$")
NOOP = re.compile(r"(not |no |nothing|none |done today|all .* done today|.*: not ready$|.* not running)", re.I)
FAIL = re.compile(r"stuck|not found|couldn't|could not|unknown screen|didn't|timed out|no reply|"
                  r"not confirmed|STOP|refused|failed", re.I)
# evidence a run achieved something (trials' "done today: genin; won in 11s ..." is work, not a no-op)
DID = re.compile(r"won in|[1-9]\d* stages? cleared|[1-9]\d* quest actions|claimed|bought|received|"
                 r"handed in|accepted|promoted|opened|picked|sent|used|sold|enhanced|joined|started map|"
                 r"injected|explores|redeem|comprehension|fought in", re.I)
DOWN_GAP = 180          # no log line for this long and no module running: the bot wasn't running


def parse(path, since, until):
    """[(time, level, text, continuation lines)] in the window."""
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = TS.match(line)
            if m:
                t = D.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
                if since <= t <= until:
                    out.append([t, m.group(2), m.group(3).rstrip(), []])
                elif t > until:
                    break
            elif out and out[-1][0] >= since:
                out[-1][3].append(line.rstrip())
    return out


def analyse(since, until, path=os.path.join(HERE, "logs", "bot.log")):
    rows = parse(path, since, until)
    buckets = collections.Counter()
    per_mod = collections.defaultdict(collections.Counter)
    slow = collections.defaultdict(list)
    exc = collections.Counter()
    cur = None                 # (module, start)
    last = since
    for t, lvl, text, cont in rows:
        if cont and any("Traceback" in c for c in cont):
            tail = [c.strip() for c in cont if c.strip()]
            frames = [c for c in tail if c.startswith("File ")]
            where = frames[-1].split("NinjaWord\\")[-1] if frames else "?"
            exc[(tail[-1][:110], where[:90])] += 1
        gap = (t - last).total_seconds()
        if cur is None and gap > DOWN_GAP:
            buckets["down"] += gap
        elif cur is None:
            buckets["between"] += gap
            if gap >= 30:
                slow["between"].append((gap, last.strftime("%m-%d %H:%M"), "->", text[:100]))
        last = t
        m = re.match(r"== (\S+)(.*)$", text)
        if m and lvl == "INFO":
            if cur:                                     # a module started before the last one logged
                buckets["failed"] += (t - cur[1]).total_seconds()
            cur = None if m.group(2).strip() else (m.group(1).rstrip(":"), t)
            continue
        if cur is None:
            continue
        name, start = cur
        s = (t - start).total_seconds()
        r = re.match(r"(\S+): (.*)$", text)
        if lvl == "INFO" and r and r.group(1) == name:
            res = r.group(2)
            if name.startswith("yggdrasil_idle"):
                kind = "idle"
            elif DID.search(res):
                kind = "work"                   # fought, claimed, bought... even if a later step failed
            elif FAIL.search(res):
                kind = "failed"
            elif NOOP.match(res.strip()):
                kind = "noop"
            else:
                kind = "work"
        elif lvl == "ERROR" and re.match(rf"{re.escape(name)} failed", text.strip()):
            kind, res = "failed", text.strip()
        else:
            continue
        buckets[kind] += s
        per_mod[name][kind] += s
        if kind in ("failed", "noop") and s >= 20:
            slow[kind].append((s, t.strftime("%m-%d %H:%M"), name, re.sub(r"\d+", "N", res)[:100]))
        cur = None
    if cur:
        buckets["work"] += (until - cur[1]).total_seconds()   # still running at the window's end
    return buckets, per_mod, slow, exc


def main():
    now = D.datetime.now().replace(microsecond=0)
    since = D.datetime.strptime(sys.argv[1], "%Y-%m-%d %H:%M") if len(sys.argv) > 1 else now - D.timedelta(days=1)
    until = D.datetime.strptime(sys.argv[2], "%Y-%m-%d %H:%M") if len(sys.argv) > 2 else now
    buckets, per_mod, slow, exc = analyse(since, until)
    total = (until - since).total_seconds()
    print(f"{since} .. {until}  ({total / 3600:.1f} h)")
    for k in ("work", "idle", "noop", "failed", "between", "down"):
        print(f"  {k:8} {buckets[k] / 3600:6.2f} h  {100 * buckets[k] / total:5.1f}%")
    print("\nfailed time by module:")
    for name, c in sorted(per_mod.items(), key=lambda kv: -kv[1]["failed"])[:12]:
        if c["failed"]:
            print(f"  {name:18} {c['failed'] / 60:6.1f} min")
    print("\nno-op time by module:")
    for name, c in sorted(per_mod.items(), key=lambda kv: -kv[1]["noop"])[:12]:
        if c["noop"] >= 60:
            print(f"  {name:18} {c['noop'] / 60:6.1f} min")
    print("\nwork time by module:")
    for name, c in sorted(per_mod.items(), key=lambda kv: -kv[1]["work"])[:15]:
        print(f"  {name:18} {c['work'] / 60:6.1f} min")
    for kind in ("failed", "noop", "between"):
        print(f"\nslowest {kind} runs:")
        for s, t, name, res in sorted(slow[kind], reverse=True)[:12]:
            print(f"  {s:5.0f}s {t} {name}: {res}")
    print("\nexceptions:")
    for (msg, where), n in exc.most_common(12):
        print(f"  {n:4}x {msg}  @ {where}")


if __name__ == "__main__":
    main()
