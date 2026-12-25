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
delivered item's template; anything else stops the run. Pre-RI1 (<50 Feather Crystals), buys
Feather Crystals first (5 pts each); otherwise proofs. Never: locked Lv.100 cells or other tabs.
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
FEATHER_CRYSTAL = 14107121
EXCHANGE = {"feather": (336, 302), "general": (564, 302), "primary": (678, 302), "mid": (792, 302),
            "advanced": (906, 302), "epic": (336, 432)}  # page 1 (TMall 11101002 FC=5 pts; proofs=1 pt)
MALL_ID = {"feather": 11101002, "general": 11101004, "primary": 11101005, "mid": 11101006,
           "advanced": 11101007, "epic": 11101008}
COST = {"feather": 5}
MAX_BUYS = 60


def _target(have):
    """(item kind, how many more) for the first unmet step:
    - Feather Crystals (14107121) whenever pre-RI1 main (<50), OR any formation companion has
      115 <= lv < 1000 (<50), OR post-RI1 main has 1038 <= lv < 2000 (<100);
    - otherwise recruit proofs for the F2P ninja plan (Six Paths Pain first!)."""
    if not statehook.roster():
        return None
    import lv100
    fc = lv100.count(FEATHER_CRYSTAL)
    lv = statehook.level() or 0
    if 0 < lv < 1000 and fc < 50:
        return ("feather", 50 - fc)
    if 1038 <= lv < 2000 and fc < 100:
        return ("feather", 100 - fc)
    team = statehook.team() or []
    if any(h.get("row", 0) > 0 and 115 <= (h.get("level") or 0) < 1000 for h in team) and fc < 50:
        return ("feather", 50 - fc)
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
        pts = sl["points"] if sl and "points" in sl else None
    have = ninjagoals.holdings()
    if have is None:
        return False
    goal = _target(have)
    if not goal:
        return False
    return True if pts is None else pts >= COST.get(goal[0], 1)


def _bought(t, kind):
    """True when the buy sent after `t` was accepted and delivered the expected item."""
    r = statehook.wait_for("SC_Mall_Buy", t, timeout=4)
    if not r:
        return False
    raw = r.get("_raw") or b""
    if raw and len(raw) >= 4:
        if int.from_bytes(raw[:4], "big") != 0:
            return False
    elif r.get("error"):
        return False
    want_tpl = FEATHER_CRYSTAL if kind == "feather" else ninjagoals.PROOFS[kind]
    for _ in range(20):
        # a new stack comes in SendThings; a top-up of an existing one in InventoryNtf with the
        # new total (live 10-22 23:12: Epic 1 -> 2)
        for _t, _n, d, _p in statehook.messages(t, {"SC_Backpack_SendThings", "SC_Backpack_InventoryNtf"}) or []:
            if any(it["template"] == want_tpl for it in (d or {}).get("items", [])):
                return True
        time.sleep(0.1)
    return False


def run(bot):
    import direct, lv100, state
    if lv100.stopped(NAME):
        return "stopped (data/loginpoints_stopped; delete it to resume)"
    have = ninjagoals.holdings()
    if have is None:
        return "no server data (state tap): nothing bought"
    goal = _target(have)
    if not goal:
        return "every proof goal is covered"
    kind, need = goal
    unit_cost = COST.get(kind, 1)
    # Prefer zero-UI direct exchange (hard AS3 zero-gold TMall allowlist); fall through to UI if pts is unknown
    if direct.available("__nwSignExchange"):
        w = statehook.wallet() or {}
        pts = w.get("integral")
        if pts is None:
            sl = state.latest("SC_Sign_Load")
            pts = sl["points"] if sl and "points" in sl else None
        if pts is not None:
            if pts < unit_cost:
                return f"not enough Login Points for {kind} ({pts}/{unit_cost})"
            bought = 0
            for _ in range(min(pts // unit_cost, need, MAX_BUYS)):
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwSignExchange", MALL_ID[kind])
                if rc is None:
                    break
                if rc != 0:
                    return f"{bought} {kind} bought (direct); refused rc={rc}"
                ok = _bought(t, kind)
                prob = lv100.guard(NAME, before, f"login points {kind}")
                if prob:
                    return f"STOP: {prob}"
                if not ok:
                    return f"{bought} {kind} bought (direct); the next buy wasn't confirmed: stopped"
                bought += 1
                time.sleep(0.25)
            if bought:
                return f"{bought} {kind} bought for {bought * unit_cost} Login Points (need {need}, direct)"
    if not ui.open_icon(bot, "checkin"):
        return "check-in not found"
    time.sleep(2)
    bot.g.click(*REDEEM_TAB)
    time.sleep(2)
    points = _points(bot)
    if not points or points < unit_cost:
        ui.to_town(bot)
        return f"not enough Login Points for {kind} ({points}/{unit_cost})"
    bought = 0
    for _ in range(min(points // unit_cost, need, MAX_BUYS)):
        t = time.time()
        bot.g.click(*EXCHANGE[kind])
        if not _bought(t, kind):
            ui.to_town(bot)
            return f"{bought} {kind} bought; the next buy wasn't confirmed: stopped"
        bought += 1
        time.sleep(0.3)
    ui.to_town(bot)
    return f"{bought} {kind} bought for {bought * unit_cost} Login Points (need {need})"
