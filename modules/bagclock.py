"""Bag storage claims (Keshav 2026-10-22: "the clock here needs to be clicked whenever it can be
since it expands my storage capacity") and the VIP-card watch (docs/vip.md plan item 1):

The Bag window's bottom left reads "Click the icon to claim" over two icons: "Online Time" (a
clock; bag slots for time online) and "Level Up" (slots for levels reached). Every hour
the bot opens the bag and clicks both; one that isn't ready yet only shows a tip. (10-23: the
half-hourly check found nothing on 18 of 19 runs - the online ladder is used up early and the
level-up clock only moves on a level-up - so it is hourly now, which still clicks them promptly.)

The same run watches for VIP items in the server's bag state (never present for a F2P account
today, but a promotion or event mail could grant one any day): a VIP Card (items 14111296-98)
is used at once as long as it beats the current VIP level — free, permanent. VIP4/5 Packs
(14120770-71) and VIP Regression Packs (14126288-97) are opened by the bag module's own rules.
Nothing else in the bag is touched here (Expand costs gold; Sell / Sort are left alone).

ready() (10-26) reads the server: SC_Backpack_OnlineExtendInforMation_Ret (slots taken on each
ladder and the seconds online banked) against the ladders in the game data (data/bag_ladders.json:
the online steps grow to 81,000 s and more, the level steps are every 5 levels). On 10-26 18 of 20
hourly opens found nothing; now the bag opens when a slot is due (or a VIP item shows up), and
without the message once every 3 h as a fallback.
"""
import json
import os
import time

import statehook as S
import ui

NAME = "bagclock"
EVERY = 60 * 60

ONLINE_TIME = (308, 525)
LEVEL_UP = (370, 525)

LADDERS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bag_ladders.json")
_looked = [0.0]

VIP_CARDS = (14111296, 14111297, 14111298)      # VIP1/2/3 Cards: use on sight
VIP_PACKS = (14120770, 14120771,                # VIP4/5 Packs
             14126288, 14126289, 14126290, 14126291, 14126292,
             14126293, 14126294, 14126295, 14126296, 14126297)  # VIP Regression Packs


def vip_watch(bot, log):
    bag = S.bag() or {}
    char = S.latest("SC_Account_CharInfoNtf") or {}
    vip = char.get("vip_level", 0)      # the packet has no vip field today (VIP0); default 0
    for it in bag.values():
        tpl = it.get("template")
        name = it.get("name") or ""
        if tpl in VIP_CARDS:
            need = int(str(name)[-1]) if name.strip()[-1:].isdigit() else 1
            if need > vip:
                log.append(f"VIP card in bag: {name} x{it.get('quantity')} - USE IT (Team panel, free)")
            else:
                log.append(f"VIP card below current VIP{vip}: {name}")
        elif tpl in VIP_PACKS:
            log.append(f"VIP pack in bag: {name} x{it.get('quantity')} (open it)")


def due():
    """(online slot due at (Unix s) or None when that ladder is done, level slot claimable now)
    from the server's message, or None without it."""
    import state
    d = state.latest("SC_Backpack_OnlineExtendInforMation_Ret")
    if not d or "online_taken" not in d:
        return None
    try:
        lad = json.load(open(LADDERS, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    on = lad["online"][d["online_taken"]][1] if d["online_taken"] < len(lad["online"]) else None
    at = d["_t"] + on - d["online_secs"] if on is not None else None
    lv = (S.wallet() or {}).get("level")
    level = d["level_taken"] < len(lad["level"]) and lv is not None and lv >= lad["level"][d["level_taken"]][1]
    return at, level


def ready(bot):
    import direct
    bag = S.bag() or {}
    if any(it.get("template") in VIP_CARDS + VIP_PACKS for it in bag.values()):
        return True
    d = due()
    if d is None:
        return time.time() - _looked[0] > 3 * 3600
    at, level = d
    # LEVEL_UP has no click listener in SWF (auto-unlocks on level-up); in direct mode only wake for online slot.
    if direct.available("__nwBagOnlineExtend"):
        return at is not None and time.time() >= at - 30
    return level or (at is not None and time.time() >= at - 30)


def _slots(img):
    import re
    import ocr
    m = re.search(r"(\d+)\s*/\s*(\d+)", ocr.read(img, (600, 515, 720, 540), scale=3))
    return m.group(0) if m else "?"


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def run(bot):
    import direct, lv100
    _looked[0] = time.time()
    log = []
    vip_watch(bot, log)
    if (not lv100.stopped(NAME)
            and direct.available("__nwBagOnlineInfo")
            and direct.available("__nwBagOnlineExtend")):
        t0 = time.time()
        rc = direct.call("__nwBagOnlineInfo")
        if _ok(rc):
            S.wait_for("SC_Backpack_OnlineExtendInforMation_Ret", t0, timeout=4)
            d = due()
            if d is None:
                tail = "online extend info unavailable (direct)"
            else:
                at, _level = d
                if at is not None and time.time() >= at - 5:
                    before = lv100.money()
                    t1 = time.time()
                    rc2 = direct.call("__nwBagOnlineExtend")
                    if _ok(rc2):
                        r = S.wait_for("SC_Backpack_OnlineExtend_Ret", t1, timeout=5)
                        if lv100.guard(NAME, before, "bag online extend"):
                            return "STOP: gold/coupons fell on bag online extend"
                        S.wait_for("SC_Backpack_OnlineExtendInforMation_Ret", t1, timeout=4)
                        tail = "claimed online-time bag slot (direct)" if r and not r.get("error") else f"online extend refused/no reply ({r})"
                    else:
                        tail = f"online extend not sent ({rc2})"
                else:
                    rem = "ladder complete" if at is None else f"next online slot in {max(0, int(at - time.time()))}s"
                    tail = f"nothing to claim yet ({rem}; level slots auto-unlock, direct)"
            return ("; ".join(log) + "; " + tail) if log else tail
    if not ui.open_icon(bot, "bag"):
        ui.to_town(bot)
        return ("; ".join(log) + "; bag not found") if log else "bag not found"
    time.sleep(1.5)
    before = _slots(bot.shot())
    for xy in (ONLINE_TIME, LEVEL_UP):
        bot.g.click(*xy)
        time.sleep(1.5)
        bot.g.move(900, 610)
        time.sleep(0.5)
    after = _slots(bot.shot())
    ui.to_town(bot)
    tail = f"bag {before} -> {after}" if after != before else f"nothing to claim yet (bag {after})"
    return ("; ".join(log) + "; " + tail) if log else tail
