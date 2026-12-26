"""Badges / Medals (TProcessorMedal): auto-equip, enchant (0->+8), and zero-UI safe refine (slots 1..4).

Exact byte-verified tables (01000000.bin TRuneEnchantValue, TRuneAdditional & TConfigValue 91900002/91900003):
- Enchant (14111340 Badge Enchant Talisman + dup +0 same-template medals):
  {0:(100,0), 1:(150,1), 2:(200,1), 3:(250,2), 4:(300,2), 5:(350,2), 6:(400,2), 7:(450,2)}
- Refine (14111341 Badge Refine Talisman): slots 1..4 cost [2, 3, 4, 5] per roll.
  op=1 roll, op=2 save/replace; discard is local (no packet). Strictly ranks TRuneAdditional
  and ONLY saves when a slot is empty or the new roll strictly beats the current score.
- Zero gold paths; strictly gated on bag counts + lv100.guard().
"""
import time

import lv100
import statehook
import ui

NAME = "badges"
EVERY = 4 * 3600
ENCHANT_MAT = 14111340
REFINE_MAT = 14111341
REFINE_COST = {1: 2, 2: 3, 3: 4, 4: 5}
MAX_REFINE_ROLLS_PER_RUN = 20
# Per-slot score caps based on score_refine_attr() maxes (stops rolling already-top-tier slots)
SLOT_CAP = {1: 140, 2: 40, 3: 110, 4: 50}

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

# Slot 3 repeating TypeEffect table (IDs 76..218)
_S3_EFFECTS = (16, 17, 20, 21, 22, 23, 26, 27, 28, 29, 34, 35, 36)
_S3_WEIGHT = {28: 10, 29: 9, 16: 8, 20: 8, 17: 6, 21: 6, 22: 5, 23: 5, 26: 4, 27: 4, 34: 3, 35: 0, 36: 0}
_S1_WEIGHT = {0: 8, 1: 7, 2: 8, 3: 7, 4: 6}  # Force, Agility, Chakra, Power, Speed
_S2_EFFECTS = tuple(list(range(39, 85)) + list(range(87, 97)))


def score_refine_attr(attr_id, slot=None):
    """Exact TRuneAdditional score (higher = better BP). Returns (slot, tier_score, attr_id) or (0, -1, 0)."""
    if not attr_id or attr_id <= 0:
        return (slot or 0, 0.0)
    if 1 <= attr_id <= 75:  # Slot 1: flat primary/Speed (15 tiers)
        tier = (attr_id - 1) // 5
        idx = (attr_id - 1) % 5
        return (1, (tier + 1) * 10 + _S1_WEIGHT.get(idx, 1))
    if 76 <= attr_id <= 218:  # Slot 3: % Combat stats (11 tiers, highest BP slot)
        tier = (attr_id - 76) // 13
        eff = _S3_EFFECTS[(attr_id - 76) % 13]
        if eff in (35, 36):  # stuck at 1% trap
            return (3, 1.0)
        return (3, (tier + 1) * 10 + _S3_WEIGHT.get(eff, 1))
    if 219 <= attr_id <= 386:  # Slot 2: CC/CritDmg (3 tiers)
        tier = (attr_id - 219) // 56
        eff = _S2_EFFECTS[(attr_id - 219) % 56]
        if eff in (57, 58):  # stuck at 1% trap
            return (2, 1.0)
        bonus = 15 if eff in (43, 44) else (12 if eff in (91, 92) else (8 if eff == 40 else 3))
        return (2, (tier + 1) * 10 + bonus)
    if 387 <= attr_id <= 466:  # Slot 4: Status immunities
        blk = (attr_id - 387) // 16
        # 1% trap offsets inside each 16-row block: Wind Escape (308/309) & Block S (314/315)
        off = (attr_id - 387) % 16
        if off in (6, 7, 12, 13):
            return (4, 1.0)
        return (4, (blk + 1) * 10 + (off % 6) * 2)
    return (slot or 0, 0.0)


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


