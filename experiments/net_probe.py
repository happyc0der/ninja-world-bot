"""Listen (read-only) to the game page's network for N seconds: what does the client talk to?"""
import collections
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import cdp  # noqa: E402

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 40
s = cdp.Session(cdp.game_page())
s.ws.settimeout(1)
s.send("Network.enable")
s.send("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=False, flatten=True)
hosts, kinds, sample = collections.Counter(), collections.Counter(), []
end = time.time() + secs
while time.time() < end:
    try:
        ev = s.next_event(timeout=1) if hasattr(s, "next_event") else None
    except Exception:
        ev = None
    if not ev:
        continue
    m, p = ev.get("method", ""), ev.get("params", {})
    kinds[m] += 1
    if m == "Network.requestWillBeSent":
        u = p["request"]["url"]
        hosts[u.split("/")[2] if "//" in u else u[:30]] += 1
        if len(sample) < 25:
            sample.append(f'{p["request"]["method"]} {p.get("type")} {u[:120]}')
    if m.startswith("Network.webSocket") and len(sample) < 40:
        sample.append(f"{m} {str(p)[:160]}")
    if m == "Target.attachedToTarget":
        sample.append(f'attached {p["targetInfo"]["type"]} {p["targetInfo"]["url"][:100]}')
print("events:", dict(kinds))
print("hosts:", dict(hosts))
print("\n".join(sample))
