"""Auto progression: take the next harder step of a ladder as soon as the account is strong enough.

Keshav 2026-10-22: "we also need auto progression: if we are strong enough to tackle a harder
stage/trial/realm/anything else it should go ahead and do that". docs/progression.md audits
every ladder; this module is the shared part the ladder modules use:

- power(bot=None): our Battle Points (the PVE fighting power the town avatar shows; the game's
  recommended powers compare with it). From the state tap's SC_Account_UserFightVauleRet (sent
  at login and on every change), else the Elite record's pvp_power, else the avatar by OCR (when
  a bot is given and the town is showing), else the last value seen (kept in the state file).
- level(): the character's level (tap, then the quiz module's last level).
- table(ladder): the ladder's requirements from data/progression.json, which
  experiments/progression_data.py builds from the game database 01000000.bin (Trials:
  recommended power; Crusade: recommended level; Top Kages / Lost Tower: unlock levels).
- can_try(ladder, step, need_power=None, retry="daily") -> (ok, why): the rule.
- record(ladder, step, result, note=""): remember a "win" or "loss" (and log it).

The rule (Keshav via the main session, 10-22):
1. A step with a known recommended power is tried only when our power is at or above it.
2. Without a number, it is simply tried (the modules try once a day and stop for the day on a loss).
3. A lost step is not tried again until the next server day, or sooner once our power has grown
   GROWTH (5%) since the loss. With retry="growth" (a loss costs something, e.g. a trial's one
   run a day) a lost step waits for the growth only, or for RETRY_DAYS days.
State: data/progression_state.json. One line per result: logs/progression.csv. A wall falling (the
first win of a step lost before) sends a toast ("Progression: ... beaten").
"""
import datetime as dt
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "progression.json")
STATE = os.path.join(HERE, "data", "progression_state.json")
LOG = os.path.join(HERE, "logs", "progression.csv")
GROWTH = 1.05          # a lost step comes back once our power is 5% above what it was at the loss
RETRY_DAYS = 7         # retry="growth" steps are tried again after a week whatever the power
# retry="daily" (11-29, Keshav: "bring the wasted time to zero"): a lost step used to come back every
# new day at the same power (power grows ~1-1.5% a day), and those losses were 3% of the bot's time.
# Now it comes back with DAILY_GROWTH more power than at the loss, or after DAILY_DAYS days.
DAILY_GROWTH = 1.02
DAILY_DAYS = 3


def _day():
    from bot import server_day
    return server_day()


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE)


_data = None


def table(ladder):
    """{step id (str): requirements} for a ladder in data/progression.json ({} if unknown)."""
    global _data
    if _data is None:
        try:
            with open(DATA, encoding="utf-8") as f:
                _data = json.load(f)
        except (OSError, ValueError):
            _data = {}
    return _data.get(ladder, {})


def _tap_power():
    import statehook
    d = statehook.latest("SC_Account_UserFightVauleRet")
    if d and d.get("pve"):
        return d["pve"]
    if d is not None:                 # the newest says 0 (login sends 0s first): an older one
        for _t, _n, dec, _p in reversed(statehook.messages(0, {"SC_Account_UserFightVauleRet"}) or []):
            if dec and dec.get("pve"):
                return dec["pve"]
    e = statehook.latest("SC_CrossServerWar_EliteRecRet")
    return e.get("pvp_power") or None if e else None


def _ocr_power(bot):
    import ui
    from modules.myoboku import battle_points
    img = bot.shot()
    return battle_points(img) if ui.in_town(img) else None


def power(bot=None):
    """Our Battle Points now (see the module docstring), or None if never seen."""
    p = None
    try:
        p = _tap_power()
    except Exception:
        pass
    if not p and bot is not None:
        try:
            p = _ocr_power(bot)
        except Exception:
            p = None
    st = _load()
    if p:
        if st.get("power") != p:
            st["power"], st["power_t"] = p, time.time()
            _save(st)
        return p
    return st.get("power")


def level():
    """The character's level: the tap (login message, then any main-hero level-up), else the
    last level the tap gave (kept in the state file; levels never go down), else the quiz
    module's last level; None if nothing knows."""
    lv = None
    try:
        import statehook
        d = statehook.latest("SC_Account_CharInfoNtf") or {}
        lv = d.get("level")
        up = statehook.level_up(d.get("_t", 0)) if lv else None
        if up and up.get("level"):
            lv = max(lv, up["level"])
    except Exception:
        lv = None
    st = _load()
    if lv:
        if lv > st.get("level", 0):
            st["level"] = lv
            _save(st)
        return lv
    if st.get("level"):
        return st["level"]
    try:
        from modules import quiz
        return quiz._last_level()
    except Exception:
        return None


def _key(ladder, step):
    return f"{ladder}/{step}"


