"""Event watch (Keshav 10-30: "continue to automate the new menus, I think they change every month").

The More Events panel and the event row rotate. At every login the server announces each open
event (SC_BaseActivity_OpenActivityRet: its TYPE_NewActiveList_* id, open, end; freebies.running()),
and data/event_types.json names the ids (read from the client's CONST_SHORTCUTS). data/events_known.json
says what each type is to the bot:
- "auto: <module>": a module plays it whenever the server says it is open (freebies, wheeloffate,
  weaponguide, fivekages), so a rerun next month needs nothing new;
- "paid: <why>": everything in it needs gold or a top-up (checked read-only, docs/menus.md);
- "info": nothing to take.
An open event of a type that file doesn't list is new: one notification per type and per run of
the event, and a log line, so it can be looked at (experiments/event_sweep.py opens windows
read-only) and then automated or marked paid. Once a day the whole open list is logged. Server data
only: no window is opened, nothing is sent.
"""
import json
import os
import time

NAME = "eventwatch"
EVERY = 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = os.path.join(HERE, "data", "event_types.json")
KNOWN = os.path.join(HERE, "data", "events_known.json")
STATE = os.path.join(HERE, "data", "eventwatch_state.json")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def name(event):
    return _load(TYPES, {}).get("types", {}).get(str(event), f"type {event}")


def survey():
    """[(id, name, end, verdict or None)] of the open events, or None without the login's list."""
    import state, statehook
    from modules import freebies
    running = freebies.running()
    if running is None:
        return None
    known = _load(KNOWN, {}).get("events", {})
    out = [(e, name(e), end, known.get(str(e))) for e, end in sorted(running.items())]
    lot = statehook.latest("SC_Lottery_OpenActiveRet") or state.latest("SC_Lottery_OpenActiveRet")
    if lot and lot.get("open") and (lot.get("end", 0) <= 0 or lot["end"] > time.time()):
        out.append((0, "Ninja Treasure", lot["end"], known.get("0")))
    try:
        rings = statehook.rings() or {}
        seen_ids = {e for e, *_ in out}
        for tid, info in (rings.get("ev") or {}).items():
            vis = info[0] if isinstance(info, (tuple, list)) and len(info) >= 1 else (
                isinstance(info, dict) and info.get("vis"))
            if not vis:
                continue
            try:
                eid = int(tid)
            except (TypeError, ValueError):
                continue
            if eid not in seen_ids:
                out.append((eid, name(eid), 0, known.get(str(eid))))
                seen_ids.add(eid)
    except Exception:
        pass
    return out


def _new(st, events):
    """The unknown open events not notified for this run of theirs yet."""
    told = st.get("told", {})
    return [x for x in events if x[3] is None and f"{x[0]}:{x[2]}" not in told]


def ready(bot):
    from bot import server_day
    events = survey()
    if events is None:
        return False
    st = _load(STATE, {})
    return st.get("day") != server_day() or bool(_new(st, events))


def _when(end):
    return time.strftime("%m-%d", time.localtime(end)) if end > 0 else "no end"


def run(bot):
    import notify
    from bot import server_day
    events = survey()
    if events is None:
        return "no open-event list from the server yet (next login)"
    st = _load(STATE, {})
    new = _new(st, events)
    if new:                             # one notification for the lot (10-30: ten at once at the first run)
        notify.send("Ninja World bot", f"{len(new)} new event(s) open, not checked yet: "
                    + ", ".join(f"{n} until {_when(end)}" for _e, n, end, _v in new)
                    + ". They may have free rewards to automate.", key=f"events-{server_day()}", every=0)
    for e, _n, end, _v in new:
        st.setdefault("told", {})[f"{e}:{end}"] = time.time()
    st["told"] = {k: t for k, t in st.get("told", {}).items() if time.time() - t < 90 * 86400}
    st["day"] = server_day()
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    def fmt(x):
        return f"{x[1]}({x[0]}, {_when(x[2])}{', ' + x[3] if x[3] else ''})"
    out = f"{len(events)} events open"
    if new:
        out += "; NEW, not checked: " + ", ".join(fmt(x) for x in new)
    unknown_old = [x for x in events if x[3] is None and x not in new]
    if unknown_old:
        out += "; still unchecked: " + ", ".join(fmt(x) for x in unknown_old)
    auto = [x for x in events if (x[3] or "").startswith("auto")]
    if auto:
        out += "; played: " + ", ".join(fmt(x) for x in auto)
    return out
