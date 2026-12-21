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


def _gdi_count(pid):
    """Windows GDI object count for `pid` (0 if unavailable or non-Windows)."""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        u32 = ctypes.windll.user32
        h = k32.OpenProcess(0x0400, False, int(pid))  # PROCESS_QUERY_INFORMATION
        if not h:
            return 0
        try:
            return int(u32.GetGuiResources(h, 0))
        finally:
            k32.CloseHandle(h)
    except Exception:
        return 0


def client_snapshot(seconds=2.0):
    """Sample all www.plaync100.net.exe processes: Flash, GPU process, and client totals."""
    procs = []
    for p in psutil.process_iter(["pid", "name", "cmdline", "create_time"]):
        try:
            if (p.info.get("name") or "").lower() != "www.plaync100.net.exe":
                continue
            cmd = " ".join(p.info.get("cmdline") or [])
            role = "browser"
            for r in ("ppapi", "gpu-process", "renderer", "utility"):
                if f"--type={r}" in cmd:
                    role = r
                    break
            procs.append((role, p, p.cpu_times()))
        except Exception:
            pass
    if not procs:
        return None
    time.sleep(seconds)
    now = time.time()
    out = {
        "flash_pid": None, "flash_private_mb": 0, "flash_cpu_pct": 0.0, "flash_gdi": 0,
        "flash_started": "", "gpu_pid": None, "gpu_private_mb": 0, "gpu_rss_mb": 0,
        "gpu_cpu_pct": 0.0, "gpu_uptime_h": 0.0, "total_private_mb": 0, "total_rss_mb": 0,
        "procs": [],
    }
    for role, p, t0 in procs:
        try:
            t1 = p.cpu_times()
            mi = p.memory_info()
            priv_mb = round(getattr(mi, "private", mi.rss) / 2**20)
            rss_mb = round(mi.rss / 2**20)
            cpu = round(((t1.user + t1.system) - (t0.user + t0.system)) / seconds * 100, 1)
            out["total_private_mb"] += priv_mb
            out["total_rss_mb"] += rss_mb
            entry = {"role": role, "pid": p.pid, "private_mb": priv_mb, "rss_mb": rss_mb, "cpu_pct": cpu}
            if role == "ppapi":
                out["flash_pid"] = p.pid
                out["flash_private_mb"] = priv_mb
                out["flash_cpu_pct"] = cpu
                out["flash_gdi"] = _gdi_count(p.pid)
                out["flash_started"] = time.strftime("%H:%M:%S", time.localtime(p.create_time()))
                entry["gdi"] = out["flash_gdi"]
            elif role == "gpu-process":
                out["gpu_pid"] = p.pid
                out["gpu_private_mb"] = priv_mb
                out["gpu_rss_mb"] = rss_mb
                out["gpu_cpu_pct"] = cpu
                out["gpu_uptime_h"] = round(max(0.0, now - p.create_time()) / 3600, 2)
            out["procs"].append(entry)
        except Exception:
            pass
    return out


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
