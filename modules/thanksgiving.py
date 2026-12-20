"""Thanksgiving Feast (event 2011, 11-09 to 11-18; town icon "Thanksgiving Rebate"; client
TProcessorNovActive / TUINovActive1; Keshav 11-14: "you didn't automate this one").

Its Daily Quest gives Slot Machine Vouchers for tasks the bot does anyway (normal stages x5, arena
x5, a trial, fortify x10), but progress only counts once a quest is accepted; the vouchers then pay
for the slot machine (Start), whose points fill the reward boxes and the ranking. Never touched:
the "Cumulative consumption" quest (gold spent), Auto Start (10 spins), the shop, and above all a
Start without the vouchers to pay for it: TUINovActive1.ProcessorOnBuyUp then charges ItemPrice
gold (FOnBuyBox). The server's state decides every click:

SC_NovActive1_LoadInfoRet, per TUnstreamizerNovActive: [u32 event 2011][u32 error][u16 tabs]
[tabs x (u32 id, utf name (u32 length + bytes), i32 open, u32 begin, i32 shine)][i32 tab shown] then tab 1:
[u32 begin][u32 end][i16 n][n x utf][u32 RankPoint][u32 ShopExchangePoint][u32 MyScore = vouchers]
[u32 CostNum = vouchers per spin][u32 TenNum][u32 ItemPrice = gold if short][u32 TotalCount] ...

1. the town icon (by its picture) opens the window, confirmed by that reply;
2. each quest's button (Accept, later Finish when its progress is done; both free) is clicked once
   per run; a click is kept only with gold and coupons unchanged;
3. Start is clicked only while the server says MyScore >= CostNum > 0, re-reading the state
   (window reopened) after every spin.
"""
import json
import os
import struct
import time

import lv100
import statehook
import ui

NAME = "thanksgiving"
EVERY = 2 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "thanksgiving_state.json")
EVENT = 2011
LOAD = "SC_NovActive1_LoadInfoRet"
QUESTS = [(480, 301), (480, 365), (480, 429), (480, 557)]   # stages, arena, trial, fortify (not 493: consumption)
START = (644, 373)
CLOSE = (1036, 123)
SPINS_PER_RUN = 20


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ready(bot):
    from modules import freebies
    if lv100.stopped(NAME):
        return False
    running = freebies.running()
    if not running or EVENT not in running:
        return False
    from bot import server_day
    st = _state()
    # a new day: straight away, so the quests are accepted before the bot does stages, arena, trials
    return st.get("day") != server_day() or time.time() >= st.get("next", 0)


def _utf(p, at):
    """Past a FetchUTF string: a u32 byte count, then the bytes."""
    n = struct.unpack_from(">I", p, at)[0]
    return at + 4 + n


def decode(p):
    """{'vouchers', 'cost', 'gold_price'} from the load reply, or None."""
    try:
        if struct.unpack_from(">I", p, 0)[0] != EVENT:
            return None
        at = 8
        tabs = struct.unpack_from(">H", p, at)[0]
        at += 2
        for _ in range(tabs):
            at = _utf(p, at + 4)              # id, name
            at += 12                          # open, begin, shine
        at += 4                               # the tab shown
        at += 8                               # tab 1 begin, end
        n = struct.unpack_from(">h", p, at)[0]
        at += 2
        for _ in range(n):
            at = _utf(p, at)
        rank, shop, score, cost, ten, price, total = struct.unpack_from(">7I", p, at)
        if cost > 1000 or score > 100000:
            return None
        return {"vouchers": score, "cost": cost, "gold_price": price, "points": rank}
    except struct.error:
        return None


def _open(bot):
    import vision
    if not ui.to_town(bot):
        return None
    hit = None
    for _ in range(5):
        hit = vision.find(bot.shot(), "ev_thanksgiving", 0.7, region=(300, 60, 1259, 300))   # it glows: 0.77 on 11-18
        if hit:
            break
        time.sleep(0.8)
    if not hit:
        return None
    t = time.time()
    bot.g.click(hit[0], hit[1] + 16)            # its glow sits above the clickable art (11-18)
    for _ in range(12):
        got = statehook.messages(t, [LOAD]) or []
        if got:
            time.sleep(2)
            return decode(got[-1][3])
        time.sleep(0.8)
    return None


def _close(bot):
    bot.g.click(*CLOSE)
    time.sleep(1)
    ui.to_town(bot)


PARTY_TAB = (882, 85)
CAKES = [(1003, 520), (832, 477), (998, 402), (828, 368), (1008, 300)]   # the explore path, bottom up


def _party(bot):
    """Thanksgiving Party tab (11-14..11-18, client TUIMayActive4): the day's free explores (3, "Free
    Chances left") earn Thanksgiving Points. Only a cake whose sweet is claimable (STATUS_CANGET,
    SWEET_TYPE_FREE) reacts to a click, and the client then sends it straight off
    (TProcessorNovActive.ProcessorOnBuyBoxUp skips the gold confirmation for a non-gold type);
    "Explore x10" (SWEET_TYPE_GOLD) is never clicked. Each explore counts only with
    SC_AllActivity_Ret for event 2011 and error 0, and gold/coupons unchanged."""
    bot.g.click(*PARTY_TAB)
    time.sleep(2.5)
    got = 0
    for _ in range(3):
        hit = False
        for xy in CAKES:
            before, t = lv100.money(), time.time()
            bot.g.click(*xy)
            raw = b""
            for _ in range(6):                 # the reply's bytes: [u32 event][i32 error] ...
                got_ = statehook.messages(t, ["SC_AllActivity_Ret"]) or []
                if got_:
                    raw = got_[-1][3] or b""
                    break
                time.sleep(0.4)
            if lv100.guard(NAME, before, "a Thanksgiving Party explore"):
                return ["STOP: gold/coupons fell on an explore"]
            if len(raw) >= 8 and struct.unpack_from(">Ii", raw, 0) == (EVENT, 0):
                got += 1
                hit = True
                time.sleep(2.5)                 # the explore animation
                break
        if not hit:
            break
    return [f"Party: {got} free explores"]


