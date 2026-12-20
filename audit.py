"""Audit: how much work the bot did today and what is left.

    .venv/Scripts/python.exe audit.py      # writes logs/audit.md and prints it

From logs/bot.log (what ran, how long, what it got), state.json (what is still due today) and the
server tap (Daily Task count, Arena chances, level/EXP, bag, coupons). Read-only: no window, no
click. bot.py rewrites logs/audit.md every 30 minutes.
"""
import collections
import datetime as dt
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "logs", "audit.md")
TROUBLE = re.compile(r"\b(stuck|not found|refused|unconfirmed|not confirmed|didn't open|timeout)\b|(?<!0 )\bfailed\b|\berror\b(?!['\"]?:\s*0\b)", re.I)
NOT_AUTOMATED = [
    "Make Equip beyond data/makeequip_plan.json (your call, by Battle Points)",
    "Saint's Road shop (needs a reincarnation); the Jinchuriki Battle Mall (Points: your pick of items)",
    "Lab jade research (Adv. Research: jades, or gold when short) and Six Paths Promote (needs Lv105)",
    "Story auto-play for stages over 3 minutes (fights take ~8 s, so rarely needed)",
    "Ultimate Challenge (needs recommended ninjas)",
    "First Name Hall advances (Naruto/Neji): supervised only (level may drop, gear is stripped)",
]


def _log_lines(day):
    with open(os.path.join(HERE, "logs", "bot.log"), encoding="utf-8", errors="replace") as f:
        return [ln.rstrip("\n") for ln in f if ln.startswith(day)]


def _ts(ln):
    return dt.datetime.strptime(ln[:19], "%Y-%m-%d %H:%M:%S")


def work(lines):
    """{module: [runs, busy seconds, last result]} and the day's span in seconds."""
    by, cur = collections.defaultdict(lambda: [0, 0.0, ""]), None
    for ln in lines:
        m = re.match(r".{23} INFO == ([a-z]+)$", ln)
        if m:
            cur = (m.group(1), _ts(ln))
            continue
        m = re.match(r".{23} INFO    ([a-z]+): (.*)$", ln)
        if m:
            name = m.group(1)
            row = by[name]
            row[0] += 1
            row[2] = f"{ln[11:16]} {m.group(2)}"
            if cur and cur[0] == name:
                row[1] += (_ts(ln) - cur[1]).total_seconds()
            cur = None
    span = (_ts(lines[-1]) - _ts(lines[0])).total_seconds() if lines else 0
    return by, span


def _hm(sec):
    sec = int(sec)
    return f"{sec // 3600} h {sec % 3600 // 60:02d} min" if sec >= 3600 else f"{sec // 60} min {sec % 60:02d} s"


