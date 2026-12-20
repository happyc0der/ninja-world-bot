"""Live pass, 2026-10-22: one freebies step per run, e.g.
    uv run python experiments/run_freebies_step.py egg_smash
Waits until Keshav hasn't clicked in the game for 60 s, yields to his clicks, 4-minute watchdog.
Saves the screen before leaving to logs/probe/fs-<step>.png."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments import probekit  # noqa: E402
from modules import freebies  # noqa: E402

step = sys.argv[1]
b = probekit.take(60)
probekit.watchdog(240)
t0 = time.time()
real_town = freebies.ui.to_town


def town_with_dump(bot, *a, **k):                      # keep the step's last screen for review
    bot.shot().save(os.path.join(probekit.OUT, f"fs-{step}-{int(time.time() - t0):03d}.png"))
    return real_town(bot, *a, **k)


freebies.ui.to_town = town_with_dump
print(step, "->", freebies.run(b, only=[step]), f"({time.time() - t0:.0f} s)", flush=True)
