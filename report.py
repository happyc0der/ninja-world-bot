"""Summarise a game day from logs/bot.log: what each module achieved and what failed.

    uv run python report.py            # today (server day, US Eastern)
    uv run python report.py 2026-10-21
Writes logs/report-<day>.md and prints it.
"""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _by_module(lines):
    by = collections.defaultdict(list)
    for ln in lines:
        m = re.search(r"INFO    ([a-z]+): (.*)$", ln)
        if m:
            by[m.group(1)].append((ln[11:19], m.group(2)))
    return by


def counts(lines):
    """[(what, count)] for one day's bot.log lines (audit.py shows these too)."""
    by = _by_module(lines)

    def total(mod, pat):
        n = 0
        for _, x in by[mod]:
            m = re.search(pat, x)
            if m:
                n += int(m.group(1))
        return n

    return [
        ("Fortify upgrades", total("fortify", r"fortified (\d+) times")),
        ("Story stages cleared", total("fights", r"(\d+) stages cleared")),
        ("Arena fights", sum(1 for _, x in by["arena"] if re.search(r"(win|lose)", x))),
        ("Global Arena fights", sum(x.count(": lose") + x.count(": win") for _, x in by["globalarena"])),
        ("Crusade battles won", total("crusade", r"(\d+) crusade battles")),
        ("Treasure hunts started", sum(1 for _, x in by["treasurehunt"] if "started map" in x)),
        ("Paid ramen makes (coupons)", sum(x.count("paid ramen made") for _, x in by["ramen"])),
        ("Janken games", total("janken", r"(\d+) games")),
        ("Daily Task hand-ins", sum(x.count("handed in") for _, x in by["dailytask"])),
        ("Realm stages (cleared + replayed)", total("realm", r"(\d+) cleared") + total("realm", r"(\d+) replayed")),
        ("S.Wpn swaps / enhances", total("swpn", r"(\d+) S.Wpn swaps") + sum(x.count("copies)") for _, x in by["swpn"] + by["bagspace"])),
        ("Bag stacks sold", sum(int(n) for _, x in by["bagspace"] for n in re.findall(r" x(\d+)", x))),
        ("Page reloads (memory / stuck UI)", sum(1 for ln in lines if "reloaded" in ln or "reloading the game" in ln)),
    ]


def main():
    from bot import server_day
    day = sys.argv[1] if len(sys.argv) > 1 else server_day()
    lines = [ln.rstrip() for ln in open(os.path.join(HERE, "logs", "bot.log"), encoding="utf-8", errors="replace")
             if ln.startswith(day)]
    by = _by_module(lines)
    res = [(t, mod, x) for mod, rows in by.items() for t, x in rows]
    out = [f"# Ninja World bot report, {day}", "", "| What | Count |", "| --- | --- |"]
    out += [f"| {k} | {v} |" for k, v in counts(lines)]
    out += ["", "## Last result per module", ""]
    for mod in sorted(by):
        if not by[mod]:                    # touched by a count above, never ran that day
            continue
        t, x = by[mod][-1]
        out.append(f"- **{mod}** ({t}): {x[:180]}")
    try:                                   # auto progression: harder steps tried today (progression.py)
        prog = [ln.rstrip().split(",", 5) for ln in open(os.path.join(HERE, "logs", "progression.csv"), encoding="utf-8")
                if ln[:10] == day]
    except OSError:
        prog = []
    if prog:
        out += ["", "## Progression (harder steps tried)", ""]
        for p in prog:
            out.append(f"- {p[0][11:]} **{p[1]}** {p[5] if len(p) > 5 and p[5] else p[2]}: {p[3]} (Battle Points {p[4]})")
    bad = [(t, mod, x) for t, mod, x in res if re.search(r"not found|stuck|failed|STOP|error", x)]
    out += ["", f"## Problems ({len(bad)})", ""]
    for t, mod, x in bad[-15:]:
        out.append(f"- {t} **{mod}**: {x[:160]}")
    text = "\n".join(out) + "\n"
    path = os.path.join(HERE, "logs", f"report-{day}.md")
    open(path, "w", encoding="utf-8").write(text)
    print(text)


if __name__ == "__main__":
    main()
