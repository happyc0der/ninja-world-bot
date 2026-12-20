"""Read-only check for new menus (Keshav 11-08: "check if there is any new menu to automate every
daily update"; "use server state info wherever it makes it easier instead of ocr").

Nothing is clicked and no screen is read. Two sources:
- the game client (the TApplication.swf that fpsboost saves at every game load): every window
  class (Processors.Game.Lobby...::TProcessor*). A new window class = a new menu or event the
  client can show, which only comes with a client update;
- the server: every message seen since the game loaded (the tap's window.__nwlast), keeping the
  ones that open or describe events and activities (SC_*Open*, SC_*Activity*, SC_*Icon*). A new
  name = an event or menu the server switched on that the bot has never seen.
Event types inside SC_BaseActivity_OpenActivityRet are modules/eventwatch.py's job.

    uv run python -P experiments/menu_scan.py           # report what isn't in data/menus_known.json
    uv run python -P experiments/menu_scan.py --seed    # add everything seen now to it
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import abcfile  # noqa: E402
import statehook  # noqa: E402

KNOWN = os.path.join(HERE, "data", "menus_known.json")
SWF = os.path.join(os.environ.get("TEMP", "."), "nwswf", "TApplication.swf")
MSG = re.compile(r"^SC_.*(Open|Activity|Activ|Icon)", re.I)


def windows():
    abc = abcfile.read_swf(open(SWF, "rb").read())
    out = set()
    for it in abc.instances:
        n = abc.mn(it["name"])
        short = n.rsplit("::", 1)[-1]
        if n.startswith("Processors.Game.Lobby") and short.startswith(("TProcessor", "TPressor")):
            out.add(n)
    return sorted(out)


def server_messages():
    tap = statehook._get_tap()
    if tap is None:
        return None
    ids = tap.eval("Object.keys(window.__nwlast || {})") or []
    names = {tap.names.get(int(k)) for k in ids}
    return sorted(n for n in names if n and MSG.match(n))


def families():
    """The SC_<Family>_ prefixes of every server message seen since the game loaded: a new system
    (11-10: Ninja Wings, unlocked at Lv.110, came with SC_Wing_*) shows as a new family even when
    its window class was in the client all along."""
    tap = statehook._get_tap()
    if tap is None:
        return None
    ids = tap.eval("Object.keys(window.__nwlast || {})") or []
    out = set()
    for k in ids:
        n = tap.names.get(int(k)) or ""
        if n.startswith("SC_") and n.count("_") >= 2:
            out.add(n.split("_")[1])
    return sorted(out)


def main():
    seen = {"windows": windows()}
    msgs = server_messages()
    if msgs is not None:
        seen["server"] = msgs
        seen["families"] = families()
    known = json.load(open(KNOWN, encoding="utf-8")) if os.path.exists(KNOWN) else {}
    if "--seed" in sys.argv:
        for area, got in seen.items():
            known[area] = sorted(set(known.get(area, [])) | set(got))
        known["_about"] = ("experiments/menu_scan.py: the client's window classes and the server's "
                           "event/activity messages and message families seen so far; anything else is reported as new.")
        json.dump(known, open(KNOWN, "w", encoding="utf-8"), indent=1, sort_keys=True)
        print("seeded:", {a: len(v) for a, v in seen.items()})
        return
    fresh = {a: [x for x in got if x not in set(known.get(a, []))] for a, got in seen.items()}
    fresh = {a: v for a, v in fresh.items() if v}
    print("read:", {a: len(v) for a, v in seen.items()}, "" if msgs is not None else "(tap not live: client only)")
    print("NEW: " + json.dumps(fresh, indent=1) if fresh else "no new menus")


if __name__ == "__main__":
    main()