def _try(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def build():
    from bot import load_state, due, server_day
    import modules
    import statehook
    day = server_day()
    lines = _log_lines(day)
    by, span = work(lines)
    st = load_state()
    out = [f"# Ninja World bot audit, {day} (server day, US Eastern)", "",
           f"Written {time.strftime('%Y-%m-%d %H:%M')} local. Refresh: `.venv/Scripts/python.exe audit.py`.", ""]

    # --- status
    last = _ts(lines[-1]) if lines else None
    age = (dt.datetime.now() - last).total_seconds() / 60 if last else None
    w = _try(statehook.wallet) or {}
    if not w:
        import state
        ci = _try(lambda: state.latest("SC_Account_CharInfoNtf")) or {}
        if ci:
            w = {"gold": ci.get("gold"), "coupons": ci.get("coupons"), "silver": ci.get("silver")}
    out += ["## Right now", "",
            f"- Bot: {'running (last log line ' + f'{age:.0f} min ago)' if age is not None and age < 20 else 'NOT RUNNING or stuck (last log line ' + (f'{age:.0f} min ago' if age is not None else 'none today') + ')'}",
            f"- Gold {w.get('gold')} (never spent), coupons " + (f"{w['coupons']:,}" if w.get('coupons') is not None else "?") if w else "- Wallet: no server data",
            f"- Silver {w.get('silver'):,}" if w.get("silver") is not None else None]
    out = [x for x in out if x is not None]
    held = _try(statehook.bag_held)
    cap = (_try(lambda: statehook.latest("SC_Account_CharInfoNtf")) or {}).get("bag_capacity")
    if held is not None and cap:
        out.append(f"- Bag {held}/{cap} ({cap - held} free)")
    bp = (_try(lambda: statehook.latest("SC_Account_UserFightVauleRet")) or {}).get("pve")
    if bp:
        out.append(f"- Battle Points {bp:,}")
    out.append("")

    # --- work done today
    busy = sum(r[1] for r in by.values())
    runs = sum(r[0] for r in by.values())
    import report
    counts = _try(lambda: report.counts(lines)) or []
    out += ["## Work done today", "",
            f"{runs} module runs, {_hm(busy)} of work in a {_hm(span)} day so far "
            f"({100 * busy / span:.0f}% busy)." if span else f"{runs} module runs.", ""]
    if counts:
        out += ["| What | Count |", "| --- | --- |"] + [f"| {k} | {v} |" for k, v in counts if v] + [""]
    top = sorted(by.items(), key=lambda kv: -kv[1][1])[:10]
    out += ["Where the time went:", "", "| Module | Runs | Time |", "| --- | --- | --- |"]
    out += [f"| {n} | {r[0]} | {_hm(r[1])} |" for n, r in top] + [""]

    # --- left today
    left, done = [], []
    for m in modules.ALL:
        if m.NAME == "health":
            continue
        if getattr(m, "DAILY", False):
            (left if due(m, st) else done).append(m.NAME)
    out += ["## Left today", ""]
    dt_done = _try(lambda: __import__("modules.dailytask", fromlist=["x"])._done_today())
    if dt_done is not None:
        out.append(f"- Daily Task: {dt_done}/10 handed in" + (" (done)" if dt_done >= 10 else f", {10 - dt_done} left"))
    ar = _try(lambda: statehook.latest("SC_Arena_Update")) or {}
    if "fight_times" in ar:
        out.append(f"- Arena: {ar['fight_times']} challenges left today (rank {ar.get('rank')})")
    tr = _try(lambda: json.load(open(os.path.join(HERE, "data", "trials_state.json"), encoding="utf-8"))) or {}
    if tr.get("day") == day:
        out.append(f"- Trials: done {', '.join(k for k, v in tr.get('done', {}).items() if v) or 'none'}"
                   + ("" if tr.get("all_done") else "; more to fight"))
    cb = _try(lambda: __import__("modules.ramen", fromlist=["x"]).coupon_budget_left())
    if cb is not None:
        out.append(f"- Coupon budget (Double Reward only): {cb} of 6 left")
    out.append(f"- Once-a-day modules: {len(done)} done ({', '.join(done) or 'none'}); "
               f"{len(left)} still to run ({', '.join(left) or 'none'})")
    out.append("- Everything else repeats through the day on its own timer (fortify, fights, realm, arena, ...).")
    out.append("")

    # --- needs attention
    bad = [(n, r[2]) for n, r in sorted(by.items()) if TROUBLE.search(r[2])]
    errors = sum(1 for ln in lines if " ERROR " in ln)
    cut = (dt.datetime.now() - dt.timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    recent = sum(1 for ln in lines if " ERROR " in ln and ln[:19] >= cut)
    out += ["## Needs a look (last result today)", ""]
    out += [f"- **{n}** {txt[:200]}" for n, txt in bad] or ["- nothing"]
    if errors:
        out.append(f"- {errors:,} ERROR lines in today's log, {recent} in the last 2 hours")
    out.append("")

    # --- long-term
    out += ["## Longer goals", ""]
    lv, exp = w.get("level"), w.get("exp")
    table = _try(lambda: json.load(open(os.path.join(HERE, "data", "level_unlocks.json"), encoding="utf-8"))
                 .get("_exp_to_next")) or {}
    need = {98: 41351575, 99: 43025049, 100: 44759820, 101: 61458714}
    if lv and exp is not None and lv < 100:
        nxt = (table.get(str(lv)) if isinstance(table, dict) else None) or need.get(lv)
        if nxt:
            rest = nxt - exp + sum(need.get(x, 0) for x in range(lv + 1, 100))
            out.append(f"- Level {lv} -> 100: {rest / 1e6:.1f}M EXP to go ({100 * exp / nxt:.0f}% of Lv{lv}); "
                       "Lv100 opens Samsara Trial and the four Lv100 functions")
    elif lv:
        out.append(f"- Level {lv}")
    goals = _try(lambda: __import__("ninjagoals").status())
    if goals:
        for g, parts, ready in goals:
            bits = ", ".join(f"{k.replace('_soul', ' soul')} {n}/{m}" for k, (n, m) in parts.items())
            out.append(f"- Ninja goal **{g['name']}**: {'READY' if ready else bits}" + (f" (Lv{g['level']})" if g.get("level") else ""))
    sp = _try(lambda: __import__("swpnplan").enhance_plan())
    if sp is not None:
        out.append(f"- S.Wpn: {len(sp)} free enhances waiting for copies" if sp else "- S.Wpn: every free enhance done; more copies come from realm drops")
    out.append("")
    out += ["## Not automated yet", ""] + [f"- {x}" for x in NOT_AUTOMATED] + [""]
    return "\n".join(out)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    text = build()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
