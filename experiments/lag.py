"""Measure client smoothness without taking the game lock (read-only: tracing + process stats).

lag.py [LABEL] [SECONDS]
Prints composited frames/s (Chromium trace), Flash CPU % of one core, Flash memory,
and the worst frame gap (ms) - the stutter you feel.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cdp  # noqa: E402
import perf  # noqa: E402


def trace(seconds):
    s = cdp.Session(cdp.game_page())
    s.send("Tracing.start", transferMode="ReportEvents",
           categories="viz,gpu")
    t0 = time.time()
    cpu = perf.sample(seconds)
    s.send("Tracing.end")
    draws = []
    end = time.time() + 30
    while time.time() < end:
        msg = s.next_event(2)
        if not msg:
            continue
        if msg["method"] == "Tracing.dataCollected":
            for e in msg["params"]["value"]:
                if e.get("name") == "SkiaRenderer::SwapBuffers" and e.get("ph") == "X":
                    draws.append(e["ts"])
        elif msg["method"] == "Tracing.tracingComplete":
            break
    s.close()
    draws.sort()
    gaps = [(b - a) / 1000 for a, b in zip(draws, draws[1:])]
    return {"fps": round(len(draws) / seconds, 1), "worst_gap_ms": round(max(gaps), 0) if gaps else None,
            "p95_gap_ms": round(sorted(gaps)[int(len(gaps) * 0.95)], 0) if gaps else None,
            "flash_cpu": cpu and cpu["cpu_pct"], "flash_mb": cpu and cpu["private_mb"]}


if __name__ == "__main__":
    label = sys.argv[1] if len(sys.argv) > 1 else "now"
    secs = float(sys.argv[2]) if len(sys.argv) > 2 else 6
    for _ in range(3):
        print(label, json.dumps(trace(secs)), flush=True)
