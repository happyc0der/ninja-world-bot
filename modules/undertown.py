"""Undertown / Dungeons (act=40, TProcessorUndertown): strict F2P.

Verified from SWF + CombinServer DB:
- Floors by level: 1001..1010 -> 10100010, 1011..1020 -> 10100020, 1021..1030 -> 10100030,
  1031..1040 -> 10100040, 1041..1050 -> 10100050.
- Practice platforms: 30100001 (10/F) .. 30100010 (100/F). DefaultCount = 4 free daily.
- NEVER calls 0x01816407 Reset_Fight or 0x01816418 Buy_Tms.
- Combat (FightBoss & Occupation_Tower) runs on main loop only (both trigger FOnInitBattle).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "undertown"
EVERY = 300
STATE = os.path.join(lv100.HERE, "data", "undertown_state.json")
MAX_LOSSES = 2
FREE_PLATFORMS_PER_DAY = 4


def _max_floor(lv):
    if lv >= 1041:
        return 10100050
    if lv >= 1031:
        return 10100040
    if lv >= 1021:
        return 10100030
    if lv >= 1011:
        return 10100020
    return 10100010


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "losses": 0, "occupy_until": st.get("occupy_until", 0)}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _load():
    import direct
    if not direct.available("__nwDungeonInfo"):
        return None, None
    t = time.time()
    d = None
    if direct.call("__nwDungeonInfo") == 0:
        d = statehook.wait_for("S2C_Dungeons_Get_BaseInfo", t, timeout=6)
    p = None
    if direct.available("__nwDungeonPracticeInfo"):
        tp = time.time()
        if direct.call("__nwDungeonPracticeInfo") == 0:
            p = statehook.wait_for("S2C_Dungeons_Get_Practise_Info", tp, timeout=6)
    return d, p


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwDungeonInfo"):
        return False
    return time.time() >= _state().get("next", 0)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    lv = statehook.level() or 0
    if lv < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwDungeonInfo"):
        return "undertown hooks unavailable"
    st = _state()
    log = []
    d, p = _load()
    if not d:
        st["next"] = time.time() + 1800
        _save(st)
        return "undertown load failed"

    # 1. Claim finished practice awards (zero-UI)
    if p and direct.available("__nwDungeonPracticeAward"):
        for ent in (p.get("entries") or []):
            dt = ent.get("drop_time") or 0
            if dt > 0 and (ent.get("awards") or []):
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwDungeonPracticeAward", dt)
                r = statehook.wait_for("S2C_Dungeons_Get_Practise_Award", t, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, "dungeon practice award"):
                    log.append("STOP: gold/coupons fell on practice award")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    log.append(f"claimed practice award ({dt})")

    last_floor = d.get("last_floor") or 0
    best_floor = d.get("best_floor") or 0
    cost_count = d.get("cost_count") or 0

    # 1b. Claim any unclaimed First-Kill Ranking Award on cleared stages (zero-UI, 0 gold)
    if best_floor >= 10100001 and direct.available("__nwDungeonRankList") and direct.available("__nwDungeonRankAward"):
        me_name = (statehook.char_name() or "").lower()
        checked = set(st.get("rank_checked") or [])
        for stage_id in range(10100001, min(best_floor, 10100100) + 1):
            if stage_id in checked:
                continue
            tr = time.time()
            if not direct.ok(direct.call("__nwDungeonRankList", stage_id)):
                break
            rl = statehook.wait_for("S2C_Dungeons_Get_RankingList", tr, timeout=4)
            if not rl:
                break
            rows = rl.get("rows") or []
            if rows and (rows[0].get("name") or "").lower() == me_name and rows[0].get("flag") == 0:
                before = lv100.money()
                direct.call("__nwDungeonRankAward", stage_id)
                time.sleep(0.6)
                if lv100.guard(NAME, before, f"dungeon first-kill award {stage_id}"):
                    log.append("STOP: gold/coupons fell on first-kill award")
                    _save(st)
                    return "; ".join(log)
                log.append(f"claimed Undertown first-kill award {stage_id}")
            checked.add(stage_id)
        st["rank_checked"] = sorted(checked)

    # 2. Daily Auto-FightBoss sweep & clean-end collect (zero-UI; 0 gold)
    now = time.time()
    sweep_end = float(st.get("sweep_end") or 0)
    if sweep_end > 0 and now >= sweep_end and direct.available("__nwDungeonCleanEnd"):
        before = lv100.money()
        t_end = time.time()
        rc_e = direct.call("__nwDungeonCleanEnd")
        if direct.ok(rc_e):
            # C2S_Dungeons_Clean_End replies with S2C_Dungeons_Auto_FightBoss (no S2C_Clean_End opcode)
            statehook.wait_for("S2C_Dungeons_Auto_FightBoss", t_end, timeout=4)
            if direct.available("__nwDungeonDrop"):
                t_drop = time.time()
                if direct.ok(direct.call("__nwDungeonDrop")):
                    statehook.wait_for("S2C_Dungeons_Get_Drop", t_drop, timeout=4)
            st["sweep_end"] = 0
            log.append("collected Undertown sweep rewards")
            d_ref, _ = _load()
            if d_ref:
                last_floor = d_ref.get("last_floor") or last_floor
                best_floor = d_ref.get("best_floor") or best_floor
        if lv100.guard(NAME, before, "dungeon clean end"):
            log.append("STOP: gold/coupons fell on dungeon clean end")
            _save(st)
            return "; ".join(log)
    if best_floor > 0 and last_floor < best_floor and st.get("sweep_end", 0) == 0 and direct.available("__nwDungeonAutoFight"):
        before = lv100.money()
        t_af = time.time()
        rc_af = direct.call("__nwDungeonAutoFight")
        r_af = statehook.wait_for("S2C_Dungeons_Auto_FightBoss", t_af, timeout=5) if direct.ok(rc_af) else None
        if r_af and not r_af.get("error"):
            end_ts = int(r_af.get("end_ts") or 0)
            if end_ts > time.time() + 2:
                st["sweep_end"] = end_ts + 2
                log.append(f"started Undertown sweep to {best_floor} (ends in {int(end_ts - time.time())}s)")
            else:
                if direct.available("__nwDungeonCleanEnd"):
                    direct.call("__nwDungeonCleanEnd")
                    time.sleep(0.5)
                if direct.available("__nwDungeonDrop"):
                    direct.call("__nwDungeonDrop")
                d_ref, _ = _load()
                if d_ref:
                    last_floor = d_ref.get("last_floor") or last_floor
                    best_floor = d_ref.get("best_floor") or best_floor
                if last_floor >= best_floor:
                    log.append(f"swept Undertown up to {best_floor}")
        else:
            log.append(f"dungeon auto-fight: {rc_af}, {r_af}")
        if lv100.guard(NAME, before, "dungeon auto-fight"):
            log.append("STOP: gold/coupons fell on dungeon auto-fight")
            _save(st)
            return "; ".join(log)

    # 3. Combat push + Practice Platform occupy (main loop ONLY — both trigger FOnInitBattle)
    import progression
    fought = False
    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    sweeping = st.get("sweep_end", 0) > time.time()
    max_fl = _max_floor(lv)
    next_fl = 10100001 if last_floor == 0 else last_floor + 1
    can_fight_wall = (not sweeping and (best_floor == 0 or last_floor >= best_floor)
                      and direct.available("__nwDungeonFight")
                      and last_floor < max_fl and st.get("losses", 0) < MAX_LOSSES
                      and progression.can_try("undertown", next_fl, retry="growth")[0])
    can_occupy = (direct.available("__nwDungeonOccupy") and cost_count < FREE_PLATFORMS_PER_DAY
                  and time.time() >= st.get("occupy_until", 0) and best_floor >= 10100010)
    if not _direct_ctx:
        try:
            if not sweeping and (best_floor == 0 or last_floor >= best_floor) and direct.available("__nwDungeonFight") and st.get("losses", 0) < MAX_LOSSES:
                while last_floor < max_fl and st.get("losses", 0) < MAX_LOSSES and not lv100.stopped(NAME):
                    nxt_fl = 10100001 if last_floor == 0 else last_floor + 1
                    ok_try, _why_try = progression.can_try("undertown", nxt_fl, retry="growth")
                    if not ok_try:
                        break
                    before = lv100.money()
                    t = time.time()
                    rc = direct.call("__nwDungeonFight")
                    r = statehook.wait_for("S2C_Dungeons_FightBoss", t, timeout=6) if rc == 0 else None
                    if lv100.guard(NAME, before, "dungeon fight"):
                        log.append("STOP: gold/coupons fell on dungeon fight")
                        _save(st)
                        return "; ".join(log)
                    if not r or r.get("error"):
                        log.append(f"dungeon fight refused ({r})")
                        st["losses"] = MAX_LOSSES
                        break
                    fought = True
                    lv100.fight(bot, NAME, ui.has_town_bar)
                    res_pkt = statehook.latest("SC_SingleBattleResult", since=t)
                    if res_pkt and not res_pkt.get("error") and not res_pkt.get("win"):
                        st["losses"] = st.get("losses", 0) + 1
                        progression.record("undertown", nxt_fl, "loss")
                        log.append(f"lost Undertown floor {nxt_fl} ({st['losses']}/{MAX_LOSSES})")
                        break
                    d2, _p2 = _load()
                    new_last = (d2 or {}).get("last_floor") or last_floor
                    best_floor = max(best_floor, (d2 or {}).get("best_floor") or best_floor)
                    cost_count = (d2 or {}).get("cost_count") or cost_count
                    if new_last > last_floor:
                        progression.record("undertown", nxt_fl, "win")
                        log.append(f"cleared Undertown floor {new_last}!")
                        last_floor = new_last
                    else:
                        st["losses"] = st.get("losses", 0) + 1
                        progression.record("undertown", nxt_fl, "loss")
                        log.append(f"lost Undertown floor {nxt_fl} ({st['losses']}/{MAX_LOSSES})")
                        break

            if (direct.available("__nwDungeonOccupy") and cost_count < FREE_PLATFORMS_PER_DAY
                    and time.time() >= st.get("occupy_until", 0) and best_floor >= 10100010):
                tier = min(10, (best_floor - 10100000) // 10)
                plat_id = 30100000 + tier
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwDungeonOccupy", plat_id)
                r = statehook.wait_for("S2C_Dungeons_Occupation_Tower", t, timeout=6) if rc == 0 else None
                if lv100.guard(NAME, before, f"dungeon occupy {plat_id}"):
                    log.append("STOP: gold/coupons fell on platform occupy")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    fought = True
                    lv100.fight(bot, NAME, ui.has_town_bar)
                    st["occupy_until"] = time.time() + 24 * 3600
                    log.append(f"occupied Undertown Practice Platform {plat_id}!")
                else:
                    st["occupy_until"] = time.time() + 6 * 3600
                    log.append(f"occupy platform {plat_id}: {r}")
        finally:
            if fought:
                time.sleep(1.5)
                ui.to_town(bot)

    if st.get("sweep_end", 0) > time.time():
        st["next"] = st["sweep_end"]
    elif _direct_ctx and (can_fight_wall or can_occupy):
        # Don't starve main-loop combat/occupy; defer to main loop via NeedsUI
        _save(st)
        raise ui.NeedsUI("Undertown combat/occupy needs main loop")
    else:
        st["next"] = time.time() + 6 * 3600
    _save(st)
    return "; ".join(log or [f"floor {last_floor}/{best_floor}, platforms used {cost_count}/{FREE_PLATFORMS_PER_DAY}"])
