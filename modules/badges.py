"""Badges / Medals (TProcessorMedal): auto-equip, enchant (0->+8), and refine (slots 1..4).

Exact byte-verified tables (01000000.bin TRuneEnchantValue & TConfigValue 91900002/91900003):
- Enchant (14111340 Badge Enchant Talisman + dup +0 same-template medals):
  {0:(100,0), 1:(150,1), 2:(200,1), 3:(250,2), 4:(300,2), 5:(350,2), 6:(400,2), 7:(450,2)}
  Zero gold path in TProcessorMedalUpgrade.
- Refine (14111341 Badge Refine Talisman): slots 1..4 cost [2, 3, 4, 5] per roll.
  op=1 roll, op=2 save/replace; discard is local (no packet).
- Strictly gated on bag counts + lv100.guard().
"""
import time

import lv100
import statehook
import ui

NAME = "badges"
EVERY = 4 * 3600
ENCHANT_MAT = 14111340
REFINE_MAT = 14111341

# cur_enchant -> (talismans_needed, dup_plus0_needed)
ENCHANT_COST = {
    0: (100, 0),
    1: (150, 1),
    2: (200, 1),
    3: (250, 2),
    4: (300, 2),
    5: (350, 2),
    6: (400, 2),
    7: (450, 2),
}


def _bag_medals():
    return [it for it in (statehook.bag() or {}).values()
            if it.get("category") == "medal" and not it.get("temporary")]


def _equipped_medals():
    out = []
    team = statehook.team() or []
    eq = statehook.equipment() or {}
    for h in team:
        for it in (eq.get(h["hero"]) or {}).get("items") or []:
            if it.get("kind") == "medal":
                out.append((h, it))
    return out


def _can_enchant(medal, bag_medals, have_enc):
    lv = medal.get("enchant") or 0
    if lv not in ENCHANT_COST:
        return False
    need_t, need_dup = ENCHANT_COST[lv]
    if have_enc < need_t:
        return False
    dups = [m for m in bag_medals if m.get("template") == medal.get("template")
            and (m.get("enchant") or 0) == 0 and tuple(m["uid"]) != tuple(medal["uid"])]
    return len(dups) >= need_dup


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    bag_m = _bag_medals()
    eq_m = _equipped_medals()
    if not bag_m and not eq_m:
        return False
    if bag_m and direct.available("__nwMount"):
        # Any empty medal slot on any formation ninja?
        for h in statehook.team() or []:
            used = sum(1 for hh, _ in eq_m if hh["hero"] == h["hero"])
            if used < 3:
                return True
    have_enc = lv100.count(ENCHANT_MAT)
    if direct.available("__nwMedalUpgrade") and any(_can_enchant(m, bag_m, have_enc) for _h, m in eq_m):
        return True
    return False


def _ensure_medal_window(bot, fn, *args, used_ui=None):
    import direct
    rc = direct.call(fn, *args)
    if rc == 4:
        if used_ui is not None:
            used_ui[0] = True
        if not ui.open_function(bot, "Badge"):
            return 4
        for _w in range(5):
            time.sleep(1.5)
            rc = direct.call(fn, *args)
            if rc != 4:
                break
    return rc


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    team = statehook.team() or []
    bag_m = _bag_medals()
    eq_m = _equipped_medals()
    if not bag_m and not eq_m:
        return "no badges owned yet"
    log = []
    used_ui = [False]
    try:
        # 1. Equip unequipped medals onto empty slots (carry-first)
        if bag_m and direct.available("__nwMount"):
            used_by = {h["hero"]: [m.get("slot") for hh, m in eq_m if hh["hero"] == h["hero"]] for h in team}
            for m in sorted(bag_m, key=lambda x: -(x.get("enchant") or 0)):
                for h in sorted(team, key=lambda x: x.get("row") or 0):
                    if len(used_by.get(h["hero"], [])) >= 3:
                        continue
                    before = lv100.money()
                    t = time.time()
                    rc = direct.call("__nwMount", None, h["hero"], m["uid"][0], m["uid"][1])
                    r = statehook.wait_for("SC_Heros_Mount", t, timeout=5) if (rc is True or (type(rc) is int and rc == 0)) else None
                    if lv100.guard(NAME, before, "badge mount"):
                        return "STOP: gold/coupons fell mounting badge"
                    if r and not r.get("error"):
                        log.append(f"mounted {m.get('name')} on {h.get('name')}")
                        used_by.setdefault(h["hero"], []).append(len(used_by.get(h["hero"], [])))
                        time.sleep(0.4)
                        break
            bag_m = _bag_medals()
            eq_m = _equipped_medals()

        # 2. Enchant equipped medals strictly gated on talismans + dup +0 medals
        if eq_m and direct.available("__nwMedalUpgrade"):
            for h, m in eq_m:
                while not lv100.stopped(NAME):
                    have_enc = lv100.count(ENCHANT_MAT)
                    if not _can_enchant(m, bag_m, have_enc):
                        break
                    lv0 = m.get("enchant") or 0
                    before = lv100.money()
                    t = time.time()
                    rc = _ensure_medal_window(bot, "__nwMedalUpgrade", m["uid"][0], m["uid"][1], used_ui=used_ui)
                    if rc != 0:
                        log.append(f"enchant {m.get('name')}: not sent ({rc})")
                        break
                    r = statehook.wait_for("SC_Rune_UpgradeRet", t, timeout=6)
                    if lv100.guard(NAME, before, "badge enchant"):
                        return "STOP: gold/coupons fell enchanting badge"
                    if not r or r.get("error"):
                        log.append(f"enchant {m.get('name')}: refused ({r})")
                        break
                    log.append(f"enchanted {h.get('name')} {m.get('name')} +{lv0} -> +{lv0 + 1}")
                    time.sleep(1.0)
                    bag_m = _bag_medals()
                    eq_m_now = dict(((hh["hero"], tuple(mm["uid"])), mm) for hh, mm in _equipped_medals())
                    m = eq_m_now.get((h["hero"], tuple(m["uid"])), {**m, "enchant": lv0 + 1})
    finally:
        if used_ui[0]:
            ui.to_town(bot)
    return "; ".join(log or ["no badge upgrades affordable"])
