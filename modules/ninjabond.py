"""Ninja Bond (TProcessorNinjaRelationship) + F2P Tavern Bond Recruits (TProcessorTavern).

Strict F2P guarantees:
- __nwTavernRecruit enforces a HARD AS3 allowlist of verified 0-gold soul-only Bond warriors.
- __nwNinjaBondAddExp enforces 1 <= soulType <= 4 in AS3 bytecode (rejects TYPE_GOLDCOIN = 5!)
  and 1 <= batches <= 9999 (10-soul batches, NEVER raw soul counts!).
- Reserves Gold Souls for the nearest incomplete ninjagoals.status() hero (e.g. Six Paths Pain
  = 2,160 Gold Souls) AND high-value unowned Gold Bond recruits (Kisame 1,000, Konan 1,500)
  before ever spending surplus Gold Souls on Bond EXP.
- Wraps every recruit and EXP call in lv100.guard().
"""
import json
import os
import time

import lv100
import ninjagoals
import statehook
import ui

NAME = "ninjabond"
EVERY = 6 * 3600
STATE = os.path.join(lv100.HERE, "data", "ninjabond_state.json")

# (tavern_warrior_id, hero_id, name, soul_wallet_key, soul_cost, note)
RECRUIT_TARGETS = [
    (30150006, 11110005, "Aburame Shino", "blue_soul", 50, "Team 8 (+5,040 Van HP) + Ninja Team 1/5"),
    (30150028, 11110024, "Kisame Hoshigaki", "gold_soul", 1000, "Vermilion-South (+12,600 HP) + Akatsuki 1/5"),
    (30150046, 11110037, "Konan", "gold_soul", 1500, "White-Zero (+2,520 Sup Spd) + Akatsuki 2/5"),
    (30150004, 11110003, "Tenten", "blue_soul", 50, "Team 3"),
    (30150007, 11110006, "Rock Lee", "purple_soul", 200, "Team 3 + Ninja Team 2/5"),
    (30150002, 11110002, "Chouji", "blue_soul", 50, "Team 10"),
    (30150005, 11110004, "Ino", "blue_soul", 50, "Team 10"),
    (30150010, 11110009, "Shikamaru", "purple_soul", 200, "Team 10 + Ninja Team 3/5"),
]

# soul_type enum (CONST_NinjaRelationship): 1=Blue, 2=Purple, 3=Gold, 4=Red (NEVER 5=GoldCoin!)
SOUL_TYPES = [
    (1, "blue_soul", 100),
    (2, "purple_soul", 222),
    (3, "gold_soul", 650),
    (4, "orange_soul", 3500),
]

# Priority active bonds for surplus EXP dumping (Speed > Vanguard HP)
BOND_PRIORITY = [9, 6, 3, 4, 2]
MIN_MAX_HEROES_RANK = 40100022   # Shadow Fang: MaxHeroNum = 16


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _max_heroes(w):
    rank = (w or {}).get("rank") or 0
    extra = (w or {}).get("hero_add_times") or 0
    base = 16 if rank >= MIN_MAX_HEROES_RANK else 10
    return base + extra


def _ever_recruited(info):
    out = {h["hero"] for h in (statehook.roster() or [])}
    if info:
        out.update(info.get("heroes") or [])
    return out


def _pain_gold_reserve():
    try:
        ns = ninjagoals.status()
        if ns is None:
            return 2160
        for _g, parts, _ready in ns:
            if "gold_soul" in parts:
                return parts["gold_soul"][1]
        return 0
    except Exception:
        return 2160


def _reserves(owned_ever):
    """Souls to keep untouched before spending on Bond EXP or lower-priority recruits."""
    res = {"blue_soul": 0, "purple_soul": 0, "gold_soul": _pain_gold_reserve(), "orange_soul": 0}
    # Reserve Blue/Purple/Gold for high-value unowned Bond recruits (Shino, Kisame, Konan)
    for _wid, hid, _nm, key, cost, _note in RECRUIT_TARGETS[:3]:
        if hid not in owned_ever:
            res[key] += cost
    return res


def _recruit_candidates(w, owned_ever):
    """[(wid, hid, name, key, cost, note)] affordable without starving reserves or hero cap."""
    roster = statehook.roster() or []
    if not roster or len(roster) >= _max_heroes(w):
        return []
    # Base pain reserve for gold recruits (Kisame/Konan only after Pain 2,160 is protected!)
    pain_need = _pain_gold_reserve()
    out = []
    avail = {k: (w.get(k) or 0) for k in ("blue_soul", "purple_soul", "gold_soul", "orange_soul")}
    avail["gold_soul"] = max(0, avail["gold_soul"] - pain_need)
    for wid, hid, name, key, cost, note in RECRUIT_TARGETS:
        if hid in owned_ever:
            continue
        if avail.get(key, 0) >= cost:
            out.append((wid, hid, name, key, cost, note))
            avail[key] -= cost
            if len(roster) + len(out) >= _max_heroes(w):
                break
    return out


