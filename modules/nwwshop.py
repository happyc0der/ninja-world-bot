"""Ninja World War Points into Colorful Spar (Keshav 11-21: every resource into Battle Points; 42 points
sat unused: modules/worldwar.py never opened the Shop).

The NWW window's Shop (TProcessorKingwarMall, docs/shops-plan.md) sells Colorful Spar 14107010 and
Super Potency Pill 14107022 for 2 points each, no buy limit. Colorful Spar feeds the enchant milestones
(the cheapest spar in the game). The buy is the client's own TProcessorKingWar.ProcessorOnMallBuy(
null, qty, template) through statehook nwKingWarBuy, which waits until the Shop has been shown once in
this game load (its reply writes to that window). Each buy must take exactly 2 x qty points, add qty
spar and leave gold and coupons unchanged, else data/nwwshop_stopped.
"""
import time

import lv100
import statehook
import ui

NAME = "nwwshop"
EVERY = 6 * 3600
POINTS, SPAR, PRICE = 14111337, 14107010, 2
BADGE_BOX, BADGE_BOX_PRICE = 14111342, 60


def _has_badge():
    if lv100.count(BADGE_BOX) > 0:
        return True
    if any(it.get("category") == "medal" for it in (statehook.bag() or {}).values()):
        return True
    return any(it.get("kind") == "medal" for eq in (statehook.equipment() or {}).values()
               for it in (eq.get("items") or []))


def _plan_buy():
    """(template, qty, unit_price, label) or None. Save 60 pts for 1st Badge Box before Colorful Spar."""
    pts = lv100.count(POINTS)
    if not _has_badge():
        if pts >= BADGE_BOX_PRICE:
            return BADGE_BOX, 1, BADGE_BOX_PRICE, "Badge Box (Low Rank)"
        return None
    qty = pts // PRICE
    if qty >= 1:
        return SPAR, qty, PRICE, "Colorful Spar"
    return None


def ready(bot):
    import direct
    return not lv100.stopped(NAME) and _plan_buy() is not None and direct.available("__nwKingWarBuy")


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    return "STOP: " + msg


def run(bot):
    import direct
    from modules import worldwar
    if lv100.stopped(NAME):
        return "stopped (data/nwwshop_stopped; delete it to resume)"
    pts = lv100.count(POINTS)
    choice = _plan_buy()
    if not choice:
        if not _has_badge() and pts >= PRICE:
            return f"{pts} points: saving for Badge Box ({BADGE_BOX_PRICE} pts)"
        return f"{pts} points: nothing to buy"
    tpl, qty, unit_price, label = choice
    # Wave L: try zero-UI direct buy first (UpdateNinjaPoint is null-guarded in SWF)
    opened_ui = False
    got0, money, t = lv100.count(tpl), lv100.money(), time.time()
    rc = direct.call("__nwKingWarBuy", tpl, qty)
    if rc == 4:
        opened_ui = True
        if not worldwar._open(bot):
            ui.to_town(bot)
            return "the Ninja World War window didn't open"
        shop = ui.find_text(bot.shot(), worldwar.WINDOW_BOX, "Shop")
        if not shop:
            ui.to_town(bot)
            return "no Shop button in the Ninja World War window"
        bot.g.click(*shop)                    # builds the shop window the reply writes to; buys nothing
        time.sleep(2.5)
        got0, money, t = lv100.count(tpl), lv100.money(), time.time()
        rc = direct.call("__nwKingWarBuy", tpl, qty)
        if rc == 4:
            ui.to_town(bot)
            return "the NWW shop window didn't build: later"
    r = statehook.wait_for("SC_KingWar_Buy_Ret", t, timeout=6)
    for _w in range(12):
        time.sleep(0.5)
        if lv100.count(tpl) != got0:
            time.sleep(0.5)
            break
    if opened_ui:
        ui.to_town(bot)
    if lv100.guard(NAME, money, "an NWW shop buy"):
        return "STOP: gold/coupons fell on an NWW shop buy"
    p1, g1 = lv100.count(POINTS), lv100.count(tpl)
    if not r:
        return f"no reply to the NWW shop buy ({rc})"
    if r.get("error"):
        return f"NWW shop refused ({r.get('error_text') or r['error']})"
    if (pts - p1, g1 - got0) != (unit_price * qty, qty):
        return _stop(f"points {pts} -> {p1}, {label} {got0} -> {g1} for {qty} bought")
    return f"{qty} {label} for {unit_price * qty} NWW points ({p1} left)" + ("" if opened_ui else " (direct)")
