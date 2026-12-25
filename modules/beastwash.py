"""Spiritual Beast silver-only stat wash (Santa Claus 100072 Main beast first).

Packet safety:
- __nwBeastWash HARDCODES mode = 0 (SILVER ONLY) in AS3 bytecode; gold modes 1..4 are unreachable.
- __nwBeastWashConfirm enforces save in (0, 1) in AS3 bytecode and direct.ALLOWED.
- Both return 4 until the Spiritual Beast window has loaded in this game load (replies call
  TongLingPractice.Updata()).
- Enforces SILVER_FLOOR (450M), daily cap (30; 50 burst while silver > 550M), 10 consecutive
  discard cap, and lv100.guard() after every wash/confirm.
"""
import json
import os
import time

import lv100
import statehook
import ui
from bot import server_day

NAME = "beastwash"
EVERY = 60 * 60
import config
SILVER_FLOOR = int(config.get("resources.beastwash_silver_floor", 100_000_000))
BURST_SILVER = 470_000_000
MAX_WASHES_DAILY = 30
BURST_WASHES_DAILY = 150
MAX_CONSEC_DISCARDS = 10

STATE = os.path.join(lv100.HERE, "data", "beastwash_state.json")
BEAST_DB = os.path.join(lv100.HERE, "data", "beast_levels.json")

# Per-ninja BP weights (docs/bp-plan.md): 11=Spd, 16=NAtk, 17=NDef, 20=SAtk, 21=SDef, 101=HP
ATTR_W = {11: 0.83, 17: 0.40, 21: 0.19, 20: 0.10, 16: 0.05, 101: 0.04}
# Stat rates for Rarity-6 Main beast (Santa Claus 100072: NAtk/SAtk 1.0, NDef/SDef 0.5, Spd 1.4, HP 5.3)
CAP_RATES = {16: 1.0, 20: 1.0, 17: 0.5, 21: 0.5, 11: 1.4, 101: 5.3}
SILVER_CAP_FRAC = 0.20       # TConfigValue FWashSaveVect[0] = 0.20 for mode=0 silver wash
CAP_DONE_FRAC = 0.92         # stop burning discards once all 6 stats >= 92% of 20% silver cap


def silver_caps(level, rarity=6):
    """Per-stat 20% silver-wash hard cap (Santa Claus Lv1 base=7050, +240/lv; Lv2=7290)."""
    base = 7050 + max(0, (level or 1) - 1) * 240 if rarity >= 6 else max(1000, int(180 * (level or 1)))
    return {k: int(base * r * SILVER_CAP_FRAC) for k, r in CAP_RATES.items()}


def _near_cap(cur_attrs, caps):
    cur = dict(cur_attrs or [])
    if not cur:
        return False
    return all(cur.get(k, 0) >= int(v * CAP_DONE_FRAC) for k, v in caps.items())


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "washes": 0, "saves": 0, "discards": 0, "silver_spent": 0,
              "consec_discards": 0, "bp_gain": 0}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _beast_info(template):
    try:
        return json.load(open(BEAST_DB, encoding="utf-8"))["beasts"].get(str(template)) or {}
    except (OSError, ValueError, KeyError):
        return {}


def _rarity(template):
    return int(_beast_info(template).get("rarity") or 0)


def wash_cost(level, rarity=6):
    """Exact client formula: int(100_000 * (Level / 5 + Rarity))."""
    return int(100_000 * (level / 5.0 + rarity))


def score_delta(cur_attrs, new_attrs, spd_cap=1973):
    """(weighted_score, d_spd, save_flag 0|1)."""
    cur = dict(cur_attrs or [])
    nxt = dict(new_attrs or [])
    score = sum(ATTR_W.get(k, 0.0) * (nxt.get(k, 0) - cur.get(k, 0)) for k in set(cur) | set(nxt))
    d_spd = nxt.get(11, 0) - cur.get(11, 0)
    spd_guard = int(0.70 * spd_cap)
    save = 1 if (score > 0 and (cur.get(11, 0) < spd_guard or d_spd >= -20)) else 0
    return score, d_spd, save