def _open_bond_info(bot):
    import direct
    t = time.time()
    rc = direct.call("__nwNinjaBondInfo")
    if rc == 0:
        r = statehook.wait_for("SC_NinjaRelation_Get_Hero_Ret", t, timeout=6)
        if r:
            return r, False
    if rc == 4 and direct.available("__nwOpenNinjaBond"):
        t = time.time()
        direct.call("__nwOpenNinjaBond", None, None)
        r = statehook.wait_for("SC_NinjaRelation_Get_Hero_Ret", t, timeout=12)
        if r:
            time.sleep(0.5)
            return r, True
    return statehook.latest("SC_NinjaRelation_Get_Hero_Ret"), False


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    w = statehook.wallet() or {}
    if not w:
        return False
    info = statehook.latest("SC_NinjaRelation_Get_Hero_Ret")
    owned = _ever_recruited(info)
    if direct.available("__nwTavernRecruit") and _recruit_candidates(w, owned):
        return True
    if not direct.available("__nwNinjaBondInfo"):
        return False
    if info is None:
        return time.time() - _state().get("info_tried", 0) > 3600
    if not direct.available("__nwNinjaBondAddExp"):
        return False
    active = [g for g in (info.get("groups") or []) if 1 <= (g.get("level") or 0) < 100]
    if not active:
        return False
    res = _reserves(owned)
    return any(((w.get(k) or 0) - res[k]) // 10 >= 1 for _st, k, _e in SOUL_TYPES)


def _recruit_one(bot, wid, name, key, cost, log):
    import direct
    from modules import janken
    before = lv100.money()
    t = time.time()
    rc = direct.call("__nwTavernRecruit", wid)
    if rc != 0:
        log.append(f"recruit {name}: not sent ({rc})")
        return False
    r = statehook.wait_for("SC_TavernRecruitRet", t, timeout=6)
    if r and r.get("error") == 49:
        if janken.open_bar(bot):
            time.sleep(1.0)
            t = time.time()
            rc_retry = direct.call("__nwTavernRecruit", wid)
            r = statehook.wait_for("SC_TavernRecruitRet", t, timeout=6) if rc_retry == 0 else None
            ui.to_town(bot)
    if lv100.guard(NAME, before, f"tavern recruit {name}"):
        log.append(f"STOP: gold/coupons fell recruiting {name}")
        return False
    if r and not r.get("error"):
        log.append(f"recruited {name} ({cost} {key.replace('_', ' ')}, hero {r.get('hero')})")
        return True
    log.append(f"recruit {name}: refused ({r})")
    return False


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    st = _state()
    log = []
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    opened = False
    try:
        w = statehook.wallet() or {}
        info = statehook.latest("SC_NinjaRelation_Get_Hero_Ret")
        owned = _ever_recruited(info)
        if direct.available("__nwTavernRecruit"):
            for wid, hid, name, key, cost, note in _recruit_candidates(w, owned):
                if _recruit_one(bot, wid, name, key, cost, log):
                    owned.add(hid)
                    time.sleep(0.6)
                    w = statehook.wallet() or w
                if lv100.stopped(NAME):
                    return "; ".join(log)

        if direct.available("__nwNinjaBondInfo"):
            st["info_tried"] = time.time()
            info, opened = _open_bond_info(bot)
            _save(st)
        if not info:
            return "; ".join(log or ["no Ninja Bond info yet"])

        active = [g for g in (info.get("groups") or []) if 1 <= (g.get("level") or 0) < 100]
        if active and direct.available("__nwNinjaBondAddExp") and not lv100.stopped(NAME):
            owned = _ever_recruited(info)
            res = _reserves(owned)
            w = statehook.wallet() or {}
            # Pick highest-priority active bond
            active.sort(key=lambda g: (BOND_PRIORITY.index(g["team_id"]) if g["team_id"] in BOND_PRIORITY else 99,
                                       g["level"]))
            target = active[0]
            tid = target["team_id"]
            for stype, key, _exp_per in SOUL_TYPES:
                have = w.get(key) or 0
                batches = min(9999, (have - res[key]) // 10)
                if batches < 1:
                    continue
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwNinjaBondAddExp", tid, stype, batches)
                if rc != 0:
                    log.append(f"bond {tid} {key}: not sent ({rc})")
                    continue
                r = statehook.wait_for("SC_NinjaRelation_Add_Exp_Ret", t, timeout=6)
                if lv100.guard(NAME, before, f"ninja bond exp {key}"):
                    log.append("STOP: gold/coupons fell on ninja bond exp")
                    break
                if r and not r.get("error"):
                    log.append(f"bond team {tid}: +{batches * 10} {key.replace('_', ' ')} -> Lv.{r.get('level')} (exp {r.get('exp')})")
                    w = statehook.wallet() or w
                else:
                    log.append(f"bond team {tid} {key}: refused ({r})")
    finally:
        closed_ok = False
        if opened and direct.available("__nwCloseNinjaBond"):
            crc = direct.call("__nwCloseNinjaBond", None)
            closed_ok = crc is True or (type(crc) is int and crc == 0)
        if opened and not closed_ok and not getattr(bot, "direct_only", False):
            ui.to_town(bot)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    if bp0 and bp1 and bp1 != bp0:
        log.append(f"BP {bp0:,}->{bp1:,} ({bp1 - bp0:+,})")
    if not log:
        n_act = sum(1 for g in (info.get("groups") or []) if (g.get("level") or 0) >= 1)
        return f"{n_act} active bond(s); no surplus souls above reserves"
    return "; ".join(log)
