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
CONVERT_SEPT = (14300443, 14121009, 14121011, 2, 1)  # (row, from_tpl, to_tpl, cost, gain)
CONVERT_NOV = (14300451, 14121011, 14121012, 2, 1)   # (row, from_tpl, to_tpl, cost, gain)
PER_RUN = 10


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not direct.available("__nwShopBuy"):
        return False
    from bot import server_day
    is_dec = server_day()[5:7] == "12"
    can_convert_sept = is_dec and CONVERT_SEPT[3] <= lv100.count(CONVERT_SEPT[1]) < PRICE
    can_convert_nov = is_dec and CONVERT_NOV[3] <= lv100.count(CONVERT_NOV[1]) < PRICE
    return any(lv100.count(c) >= PRICE for _r, c in ROWS) or can_convert_sept or can_convert_nov


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    import notify
    notify.send("Ninja World bot", f"warlordshop stopped: {msg}", key="warlordshop", every=0)
    return "STOP: " + msg


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/warlordshop_stopped; delete it to resume)"
    if not direct.available("__nwShopBuy"):
        return "the shop's buy sender isn't live"
    from bot import server_day
    bought, converted_s, converted_n, why = 0, 0, 0, ""
    if server_day()[5:7] == "12":
        for conv_cfg, label in ((CONVERT_SEPT, "Sept->Nov"), (CONVERT_NOV, "Nov->Dec")):
            crow, cfrom, cto, ccost, cgain = conv_cfg
            if not (ccost <= lv100.count(cfrom) < PRICE):
                continue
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
                    return _stop(f"gold/coupons {money[:2]} -> {after[:2]} on a {label} convert")
                if not r and h2 == have:
                    why = f"row {crow}: no reply ({rc})"
                    break
                if (have - h2, g2 - got0) != (ccost, cgain):
                    return _stop(f"row {crow}: {label} {have}->{h2}, {got0}->{g2} on one convert")
                if crow == CONVERT_SEPT[0]:
                    converted_s += 1
                else:
                    converted_n += 1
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
                return _stop(f"gold/coupons {money[:2]} -> {after[:2]} on a Warlord shop buy")
            if not r and h2 == have:
                why = f"row {ROW}: no reply ({rc})"
                break
            if (have - h2, p2 - pills) != (PRICE, PILLS):
                return _stop(f"row {ROW}: collections {have} -> {h2}, pills {pills} -> {p2} on one buy")
            bought += 1
    parts = []
    if converted_s:
        parts.append(f"converted {converted_s} x (2 Sept -> 1 Nov)")
    if converted_n:
        parts.append(f"converted {converted_n} x (2 Nov -> 1 Dec)")
    conv = ("; ".join(parts) + "; ") if parts else ""
    return (f"{conv}{bought} x Super Potency Pill x10 for {bought * PRICE} collections "
            f"(Sept {lv100.count(ROWS[0][1])}, Nov {lv100.count(ROWS[1][1])}, Dec {lv100.count(ROWS[2][1])} left)") + (f"; {why}" if why else "")
