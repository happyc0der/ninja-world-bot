"""Keeps the bot running without anyone driving it (Keshav 2026-10-22: "eventually i want this
automated without having to drive it using claude"; autostart at logon approved).

Started by the per-user scheduled task "Ninja World bot" (at logon + every 10 min as a keep-alive;
a second supervisor exits at once). It runs bot.py and starts it again whenever it exits:
  - 5 s after a clean exit (bot.py exits 0 to pick up new code), 30 s after a crash;
  - 5 crashes within 15 min: a notification, then 5 min of rest;
  - exit code 42 (the bot stopped itself, e.g. gold went down): not restarted; notification;
  - exit code 3 (another bot.py holds the bot lock): checked again a minute later;
  - no bot log or click for 75 min (a hang; Yggdrasil's hour went 48 min without one): the bot's
    process tree is killed and it is restarted, with a notification.
Once a day it prunes logs/ (trail files older than 7 days; bot.log rotated past 50 MB, one old
copy kept). The bot itself (re)launches the game client in bot mode through Explorer.

    pythonw supervisor.py            run (what the task does)
    python supervisor.py --install   register the scheduled task (per user, no admin)
    python supervisor.py --status    task, supervisor and bot state
    python supervisor.py --stop      stop the bot and supervisor until the next logon/keep-alive
    python supervisor.py --uninstall remove the task
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "logs")
LOG = os.path.join(LOGS, "supervisor.log")
LOCK_DIR = os.path.join(os.path.expanduser("~"), ".ninjaworldbot")   # not AppData: see game.py
LOCK = os.path.join(LOCK_DIR, "supervisor.lock")
STOP_FLAG = os.path.join(LOCK_DIR, "stopped")
TASK = "Ninja World bot"
VENV_PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
VENV_PYW = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
HANG_MIN = 75   # Yggdrasil's hour went 48 min without a click (10-22)
STOPPED_ITSELF = 42


def say(msg):
    os.makedirs(LOGS, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def _single_instance():
    import msvcrt
    os.makedirs(LOCK_DIR, exist_ok=True)
    f = open(LOCK, "a+")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return None
    return f                                   # kept open for the process's life


def _last_activity():
    paths = [
        os.path.join(LOGS, "bot.log"),
        os.path.join(LOGS, "clicks", "clicks.log"),
        os.path.join(LOGS, "health.csv"),
        os.path.join(HERE, "state.json"),
    ]
    return max((os.path.getmtime(p) for p in paths if os.path.exists(p)), default=time.time())


def _fail_loop(started_at, minutes=20, min_reloads=4):
    """True when this bot.py run shows repeated failed reloads over `minutes` with zero clicks."""
    if time.time() - started_at < minutes * 60:
        return False
    clicks = os.path.join(LOGS, "clicks", "clicks.log")
    if os.path.exists(clicks) and time.time() - os.path.getmtime(clicks) < minutes * 60:
        return False
    blog = os.path.join(LOGS, "bot.log")
    if not os.path.exists(blog):
        return False
    import re
    floor_ts = max(started_at, time.time() - minutes * 60)
    cutoff = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(floor_ts))
    try:
        size = os.path.getsize(blog)
        with open(blog, "rb") as f:
            f.seek(max(0, size - 65536))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return False
    if size > 65536 and lines:
        lines = lines[1:]
    ts_re = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
    hits = sum(1 for l in lines if ts_re.match(l) and l[:19] >= cutoff
               and ("reloaded the game (False)" in l or "reload (False)" in l
                    or "town not back" in l or "wrong server" in l))
    return hits >= min_reloads


def prune(days=7, in_loop=False):
    """Trail files (screenshots, json) older than `days` (3 days for bulky event/battle dirs) in
    logs/ subfolders; bot.log past 50 MB becomes bot.log.1 (skipped when in_loop=True)."""
    now = time.time()
    cutoff, removed = now - days * 86400, 0
    fast_dirs = {"events", "crusade", "yggdrasil", "arena", "tournament", "realm"}
    fast_cutoff = now - 3 * 86400
    for root, _, files in os.walk(LOGS):
        if os.path.abspath(root) == os.path.abspath(LOGS):
            continue
        rel = os.path.relpath(root, LOGS)
        top_dir = rel.split(os.sep)[0]
        if top_dir == "clicks":
            old_clog = os.path.join(root, "clicks.log.old")
            try:
                if os.path.exists(old_clog) and os.path.getmtime(old_clog) < cutoff:
                    os.remove(old_clog)
                    removed += 1
            except OSError:
                pass
            continue
        dir_cutoff = fast_cutoff if top_dir in fast_dirs else cutoff
        for name in files:
            p = os.path.join(root, name)
            try:
                if os.path.getmtime(p) < dir_cutoff:
                    os.remove(p)
                    removed += 1
            except OSError:
                pass
    for name in os.listdir(LOGS):              # loose trail images in logs/ itself
        p = os.path.join(LOGS, name)
        try:
            if name.lower().endswith((".png", ".jpg")) and os.path.getmtime(p) < cutoff:
                os.remove(p)
                removed += 1
        except OSError:
            pass
    if not in_loop:
        big = os.path.join(LOGS, "bot.log")
        if os.path.exists(big) and os.path.getsize(big) > 50 * 2**20:
            try:
                os.replace(big, big + ".1")        # the bot reopens bot.log at its next start
            except OSError:
                pass
        con = os.path.join(LOGS, "bot-console.log")
        if os.path.exists(con) and os.path.getsize(con) > 10 * 2**20:
            try:
                os.replace(con, con + ".1")
            except OSError:
                pass
    def prune_sql():
        import sqlite3
        db = os.path.join(HERE, "data", "state.db")
        if not os.path.exists(db):
            return
        try:
            con = sqlite3.connect(db, timeout=15)
            cutoff_db = time.time() - 30 * 86400
            con.execute("DELETE FROM ledger WHERE t < ?", (cutoff_db,))
            con.execute("DELETE FROM loads WHERE first_seen < ?", (cutoff_db,))
            con.commit()
            mode = "PASSIVE" if in_loop else "TRUNCATE"
            con.execute(f"PRAGMA wal_checkpoint({mode})")
            con.close()
        except Exception as e:
            say(f"state.db prune skipped: {e}")
    prune_sql()
    say(f"pruned {removed} trail files older than {days} days (fast={3}d, in_loop={in_loop})")


def run():
    import notify
    me = _single_instance()
    if me is None:
        return                                 # one is running already (keep-alive start)
    if os.path.exists(STOP_FLAG):
        say("stopped by --stop or by the bot itself: not starting (delete the 'stopped' file or run --install)")
        return
    say("supervisor started")
    self_mtime = os.path.getmtime(__file__)
    crashes, pruned_day = [], None
    while True:
        day = time.strftime("%Y-%m-%d")
        stamp = os.path.join(LOCK_DIR, "pruned")
        try:
            last = open(stamp, encoding="utf-8").read().strip()
        except OSError:
            last = ""
        if day != pruned_day and last != day:
            prune()
            open(stamp, "w", encoding="utf-8").write(day)
        pruned_day = day
        console = open(os.path.join(LOGS, "bot-console.log"), "a", encoding="utf-8")
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", NW_SUPERVISED="1")   # see bot.py: 740 MB less for the bot
        p = subprocess.Popen([VENV_PY, "bot.py"], cwd=HERE, stdout=console, stderr=subprocess.STDOUT, env=env,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        started_at = time.time()
        say(f"bot started (pid {p.pid})")
        while p.poll() is None:
            time.sleep(20)
            cur_day = time.strftime("%Y-%m-%d")
            if cur_day != pruned_day:
                prune(in_loop=True)
                try:
                    open(stamp, "w", encoding="utf-8").write(cur_day)
                except OSError:
                    pass
                pruned_day = cur_day
            if time.time() - _last_activity() > HANG_MIN * 60:
                say(f"no bot log or click for {HANG_MIN} min: killing the bot")
                notify.send("Ninja World bot", f"The bot was stuck for {HANG_MIN} min; restarting it.", key="hang")
                _kill_tree(p.pid)
                p.wait()
                break
            if _fail_loop(started_at):
                say("fail-loop detected (>=4 failed reloads in 20 min, 0 clicks): restarting bot")
                notify.send("Ninja World bot", "Repeated failed reloads with no clicks; restarting bot.", key="failloop")
                _kill_tree(p.pid)
                p.wait()
                break
        console.close()
        code = p.returncode
        say(f"bot exited with code {code}")
        if code == STOPPED_ITSELF:
            open(STOP_FLAG, "w").write(time.strftime("%Y-%m-%d %H:%M:%S"))
            say("bot stopped itself (gold watch): leaving it stopped")
            notify.send("Ninja World bot", "The bot stopped itself (see logs/bot.log). It won't restart until "
                        "you run supervisor.py --install or delete the 'stopped' file.", key="stopped", every=0)
            return
        try:
            if os.path.getmtime(__file__) > self_mtime:
                say("supervisor.py changed on disk: exiting for keep-alive reload")
                return
        except OSError:
            pass
        if code == 0:
            time.sleep(5)
            continue
        if code == 3:                          # another bot.py is running (e.g. started by hand)
            time.sleep(60)
            continue
        crashes = [t for t in crashes if time.time() - t < 900] + [time.time()]
        if len(crashes) >= 5:
            notify.send("Ninja World bot", "bot.py crashed 5 times in 15 min; resting 5 min (logs/bot-console.log).",
                        key="crashloop", every=3600)
            crashes = []
            time.sleep(300)
        else:
            time.sleep(30)


def _kill_tree(pid):
    # the venv's python.exe is a launcher with the real interpreter as its child: kill both
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _ours():
    """PIDs of this project's supervisor.py / bot.py processes (the venv launchers)."""
    import re as _re
    tag = _re.escape(os.path.basename(HERE))
    r = _ps(f"Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object {{ $_.CommandLine -match "
            f"'{tag}' -and $_.CommandLine -match '(supervisor|bot)[.]py' }} | ForEach-Object {{ $_.ProcessId }}")
    me = {os.getpid(), os.getppid()}                # this process and its venv launcher
    return [int(x) for x in r.stdout.split() if x.isdigit() and int(x) not in me]


