"""Flash memory probe (10-28, the reload-free fix): Flash's own counters (statehook nwMem: AS3 heap
in use, whole player, heap free) next to the process's private memory, then a garbage-collection
nudge (nwGC) and the same again. Read-only: no packet is sent.

    uv run python experiments/flash_mem.py            # once
    uv run python experiments/flash_mem.py watch 60   # every 60 s, no GC
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import direct  # noqa: E402
import perf  # noqa: E402

MB = 1024 * 1024


def counters(name="__nwMem"):
    r = direct.call(name)
    if not isinstance(r, str):
        return None
    total, private, free = (float(x) / MB for x in r.split(","))
    return total, private, free


def line(tag, c):
    s = perf.sample(1) or {}
    if c is None:
        return f"{tag}: probe not in this game load (next reload); process {s.get('private_mb')} MB"
    return (f"{tag}: AS3 heap {c[0]:.0f} MB, player {c[1]:.0f} MB, heap free {c[2]:.0f} MB; "
            f"process {s.get('private_mb')} MB, CPU {s.get('cpu_pct')}%")


if __name__ == "__main__":
    if sys.argv[1:2] == ["watch"]:
        every = float(sys.argv[2]) if len(sys.argv) > 2 else 60
        while True:
            print(time.strftime("%H:%M:%S"), line("now", counters()), flush=True)
            time.sleep(every)
    print(line("before GC", counters()))
    c = counters("__nwGC")
    time.sleep(3)
    print(line("after GC ", counters()))
