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
    return v - jbattle.reserve()


def summary():
    import statehook
    from modules import jbattle
    return (f"Vitality {statehook.vitality()}: Daily Task keeps {daily_reserve()}, Jinchuriki keeps "
            f"{jbattle.reserve()}, realms/stages may spend {spendable('stages')}")
