"""Jinchuriki Awakening (Lv.100; Functions -> "Jinchuriki"; docs/lv100-functions.md section 2, mapped
live 10-25: shots/lv100-jinchuriki.png).

Three statues (Seal Gedo Statue, 10-Tailed Gedo Statue, The Divine Tree), each with one explore
button (its label says what it costs) and a "Bulk Explore" (always gold: never). The server's
S2C_Awaken_Get_Idolum_Info (sent when the window opens and after each explore) gives per statue
the free-explore timer and today's counts. Per statue, at most:
- the timer's free explore: timer run out (next_free <= now) and the label reads "Free Explore";
- Exploration Cards: label "Explore Card(n)" (free, one card each);
- Seal Gedo Statue only: SILVER_ROUNDS "Explore" rounds a day (round n costs 100,000 x (n + 1)
  silver; rounds 11+ and the other statues' "Explore" are gold: never).
Each press waits for S2C_Awaken_Search_Idolum_Info (error 0). Gold explores open a dialog that
doesn't name its cost, so any dialog after a press is cancelled and stops the module, and gold /
coupons / silver are checked after each press (lv100.guard: data/awaken_stopped).
Then, with the window open: Lv.1 syntheses from complete piece sets (_synthesize) and the
formation's awakening slots (_equip: best skill per role, docs/awaken-skills.md section 5).
Never: Bulk Explore, Redeem, decompose, upgrades with General materials, a "don't remind" box.
"""
import json
import os
import time

import lv100
import ocr
import statehook
import ui

NAME = "awaken"
EVERY = 60 * 60
STATE = os.path.join(lv100.HERE, "data", "awaken_state.json")
TITLE = (530, 8, 730, 42)                   # "Jinchuriki Awakening"
BUTTON_X = {1: 209, 2: 570, 3: 912}         # each statue's single-explore button
BUTTON_Y = 582
NAMES = {1: "Seal Gedo Statue", 2: "10-Tailed Gedo Statue", 3: "The Divine Tree"}
SILVER_ROUNDS = 10                          # rounds 1-10 are silver (200k ... 1.1M = 6.5M a day; 11+ gold:
                                            # never); 10-26: doubles the pieces (docs/awaken-skills.md)
SKILLS = os.path.join(lv100.HERE, "data", "awaken_skills.json")
_SKILLS_CACHE = None


def _skills_db():
    global _SKILLS_CACHE
    if _SKILLS_CACHE is None:
        with open(SKILLS, encoding="utf-8") as _f:
            _SKILLS_CACHE = json.load(_f)["skills"]
    return _SKILLS_CACHE


def _box(t):
    x = BUTTON_X[t]
    return (x - 80, BUTTON_Y - 16, x + 80, BUTTON_Y + 16)


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day()}
    return st


def _statues(since=None):
    """The statues' timers and counts, kept across reloads by state.py (10-26 a reload after the
    00:12 run left none in the tap and the module didn't come back for the 02:55 free explores)."""
    import state
    d = state.latest("S2C_Awaken_Get_Idolum_Info", since)
    return (d or {}).get("statues")


def _wants(statues, now):
    """Statue types with something free (or a cheap silver round) to press, from the server's data."""
    out = []
    for t, s in sorted((statues or {}).items()):
        if s["next_free"] <= now:
            out.append(t)
        elif t == 1 and s["singles"] < SILVER_ROUNDS and not _state().get("silver_off"):
            out.append(t)
    return out


