"""Kaguya trial follow-ups, run once the trial is live (state 1):

1. Daily Benefit Pack claim (the window's free daily chest; CS_Dark_Bright_Get_Reward).
2. Trial bookkeeping: end time, level, and a reminder file when < 24 h remain.

Run: .venv/Scripts/python.exe experiments/kaguya_daily.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTE = os.path.join(HERE, "data", "kaguya_trial.json")

def check_note():
    import statehook as S
    info = S.latest("SC_Dark_Bright_Get_Info")
    if not info:
        print("no kaguya info")
        return
    left = info["end_time"] - time.time()
    st = {"state": info["state"], "level": info["level"], "end_time": info["end_time"]}
    json.dump(st, open(NOTE, "w"))
    h = left / 3600
    print(f"kaguya: state {info['state']}, level {info['level']}, ends in {h:.1f} h"
          f" ({time.strftime('%m-%d %H:%M', time.localtime(info['end_time']))})")
    if info["state"] == 1 and left < 24 * 3600:
        print("TRIAL ENDING SOON - decide whether the 500-gold renewal is worth it (Keshav says no gold; it lapses)")

if __name__ == "__main__":
    import game
    game._take_lock(wait=2400)
    import bot as B, ui, ocr, statehook as S  # noqa

    b = B.Bot()
    w0 = S.wallet()
    print("before: gold", w0.get("gold"), "bag", len(S.bag() or {}))
    ui.to_town(b)
    img = b.shot()
    if "kaguya" not in ocr.read(img, (380, 90, 1000, 120)).lower():
        hit = ui.find_label(b.shot(), (150, 0, 1259, 120), "Kaguya")
        if not hit:
            print("kaguya label not found (event row may have rotated away)")
            sys.exit(1)
        b.g.click(hit[0], hit[1] - 22)
        time.sleep(2.5)
    img = b.shot()
    hit = ui.find_text(img, (850, 150, 1080, 230), "claim", exact=False)
    if not hit:
        print("no Claim button (already claimed today?)")
    else:
        t = time.time()
        b.g.click(*hit)
        r = S.wait_for("SC_Dark_Bright_Get_Reward", t, timeout=6)
        time.sleep(2)
        import struct
        err = struct.unpack_from(">i", (r or {}).get("_raw", b"\x00\x00\x00\x00"))[0] if r else None
        bag1 = S.bag() or {}
        print("claim reply error:", err, "| bag now", len(bag1))
    check_note()
    ui.to_town(b)
