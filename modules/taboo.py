"""Land of Taboo (act=35, TPressorWindowTaboo): strict F2P.

Verified from SWF + CombinServer DB:
- Free daily surplus attempt(s) on Tower (surplus > 0).
- Auto-claim floor awards (got == 0), auto-sweep cleared floors, synth Rank-1 Taboo Endurance
  (10001001: 10010001 x5, 10020001 x25, 10020002 x8), and learn unlearned skill books onto main hero.
- NEVER calls 0x01815e07 Add_Tms or 0x01815e05 Use_Succe.
- Combat push runs on main loop only (triggers FOnInitBattle).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "taboo"
EVERY = 2 * 3600
STATE = os.path.join(lv100.HERE, "data", "taboo_state.json")
FIRST_STAGE = 10000001
MAX_LOSSES = 2
RECIPES = (
    (10001001, ((10010001, 5), (10020001, 25), (10020002, 8)), "Rank-1 Taboo Endurance"),
    (10001002, ((10010002, 5), (10020003, 25), (10020004, 8)), "Rank-2 Taboo Endurance"),
)


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "losses": 0, "award_blocked": st.get("award_blocked", {})}
    st.setdefault("award_blocked", {})
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _load():
    import direct
    tower = bag = learned = None
    if direct.available("__nwTabooTowerInfo"):
        t = time.time()
        if direct.call("__nwTabooTowerInfo") == 0:
            tower = statehook.wait_for("S2C_Taboo_Tower_Get_Info", t, timeout=6)
    if direct.available("__nwTabooBagInfo"):
        t = time.time()
        if direct.call("__nwTabooBagInfo") == 0:
            bag = statehook.wait_for("S2C_Taboo_Skill_Get_Bag", t, timeout=6)
    if direct.available("__nwTabooLearnInfo"):
        t = time.time()
        if direct.call("__nwTabooLearnInfo") == 0:
            learned = statehook.wait_for("S2C_Taboo_Skill_Get_Learn", t, timeout=6)
    return tower, bag, learned


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwTabooTowerInfo"):
        return False
    return time.time() >= _state().get("next", 0)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwTabooTowerInfo"):
        return "taboo hooks unavailable"
    st = _state()
    log = []
    tower, bag, learned = _load()
    if not tower:
        st["next"] = time.time() + 1800
        _save(st)
        return "taboo load failed"

    cur_stage = tower.get("cur_stage") or 0
    surplus = tower.get("surplus") or 0

    # 1. Claim any unclaimed floor awards (zero-UI); skip IDs rejected by server (e.g. error 10) for 24h
    if direct.available("__nwTabooAward"):
        blocked = st.setdefault("award_blocked", {})
        for fl in (tower.get("floors") or []):
            if fl.get("got") == 0:
                sid = fl["stage_id"]
                if time.time() < blocked.get(str(sid), 0):
                    continue
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwTabooAward", sid)
                r = statehook.wait_for("S2C_Taboo_Tower_Get_Award", t, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, f"taboo award {sid}"):
                    log.append("STOP: gold/coupons fell on taboo award")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    log.append(f"claimed Taboo award {sid}")
                    blocked.pop(str(sid), None)
                elif r and r.get("error"):
                    days = 30 if r.get("error") == 10 else 1
                    blocked[str(sid)] = time.time() + days * 24 * 3600
                    log.append(f"taboo award {sid} skipped {days}d ({r.get('error_text') or r.get('error')})")

    # 2. Combat push on free daily attempt FIRST (main loop ONLY — triggers FOnInitBattle, BP-growth gated)
    import progression
    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    pushed_won = False
    for _step in range(5):
        nxt = FIRST_STAGE if cur_stage == 0 else cur_stage + 1
        can_fight = (direct.available("__nwTabooFight") and surplus > 0 and cur_stage < 10000100
                     and st.get("losses", 0) < MAX_LOSSES
                     and progression.can_try("taboo", nxt, retry="growth")[0])
        if _direct_ctx and can_fight:
            _save(st)
            raise ui.NeedsUI("Taboo stage push needs main loop")
        if _direct_ctx or not can_fight:
            break
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwTabooFight", nxt)
        r = statehook.wait_for("S2C_Taboo_Tower_Tower_Fight", t, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, f"taboo fight {nxt}"):
            log.append("STOP: gold/coupons fell on taboo fight")
            _save(st)
            return "; ".join(log)
        if not r or r.get("error"):
            log.append(f"taboo fight {nxt}: refused ({r})")
            st["losses"] = MAX_LOSSES
            break
        try:
            lv100.fight(bot, NAME, ui.has_town_bar)
        finally:
            time.sleep(1.5)
            ui.to_town(bot)
        t2, b2, l2 = _load()
        if t2:
            surplus = t2.get("surplus") or 0
            if b2:
                bag = b2
            if l2:
                learned = l2
            if (t2.get("cur_stage") or 0) > cur_stage:
                cur_stage = t2["cur_stage"]
                pushed_won = True
                progression.record("taboo", nxt, "win")
                log.append(f"cleared Taboo stage {cur_stage}!")
                continue
        progression.record("taboo", nxt, "loss")
        st["losses"] = st.get("losses", 0) + 1
        log.append(f"lost Taboo stage {nxt} ({st['losses']}/{MAX_LOSSES})")
        break

    # 3. Auto-sweep cleared floor only when surplus remains after push is walled/finished (zero-UI)
    if direct.available("__nwTabooAuto") and surplus > 0 and cur_stage > 0 and not pushed_won:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwTabooAuto", cur_stage)
        r = statehook.wait_for("S2C_Taboo_Tower_Auto_Fight", t, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, "taboo auto"):
            log.append("STOP: gold/coupons fell on taboo auto")
            _save(st)
            return "; ".join(log)
        if r and not r.get("error"):
            surplus = max(0, surplus - 1)
            log.append(f"auto-swept Taboo stage {cur_stage} ({len(r.get('floors') or [])} floor(s))")
        else:
            log.append(f"taboo auto {cur_stage}: {r}")

    # 4. Synth verified Rank-1..2 Taboo recipes & learn unlearned skill books on main hero
    bag_map = {it["id"]: it["count"] for it in ((bag or {}).get("items") or [])}
    if direct.available("__nwTabooSynth"):
        for cfg_id, mats, label in RECIPES:
            if all(bag_map.get(mid, 0) >= qty for mid, qty in mats):
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwTabooSynth", cfg_id)
                r = statehook.wait_for("S2C_Taboo_Skill_Use_Synth", t, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, f"taboo synth {cfg_id}"):
                    log.append("STOP: gold/coupons fell on taboo synth")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    log.append(f"synthed {label}!")
                    for mid, qty in mats:
                        bag_map[mid] = max(0, bag_map.get(mid, 0) - qty)
                    bag_map[cfg_id] = bag_map.get(cfg_id, 0) + 1

    main = next((h for h in (statehook.team() or []) if h.get("row") == 0), None)
    learned_set = {(x.get("hero_id"), x.get("skill_id")) for x in ((learned or {}).get("learned") or [])}
    if main and direct.available("__nwTabooLearn"):
        hid = main["hero"]
        for sid, cnt in list(bag_map.items()):
            if 10001001 <= sid < 10010000 and cnt > 0 and (hid, sid) not in learned_set:
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwTabooLearn", hid, sid)
                r = statehook.wait_for("S2C_Taboo_Skill_Use_Learn", t, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, f"taboo learn {sid}"):
                    log.append("STOP: gold/coupons fell on taboo learn")
                    _save(st)
                    return "; ".join(log)
                if r and not r.get("error"):
                    log.append(f"learned Taboo skill {sid} on {main.get('name', hid)}!")
                    learned_set.add((hid, sid))

    if surplus <= 0:
        st["next"] = max(time.time() + 6 * 3600, statehook.day_start() + 86400 + 60)
    else:
        st["next"] = time.time() + 6 * 3600
    _save(st)
    return "; ".join(log or [f"stage {cur_stage}, surplus {surplus}"])