def _has_upgrade():
    import direct
    import json
    import state
    if not direct.available("__nwAwakenSynth"):
        return False
    bag = state.latest("S2C_Awaken_Get_Bag_Info")
    if not bag:
        return False
    have = dict(bag.get("pieces") or [])
    slots = (state.latest("S2C_Awaken_Get_OnOff_Skill_Info") or {}).get("heroes") or {}
    team_ids = {h["hero"] for h in (statehook.team() or [])}
    worn = {sid for hero, pair in slots.items() if hero in team_ids for sid in pair if sid}
    worn_fams = {sid // 100 for sid in worn}
    with open(SKILLS, encoding="utf-8") as _f:
        skills = json.load(_f)["skills"]
    silver = (statehook.wallet() or {}).get("silver")
    for sid, sk in skills.items():
        needs = sk.get("needs") or []
        if not needs or not any(i >= 20000000 for i, _ in needs):
            continue
        if not all((skills.get(str(i), {}).get("quality", 0) >= 3 or i in worn or (i // 100) in worn_fams)
                   for i, _ in needs if i >= 20000000):
            continue
        if silver is not None and silver < (sk.get("silver") or 0) * 3:
            continue
        if all(have.get(i, 0) >= c for i, c in needs):
            return True
    return False


def _dust_plan(bag=None):
    """([(id, count, dust_each)], current_dust) for surplus Basic (q2) pieces/skills safe to decompose.
    Protects any Basic family where a formation ninja wears a < Lv.3 Basic skill."""
    import state
    if bag is None:
        bag = state.latest("S2C_Awaken_Get_Bag_Info")
    if not bag:
        return [], 0
    aw = json.load(open(SKILLS, encoding="utf-8"))
    skills, pieces = aw["skills"], aw["pieces"]
    slots = (state.latest("S2C_Awaken_Get_OnOff_Skill_Info") or {}).get("heroes") or {}
    team_ids = {h["hero"] for h in (statehook.team() or [])}
    if not slots or not team_ids:
        return [], 0
    protect_fams = set()
    for hero, pair in slots.items():
        if hero not in team_ids:
            continue
        for sid in pair:
            sk = skills.get(str(sid))
            if sk and sk.get("quality") == 2 and not sk.get("name", "").startswith("Lv.3"):
                protect_fams.add(sid // 100)
    # Map piece/skill id -> family id (from skills[sid].needs for pieces; sid//100 for skills)
    piece_fam = {}
    for sid_s, sk in skills.items():
        if sk.get("quality") != 2:
            continue
        for need_id, _c in sk.get("needs") or []:
            if need_id < 20000000:
                piece_fam[need_id] = int(sid_s) // 100
    have = dict(bag.get("pieces") or [])
    cur_dust = have.get(11000001, 0)
    cands = []
    for item_id, cnt in sorted(have.items()):
        if cnt <= 0 or item_id == 11000001:
            continue
        meta = pieces.get(str(item_id))
        if not meta or meta.get("quality") != 2:
            continue
        fam = (item_id // 100) if item_id >= 20000000 else piece_fam.get(item_id)
        if fam in protect_fams:
            continue
        cands.append((item_id, cnt, int(meta.get("dust") or 0)))
    return cands, cur_dust


def _has_dust_redeem():
    import direct
    if not (direct.available("__nwAwakenSynth") and direct.available("__nwAwakenExchange")):
        return False
    cands, cur_dust = _dust_plan()
    potential = cur_dust + sum(cnt * d for _i, cnt, d in cands)
    return potential >= 500


def _has_better_equip():
    import direct
    import state
    if not direct.available("__nwAwakenEquip"):
        return False
    slots = (state.latest("S2C_Awaken_Get_OnOff_Skill_Info") or {}).get("heroes") or {}
    bag = state.latest("S2C_Awaken_Get_Bag_Info")
    team = statehook.team() or []
    if not slots or not bag or not team:
        return False
    skills = _skills_db()
    have = {i: c for i, c in (bag.get("pieces") or []) if str(i) in skills and c > 0}
    if not have:
        return False
    guards = _guard_ids()
    for h in team:
        hero = h["hero"]
        for typ, idx in ((3, 0), (4, 1)):
            cur = slots.get(hero, (0, 0))[idx]
            cands = [i for i in have if skills[str(i)]["type"] == typ]
            best = max(cands, key=lambda i: _rank(hero, i, skills, guards), default=None)
            if best is not None and (not cur or _rank(hero, best, skills, guards) > _rank(hero, cur, skills, guards)):
                return True
    return False


def _decompose_and_redeem(log, done, ensure_ui=None):
    """Decompose surplus q2 Basic pieces/skills into dust, then redeem Divine Tree Card (500 dust)."""
    import direct
    if not (direct.available("__nwAwakenSynth") and direct.available("__nwAwakenExchange")):
        return
    t = time.time()
    direct.call("__nwAwakenBag")
    bag = statehook.wait_for("S2C_Awaken_Get_Bag_Info", t, timeout=5)
    if not bag:
        return
    cands, cur_dust = _dust_plan(bag)
    potential = cur_dust + sum(cnt * d for _i, cnt, d in cands)
    if potential < 500:
        return
    decomposed = 0
    # Fast 1-packet auto-decompose of all Basic (q2) pieces when NO Basic family is protected
    import state as _aw_state
    slots = (_aw_state.latest("S2C_Awaken_Get_OnOff_Skill_Info") or {}).get("heroes") or {}
    team_ids = {h["hero"] for h in (statehook.team() or [])}
    skills = _skills_db()
    has_protected_basic = any(
        (skills.get(str(sid)) or {}).get("quality") == 2 and not (skills.get(str(sid)) or {}).get("name", "").startswith("Lv.3")
        for hero, pair in slots.items() if hero in team_ids for sid in pair
    )
    if cands and not has_protected_basic and slots and team_ids and direct.available("__nwAwakenAutoDecompose"):
        before = lv100.money()
        ta = time.time()
        rc_a = direct.call("__nwAwakenAutoDecompose")
        ra = statehook.wait_for("S2C_Awaken_Auto_Fenjie", ta, timeout=6) if direct.ok(rc_a) else None
        if lv100.guard(NAME, before, "auto-decomposing Basic awaken items"):
            log.append("STOP: money moved on auto-decompose")
            return
        if ra and not ra.get("error"):
            gained = int(ra.get("dust") or 0)
            if gained > 0:
                decomposed += gained
                cur_dust += gained
            # Auto_Fenjie(1) disassembles Basic pieces (< 20000000); retain any Basic skill books for individual pass
            cands = [c for c in cands if c[0] >= 20000000]
    for item_id, cnt, dust_each in cands:
        while cnt > 0:
            batch = min(cnt, 99)
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwAwakenSynth", 1, item_id, batch, 0)
            if rc == 4 and ensure_ui and ensure_ui():
                t = time.time()
                rc = direct.call("__nwAwakenSynth", 1, item_id, batch, 0)
            r = statehook.wait_for("S2C_Awaken_Synthesis_Skill_Info", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, "decomposing Basic awaken item"):
                log.append("STOP: money moved on decompose")
                return
            if rc != 0 or not r or r.get("error"):
                log.append(f"decompose {item_id} x{batch} refused ({rc}, {r})")
                return
            decomposed += batch * dust_each
            cnt -= batch
            cur_dust += batch * dust_each
    if decomposed:
        done.append(f"decomposed Basic -> +{decomposed} dust")
    t = time.time()
    direct.call("__nwAwakenBag")
    bag2 = statehook.wait_for("S2C_Awaken_Get_Bag_Info", t, timeout=5)
    dust_now = dict((bag2 or {}).get("pieces") or []).get(11000001, cur_dust)
    while dust_now >= 500:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwAwakenExchange", 3)
        r = statehook.wait_for("S2C_Awaken_Exchange_Idolum_Info", t, timeout=6) if direct.ok(rc) else None
        if lv100.guard(NAME, before, "redeeming Divine Tree card"):
            log.append("STOP: money moved on Divine Tree card redeem")
            return
        if not direct.ok(rc) or not r or r.get("error"):
            log.append(f"Divine Tree card redeem refused ({rc}, {r})")
            break
        dust_now -= 500
        done.append("redeemed Divine Tree Card (500 dust)")


def ready(bot):
    if lv100.stopped(NAME):
        return False
    if _has_upgrade() or _has_dust_redeem() or _has_better_equip():
        return True
    st = _state()
    if time.time() < st.get("next", 0):
        return False
    statues = _statues()
    if statues is None:
        return not st.get("opened")          # once a day without data, to get it
    return bool(_wants(statues, time.time()))


def _open(bot):
    if not ui.open_function(bot, "Jinchuriki"):
        return False
    time.sleep(2)
    return lv100.title(bot.shot(), TITLE, "awakening")


def _label(img, t):
    """The statue's single-explore button text. A second, taller crop when the first reads nothing:
    from 12-15 the Seal Gedo Statue's "Free Explore" read '' in the button-sized crop (32 runs over
    3 days, no free explore pressed on it) and reads in a taller one."""
    for pad in (0, 6):
        x0, y0, x1, y1 = _box(t)
        text = " ".join(x for x, _ in ocr.groups(img, (x0, y0 - pad, x1, y1 + pad))).strip()
        if text:
            return text
    return ""


def _synthesize(log, done, ensure_ui=None):
    """Every Lv.1 skill the pieces in the awaken bag cover, made through the client's own synthesis
    (statehook nwAwakenSynth: [0][skill][count][0], pieces + SilverSynthesis x count, no gold field;
    the window open builds its panel), confirmed by S2C_Awaken_Synthesis_Skill_Info error 0;
    gold/coupons checked (lv100.guard). Upgrades (3 copies -> Lv.2) wait: the policy is one Lv.1 per
    slot first (docs/awaken-skills.md section 5); _equip() puts them on."""
    import json
    import direct
    if not direct.available("__nwAwakenSynth"):
        return
    t = time.time()
    direct.call("__nwAwakenBag")
    bag = statehook.wait_for("S2C_Awaken_Get_Bag_Info", t, timeout=5)
    if not bag:
        return
    have = dict(bag["pieces"])
    skills = json.load(open(SKILLS, encoding="utf-8"))["skills"]
    slots = _slots() or {}
    team_ids = {h["hero"] for h in (statehook.team() or [])}
    worn = {sid for hero, pair in slots.items() if hero in team_ids for sid in pair if sid}
    worn_families = {sid // 100 for sid in worn}
    for sid, sk in sorted(skills.items(), key=lambda kv: (-kv[1]["quality"], int(kv[0]))):
        needs = sk["needs"]
        if not needs:
            continue
        is_upgrade = any(i >= 20000000 for i, _ in needs)
        if is_upgrade:
            # Upgrade Middle/Advanced/Top (quality >= 3) freely, or Basic in a family currently worn.
            if not all((skills.get(str(i), {}).get("quality", 0) >= 3 or i in worn or (i // 100) in worn_families)
                       for i, _ in needs if i >= 20000000):
                continue
        elif sk["quality"] == 2 and sk["name"].startswith("Lv.1") and have.get(int(sid), 0) >= 3:
            continue                                      # don't burn silver making redundant Lv.1 Basics
        n = min(have.get(i, 0) // c for i, c in needs)
        if n < 1:
            continue
        before = lv100.money()
        if (before[2] or 0) < sk["silver"] * n * 3:
            log.append(f"{sk['name']}: silver too low")
            continue
        t = time.time()
        rc = direct.call("__nwAwakenSynth", 0, int(sid), n, 0)
        if rc == 4 and ensure_ui and ensure_ui():
            t = time.time()
            rc = direct.call("__nwAwakenSynth", 0, int(sid), n, 0)
        r = statehook.wait_for("S2C_Awaken_Synthesis_Skill_Info", t, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, "a skill synthesis"):
            log.append("STOP: money moved on a synthesis")
            return
        if rc != 0 or not r or r.get("error"):
            log.append(f"{sk['name']} x{n}: not made ({rc}, {r})")
            return
        for i, c in needs:
            have[i] = have.get(i, 0) - c * n
        have[int(sid)] = have.get(int(sid), 0) + n
        done.append(f"made {sk['name']} x{n}")


# Slot policy (docs/awaken-skills.md section 5): main character and tank/defending heroes want
# survival first, everyone else damage. Optional override via config plans.awaken_guard_hero_ids.
def _guard_ids():
    import config
    cfg = config.get("plans.awaken_guard_hero_ids")
    if cfg is not None:
        return {int(x) for x in cfg}
    info = statehook.latest("SC_Account_CharInfoNtf") or {}
    hlist = statehook._hero_list(info) if info.get("hero_list") else []
    profs = {h["hero"]: h.get("profession") for h in hlist}
    return {h["hero"] for h in (statehook.team() or [])
            if h.get("row") == 0 or profs.get(h["hero"]) == 2}


PREFER = {
    (4, False): ["Wrath", "Resolution", "Firm Will", "Firm Defense"],
    (4, True): ["Firm Will", "Firm Defense", "Wrath", "Resolution"],
    (3, False): ["Warpath", "HP Absorption", "Piercing Bone", "Challenge", "Beheading", "Hold Fast", "Tenacity"],
    (3, True): ["Hold Fast", "Tenacity", "Warpath", "Piercing Bone", "Challenge", "Beheading"],
}


def _rank(hero, skill, skills, guards=None):
    """(in_prefer, tier quality, level, family preference) of `skill` on `hero`: higher is better.
    Prioritizing in_prefer prevents 0-BP proc skills (e.g. Fury Reduction) from displacing stat skills."""
    s = skills.get(str(skill))
    if not s:
        return (0, 0, 0, 0)
    lv, _tier, family = s["name"].split(" ", 2)
    if guards is None:
        guards = _guard_ids()
    order = PREFER[s["type"], hero in guards]
    in_pref = 1 if family in order else 0
    return (in_pref, s["quality"], int(lv[3:]), -(order.index(family) if in_pref else len(order)))


def _slots():
    """{hero: (special, normal)} fresh from the server (the login's request), or None."""
    import direct
    t = time.time()
    if direct.call("__nwAwakenSkills") is None:
        return None
    r = statehook.wait_for("S2C_Awaken_Get_OnOff_Skill_Info", t, timeout=5)
    return r and r["heroes"]


def _skill_bag(skills):
    import direct
    t = time.time()
    direct.call("__nwAwakenBag")
    bag = statehook.wait_for("S2C_Awaken_Get_Bag_Info", t, timeout=5)
    return None if bag is None else {i: c for i, c in bag["pieces"] if str(i) in skills and c > 0}


def _switch(hero, skill, off, ensure_ui=None):
    """One equip (off=0) or take-off (off=1) through the panel's own click; the reply's error or None."""
    import direct
    t = time.time()
    rc = direct.call("__nwAwakenEquip", hero, skill, off)
    if rc == 4 and ensure_ui and ensure_ui():
        t = time.time()
        rc = direct.call("__nwAwakenEquip", hero, skill, off)
    if rc != 0:
        return f"nwAwakenEquip {rc}"
    r = statehook.wait_for("S2C_Awaken_OnOff_Skill_Info", t, timeout=6)
    if not r or r.get("error"):
        return (r or {}).get("error_text") or (f"error {r['error']}" if r else "no reply")
    time.sleep(0.8)
    return None


def _equip(log, done, ensure_ui=None):
    """Each formation ninja's two awakening slots (Type 3 special, Type 4 normal) get the best skill
    in the awaken bag for its role, when strictly better than the one worn (the old one is taken off
    first), through the panel's own clicks (statehook nwAwakenEquip), one at a time, each confirmed
    by the reply (error 0) and the server's slot table. The bag is re-read after each change, so
    whatever the server does with a taken-off copy is followed."""
    import direct
    if not direct.available("__nwAwakenEquip"):
        return
    skills = _skills_db()
    names = statehook.items()
    slots, have = _slots(), _skill_bag(skills)
    if slots is None or have is None:
        log.append("no awakening slot/bag data: nothing equipped")
        return
    guards = _guard_ids()
    for h in statehook.team() or []:
        hero = h["hero"]
        for typ, idx in ((3, 0), (4, 1)):
            cur = slots.get(hero, (0, 0))[idx]
            cands = [i for i in have if skills[str(i)]["type"] == typ]
            best = max(cands, key=lambda i: _rank(hero, i, skills, guards), default=None)
            if best is None or (cur and _rank(hero, best, skills, guards) <= _rank(hero, cur, skills, guards)):
                continue
            who = h.get("name") or names.get(hero, {}).get("name") or hero
            if cur:
                err = _switch(hero, cur, 1, ensure_ui=ensure_ui)
                if err:
                    log.append(f"{who}: taking off {skills.get(str(cur), {}).get('name', cur)} refused ({err}): stopped")
                    return
            err = _switch(hero, best, 0, ensure_ui=ensure_ui)
            if err:
                log.append(f"{who}: {skills[str(best)]['name']} refused ({err}): stopped")
                return
            slots, have = _slots(), _skill_bag(skills)
            if slots is None or have is None or slots.get(hero, (0, 0))[idx] != best:
                log.append(f"{who}: {skills[str(best)]['name']} not in the server's slot table afterwards: stopped")
                return
            done.append(f"{who} <- {skills[str(best)]['name']}"
                        + (f" (was {skills.get(str(cur), {}).get('name', cur)})" if cur else ""))


def strip(bot, hero, log):
    """Take both awakening skills off `hero` (error 1116 "Please remove the Jinchuriki Awakening
    skill" refuses a Name Hall advance or a reincarnation otherwise; docs/awaken-skills.md section
    3). Opens the Awakening window for the panel. True when the server's table shows both empty."""
    slots = _slots()
    if slots is None:
        return False
    if not any(slots.get(hero, (0, 0))):
        return True
    if not _open(bot):
        log.append("the Awakening window didn't open to take the skills off")
        return False
    for idx in (0, 1):
        cur = slots.get(hero, (0, 0))[idx]
        if cur:
            err = _switch(hero, cur, 1)
            if err:
                log.append(f"taking off awakening skill {cur} refused ({err})")
                return False
    slots = _slots() or {}
    ui.to_town(bot)
    return not any(slots.get(hero, (0, 0)))


def _run_direct(bot, st, log, done):
    """Run free, Exploration Card, and Seal Gedo silver explores via direct packet sender.
    Returns True if direct path handled the run (False to fall back to UI click flow)."""
    import direct
    if not (direct.available("__nwAwakenIdolumInfo") and direct.available("__nwAwakenExplore")):
        return False
    opened = False
    try:
        t0 = time.time()
        rc = direct.call("__nwAwakenIdolumInfo")
        if rc == 4:
            if not _open(bot):
                return False
            opened = True
            t0 = time.time()
            rc = direct.call("__nwAwakenIdolumInfo")
        if rc != 0:
            return False
        st["opened"] = True
        statues = (statehook.wait_for("S2C_Awaken_Get_Idolum_Info", t0, timeout=6) or {}).get("statues") or _statues()
        if not statues:
            log.append("no statue data from the server: nothing pressed")
            return True
        for t in sorted(statues):
            for _ in range(12):
                s = statues[t]
                now = time.time()
                if s["next_free"] <= now:
                    kind, tid, silver = "free", 10_000_000 + t * 1_000_000 + 300_000, 0
                elif s.get("redeemed", 0) > s.get("redeem_used", 0):
                    kind, tid, silver = "card", 10_000_000 + t * 1_000_000 + 400_000, 0
                elif t == 1 and s["singles"] < SILVER_ROUNDS and s["singles"] < 10 and not st.get("silver_off"):
                    kind, tid, silver = "silver", 11100001 + s["singles"], 100_000 * (s["singles"] + 2)
                else:
                    break
                before = lv100.money()
                if kind == "silver" and (before[2] or 0) < silver * 3:
                    log.append("silver too low for a silver round")
                    break
                tp = time.time()
                rc = direct.call("__nwAwakenExplore", tid)
                if rc == 4 and not opened:
                    if not _open(bot):
                        return False
                    opened = True
                    tp = time.time()
                    rc = direct.call("__nwAwakenExplore", tid)
                r = statehook.wait_for("S2C_Awaken_Search_Idolum_Info", tp, timeout=6) if rc == 0 else None
                problem = lv100.guard(NAME, before, f"a direct {kind} explore", silver_max=silver)
                if problem:
                    log.append("STOP: " + problem)
                    return True
                if rc != 0 or not r or r.get("error"):
                    log.append(f"{NAMES[t]}: direct {kind} explore refused ({rc}, {(r or {}).get('error_text') or r})")
                    if kind == "silver" and r and r.get("error"):
                        st["silver_off"] = True
                    break
                done.append(f"{NAMES[t]} {kind} ({len(r.get('found') or [])} found, direct)")
                fresh = (statehook.wait_for("S2C_Awaken_Get_Idolum_Info", tp, timeout=4) or {}).get("statues")
                if fresh:
                    statues = fresh
                else:
                    statues[t] = dict(s, singles=s["singles"] + (kind == "silver"),
                                      redeem_used=s.get("redeem_used", 0) + (kind == "card"),
                                      next_free=time.time() + 3600 if kind == "free" else s["next_free"])
                time.sleep(0.25)
        def _ensure_ui():
            nonlocal opened
            if not opened and _open(bot):
                opened = True
            return opened
        _synthesize(log, done, ensure_ui=_ensure_ui)
        _equip(log, done, ensure_ui=_ensure_ui)
        _decompose_and_redeem(log, done, ensure_ui=_ensure_ui)
        nf = [s["next_free"] for s in (statues or {}).values() if s["next_free"] > time.time()]
        st["next"] = (min([*nf, time.time() + 3600]) if _wants(statues, time.time()) else min(nf)) if nf else time.time() + 3600
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        return True
    finally:
        if opened:
            ui.to_town(bot)


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/awaken_stopped; delete it to resume)"
    st = _state()
    log, done = [], []
    if _run_direct(bot, st, log, done):
        return (f"{len(done)} explores: " + ", ".join(done) if done else "nothing to explore") + \
            ("; " + "; ".join(log) if log else "")
    t0 = time.time()
    if not _open(bot):
        ui.to_town(bot)
        return "the Jinchuriki Awakening window didn't open"
    st["opened"] = True
    statues = (statehook.wait_for("S2C_Awaken_Get_Idolum_Info", t0, timeout=6) or {}).get("statues")         or _statues()                    # the newest known (the window updates it after each explore)
    log, done = [], []
    if not statues:
        log.append("no statue data from the server: nothing pressed")
    for t in sorted(statues or {}):
        for _ in range(12):                                   # free, then cards, then silver rounds
            s = statues[t]
            for _ in range(4):                                # the "found" popup covers the buttons a while
                img = bot.shot()
                label = _label(img, t).lower().replace(" ", "")
                if "explore" in label or not lv100.title(img, TITLE, "awakening"):
                    break
                time.sleep(1)
            if not lv100.title(img, TITLE, "awakening"):
                log.append("the window closed")
                break
            # "in", not startswith: the icon left of the label OCRs as a stray letter ("efreeexplore",
            # 10-28 15:49-21:33: the server said free six runs running and nothing was pressed)
            if s["next_free"] <= time.time() and "freeexplore" in label:
                kind, silver = "free", 0
            elif "explorecard" in label:
                kind, silver = "card", 0
            elif (t == 1 and label.endswith("explore") and "free" not in label and "card" not in label
                  and "bulk" not in label and "gold" not in label and s["singles"] < SILVER_ROUNDS
                  and s["singles"] < 10 and not st.get("silver_off")):
                kind, silver = "silver", 100_000 * (s["singles"] + 2)
            else:
                if s["next_free"] <= time.time():
                    # the server says this statue's free explore is up but its button doesn't read
                    # "Free Explore" (10-26 04:44: statues 2 and 3 skipped): keep the evidence
                    img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-awaken-label{t}.png"))
                    log.append(f"{NAMES[t]}: free by the server, button reads {label!r} (screen saved)")
                elif t == 1 and s["singles"] < SILVER_ROUNDS and not st.get("silver_off"):
                    if st.get("silver_label_day") != st.get("day"):
                        img.save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-awaken-silver1.png"))
                        st["silver_label_day"] = st.get("day")
                    log.append(f"{NAMES[t]}: silver round skipped, button reads {label!r}")
                break
            before = lv100.money()
            if kind == "silver" and (before[2] or 0) < silver * 3:
                log.append("silver too low for a silver round")
                break
            tp = time.time()
            bot.g.click(BUTTON_X[t], BUTTON_Y)
            r = statehook.wait_for("S2C_Awaken_Search_Idolum_Info", tp, timeout=6)
            time.sleep(1)
            groups = lv100.dialog(bot.shot())
            if groups:
                lv100.cancel(bot, groups)
                bot.shot().save(os.path.join(lv100.HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-awaken-dialog.png"))
                with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"a dialog after {kind} explore on {NAMES[t]}")
                log.append(f"STOP: a dialog appeared after a {kind} explore on {NAMES[t]} (cancelled)")
                st["next"] = time.time() + 3600
                json.dump(st, open(STATE, "w", encoding="utf-8"))
                ui.to_town(bot)
                return "; ".join(log)
            problem = lv100.guard(NAME, before, f"a {kind} explore", silver_max=silver)
            if problem:
                log.append("STOP: " + problem)
                ui.to_town(bot)
                return "; ".join(log)
            if not r or r.get("error"):
                log.append(f"{NAMES[t]}: {kind} explore refused ({(r or {}).get('error_text') or r})")
                if kind == "silver" and r and r.get("error"):
                    st["silver_off"] = True                   # no silver rounds again today (real server error only)
                break
            done.append(f"{NAMES[t]} {kind} ({len(r.get('found') or [])} found)")
            fresh = (statehook.wait_for("S2C_Awaken_Get_Idolum_Info", tp, timeout=4) or {}).get("statues")
            if fresh:
                statues = fresh
            else:
                statues[t] = dict(s, singles=s["singles"] + (kind == "silver"),
                                  next_free=time.time() + 3600 if kind == "free" else s["next_free"])
            time.sleep(2.5)                                    # the "found" animation
    _synthesize(log, done)
    _equip(log, done)
    _decompose_and_redeem(log, done)
    # come back when the earliest timer runs out (always respect min(nf), capped at 1h when _wants)
    nf = [s["next_free"] for s in (statues or {}).values() if s["next_free"] > time.time()]
    if nf:
        st["next"] = min([*nf, time.time() + 3600]) if _wants(statues, time.time()) else min(nf)
    else:
        st["next"] = time.time() + 3600
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    ui.to_town(bot)
    return (f"{len(done)} explores: " + ", ".join(done) if done else "nothing to explore") + \
        ("; " + "; ".join(log) if log else "")
