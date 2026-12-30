"""Military rank promotion with prestige (Keshav 11-21: use every resource for Battle Points; nothing
sent it before, so promotions waited for a hand click).

Each rank adds attributes and a bigger daily salary (ANBU·Secret: +40 Force/AGI/Chakra, +100 stat 101).
The requirement is the next rank's row in the game database (rank id + 1: [u32 id][utf full name]
[utf group][utf grade][u32 prestige needed]...: Spirit 70,000, Secret 80,000, Devil 90,000), the
credit is the server's own (SC_MilitaryRank_MilitaryRankInfoRet). The promotion is the client's
empty CS_MilitaryRank_Upgrade (TProcessorProtagonist.PerformPacket_CS_UpgradeReq): prestige only,
no gold path. A promotion counts with the rank id up by one and gold/coupons unchanged.
"""
import struct
import time

import lv100
import statehook

NAME = "militaryrank"
EVERY = 2 * 3600
INFO = "SC_MilitaryRank_MilitaryRankInfoRet"
_need = {}


def need(rank):
    """Prestige the rank `rank` asks for, from the game database, or None."""
    if rank not in _need:
        try:
            import sys
            import os
            sys.path.insert(0, os.path.join(lv100.HERE, "experiments"))
            import progression_data as pd
            d = pd.load(statehook.items_url())
            i = d.find(struct.pack("<I", rank))
            at = i + 4
            for _ in range(3):                     # full name, group, grade
                n = struct.unpack_from("<I", d, at)[0]
                if n > 64:
                    raise ValueError("not a rank row")
                at += 4 + n
            _need[rank] = struct.unpack_from("<I", d, at)[0] if i >= 0 else None
        except (ValueError, struct.error, OSError):
            _need[rank] = None
    return _need[rank]


def _live_credit(info):
    live = (statehook.wallet() or {}).get("prestige") or 0
    return max(int(info.get("credit") or 0), int(live))


def ready(bot):
    import direct
    info = statehook.latest(INFO)
    if lv100.stopped(NAME) or not info or not direct.available("__nwRankUp"):
        return False
    n = need(info["rank"] + 1)
    return bool(n) and _live_credit(info) >= n


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    info = statehook.latest(INFO)
    if not info:
        return "no rank data from the server"
    rank, credit = info["rank"], _live_credit(info)
    n = need(rank + 1)
    if not n or credit < n:
        return f"next rank needs {n} prestige (have {credit})"
    used_ui = False
    money, t = lv100.money(), time.time()
    rc = direct.call("__nwRankUp")
    if rc == 4:
        used_ui = True
        import ui
        from modules import claims
        try:
            if ui.to_town(bot):
                bot.g.click(*claims.AVATAR)
                time.sleep(2)
                t = time.time()
                rc = direct.call("__nwRankUp")
        finally:
            ui.to_town(bot)
    if rc != 0:
        return f"rank promotion not sent ({rc})"
    r = statehook.wait_for("SC_MilitaryRank_UpgradeRet", t, timeout=6)
    new = statehook.wait_for(INFO, t, timeout=6) or statehook.latest(INFO)
    if lv100.guard(NAME, money, "a rank promotion"):
        return "STOP: gold/coupons fell on a rank promotion"
    promoted = (r and r.get("result") == 0 and r.get("rank") == rank + 1) or (new and new["rank"] == rank + 1)
    if not promoted:
        return f"promotion not confirmed (reply {r}, rank {new and new['rank']})"
    log = [f"promoted to rank {rank + 1} ({n:,} prestige)"]
    # a promotion resets the rank salary to claimable (Keshav 11-24: "auto claim whenever the military
    # rank is promoted"): the claims module's own salary step, right away
    from modules import claims
    try:
        claims.salary(bot, log)
    except Exception as e:                      # the promotion stands; claims retries on its next run
        log.append(f"salary not claimed now ({e!r})")
    if used_ui:
        import ui
        ui.to_town(bot)
    return "; ".join(log)
