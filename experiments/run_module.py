"""Run one bot module once under supervision: python experiments/run_module.py <module> (2026-10-25)."""
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B
import safety

print("idle", round(safety.idle_seconds()), "s", flush=True)
m = importlib.import_module("modules." + sys.argv[1])
b = B.Bot()
t = time.time()
print("ready:", m.ready(b) if hasattr(m, "ready") else "-", flush=True)
print("result:", m.run(b), flush=True)
print(f"took {time.time() - t:.0f}s", flush=True)
