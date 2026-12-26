"""Titles auto-equip (TProcessorHeros / TProcessorTitle, zero-UI, zero-gold).

Always equips the highest-BP non-expired title owned (data/titles.json from TTitleConfig).
Percentage combat multipliers (Damage%, Avoid Injury%, Punch%, Dodge%, Block%) vastly outweigh
flat stat titles at endgame BP, so timed Ninja Clash titles like Eye of the Red Lotus (+6% DMG,
+3% Punch, +6% Avoid, +10% Dodge) are equipped automatically while active, and the bot falls back
to the strongest permanent title (e.g. Shadow Secret Ninja +500/+2000 HP) immediately on expiry.
"""
import json
import os
import time

import lv100
import statehook

NAME = "titles"
EVERY = 10 * 60
DATA_PATH = os.path.join(lv100.HERE, "data", "titles.json")
STATE = os.path.join(lv100.HERE, "data", "titles_state.json")
_TITLES = None

# Percentage combat addTypes (< 1 values) vs flat stat addTypes (>= 1 values)
_PCT_WEIGHT = {
    28: 12_000_000.0,  # Damage rate
    29: 12_000_000.0,  # Avoid injury rate
    26: 11_000_000.0,  # Punch rate
    23: 10_000_000.0,  # Dodge rate
    25: 10_000_000.0,  # Block rate
    91: 8_000_000.0,   # Control success rate
    92: 8_000_000.0,   # Control resist rate
    209: 10_000_000.0, # HP % (if < 1)
    213: 8_000_000.0,  # Def % (if < 1)
    214: 8_000_000.0,  # Def % (if < 1)
}
_FLAT_WEIGHT = {
    11: 2.0,   # Speed
    16: 1.5,   # Physical Attack
    20: 1.5,   # Strategy Attack
    101: 0.5,  # Max HP
    209: 0.5,  # HP flat
    213: 1.0,  # Defense
    214: 1.0,  # Defense
}


def _db():
    global _TITLES
    if _TITLES is None:
        try:
            _TITLES = json.load(open(DATA_PATH, encoding="utf-8")).get("titles", {})
        except (OSError, ValueError):
            _TITLES = {}
    return _TITLES


def score(tid):
    meta = _db().get(str(tid))
    if not meta:
        return 0.0
    total = 0.0
    for add_type, val in meta.get("adds") or []:
        if not val:
            continue
        if abs(val) < 1.0:
            total += float(val) * _PCT_WEIGHT.get(add_type, 5_000_000.0)
        else:
            total += float(val) * _FLAT_WEIGHT.get(add_type, 1.0)
    return total


def title_name(tid):
    return (_db().get(str(tid)) or {}).get("name") or str(tid)


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day()}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _pick_best(titles, now):
    db = _db()
    valid = []
    for t in titles or []:
        tid = int(t.get("id") or 0)
        end = int(t.get("end") or 0)
        if tid <= 0:
            continue
        meta = db.get(str(tid))
        if meta and meta.get("title_type") not in (None, 1):
            continue
        if end > 0 and end <= now + 15:
            continue
        valid.append((score(tid), end == 0, tid))
    if not valid:
        return None
    valid.sort(reverse=True)
    return valid[0][2]


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if not (direct.available("__nwTitleLoad") and direct.available("__nwTitleEquip")):
        return False
    st = _state()
    now = time.time()
    if now < st.get("next", 0):
        return False
    # Re-check if never checked today, or current timed title expired, or a title add/del arrived
    if not st.get("checked_at"):
        return True
    if st.get("cur_end") and now >= st["cur_end"] - 10:
        return True
    for pkt in ("SC_Title_AddTitle_Ret", "SC_Title_DelTitle_Ret"):
        d = statehook.latest(pkt, since=st["checked_at"])
        if d:
            return True
    # Check cached list against our latest known equipped title (avoid stale list re-triggers!)
    lst = statehook.latest("SC_Title_LoadTitleList_Ret")
    if lst and not lst.get("error"):
        eq = statehook.latest("SC_Title_EquipTitle_Ret", since=lst["_t"])
        cur_now = int((eq or {}).get("cur") or st.get("cur") or lst.get("cur") or 0)
        best = _pick_best(lst.get("titles"), now)
        if best and best != cur_now:
            return True
    return False


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if not (direct.available("__nwTitleLoad") and direct.available("__nwTitleEquip")):
        return "title hooks unavailable"
    t = time.time()
    if not direct.ok(direct.call("__nwTitleLoad")):
        return "title load not sent"
    lst = statehook.wait_for("SC_Title_LoadTitleList_Ret", t, timeout=6)
    if not lst or lst.get("error"):
        return f"title load failed ({lst})"
    now = time.time()
    cur = int(lst.get("cur") or 0)
    titles = lst.get("titles") or []
    best = _pick_best(titles, now)
    st = _state()
    st["checked_at"] = now
    cur_end = next((int(x.get("end") or 0) for x in titles if int(x.get("id") or 0) == cur), 0)
    st["cur"] = cur
    st["cur_end"] = cur_end
    if not best or best == cur:
        _save(st)
        return f"keeping {title_name(cur)} ({cur}, score {score(cur):.0f}; {len(titles)} owned)"
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    before = lv100.money()
    te = time.time()
    rc = direct.call("__nwTitleEquip", best)
    r = statehook.wait_for("SC_Title_EquipTitle_Ret", te, timeout=6) if direct.ok(rc) else None
    if lv100.guard(NAME, before, f"equip title {best}"):
        _save(st)
        return "STOP: gold/coupons fell on title equip"
    if not r or r.get("error"):
        st["next"] = time.time() + 1800
        _save(st)
        return f"equip {title_name(best)} ({best}) refused ({r})"
    new_end = next((int(x.get("end") or 0) for x in titles if int(x.get("id") or 0) == best), 0)
    st["cur"] = best
    st["cur_end"] = new_end
    st.pop("next", None)
    _save(st)
    # Refresh list so SC_Title_LoadTitleList_Ret reflects the newly equipped title
    direct.call("__nwTitleLoad")
    time.sleep(0.8)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    bp_s = f" (BP {bp0:,} -> {bp1:,})" if bp0 and bp1 else ""
    return f"equipped {title_name(best)} ({best}, score {score(best):.0f}) over {title_name(cur)} ({cur}){bp_s}"