def last(ladder, step):
    """The remembered result of a step: {"result", "day", "t", "power", "wins", "losses"} or None."""
    return _load().get("steps", {}).get(_key(ladder, step))


def can_try(ladder, step, need_power=None, retry="daily", p=None):
    """(ok, why). See the module docstring for the rule. `p` overrides our power (tests)."""
    p = power() if p is None else p
    if need_power and p is not None and p < need_power:
        try:
            import state
            state.need(ladder, f"power:{step}", f"Battle Points for {step} (recommended)", p, need_power)
        except Exception:
            pass
        return False, f"power {p:,} < recommended {need_power:,}"
    r = last(ladder, step)
    if not r or r.get("result") != "loss":
        return True, (f"power {p:,} >= recommended {need_power:,}" if need_power and p else "")
    lost_at = r.get("power")
    if p and lost_at and p >= lost_at * GROWTH:
        return True, f"lost on {r['day']} at {lost_at:,}; power is now {p:,} (+{p / lost_at - 1:.0%})"
    today = _day()
    if retry == "daily" and r.get("day") != today:
        days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(r["day"])).days if r.get("day") else 99
        if p and lost_at and p >= lost_at * DAILY_GROWTH:
            return True, f"lost on {r['day']} at {lost_at:,}; power is now {p:,} (+{p / lost_at - 1:.1%})"
        if days >= DAILY_DAYS or not lost_at:
            return True, f"lost on {r['day']}: trying again"
    if retry == "growth" and r.get("day"):
        days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(r["day"])).days
        if days >= RETRY_DAYS:
            return True, f"lost {days} days ago: trying again"
    want = f"{int(lost_at * (DAILY_GROWTH if retry == 'daily' else GROWTH)):,}" if lost_at else "more"
    if lost_at:
        try:
            import state
            state.need(ladder, f"power:{step}", f"Battle Points to beat {step}", p, int(lost_at * GROWTH),
                       f"lost on {r['day']} at {lost_at:,}")
        except Exception:
            pass
    return False, (f"lost on {r['day']} at power {f'{lost_at:,}' if lost_at else '?'}; waiting for "
                   + (f"{DAILY_DAYS} days or " if retry == "daily" else "") + f"power {want}")


def ladder_wall(ladder):
    """(step, can_try) for the ladder's most recent result when it was a loss, else (None, (True, "")).
    For modules that fight straight on without naming the next step first (Six Paths, Samsara, the
    Forbidden Jutsu Lab): their fights wait while the last loss's step isn't worth another try."""
    steps = _load().get("steps", {})
    pre = _key(ladder, "")
    mine = [(k, v) for k, v in steps.items() if k.startswith(pre) and v.get("t")]
    if not mine:
        return None, (True, "")
    k, v = max(mine, key=lambda kv: kv[1]["t"])
    if v.get("result") != "loss":
        return None, (True, "")
    step = k[len(pre):]
    return step, can_try(ladder, step)


def record(ladder, step, result, note="", label=None):
    """Remember a step's result ("win" / "loss"), log it, and toast a wall falling (a win after losses)."""
    p = power()
    if result == "win":
        try:
            import state
            state.clear_need(ladder, f"power:{step}")
        except Exception:
            pass
    st = _load()
    steps = st.setdefault("steps", {})
    r = steps.setdefault(_key(ladder, step), {"wins": 0, "losses": 0})
    # a wall falls: the first win of a step that was lost before (a plain first record of a step
    # the account already beat, e.g. Genin Hard, is not news)
    wall = result == "win" and not r.get("wins") and r.get("losses")
    lost_at = r.get("power")
    r.update(result=result, day=_day(), t=time.time(), power=p, note=note[:120])
    r["wins" if result == "win" else "losses"] = r.get("wins" if result == "win" else "losses", 0) + 1
    _save(st)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8") as f:
        if new:
            f.write("time,ladder,step,result,power,note\n")
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')},{ladder},{step},{result},{p or ''},"
                f"{(label or note).replace(',', ';')}\n")
    if wall:
        try:
            import notify
            notify.send("Ninja World bot", f"Progression: {label or step} ({ladder}) beaten at Battle Points "
                        f"{p or '?'} (lost before at {lost_at or '?'}).", key=f"progression-{ladder}-{step}", every=0)
        except Exception:
            pass
    return r


def summary():
    """One line per remembered step, for logs and reports."""
    out = []
    for k, r in sorted(_load().get("steps", {}).items()):
        out.append(f"{k}: {r.get('result')} {r.get('day')} (power {r.get('power')}; "
                   f"{r.get('wins', 0)}W/{r.get('losses', 0)}L)")
    return out


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print("power:", power(), " level:", level())
    print("\n".join(summary()) or "no results yet")