SHOP_BTN = (975, 525)
SHOP_CLOSE = (900, 170)
SHOP_PREV, SHOP_NEXT = (583, 504), (687, 504)
SHOP_X, SHOP_Y = (388, 467, 546, 625, 704, 783, 862), (315, 437)


def _shop(bot):
    """Spend the slot points in the Thanksgiving Shop (Keshav 11-17 "automate spending the leftover
    shop points too"). A Redeem button is lit (saturation ~175) only when the points cover it and it
    isn't sold out; greyed ones (~53) and empty slots (~150) are left. The most expensive lit item
    (its "Point: N" label) goes first, until nothing is lit. Each redeem counts only with
    SC_AllActivity_Ret [2011][0], and gold/coupons unchanged (the points are the event's own)."""
    import ocr
    import re
    bot.g.click(*SHOP_BTN)
    time.sleep(3)
    bought = 0
    for _ in range(12):
        bot.g.click(*SHOP_PREV); time.sleep(1)
        bot.g.click(*SHOP_PREV); time.sleep(1.5)
        best = None
        for page in range(3):
            if page:
                bot.g.click(*SHOP_NEXT)
                time.sleep(1.5)
            img = bot.shot()
            for y in SHOP_Y:
                for x in SHOP_X:
                    if ui.saturation(img, (x - 25, y - 8, x + 25, y + 8)) < 168:
                        continue
                    m = re.search(r"(\d+)", ocr.read(img, (x - 38, y - 30, x + 38, y - 12), scale=3))
                    cost = int(m.group(1)) if m else 0
                    if not best or cost > best[0]:
                        best = (cost, page, (x, y))
        if not best:
            break
        cost, page, xy = best
        bot.g.click(*SHOP_PREV); time.sleep(1)
        bot.g.click(*SHOP_PREV); time.sleep(1.5)
        for _p in range(page):
            bot.g.click(*SHOP_NEXT)
            time.sleep(1.5)
        before, t = lv100.money(), time.time()
        bot.g.click(*xy)
        raw = b""
        for _w in range(10):
            got_ = statehook.messages(t, ["SC_AllActivity_Ret"]) or []
            if got_:
                raw = got_[-1][3] or b""
                break
            time.sleep(0.4)
        if lv100.guard(NAME, before, "a Thanksgiving Shop redeem"):
            return ["STOP: gold/coupons fell on a shop redeem"]
        if not (len(raw) >= 8 and struct.unpack_from(">Ii", raw, 0) == (EVENT, 0)):
            break
        bought += 1
        time.sleep(1.5)
    bot.g.click(*SHOP_CLOSE)
    time.sleep(1)
    return [f"shop: {bought} redeemed"]


def run(bot):
    info = _open(bot)
    if not info:
        ui.to_town(bot)
        return "the Thanksgiving Feast window didn't open (no load reply from the server)"
    log = [f"vouchers {info['vouchers']} (a spin costs {info['cost']})"]
    clicked = 0
    for xy in QUESTS:
        before = lv100.money()
        bot.g.click(*xy)
        time.sleep(1.5)
        if lv100.guard(NAME, before, "a Thanksgiving quest button"):
            return "STOP: gold/coupons changed on a quest button"
        clicked += 1
    log.append(f"{clicked} quest buttons pressed (accept / finish)")
    _close(bot)
    info = _open(bot) or info
    spins = 0
    while info and info["cost"] > 0 and info["vouchers"] >= info["cost"] and spins < SPINS_PER_RUN:
        import safety
        before = lv100.money()
        # this "Start" is drawn like the fights' Auto-battle Start (forbidden: it spends Vitality);
        # here it spends one voucher, and only while the server says the vouchers cover it (11-16
        # the safety net blocked it and the 3 vouchers waited)
        with safety.allowing("autobattle_start"):
            bot.g.click(*START)
        time.sleep(5)                          # the slot animation
        if lv100.guard(NAME, before, "a Thanksgiving spin"):
            return "STOP: gold/coupons changed on a spin"
        _close(bot)
        new = _open(bot)
        if not new or new["vouchers"] >= info["vouchers"]:
            log.append("a spin wasn't confirmed (vouchers didn't drop)")
            info = new
            break
        spins += 1
        info = new
    if spins:
        log.append(f"{spins} spins, vouchers left {info['vouchers'] if info else '?'}, points {info['points'] if info else '?'}")
    from bot import server_day
    log += _party(bot)
    _close(bot)
    if _open(bot):
        log += _shop(bot)
    st = _state()
    st["next"] = time.time() + EVERY
    st["day"] = server_day()
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    _close(bot)
    return "; ".join(log)
