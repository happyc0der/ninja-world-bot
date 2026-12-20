"""Sept Collections into Super Potency Pills (docs/shops-plan.md section 3, bp-plan #13; 11-20 161 held).

The exchange shop's Warlord tab, row 14300434: Super Potency Pill x10 (14107022_10) for 70 Sept
Collections (14121009_70), per the game database's shop table (the server's SC_NewShop_InfoRet holds
no rows). The pills feed Pain's potency through the potency module. The shop is opened with the
client's own ProcessorGotoOpenShop (never the gold Mall window) and the row bought with its
PacketPerform_CS_NewShop_Buy; every buy must take exactly 70 collections, add exactly 10 pills and
leave gold and coupons unchanged, else data/warlordshop_stopped.
"""
import time

import lv100
import statehook

NAME = "warlordshop"
EVERY = 6 * 3600
PILL, PILLS, PRICE = 14107022, 10, 70
# (row, collections template): Sept, Nov (14300442), and Dec (14300450; 70 -> 10 Super Potency Pills)
ROWS = [(14300434, 14121009), (14300442, 14121011), (14300450, 14121012)]
CONVERT_NOV = (14300451, 14121011, 14121012, 2, 1)   # (row, from_tpl, to_tpl, cost, gain)
PER_RUN = 10


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not direct.available("__nwOpenShop"):
        return False
    can_convert = time.strftime("%m") == "12" and CONVERT_NOV[3] <= lv100.count(CONVERT_NOV[1]) < PRICE
    return any(lv100.count(c) >= PRICE for _r, c in ROWS) or can_convert


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    import notify
    notify.send("Ninja World bot", f"warlordshop stopped: {msg}", key="warlordshop", every=0)
    return "STOP: " + msg


def run(bot):
    import direct
    import ui
    if lv100.stopped(NAME):
        return "stopped (data/warlordshop_stopped; delete it to resume)"
    ui.to_town(bot)
    if direct.call("__nwOpenShop", None, None) is None:
        return "the shop opener isn't in this game load"
    time.sleep(3)
    bought, converted, why = 0, 0, ""
    if time.strftime("%m") == "12" and CONVERT_NOV[3] <= lv100.count(CONVERT_NOV[1]) < PRICE:
        crow, cfrom, cto, ccost, cgain = CONVERT_NOV
        for _ in range(40):
            have, got0, money = lv100.count(cfrom), lv100.count(cto), lv100.money()
            if not (ccost <= have < PRICE):
                break
            if not direct.available("__nwShopBuy"):
                why = "the shop's buy sender isn't live (window not built)"
                break
            t = time.time()
            rc = direct.call("__nwShopBuy", crow)
            r = statehook.wait_for("SC_NewShop_BuyRet", t, timeout=6)
            for _w in range(12):                         # the bag updates trail the reply
                time.sleep(0.5)
                h2, g2 = lv100.count(cfrom), lv100.count(cto)
                if h2 != have or g2 != got0:
                    time.sleep(0.5)
                    h2, g2 = lv100.count(cfrom), lv100.count(cto)
                    break
            after = lv100.money()
            if any(a is not None and b is not None and a < b for a, b in zip(after[:2], money[:2])):
                ui.to_town(bot)
                return _stop(f"gold/coupons {money[:2]} -> {after[:2]} on a Nov->Dec convert")
            if not r and h2 == have:
                why = f"row {crow}: no reply ({rc})"
                break
            if (have - h2, g2 - got0) != (ccost, cgain):
                ui.to_town(bot)
                return _stop(f"row {crow}: Nov {have} -> {h2}, Dec {got0} -> {g2} on one convert")
            converted += 1
    for ROW, CURRENCY in ROWS:
        for _ in range(PER_RUN):
            have, pills, money = lv100.count(CURRENCY), lv100.count(PILL), lv100.money()
            if have < PRICE:
                break
            if not direct.available("__nwShopBuy"):
                why = "the shop's buy sender isn't live (window not built)"
                break
            t = time.time()
            rc = direct.call("__nwShopBuy", ROW)
            r = statehook.wait_for("SC_NewShop_BuyRet", t, timeout=6)
            for _w in range(12):                         # the bag updates trail the reply
                time.sleep(0.5)
                h2, p2 = lv100.count(CURRENCY), lv100.count(PILL)
                if h2 != have or p2 != pills:
                    time.sleep(0.5)
                    h2, p2 = lv100.count(CURRENCY), lv100.count(PILL)
                    break
            after = lv100.money()
            if any(a is not None and b is not None and a < b for a, b in zip(after[:2], money[:2])):
                ui.to_town(bot)
                return _stop(f"gold/coupons {money[:2]} -> {after[:2]} on a Warlord shop buy")
            if not r and h2 == have:
                why = f"row {ROW}: no reply ({rc})"
                break
            if (have - h2, p2 - pills) != (PRICE, PILLS):
                ui.to_town(bot)
                return _stop(f"row {ROW}: collections {have} -> {h2}, pills {pills} -> {p2} on one buy")
            bought += 1
    ui.to_town(bot)
    conv = f"converted {converted} x (2 Nov -> 1 Dec); " if converted else ""
    return (f"{conv}{bought} x Super Potency Pill x10 for {bought * PRICE} collections "
            f"(Sept {lv100.count(ROWS[0][1])}, Nov {lv100.count(ROWS[1][1])}, Dec {lv100.count(ROWS[2][1])} left)") + (f"; {why}" if why else "")
