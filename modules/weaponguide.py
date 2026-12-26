"""Weapon Guide ("Redeem Rare Orange Set", 10-30 to 11-08): the event's free draws, 3 a day, in its
Treasure House (Keshav 10-30: "bunch of objects of interest and its not working on those"; the
read-only sweep of the town's events, experiments/event_sweep.py, found this the only new free
one: FrogWallet, Juubi's Present, Flash Sale, Giveaways, Konoha Izakaya, Valued Buy, Daily Bargain,
Top-up Everyday, Treasure Pagoda, Money Tree, VIP Benefits and Witch's Trial all need gold or a
top-up).

All through the client's own code, confirmed by the server:
1. More Events -> Weapon Guide: its window mounts, which registers statehook nwOrangeFree /
   nwOrangeFreeTimes, and asks the server for the event's state (free draws left);
2. its Treasure House: the draw window, open so the reply handler has it;
3. per free draw, nwOrangeFree = the free box's Get (ProcessorOnBuyUp(-1, -1)), which the
   client only sends while the event's free count is above 0 -> SC_BaseActivity_BuyBoxRet
   (error 0); the drawn set pieces are kept for the Artifact House.
Gold and coupons are read before and after every draw; a change stops the module for good
(data/weaponguide_stopped). Never: the paid boxes (gold or coupons), the Artifact House's redeem
(it takes gold when pieces are short).
"""
import json
import os
import time

import statehook
import ui

NAME = "weaponguide"
EVERY = 3 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "weaponguide_state.json")
STOPPED = os.path.join(HERE, "data", "weaponguide_stopped")
EVENT = 20                             # TYPE_NewActiveList_OrangeEquipment (data/event_types.json)
ENDS = "2026-11-08"                    # this run's last day, used only without the server's open list
TREASURE_HOUSE = (625, 345)            # the left picture in the event window
DRAWS_PER_RUN = 5                      # more than the 3 a day, in case the event gives more


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ready(bot):
    """While the server announces the event open (it comes back with the monthly rotation; the
    open list is each login's SC_BaseActivity_OpenActivityRet), until today's free draws are taken."""
    from bot import server_day
    from modules import freebies
    if os.path.exists(STOPPED):
        return False
    running = freebies.running()
    if (EVENT not in running) if running is not None else server_day() > ENDS:
        return False
    if statehook.event_vis(EVENT) is False:
        return False
    return _state().get("done") != server_day()


def _money():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons")


def run(bot):
    import direct
    import notify
    from bot import server_day
    t0 = time.time()
    if not ui.open_event(bot, "ev_weapon_guide"):
        ui.to_town(bot)
        return "Weapon Guide not in More Events (event over or moved)"
    if not statehook.wait_for("SC_OrangeEquipment_LoadInfoRet", t0, timeout=10):
        ui.to_town(bot)
        return "the Weapon Guide window didn't open (no reply from the server)"
    time.sleep(2)
    free = None
    for _ in range(6):                  # the event's state arrives with the window
        free = direct.call("__nwOrangeFreeTimes")
        if isinstance(free, int) and free >= 0:
            break
        time.sleep(1)
    if not isinstance(free, int) or free < 0:
        ui.to_town(bot)
        return f"no event data from the client ({free}): the sender comes with the next game load"
    log = []
    if free > 0:
        bot.g.click(*TREASURE_HOUSE)
        time.sleep(2.5)
        for _ in range(min(free, DRAWS_PER_RUN)):
            money = _money()
            t = time.time()
            rc = direct.call("__nwOrangeFree")
            if rc == 5:                 # the previous draw's reply is still on its way
                time.sleep(1.5)
                rc = direct.call("__nwOrangeFree")
            if rc != 0:
                log.append({2: "no event data", 3: "no free draw left", 4: "window not loaded"}.get(rc, f"not sent ({rc})"))
                break
            r = statehook.wait_for("SC_BaseActivity_BuyBoxRet", t, timeout=6)
            if not r or r.get("error"):
                log.append(f"draw refused: {(r or {}).get('error_text') or (r or {}).get('error') or 'no reply'}")
                break
            time.sleep(1.0)
            after_m = _money()
            if any(b is not None and a is not None and a < b for b, a in zip(money, after_m)):
                open(STOPPED, "w").write(f"{time.ctime()}: gold/coupons {money} -> {after_m} after a free draw\n")
                notify.send("Ninja World bot", "Gold or coupons changed during a Weapon Guide free draw: "
                            "weaponguide is stopped (data/weaponguide_stopped).", key="weaponguide-gold", every=0)
                log.append("gold/coupons changed: stopped for good")
                break
            log.append("free draw")
    left = direct.call("__nwOrangeFreeTimes")
    if left == 0:
        st = _state()
        st["done"] = server_day()
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(st, f)
    ui.to_town(bot)
    draws = sum(1 for x in log if x == "free draw")
    rest = [x for x in log if x != "free draw"]
    return (f"{draws} free draws" + (f"; {'; '.join(rest)}" if rest else "")
            + f"; free draws left today: {left}")
