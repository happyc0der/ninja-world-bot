"""Arena Token shop (Keshav 10-25: "automate the arena token ... shops"; docs/shops.md).

The Global Arena scene's own "Mall" (top right, under "Add"; not the gold Mall icon) sells for Arena
Tokens (14111405, 1 a fight + the rank chests). The buy is the Super Potency Pill (14107022, 1 token,
500 Potency EXP; the potency module feeds them), with every token: the other rows are traps (Warlord
myth for weapons Pajeet can't own, a 15-day Lv110 wings costume) or Keshav's call (the 6,000-token
Halo Proof). The scene opens on server days 2-13 and 17-28 only.

The purchase is one direct call (statehook nwWorldMatchBuy = the client's own ProcessorOnMallBuy,
CS_WorldMatch_Buy [u32 template][u32 qty]) once the shop window has been shown in this game load
(its success reply writes to that window): the module opens Global Arena and presses Mall once.
The quantity is the tokens in the main bag at 1 each; after the reply the tokens must have dropped by
exactly that and the pills risen by it, and gold and coupons must not have moved (else
data/arenashop_stopped and a toast). Never: Add (gold challenges), the quantity field, other rows.
"""
import os
import time

import statehook
import ui

NAME = "arenashop"
EVERY = 3 * 3600
TOKEN, PILL, PRICE = 14111405, 14107022, 1
MALL_BOX = (1172, 192, 1250, 228)        # (11-19: wider took in "Ranking", read "Mail | king") the scene's "Mall" text button (about 1207, 209)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = os.path.join(HERE, "data", "arenashop_stopped")


def _count(template):
    return sum(it.get("quantity") or 0 for it in (statehook.bag() or {}).values()
               if it["template"] == template and not it.get("temporary"))


def _open_day():
    from bot import server_day
    d = int(server_day()[-2:])
    return 2 <= d <= 13 or 17 <= d <= 28


def ready(bot):
    return not os.path.exists(STOP) and _open_day() and _count(TOKEN) >= PRICE


def _buy(qty):
    """One buy of `qty` pills, checked: True, or why it stopped (a stop file for any money surprise)."""
    import direct
    w = statehook.wallet() or {}
    g0, c0 = w.get("gold"), w.get("coupons")
    tokens, pills0 = _count(TOKEN), _count(PILL)
    if tokens < qty * PRICE:
        return f"{tokens} tokens don't cover {qty}"
    t = time.time()
    rc = direct.call("__nwWorldMatchBuy", PILL, qty)
    if rc != 0:
        return f"buy not sent ({rc}: 4 = the shop window isn't built)"
    r = statehook.wait_for("SC_WorldMatch_Buy", t, timeout=6)
    time.sleep(1.5)
    w = statehook.wallet() or {}
    tokens1, pills1 = _count(TOKEN), _count(PILL)
    problem = None
    g1, c1 = w.get("gold"), w.get("coupons")
    if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
        problem = f"gold/coupons dropped ({g0}/{c0} -> {g1}/{c1})"
    elif r and not r.get("error") and (tokens - tokens1 != qty * PRICE or pills1 - pills0 != qty):
        problem = f"tokens {tokens} -> {tokens1} and pills {pills0} -> {pills1} for {qty} bought"
    if problem:
        import notify
        open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + problem)
        notify.send("Ninja World bot", f"Arena Token shop: {problem}: stopped.", key="arenashop", every=0)
        return "STOP: " + problem
    if not r or r.get("error"):
        return f"buy refused ({r})"
    return True


def run(bot):
    import direct
    if os.path.exists(STOP):
        return "stopped (data/arenashop_stopped; delete it to resume)"
    if not _open_day():
        return "the Global Arena is closed today (open on days 2-13 and 17-28)"
    if not direct.available("__nwWorldMatchBuy"):
        return "the shop sender isn't in this game load (next reload): nothing bought"
    tokens = _count(TOKEN)
    qty = min(tokens // PRICE, 999)
    if qty < 1:
        return f"{tokens} Arena Tokens: nothing to buy"
    # Wave L: try zero-UI direct buy first (UpdateNinjaPoint is null-guarded in SWF)
    bought, out = 0, None
    need_ui = False
    for n in (1, qty - 1):                       # one pill first: the price and any limit, checked
        if n < 1:
            continue
        res = _buy(n)
        if isinstance(res, str):
            if "4 = the shop window" in res:
                need_ui = True
                break
            out = res
            break
        bought += n
    if not need_ui:
        if out:
            return (f"bought {bought} Super Potency Pills; " if bought else "") + out
        return f"bought {bought} Super Potency Pills with {bought * PRICE} Arena Tokens (pills now {_count(PILL)}, direct)"
    # Fallback: open Global Arena's Mall once to build the shop window
    hit = None
    for _try in range(2):
        t = time.time()
        if not ui.open_function(bot, "Global Arena"):
            ui.to_town(bot)
            return "Global Arena not found"
        if not statehook.wait_for("SC_WorldMatch_Info", t, timeout=6):
            ui.to_town(bot)
            continue
        for _ in range(5):
            time.sleep(1.2)
            hit = ui.find_text(bot.shot(), MALL_BOX, "Mall")
            if hit:
                break
        break
    if not hit:
        ui.to_town(bot)
        return "the Global Arena's Mall button not found: nothing bought"
    bot.g.click(*hit)
    time.sleep(2)
    bought, out = 0, None
    for n in (1, qty - 1):
        if n < 1:
            continue
        res = _buy(n)
        if isinstance(res, str):
            out = res
            break
        bought += n
    ui.to_town(bot)
    if out:
        return (f"bought {bought} Super Potency Pills; " if bought else "") + out
    return f"bought {bought} Super Potency Pills with {bought * PRICE} Arena Tokens (pills now {_count(PILL)})"
