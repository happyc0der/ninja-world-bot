"""Login Points (Check In -> Redeem): spend the sign-in points (5 a day, cap 300) on the recruit
proofs the F2P ninja plan needs (docs/ninjas.md; Keshav 2026-10-22: "devise strategies as to how
we will obtain all the good ninjas you can get with f2p").

One point buys one proof of any tier; Exchange buys at once, no dialog (live 10-22 23:06:
"Purchased successfully", SC_Mall_Buy error 0, SC_Account_CharBaseInfoUpdate integral 15 -> 14,
SC_Backpack_SendThings with the Epic Recruit Proof). What to buy (ninjagoals.holdings()):
1. Epic until Pain is covered (Epic + General >= 300; Pain needs Lv.100 too).
2. Primary until Gossip Neji is covered (300).
3. Epic until Six Paths Pain (648, General counted), then Advanced for Itachi (320, then 672).
Naruto's Mid comes from Treasure Hunt. Every buy is checked: SC_Mall_Buy error 0 and the
delivered item's template; anything else stops the run. Never: Feather Crystals / the locked
Lv.100 cells / anything but these five Exchange buttons.
"""
import re
import time

import ninjagoals
import ocr
import statehook
import ui

NAME = "loginpoints"
EVERY = 30 * 60          # ready() reads the points from the server, so this is cheap

REDEEM_TAB = (388, 120)
POINTS_BOX = (300, 530, 440, 556)        # "Login Point 15/300"
EXCHANGE = {"general": (564, 302), "primary": (678, 302), "mid": (792, 302), "advanced": (906, 302),
            "epic": (336, 432)}           # page 1 (10-22, hovered names: experiments/redeem_look.py)
MAX_BUYS = 60


def _target(have):
    """(proof kind, how many more) for the first unmet step of the plan, or None."""
    if not statehook.roster():
        return None
    for _g, parts, _ready in ninjagoals.status(have) or []:
        for kind, (n, need) in parts.items():
            if kind in EXCHANGE and n < need:
                return (kind, need - n)
    return None


def _points(bot):
    w = statehook.wallet() or {}
    if w.get("integral") is not None:
        return w["integral"]
    for t, _box in ocr.groups(bot.shot(), POINTS_BOX):
        m = re.search(r"(\d+)\s*/\s*300", t.replace(" ", ""))
        if m:
            return int(m.group(1))
    return None


def ready(bot):
    """The Login Points from this load's updates, else the login's SC_Sign_Load (kept across reloads
    by state.py): "integral" isn't in the login snapshot, so after every reload this defaulted to 1
    and the module opened Check-in -> Redeem to read 0 (35 times a day, docs/state-db-plan.md)."""
    import state
    w = statehook.wallet() or {}
    pts = w.get("integral")
    if pts is None:
        sl = state.latest("SC_Sign_Load")
        pts = sl["points"] if sl and "points" in sl else 1
    have = ninjagoals.holdings()
    return have is not None and _target(have) is not None and pts > 0


def _bought(t, kind):
    """True when the buy sent after `t` was accepted and delivered a `kind` proof."""
    r = statehook.wait_for("SC_Mall_Buy", t, timeout=4)
    raw = (r or {}).get("_raw") or b""
    if len(raw) < 4 or int.from_bytes(raw[:4], "big") != 0:
        return False
    for _ in range(20):
        # a new stack comes in SendThings; a top-up of an existing one in InventoryNtf with the
        # new total (live 10-22 23:12: Epic 1 -> 2)
        for _t, _n, d, _p in statehook.messages(t, {"SC_Backpack_SendThings", "SC_Backpack_InventoryNtf"}) or []:
            if any(it["template"] == ninjagoals.PROOFS[kind] for it in (d or {}).get("items", [])):
                return True
        time.sleep(0.1)
    return False


def run(bot):
    have = ninjagoals.holdings()
    if have is None:
        return "no server data (state tap): nothing bought"
    goal = _target(have)
    if not goal:
        return "every proof goal is covered"
    if not ui.open_icon(bot, "checkin"):
        return "check-in not found"
    time.sleep(2)
    bot.g.click(*REDEEM_TAB)
    time.sleep(2)
    points = _points(bot)
    if not points:
        ui.to_town(bot)
        return f"no Login Points to spend ({points})"
    kind, need = goal
    bought = 0
    for _ in range(min(points, need, MAX_BUYS)):
        t = time.time()
        bot.g.click(*EXCHANGE[kind])
        if not _bought(t, kind):
            ui.to_town(bot)
            return f"{bought} {kind} proofs bought; the next buy wasn't confirmed as a {kind} proof: stopped"
        bought += 1
        time.sleep(0.3)
    ui.to_town(bot)
    return f"{bought} {kind} recruit proofs for {points} Login Points (plan: {kind} short {need})"
