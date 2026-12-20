"""Client performance numbers: Flash (ppapi) process memory and CPU, and game frame rate.

  uv run python perf.py [SECONDS]
"""
import sys
import time

import psutil


def flash_process():
    for p in psutil.process_iter(["name", "cmdline"]):
        if p.info["name"] == "www.plaync100.net.exe" and "--type=ppapi" in (p.info["cmdline"] or []):
            return p
    return None


def sample(seconds=5.0):
    """{'pid', 'private_mb', 'cpu_pct' (of one core), 'started'} for the Flash process."""
    p = flash_process()
    if not p:
        return None
    t0 = p.cpu_times()
    time.sleep(seconds)
    t1 = p.cpu_times()
    busy = (t1.user + t1.system) - (t0.user + t0.system)
    return {"pid": p.pid, "private_mb": round(p.memory_info().private / 2**20),
            "cpu_pct": round(busy / seconds * 100, 1),
            "started": time.strftime("%H:%M:%S", time.localtime(p.create_time()))}


def fps(game, seconds=4.0):
    """Frames the page actually painted per second (screencast frame count)."""
    frames = game.s.screencast(seconds)
    return round(len(frames) / seconds, 1)


def drawn_fps(game, seconds=5.0):
    """Frames actually composited per second, from a Chromium trace (no screencast cap)."""
    s = game.s
    s.events.clear()
    s.send("Tracing.start", transferMode="ReportEvents",
           categories="disabled-by-default-devtools.timeline.frame,benchmark,viz")
    time.sleep(seconds)
    s.send("Tracing.end")
    names = {}
    end = time.time() + 30
    while time.time() < end:
        msg = s.next_event(2)
        if not msg:
            continue
        if msg["method"] == "Tracing.dataCollected":
            for e in msg["params"]["value"]:
                names[e.get("name")] = names.get(e.get("name"), 0) + 1
        elif msg["method"] == "Tracing.tracingComplete":
            break
    frames = names.get("DrawFrame") or names.get("Graphics.Pipeline") or 0
    return round(frames / seconds, 1), {k: v for k, v in sorted(names.items(), key=lambda kv: -kv[1])[:8]}


if __name__ == "__main__":
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 5
    print(sample(secs))