def _medal_slot_attr(medal, slot):
    """Current TRuneAdditional attr_id for 1-based `slot`, 0 if genuinely empty, or None if attributes unknown."""
    attrs = medal.get("attributes")
    if attrs is None:
        return None  # fail-safe: NEVER assume empty when packet omitted attributes!
    for row in attrs:
        if isinstance(row, (list, tuple)) and row:
            aid = int(row[0] or 0)
        elif isinstance(row, dict):
            aid = int(row.get("id") or 0)
        else:
            continue
        if aid > 0 and score_refine_attr(aid)[0] == slot:
            return aid
    return 0


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    bag_m = _bag_medals()
    eq_m = _equipped_medals()
    if not bag_m and not eq_m:
        return False
    if bag_m and direct.available("__nwMount"):
        for h in statehook.team() or []:
            used = sum(1 for hh, _ in eq_m if hh["hero"] == h["hero"])
            if used < 3:
                return True
    have_enc = lv100.count(ENCHANT_MAT)
    if direct.available("__nwMedalUpgrade") and any(_can_enchant(m, bag_m, have_enc) for _h, m in eq_m):
        return True
    if eq_m and direct.available("__nwMedalRefine"):
        have_ref = lv100.count(REFINE_MAT)
        for _h, m in eq_m:
            if m.get("attributes") is None:
                continue
            for slot in (3, 1, 2, 4):
                if have_ref < REFINE_COST[slot]:
                    continue
                cur_id = _medal_slot_attr(m, slot)
                if cur_id is not None and score_refine_attr(cur_id)[1] < SLOT_CAP[slot]:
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


def _refine_medals(bot, eq_m, log):
    """Zero-UI safe Badge Refine: prioritize empty slots, then Slot 3 & Slot 1. Saves ONLY on strict improvement."""
    import direct
    if not eq_m or not direct.available("__nwMedalRefine"):
        return
    rolls = saved = 0
    # Highest-leverage slots first: Slot 3 (% combat), Slot 1 (flat primary/Speed), Slot 2, Slot 4
    slot_order = (3, 1, 2, 4)
    for h, m in eq_m:
        for slot in slot_order:
            cost = REFINE_COST[slot]
            while rolls < MAX_REFINE_ROLLS_PER_RUN and not lv100.stopped(NAME):
                if lv100.count(REFINE_MAT) < cost:
                    break
                cur_id = _medal_slot_attr(m, slot)
                if cur_id is None:
                    break  # fail-safe: attributes missing from snapshot, never overwrite blindly
                cur_score = score_refine_attr(cur_id, slot)[1]
                # Stop upgrading a slot once it's already high tier (saves talismans for weaker slots)
                if cur_id > 0 and cur_score >= SLOT_CAP.get(slot, 95):
                    break
                before = lv100.money()
                t = time.time()
                rc = direct.call("__nwMedalRefine", m["uid"][0], m["uid"][1], 1, slot)
                r = statehook.wait_for("SC_Rune_RefinedRet", t, timeout=5) if direct.ok(rc) else None
                if lv100.guard(NAME, before, f"badge refine roll s{slot}"):
                    log.append("STOP: gold/coupons fell refining badge")
                    return
                if not r or r.get("error"):
                    break
                rolls += 1
                new_id = r.get("attr_id") or 0
                new_slot, new_score = score_refine_attr(new_id, slot)
                if new_id > 0 and new_slot == slot and (cur_id == 0 or new_score > cur_score):
                    b2 = lv100.money()
                    t2 = time.time()
                    rc2 = direct.call("__nwMedalRefine", m["uid"][0], m["uid"][1], 2, slot)
                    r2 = statehook.wait_for("SC_Rune_RefinedRet", t2, timeout=5) if direct.ok(rc2) else None
                    if lv100.guard(NAME, b2, f"badge refine save s{slot}"):
                        log.append("STOP: gold/coupons fell saving badge refine")
                        return
                    if r2 and not r2.get("error"):
                        saved += 1
                        cur_id = new_id
                        # Update local snapshot (preserve sparse unordered format)
                        attrs = [row for row in (m.get("attributes") or [])
                                 if not (isinstance(row, (list, tuple)) and row and score_refine_attr(int(row[0] or 0))[0] == slot)]
                        attrs.append((new_id, 0, 0))
                        m = {**m, "attributes": attrs}
                time.sleep(0.2)
    if rolls:
        log.append(f"refined badges: {rolls} roll(s), {saved} upgrade(s) saved")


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
                    r = statehook.wait_for("SC_Heros_Mount", t, timeout=5) if direct.ok(rc) else None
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

        # 3. Safe zero-UI refine (saves ONLY on empty slot or strict score upgrade)
        _refine_medals(bot, eq_m, log)
    finally:
        if used_ui[0]:
            ui.to_town(bot)
    return "; ".join(log or ["no badge upgrades affordable"])
