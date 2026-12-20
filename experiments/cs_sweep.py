"""Sweep the client's processors for read-only 'load/info' request senders we can fire for free
and whose replies might reveal unclaimed free stuff the bot's click flows never open:
- TProcessor<Name>.PerformPacket_CS_*LoadInfo* / *InfoReq / *Req with no spendable args.
The list below is from data/packet_handlers.json CS_* names; we print them grouped by processor
with the packet ids, to pick safe ones (query-only) vs spending ones (Buy/Req with cost).

Usage: .venv/Scripts/python.exe experiments/cs_sweep.py [name-filter]
"""
import json, os, sys, re
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
h = json.load(open(os.path.join(HERE, "data", "packet_handlers.json"), encoding="utf-8"))
ids = json.load(open(os.path.join(HERE, "data", "packet_ids.json"), encoding="utf-8"))

# SC -> handler method -> owning processor; CS senders are the client methods that SEND.
cs = {v: k for k, v in ids.items() if str(v).startswith("CS_") or str(k).startswith("252")}
filt = sys.argv[1].lower() if len(sys.argv) > 1 else ""
rows = []
for pid, name in cs.items():
    if filt and filt not in str(name).lower():
        continue
    # skip obvious spenders
    if re.search(r"Buy|Recharge|Exchange|Smash|Lottery|Recruit|Gacha|Revive|BuyLife", name):
        kind = "spend?"
    elif re.search(r"Load|Info|Record|Status|Open|List|Data|Panel", name):
        kind = "query"
    else:
        kind = "?"
    rows.append((name, pid, kind))

q = [r for r in rows if r[2] == "query"]
print(f"{len(rows)} CS packets shown ({len(q)} query-like)")
for name, pid, kind in q:
    print(f"  {pid:>9} {name}")