def _ps(cmd):
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                          capture_output=True, text=True)


def install():
    """Per-user task: at logon (1 min delay) and every 10 min (keep-alive), pythonw supervisor.py."""
    if os.path.exists(STOP_FLAG):
        os.remove(STOP_FLAG)
    cmd = f"""
$a = New-ScheduledTaskAction -Execute '{VENV_PYW}' -Argument 'supervisor.py' -WorkingDirectory '{HERE}'
$t1 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$t1.Delay = 'PT1M'
$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10)
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -MultipleInstances IgnoreNew -StartWhenAvailable
$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName '{TASK}' -Action $a -Trigger $t1,$t2 -Settings $s -Principal $p -Description 'Ninja World AFK bot supervisor ({os.path.join(HERE, "supervisor.py")})' -Force | Out-Null
(Get-ScheduledTask -TaskName '{TASK}').State
"""
    r = _ps(cmd)
    print(r.stdout.strip() or r.stderr.strip())


def status():
    r = _ps(f"$t = Get-ScheduledTask -TaskName '{TASK}' -EA SilentlyContinue; if ($t) {{ $i = $t | Get-ScheduledTaskInfo; "
            f"'task: ' + $t.State + ', last run ' + $i.LastRunTime + ' (result ' + $i.LastTaskResult + ')' }} else {{ 'task: not installed' }}")
    print(r.stdout.strip())
    r = _ps("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -match 'supervisor.py|bot.py' } | "
            "ForEach-Object { '{0} {1}' -f $_.ProcessId, ($_.CommandLine -replace '.*\\\\', '') }")
    print(r.stdout.strip() or "no supervisor or bot running")
    print("stopped flag:", "yes" if os.path.exists(STOP_FLAG) else "no")
    if os.path.exists(LOG):
        print("".join(open(LOG, encoding="utf-8").readlines()[-5:]).rstrip())


def stop():
    os.makedirs(LOCK_DIR, exist_ok=True)
    open(STOP_FLAG, "w").write(time.strftime("%Y-%m-%d %H:%M:%S"))
    for pid in _ours():
        _kill_tree(pid)
    print("stopped; run --install (or delete the 'stopped' file) to let the task start it again")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--install":
        install()
    elif arg == "--uninstall":
        print(_ps(f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false; 'removed'").stdout.strip())
    elif arg == "--status":
        status()
    elif arg == "--stop":
        stop()
    else:
        run()
