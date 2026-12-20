"""Auto progression, live test: takes the game lock (waits up to an hour for it), then
- prints our power / level and the Trials modes the bot would pick (opens the Trials window, no fight);
- runs topkages (practice + challenge the next Kage stage: a real 1-v-1 fight);
- runs myoboku (the daily try of the next stage: a real fight, waited out);
- prints every remembered progression step.
    uv run python experiments/progression_live.py [kages] [myoboku] [trials]"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game  # noqa: E402

args = sys.argv[1:]
latest = args[args.index("--latest") + 1] if "--latest" in args else None   # HHMM: give up after it
want = {a for a in args if a.isalpha()} or {"trials", "kages", "myoboku"}
t0 = time.time()
game._take_lock(wait=3600)
print(time.strftime("%H:%M:%S"), f"lock after {time.time() - t0:.0f} s", flush=True)
if latest and time.strftime("%H%M") > latest:
    print("too late (a timed event is near): not testing", flush=True)
    sys.exit(0)
import bot as B  # noqa: E402
import progression  # noqa: E402
import statehook  # noqa: E402
import ui  # noqa: E402

b = B.Bot()
print("power", progression.power(b), "level", progression.level(), flush=True)
if "trials" in want:
    from modules import trials
    ok = trials._open(b)
    d = statehook.latest("SC_Enter_WorldMap") or {}
    print("trials window", ok, "camp_stars", d.get("camp_stars"), flush=True)
    stars = trials._camp_stars()
    for t in trials.TRIAL_IDS:
        log = []
        print("  ", t, trials._modes(t, stars, log), log, flush=True)
    ui.to_town(b)
if "kages" in want:
    from modules import topkages
    t = time.time()
    print(time.strftime("%H:%M:%S"), "topkages ->", topkages.run(b), f"({time.time() - t:.0f} s)", flush=True)
if "myoboku" in want:
    from modules import myoboku
    t = time.time()
    print(time.strftime("%H:%M:%S"), "myoboku ->", myoboku.run(b), f"({time.time() - t:.0f} s)", flush=True)
print("\n".join(progression.summary()), flush=True)
