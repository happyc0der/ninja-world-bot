"""Keep the Ninja World client light (per process; nothing system-wide). Since 11-24 it yields to
everything else (Below Normal); before, it took priority over background work.

For every www.plaync100.net.exe process (and bot.py itself):
- CPU priority: Below Normal (so interactive work always comes first).
- Power throttling: keep timer resolution active while allowing EcoQoS for efficiency.
- GPU scheduling priority High is disabled (GPU_HIGH = False).
All of it resets when the client restarts. Run: uv run python perfboost.py
"""
import ctypes
import ctypes.wintypes as wt

import psutil

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

PROCESS_SET_INFORMATION = 0x0200
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ProcessPowerThrottling = 4
PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION = 0x4
D3DKMT_SCHEDULINGPRIORITYCLASS_HIGH = 4


class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [("Version", wt.ULONG), ("ControlMask", wt.ULONG), ("StateMask", wt.ULONG)]


# Keshav 11-24: "consume minimal resources on my computer ... stay minimized and pose no problem":
# every client process Below Normal (was Flash High, the rest Above Normal), so whatever he runs comes
# first; power throttling stays off only so a minimized client keeps its timers (the bot needs it live)
PRIORITY = {k: psutil.BELOW_NORMAL_PRIORITY_CLASS for k in ("ppapi", "gpu-process", "renderer", "browser", "utility")}
GPU_HIGH = False            # was: the client's GPU process at High GPU priority


def client_processes():
    for p in psutil.process_iter(["name", "cmdline"]):
        if p.info["name"] == "www.plaync100.net.exe":
            cmd = " ".join(p.info["cmdline"] or [])
            kind = cmd.split("--type=")[1].split()[0] if "--type=" in cmd else "browser"
            yield p, kind


def no_throttling(pid):
    h = kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return False
    st = PROCESS_POWER_THROTTLING_STATE(PROCESS_POWER_THROTTLING_CURRENT_VERSION,
                                        PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION,
                                        0)  # keep timer resolution; allow EcoQoS (E-cores) for low power/P-core contention
    ok = kernel32.SetProcessInformation(h, ProcessPowerThrottling, ctypes.byref(st), ctypes.sizeof(st))
    kernel32.CloseHandle(h)
    return bool(ok)


def gpu_priority_high(pid):
    h = kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return False
    try:
        fn = gdi32.D3DKMTSetProcessSchedulingPriorityClass
        fn.argtypes = [wt.HANDLE, ctypes.c_int]
        return fn(h, D3DKMT_SCHEDULINGPRIORITYCLASS_HIGH) == 0  # NTSTATUS 0 = success
    except AttributeError:
        return False
    finally:
        kernel32.CloseHandle(h)


def apply():
    out = []
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except psutil.Error:
        pass
    for p, kind in client_processes():
        r = [kind, p.pid]
        if kind in PRIORITY:
            try:
                p.nice(PRIORITY[kind])
                r.append("prio ok")
            except psutil.Error as e:
                r.append(f"prio {type(e).__name__}")
        r.append("no-throttle ok" if no_throttling(p.pid) else f"no-throttle err {ctypes.get_last_error()}")
        if kind == "gpu-process" and GPU_HIGH:
            r.append("gpu-prio high ok" if gpu_priority_high(p.pid) else "gpu-prio failed")
        out.append(r)
    return out


if __name__ == "__main__":
    for r in apply():
        print(*r)
