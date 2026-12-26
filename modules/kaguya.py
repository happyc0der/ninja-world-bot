"""Kaguya Power (the trial from experiments/kaguya_free.py, 10-23): claim its free Daily Benefit
Pack each day while the trial/subscription is active, and note when it ends.

- The window opens from its event-row label ("Kaguya Power"; the OCR title garbles, so the
  header "Current Kaguya Power Level" is the check).
- The pack's Claim button (right of the Daily Benefit Pack chest) is pressed only while it
  OCRs; the press sends the client's own CS_Dark_Bright_Get_Reward. `daily_pack` in
  SC_Dark_Bright_Get_Info flipping to True is the server's word.
- Never "Renew Now" (500 gold) — when the trial lapses the module just reports it.
"""
import json
import os
import struct
import time

import ocr
import statehook as S
import ui

NAME = "kaguya"
DAILY = True
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "kaguya_state.json")


def _info():
    import state
    return S.latest("SC_Dark_Bright_Get_Info") or state.latest("SC_Dark_Bright_Get_Info") or {}


def ready(bot):
    """Active by the server's own word: a state and an end time still ahead (10-25 and 10-26 it
    opened the window a day after the trial's end time, 10-25 00:00, for "nothing to claim")."""
    info = _info()
    return not info or bool(info.get("state") and info.get("end_time", 0) > time.time())


def run(bot):
    info = _info()
    log = []
    if not info or not info.get("state"):
        return "not active (no trial / lapsed)"
    if info.get("end_time", 0) <= time.time():
        return f"not active (ended {time.strftime('%m-%d %H:%M', time.localtime(info['end_time']))})"
    left = info["end_time"] - time.time()
    log.append(f"lv{info['level']}, ends {time.strftime('%m-%d %H:%M', time.localtime(info['end_time']))}"
               f" ({left / 3600:.0f} h)")

    ui.to_town(bot)
    img = bot.shot()
    if "kaguya" not in ocr.read(img, (380, 90, 1000, 120)).lower():
        hit = ui.find_label(bot.shot(), (150, 0, 1259, 120), "Kaguya")
        if not hit:
            return "; ".join(log) + "; event label not found"
        bot.g.click(hit[0], hit[1] - 22)
        time.sleep(2.5)
    img = bot.shot()
    hit = ui.find_text(img, (850, 150, 1080, 230), "claim", exact=False)
    if not hit:
        log.append("pack: nothing to claim")
    else:
        t = time.time()
        bot.g.click(*hit)
        r = S.wait_for("SC_Dark_Bright_Get_Reward", t, timeout=6)
        info2 = S.wait_for("SC_Dark_Bright_Get_Info", t, timeout=6) or _info()
        err = struct.unpack_from(">i", (r or {}).get("_raw", b"\x00\x00\x00\x00"))[0] if r else None
        claimed = info2.get("daily_pack") and not info.get("daily_pack")
        log.append(f"pack: {'claimed' if claimed else 'no change (already claimed?)'}"
                   + (f" (reply err {err})" if err is not None else " (no reply seen)"))
    ui.to_town(bot)

    from bot import server_day
    st = {"state": info.get("state"), "level": info.get("level"), "end_time": info.get("end_time"),
          "day": server_day()}
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    return "; ".join(log)
