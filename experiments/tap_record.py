"""Record every message the state tap sees to logs/tap/<YYYY-MM-DD>.jsonl, read-only, so the
packets behind a module's run survive page reloads (a reload empties the tap's queue).
    uv run python experiments/tap_record.py [HOURS]
One line per message: {"t": unix seconds, "name": ..., "hex": payload}. Polls every 5 s with
statehook.messages(), which removes nothing from the tap."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import statehook  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "tap")
os.makedirs(OUT, exist_ok=True)
end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 6) * 3600
last, seen = time.time() - 60, set()
while time.time() < end:
    ms = statehook.messages(last)
    if ms:
        path = os.path.join(OUT, time.strftime("%Y-%m-%d") + ".jsonl")
        with open(path, "a", encoding="utf-8") as f:
            for t, name, _dec, payload in ms:
                key = (t, name, payload[:16])
                if key in seen:
                    continue
                seen.add(key)
                f.write(json.dumps({"t": t, "name": name, "hex": payload.hex()}) + "\n")
        last = max(t for t, *_ in ms)
        if len(seen) > 50000:
            seen = {k for k in seen if k[0] >= last - 60}
    time.sleep(5)
