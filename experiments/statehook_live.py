"""Live test of statehook (Keshav OK'd it 2026-10-21): load the game with the hook, then without,
idle in town, and compare Flash CPU; also capture the messages.

Needs bot.py stopped (its own fps interceptor would clash with this one). Holds the main
checkout's game lock for the whole run.

  uv run python experiments/statehook_live.py [SECONDS_PER_PHASE] [hooked|plain|both]
"""
import collections
import json
import msvcrt
import os
import statistics
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fpsboost  # noqa: E402
import perf  # noqa: E402
import statehook  # noqa: E402
import vision  # noqa: E402
from game import Game  # noqa: E402

MAIN_LOCK = os.path.join(os.path.expanduser("~"), ".ninjaworldbot", "game.lock")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "statehook")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def reload_to_town():
    """reload.py's flow: reload the page, press Play if the login screen shows, wait for town."""
    g = Game(lock=False)
    g.s.send("Page.reload", ignoreCache=False)
    time.sleep(10)
    end = time.time() + 150
    while time.time() < end:
        try:
            g = Game(lock=False)
            img = g.shot()
            if vision.find(img, "town_bar", 0.8):
                return True
            hit = vision.find(img, "play_btn", 0.8)
            if hit:
                g.click(hit[0], hit[1])
        except Exception as e:
            log("waiting:", e)
        time.sleep(3)
    return False


def phase(hooked, secs):
    fpsboost.STATE_HOOK = hooked
    b = fpsboost.FpsBoost(60)
    b.start_thread()
    log(f"interceptor up (hook {'ON' if hooked else 'off'}); reloading")
    t_load = time.time()
    town = reload_to_town()
    log(f"town: {town} after {time.time() - t_load:.0f} s; patched SWFs: {b.patched}")
    b.stop = True
    b.thread.join(5)
    b.s.close()
    time.sleep(10)  # let the town settle
    tap = statehook.Tap()
    at_town = tap.hooked()
    login = tap.drain()  # everything since the load (login burst)
    seen_ids = tap.eval("Object.keys(window.__nwlast || {}).map(Number)") or []
    msgs, cpu, mem, stop = [], [], [], threading.Event()

    def drainer():
        while not stop.is_set():
            try:
                msgs.extend(tap.drain())
            except Exception as e:
                log("drain:", e)
            stop.wait(1)
    th = threading.Thread(target=drainer, daemon=True)
    th.start()
    end = time.time() + secs
    while time.time() < end:
        s = perf.sample(15)
        if s:
            cpu.append(s["cpu_pct"]); mem.append(s["private_mb"])
            log(f"  flash {s['private_mb']} MB, {s['cpu_pct']}% CPU; messages so far {len(msgs)}")
    stop.set(); th.join(5)
    msgs.extend(tap.drain())
    res = dict(hooked=hooked, town=town, messages_at_town=at_town, login_burst=len(login),
               login_bytes=sum(len(m[4]) for m in login), kinds_seen=len(seen_ids),
               cpu_median=statistics.median(cpu) if cpu else None, cpu_mean=round(statistics.mean(cpu), 1) if cpu else None,
               cpu_samples=cpu, mem_mb=mem, idle_messages=len(msgs), idle_rate=round(len(msgs) / secs, 2),
               idle_bytes=sum(len(m[4]) for m in msgs))
    if hooked:
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, time.strftime("capture-%Y%m%d-%H%M%S.jsonl"))
        with open(path, "w", encoding="utf-8") as f:
            for n, t, i, name, d in login + msgs:
                f.write(json.dumps([n, t, i, name, d.hex()]) + "\n")
        res["capture"] = path
        res["top_login"] = collections.Counter(m[3] for m in login).most_common(25)
        res["top_idle"] = collections.Counter(m[3] for m in msgs).most_common(15)
        res["largest"] = sorted(((len(m[4]), m[3]) for m in login + msgs), reverse=True)[:10]
        dec = {}
        for n, t, i, name, d in login + msgs:
            if name in statehook.DECODERS:
                try:
                    dec[name] = statehook.decode(name, d)
                except Exception as e:
                    dec[name] = f"decode failed: {e} ({d.hex()})"
        res["decoded"] = dec
    tap.s.close()
    return res


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 180
    which = sys.argv[2] if len(sys.argv) > 2 else "both"
    f = open(MAIN_LOCK, "a+")
    f.seek(0)
    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)  # raises if a bot script holds it
    log("holding the game lock")
    results = []
    try:
        if which in ("hooked", "both"):
            results.append(phase(True, secs))
        if which in ("plain", "both"):
            results.append(phase(False, secs))
    finally:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        f.close()
        log("lock released")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, time.strftime("results-%Y%m%d-%H%M%S.json")), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1, default=str)
    for r in results:
        print(json.dumps(r, default=str)[:3000])


if __name__ == "__main__":
    main()
