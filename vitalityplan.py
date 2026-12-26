"""Who gets Vitality, in Keshav's order (10-28: "first save it for the daily task > jinchuriki >
realms(only for the gear we need) > stages").

Each spender asks spendable(purpose) instead of reading Vitality itself:
- "daily": the Daily Task's own Clear Stage work (modules/dailytask -> fights.run(daily=True)): all of it.
- "jbattle": the Jinchuriki Battle capture: what the Daily Task reserve leaves.
- "realm" / "stages": what both reserves leave (realms only fight the rounds whose S.Wpn pool the
  formation still needs: modules/realm.wanted_pages()).

Daily Task reserve: while fewer than 10 tasks are handed in today, the Vitality the accepted Clear
Stage task still needs, plus 4 for one more (Clear Stage tasks ask 1-4 stages; it's the only Daily
Task that costs Vitality: the Realms one isn't taken). Jinchuriki reserve: 60 while no beast is held,
and during a hold 60 less the regeneration due before it ends, for a capture every day (Keshav 12-04;
modules/jbattle.reserve()). Income is ~58 a day (48 regen + 2 x 5 Extra), so stages get little.
"""
DAILY_TASKS = 10
NEXT_CLEAR_STAGE = 4


def daily_reserve():
    """Vitality kept for today's Daily Task Clear Stage work, from the server's task state."""
    try:
        from modules import dailytask
        done = dailytask._done_today()
        if done is not None and done >= DAILY_TASKS:
            return 0
        q = (dailytask._server_state() or {}).get("quest") or {}
        left = max(0, (q.get("need") or 0) - (q.get("have") or 0)) if q.get("name") == "clear stage" else 0
        return left + NEXT_CLEAR_STAGE
    except Exception:
        return NEXT_CLEAR_STAGE


def expiring_buff():
    """Extra Vitality (military_orders_buff, refreshed non-stacking to 5 at 12:00 & 18:00 ET)
    that would be overwritten before either Daily Task or Jinchuriki Battle can use it.
    Because the server spends military_orders_buff BEFORE military_orders stock, spending this
    on realms/stages costs stock 0 and rescues free EXP that otherwise vanishes at refresh."""
    import datetime as dt
    import statehook
    from bot import SERVER_TZ
    w = statehook.wallet() or {}
    buff = int(w.get("military_orders_buff") or 0)
    if buff <= 0 or daily_reserve() > 0:
        return 0
    now = dt.datetime.now(SERVER_TZ)
    # Preserve the 18:00 buff overnight (18:00-23:59) so tomorrow's 00:00 Daily Task spends it
    # first; whatever remains after Daily Task finishes (00:00-11:59) is rescued before 12:00.
    if now.hour >= 18:
        return 0
    next_refresh = now.replace(hour=12 if now.hour < 12 else 18, minute=0, second=0, microsecond=0).timestamp()
    from modules import jbattle
    held = jbattle._state().get("held") or {}
    end = held.get("end") or (held.get("since", 0) + held.get("hours", jbattle.HOURS) * 3600 if held else 0)
    if end <= 0 or end < next_refresh:
        return 0
    return buff


def spendable(purpose):
    """Vitality `purpose` may spend now (see the docstring), or None without the tap."""
    import statehook
    v = statehook.vitality()
    if v is None or purpose == "daily":
        return v
    v -= daily_reserve()
    if purpose == "jbattle":
        return v
    from modules import jbattle
    base = v - jbattle.reserve()
    eb = expiring_buff()
    return max(base, eb) if eb else base


def summary():
    import statehook
    from modules import jbattle
    eb = expiring_buff()
    extra = f", expiring buff {eb}" if eb else ""
    return (f"Vitality {statehook.vitality()}: Daily Task keeps {daily_reserve()}, Jinchuriki keeps "
            f"{jbattle.reserve()}{extra}, realms/stages may spend {spendable('stages')}")
