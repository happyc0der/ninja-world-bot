"""Read-only sweep of the town's event icons (10-30, Keshav: "bunch of objects of interest and its not
working on those"): each event window is opened from its icon, its screen and OCR text saved to
logs/probe/sweep-<label>.png, then closed. Nothing inside a window is clicked (10-20: a Recharge
button inside Juubi's Present opened the payment page). Takes the game lock; a watchdog lets go.

    uv run python experiments/event_sweep.py [label ...]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments import probekit  # noqa: E402
import ui  # noqa: E402

PANEL = ["VIP Pack", "Dice", "Group", "Scratch", "Ninja's Gift", "Be Quick", "Ferris", "FrogWallet", "Feedback", "Present", "Flash Sale", "Giveaways", "Izakaya", "Valued Buy",
         "Daily Bargain", "Top-up", "Weapon Guide", "Pagoda", "Money Tree", "Ancient Treasure",
         "VIP Benefits", "Magic Box"]
TOP = ["Blackmarket", "Cornucopia", "Fund", "Anniversary", "Warehouse", "Witch", "Five Kages", "Gold Change", "Momentary", "Recharge", "1stTop", "Giveback", "Daily Events",
       "Main Level", "Christmas"]
PANEL_BOX = (340, 230, 830, 410)       # the More Events dropdown (game coords)
# icon centres from the 10-30 12:59 capture, for labels OCR misreads (icons move as events rotate)
POS = {"VIP Pack": (405, 212), "Dice": (462, 212), "Group": (600, 212), "Scratch": (340, 292), "Ninja's Gift": (403, 292),
       "Be Quick": (469, 292), "Ferris": (665, 292), "Blackmarket": (665, 118), "Cornucopia": (858, 118),
       "Fund": (925, 118), "Anniversary": (987, 112), "Warehouse": (945, 180)}
TOP_BOX = (300, 60, 1259, 300)


def label_hit(img, box, word):
    return ui.find_text(img, box, word, exact=False)


def open_panel(bot):
    if not probekit.town(bot):
        return False
    hit = label_hit(bot.shot(), (480, 120, 720, 175), "More Events")
    if not hit:
        return False
    bot.g.click(hit[0], hit[1] - 25)
    time.sleep(1.5)
    return True


def sweep(bot, label, top):
    if top:
        if not probekit.town(bot):
            print("no town", flush=True)
            return
        img, box = bot.shot(), TOP_BOX
    else:
        if not open_panel(bot):
            print(f"{label}: More Events didn't open", flush=True)
            return
        img, box = bot.shot(), PANEL_BOX
    hit = label_hit(img, box, label)
    if not hit and label in POS:
        hit = (POS[label][0], POS[label][1] + 28)
    if not hit:
        img.save(os.path.join(probekit.OUT, f"sweep-{label}-notfound.png"))
        print(f"{label}: label not found", flush=True)
        return
    import statehook
    t = time.time()
    bot.g.click(hit[0], hit[1] - 28)          # the icon sits above its label
    time.sleep(3.5)
    probekit.dump(bot, f"sweep-{label.replace(' ', '_')}")
    # the window's own load reply names its client class (SC_<Event>_LoadInfoRet, or the shared
    # SC_BaseActivity_LoadInfoRet whose first u32 is the event type)
    for _t, n, _d, p in statehook.messages(t, None) or []:
        if n.startswith("SC_") and ("LoadInfo" in n or "Info" in n or "Load" in n):
            first = int.from_bytes(p[:4], "big") if p and len(p) >= 4 else None
            print(f"  >> {label}: {n} first u32 {first} ({len(p or b'')} bytes)", flush=True)
    probekit.town(bot)


def main():
    probekit.watchdog(1800)
    bot = probekit.take(20)
    want = sys.argv[1:]
    try:
        for label in PANEL:
            if not want or label in want:
                sweep(bot, label, top=False)
        for label in TOP:
            if not want or label in want:
                sweep(bot, label, top=True)
    finally:
        probekit.town(bot)
        import game
        game.release_lock()


if __name__ == "__main__":
    main()
