"""Run modules/worldwar.run with the date window faked open and a scratch state file, 2026-10-22.
Registration is really closed, so Register is greyed out and the module must not click it."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
from experiments import probekit  # noqa: E402
from modules import worldwar  # noqa: E402

worldwar._period = lambda now=None: "TEST-period"
worldwar.STATE = os.path.join(tempfile.gettempdir(), "worldwar_state_test.json")
if os.path.exists(worldwar.STATE):
    os.remove(worldwar.STATE)
b = B.Bot()
probekit.watchdog(180)
print("run 1:", worldwar.run(b), flush=True)
print("run 2:", worldwar.run(b), flush=True)
print("run 3:", worldwar.run(b), flush=True)
print("state:", open(worldwar.STATE).read(), flush=True)
