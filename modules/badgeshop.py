"""Tournament Ninja Badge shop (Keshav 10-25: "use the ninja badges to buy stuff optimally";
docs/shops-plan.md section 2.7, mapped live 10-25: shots/sb-tournament.png).

Ninja Badges come from Tournament fights (more on win streaks). The shop opens from the Tournament
window's "Badge Shop" button (Functions -> Tournament, any time of day); opening it asks the server
for the balance (SC_TopTeam_LoadPointShopInfo_Ret). The buy is Jinchuriki Practice Pills (120
badges): they feed Six Paths Arcanum practice, team-wide Force/Chakra/Agility for every formation
ninja, and the 1-Tail alone takes ~2,400 pills to Lv.10 (the free stage pills are 10-15 a stage).
Barrier·Crash gear (7,000-30,000 a piece) would replace the Thunder Spirit sets the bot builds and
enchants: not bought (a gear decision, like makeequip's plan).
Each buy is the client's own ProcessorOnMallBuy (statehook nwTopTeamBuy, 4 until the shop window has
been shown in this load): one pill first (price check: the badges must fall by exactly 120), then
the rest; each confirmed by SC_TopTeam_Charge_Ret and the bag, gold/coupons checked (lv100.guard:
data/badgeshop_stopped). Never: the window's Recharge button, any other row.
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "badgeshop"
EVERY = 6 * 3600
STATE = os.path.join(lv100.HERE, "data", "badgeshop_state.json")
PILL, PRICE = 14107080, 120
ROW = 11101006                               # its PvpMall row: this shop's buy names the row, not the
                                             # item (the window passes the sample's Indentifier; 10-25
                                             # the item id was refused "Pass parameter error")
SHOP_BOX = (350, 405, 470, 440)              # "Badge Shop" under the rank rewards
SHOP_BTN = (414, 424)
TITLE = (560, 105, 710, 140)                 # "Tournament" over the window (centre 633, 122)


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _balance():
    import state
    ds = [d for d in (state.latest("SC_TopTeam_LoadPointShopInfo_Ret"), state.latest("SC_TopTeam_Charge_Ret"))
          if d and "points" in d]
    return max(ds, key=lambda d: d["_t"])["points"] if ds else None


def ready(bot):
    if lv100.stopped(NAME):
        return False
    b = _balance()
    return b is None or b >= PRICE or time.time() - _state().get("looked", 0) > 24 * 3600


def _open(bot):
    """The Tournament window (its icon template, else its Functions label), then its Badge Shop:
    the shop's balance reply, or None. Badge Shop is clicked only inside the verified window (10-25 a
    blind click at its spot in town opened the Matchmaker's Marriage dialog)."""
    import ocr
    opened = ui.open_panel_item(bot, "functions", "functions_panel", "fn_tournament") or         ui.open_function(bot, "Tournament")
    if not opened:
        return None
    time.sleep(2)
    img = bot.shot()
    if "tournament" not in ocr.read(img, TITLE).lower():
        return None
    hit = ui.find_text(img, SHOP_BOX, "Badge Shop", exact=False) or SHOP_BTN
    t = time.time()
    bot.g.click(*hit)
    return statehook.wait_for("SC_TopTeam_LoadPointShopInfo_Ret", t, timeout=6)


def _buy(qty):
    import direct
    before, pills, t = lv100.money(), lv100.count(PILL), time.time()
    b0 = _balance()
    rc = direct.call("__nwTopTeamBuy", ROW, qty)
    if rc != 0:
        return f"not sent ({rc}: 4 = the shop window isn't built)"
    r = statehook.wait_for("SC_TopTeam_Charge_Ret", t, timeout=6)
    if lv100.guard(NAME, before, "a badge buy"):
        return "STOP: gold/coupons moved"
    if not r or r.get("error"):
        return f"refused ({(r or {}).get('error_text') or r})"
    time.sleep(1)
    if b0 is not None and b0 - r["points"] != qty * PRICE:
        with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"{qty} pills took {b0 - r['points']} badges")
        return f"STOP: {qty} pills took {b0 - r['points']} badges (expected {qty * PRICE})"
    return lv100.count(PILL) - pills


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/badgeshop_stopped; delete it to resume)"
    st = _state()
    if not direct.available("__nwTopTeamBuy"):
        return "the badge shop sender isn't in this game load (next reload)"
    # Wave L: try zero-UI balance + buy first (UpdateNinjaPoint is null-guarded in SWF)
    r = None
    opened_ui = False
    if direct.available("__nwTopTeamPoints"):
        t_p = time.time()
        rc_p = direct.call("__nwTopTeamPoints")
        if rc_p == 0:
            r = statehook.wait_for("SC_TopTeam_LoadPointShopInfo_Ret", t_p, timeout=6)
    if not r:
        if getattr(bot, "direct_only", False):
            return "badge shop balance unavailable (direct)"
        opened_ui = True
        r = _open(bot)
    if not r:
        if opened_ui:
            ui.to_town(bot)
        return "the Tournament window or its Badge Shop didn't open"
    st["looked"] = time.time()
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    points, bought, log = r["points"], 0, []
    qty = min(points // PRICE, 999)
    for n in (1, qty - 1):                    # one first: the price, checked
        if n < 1:
            continue
        got = _buy(n)
        if isinstance(got, str) and "4 = the shop window" in got and not opened_ui:
            opened_ui = True
            if _open(bot):
                got = _buy(n)
        if isinstance(got, str):
            log.append(got)
            break
        bought += got
    if opened_ui:
        ui.to_town(bot)
    return (f"{points} Ninja Badges: bought {bought} Jinchuriki Practice Pills; badges left {_balance()}"
            + ("" if opened_ui else " (direct)")
            + ("; " + "; ".join(log) if log else ""))