def _target_beast():
    """Highest-priority non-raising Rarity-6 deployed beast (pos 1..4, never Toad Kichi)."""
    from modules import beastraise
    beasts, _slots = beastraise._all_beasts()
    if not beasts:
        return None
    eligible = [b for b in sorted(beasts, key=lambda x: x.get("position") or 99)
                if b.get("position") in (1, 2, 3, 4) and b.get("template") not in (100001, 100003)
                and _rarity(b.get("template")) >= 6 and not b.get("raise_slot")]
    if not eligible:
        return None
    pend = next((b for b in eligible if _has_pending_wash(b)), None)
    if pend:
        return pend
    for b in eligible:
        caps = silver_caps(b.get("level") or 1, _rarity(b.get("template")))
        if not _near_cap(b.get("wash"), caps):
            return b
    return None


def _main_beast():
    return _target_beast()


def _daily_cap(silver):
    return BURST_WASHES_DAILY if silver > BURST_SILVER else MAX_WASHES_DAILY


def _has_pending_wash(b):
    """True only when washing attrs actually differ from current wash attrs (server leaves washing==wash after confirm=0)."""
    w = b.get("washing")
    if not w:
        return False
    return dict(w) != dict(b.get("wash") or [])


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not direct.available("__nwBeastWash") or not direct.available("__nwBeastWashConfirm"):
        return False
    b = _main_beast()
    if not b:
        return False
    if b.get("raise_slot"):
        return False
    if _has_pending_wash(b):
        return True
    caps = silver_caps(b.get("level") or 1, _rarity(b.get("template")))
    if _near_cap(b.get("wash"), caps):
        return False
    st = _state()
    if st.get("consec_discards", 0) >= MAX_CONSEC_DISCARDS:
        return False
    silver = (statehook.wallet() or {}).get("silver") or 0
    cost = wash_cost(b.get("level") or 1, _rarity(b.get("template")))
    return st.get("washes", 0) < _daily_cap(silver) and silver - cost >= SILVER_FLOOR


def _ensure_loaded(bot, fn, *args, used_ui=None):
    """Call `fn(*args)`; if it returns 4 (Spiritual Beast SWF unloaded), open window once and retry."""
    import direct
    rc = direct.call(fn, *args)
    if rc == 4:
        if used_ui is not None:
            used_ui[0] = True
        if not ui.to_town(bot):
            return 4
        pos = ui.find_icon(bot.shot(), "spiritual_beast")
        if not pos:
            return 4
        bot.g.click(*pos)
        end = time.time() + 12
        while ui.in_town(bot.shot()):
            if time.time() > end:
                return 4
            time.sleep(0.5)
        for _w in range(5):
            time.sleep(1.5)
            rc = direct.call(fn, *args)
            if rc != 4:
                break
    return rc


