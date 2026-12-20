"""Coupons into Battle Points (Keshav 11-19: "we should use coupons for something").

Buying Vitality was the first idea (other F2P players spend ~140 a day on it), but VIP0 has no
Vitality buys at all ("Today's purchases used up, please increase your VIP level", 11-19). The
always-open Mall (NewMall tab 1, data/newmall.json from the game database) sells recruit proofs for
coupons, and the formation's next advance is Gossip Neji: Neji (fielded) + 300 Primary Recruit
Proofs + 100 Blue Souls (held). So Primary Recruit Proofs (row 11101008, 110 coupons each) are bought
until the plan's need is met, keeping RESERVE coupons for the Daily Task's Double Reward.

The Mall's currency 3 is "gold or coupons", so every buy is checked: coupons must fall by the price
and gold must not move; anything else stops the module for good (data/couponshop_stopped). The buy
goes through statehook nwMallBuy (the bytes TPressorWindowNewMall.C_S_BuyGoods writes), so the Mall
window and its Recharge button are never opened. Each buy is confirmed by SC_NewMall_BuyGoods and the
proof count in the bag.
"""
import os
import time

import lv100
import statehook

NAME = "couponshop"
EVERY = 3 * 3600
import config
RESERVE = int(config.get("safety.coupon_shop_reserve", 1000))  # coupons kept for Double Reward and surprises
# Mall rows by proof kind (always-open tab 1): Primary for Gossip Neji (advanced 11-23), then Epic
# for Six Paths Pain (its bottleneck: 648; Keshav 11-21 "increase BP in short and long term")
ROWS = {"primary": (11101008, 110, 14107059), "epic": (11101011, 180, 14107062)}
ROW, PRICE, ITEM = ROWS["primary"]
BATCH = 10                    # proofs per buy call
MAX_PER_RUN = 120


def _need():
    """The proof kind the first unmet goal (ninjagoals order) is short of among ROWS, and how many:
    (kind, short) or (None, 0). Sets ROW/PRICE/ITEM for that kind."""
    import ninjagoals
    global ROW, PRICE, ITEM
    for _g, parts, ok in ninjagoals.status() or []:
        if ok:
            continue
        for kind in ROWS:
            n, need = parts.get(kind, (0, 0))
            if need > n:
                ROW, PRICE, ITEM = ROWS[kind]
                return kind, need - n
    return None, 0


def _held():
    return sum(it["quantity"] for it in (statehook.bag() or {}).values() if it["template"] == ITEM)


def ready(bot):
    import direct
    if not config.get("safety.coupon_shop_enabled", False):
        return False
    if lv100.stopped(NAME) or not direct.available("__nwMallBuy"):
        return False
    coupons = (lv100.money() or (None, None))[1]
    kind, short = _need()
    return bool(coupons and kind and short > 0 and coupons - PRICE >= RESERVE)


def run(bot):
    import direct
    if not direct.available("__nwMallBuy"):
        return "the Mall sender comes with the next game load"
    bought, why, opened = 0, "", False
    while bought < MAX_PER_RUN:
        kind, need = _need()
        gold, coupons, _s = lv100.money()
        if need <= 0:
            why = "goal covered"
            break
        n = min(BATCH, need, (coupons - RESERVE) // PRICE)
        if n <= 0:
            why = f"reserve of {RESERVE} coupons reached"
            break
        held, t = _held(), time.time()
        rc = direct.call("__nwMallBuy", ROW, n)
        if rc == 4 and not opened:                # the bag UI isn't built in this load (as useitems)
            import ui
            opened = True
            if ui.open_icon(bot, "bag"):
                time.sleep(2)
            ui.to_town(bot)
            t = time.time()
            rc = direct.call("__nwMallBuy", ROW, n)
        if rc != 0:
            why = f"not sent ({rc})"
            break
        statehook.wait_for("SC_NewMall_BuyGoods", t, timeout=6)
        # the coupon update can trail the reply by seconds (11-21 14:55: read unchanged 1.2 s after a
        # good buy, then 1124 -> 1014 arrived, and the module stopped itself for nothing)
        for _w in range(12):
            time.sleep(0.5)
            g1, c1, _s1 = lv100.money()
            if c1 != coupons or g1 != gold:
                time.sleep(0.5)
                g1, c1, _s1 = lv100.money()
                break
        if g1 != gold or c1 != coupons - n * PRICE:
            msg = f"gold/coupons {gold}/{coupons} -> {g1}/{c1} after buying {n} {kind} proofs ({n * PRICE} expected)"
            open(lv100.stop_path(NAME), "w", encoding="utf-8").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
            import notify
            notify.send("Ninja World bot", f"couponshop stopped: {msg}", key="couponshop-money", every=0)
            return "STOP: " + msg
        if _held() < held + n:
            why = f"bag didn't show the proofs ({held} -> {_held()})"
            break
        bought += n
    coupons = lv100.money()[1]
    return f"{bought} {kind or ''} Recruit Proofs bought ({bought * PRICE} coupons); coupons left {coupons}" + (
        f"; {why}" if why else "")