def _confirm(bot, uid, save, log, used_ui=None):
    before = lv100.money()
    t = time.time()
    rc = _ensure_loaded(bot, "__nwBeastWashConfirm", uid[0], uid[1], int(save), used_ui=used_ui)
    if rc != 0:
        log.append(f"confirm({save}) not sent ({rc})")
        return False
    r = statehook.wait_for("SC_WashBeastConfirm_Ret", t, timeout=6)
    if lv100.guard(NAME, before, "beast wash confirm"):
        log.append("STOP: gold/coupons fell on beast wash confirm")
        return False
    if not r or r.get("error"):
        log.append(f"confirm({save}) refused ({r})")
        return False
    return True


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if not direct.available("__nwBeastWash") or not direct.available("__nwBeastWashConfirm"):
        return "beast wash senders not in this game load"
    b = _main_beast()
    if not b:
        return "no Main spiritual beast found"
    st = _state()
    uid = tuple(b["uid"])
    rarity = _rarity(b.get("template"))
    cost = wash_cost(b.get("level") or 1, rarity)
    caps = silver_caps(b.get("level") or 1, rarity)
    cur = list(b.get("wash") or [])
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    log = []
    did_save = did_discard = spent = 0
    used_ui = [False]
    try:
        if _has_pending_wash(b):
            sc, d_spd, save = score_delta(cur, b["washing"], caps[11])
            if _confirm(bot, uid, save, log, used_ui=used_ui):
                if save:
                    cur = list(b["washing"])
                    did_save += 1
                    st["saves"] = st.get("saves", 0) + 1
                    st["consec_discards"] = 0
                else:
                    did_discard += 1
                    st["discards"] = st.get("discards", 0) + 1
                log.append(f"pending wash {'saved' if save else 'discarded'} (score={sc:+.1f}, dSpd={d_spd:+d})")
            else:
                return "; ".join(log)
        if b.get("raise_slot"):
            rem = (b.get("raise_until") or 0) - time.time()
            msg = (f"{_beast_info(b.get('template')).get('name') or 'Main beast'} is raising ({max(1, int(rem / 60))} min left)"
                   if rem > 0 else
                   f"{_beast_info(b.get('template')).get('name') or 'Main beast'} raise finished (unclaimed in slot {b.get('raise_slot')})")
            return "; ".join([msg, *log]) if log else msg

        while not lv100.stopped(NAME):
            if _near_cap(cur, caps):
                log.append("reached >=92% of 20% silver cap across all 6 stats")
                break
            silver = (statehook.wallet() or {}).get("silver") or 0
            if st.get("washes", 0) >= _daily_cap(silver):
                log.append(f"daily cap {st['washes']}/{_daily_cap(silver)}")
                break
            if st.get("consec_discards", 0) >= MAX_CONSEC_DISCARDS:
                log.append(f"stopped after {MAX_CONSEC_DISCARDS} consecutive discards")
                break
            if silver - cost < SILVER_FLOOR:
                log.append(f"silver floor hit ({silver:,} - {cost:,} < {SILVER_FLOOR:,})")
                break
            before = lv100.money()
            t = time.time()
            rc = _ensure_loaded(bot, "__nwBeastWash", uid[0], uid[1], used_ui=used_ui)
            if rc != 0:
                log.append(f"wash not sent ({rc})")
                break
            r = statehook.wait_for("SC_WashBeast_Ret", t, timeout=6)
            if lv100.guard(NAME, before, "beast wash"):
                log.append("STOP: gold/coupons moved on beast wash")
                break
            if not r or r.get("error"):
                log.append(f"wash refused ({r})")
                break
            st["washes"] = st.get("washes", 0) + 1
            st["silver_spent"] = st.get("silver_spent", 0) + cost
            spent += cost
            attrs = r.get("attrs") or []
            sc, d_spd, save = score_delta(cur, attrs, caps[11])
            if not _confirm(bot, uid, save, log, used_ui=used_ui):
                break
            if save:
                cur = attrs
                did_save += 1
                st["saves"] = st.get("saves", 0) + 1
                st["consec_discards"] = 0
            else:
                did_discard += 1
                st["discards"] = st.get("discards", 0) + 1
                st["consec_discards"] = st.get("consec_discards", 0) + 1
            time.sleep(0.25)
    finally:
        if used_ui[0]:
            ui.to_town(bot)
        t_end = time.time()
        if direct.available("__nwBeastLoad"):
            direct.call("__nwBeastLoad")
            statehook.wait_for("SC_TongLingAnimal_Back", t_end, timeout=3.0)
        bp1 = (statehook.wait_for("SC_Account_UserFightVauleRet", t_end, timeout=2.0)
               or statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
        if bp0 and bp1 and bp1 != bp0:
            st["bp_gain"] = st.get("bp_gain", 0) + (bp1 - bp0)
        _save(st)
    if bp0 and bp1 and spent:
        ratio = (bp1 - bp0) / (spent / 1_000_000.0)
        bp_msg = f"BP {bp0:,}->{bp1:,} ({bp1 - bp0:+,}, {ratio:+.1f} BP/M)"
    elif bp0 and bp1:
        bp_msg = f"BP {bp0:,}->{bp1:,}"
    else:
        bp_msg = ""
    bname = _beast_info(b.get("template")).get("name") or f"beast {b.get('template')}"
    head = f"{bname}/pos{b.get('position')} Lv{b.get('level')} wash: {did_save} saved, {did_discard} discarded, {spent:,} silver"
    return "; ".join(x for x in (head, bp_msg, *log) if x)
