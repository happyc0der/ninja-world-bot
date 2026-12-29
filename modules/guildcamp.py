"""Guild Camp (Guild -> Barracks -> Guild Camp): team-wide attribute buffs bought with feats,
and Guild Camp / Main Guild upgrade bought with Guild Assets (OrgMoney).

Keshav 2026-12-19: automated Assets-only Guild Camp Upgrade and Feats-only Guild Tech learning
via direct senders (__nwOrgUpgrade type 1, __nwOrgTech types 1..5), with strict gold/coupon/silver
guards (any movement stops the module: data/guildcamp_stopped). Silver donation remains daily
(up to today's allowance from TOrganizationDevotion).
"""
import json
import os
import time

import lv100
import statehook
import ui
import vision

NAME = "guildcamp"
EVERY = 60 * 60

CARDS = {"attack": (425, 240), "physical_defense": (620, 240), "strategy_defense": (425, 326),
         "hp": (620, 326), "speed": (425, 412)}
TECH_NAMES = {1: "Atk", 2: "PDef", 3: "SDef", 4: "HP", 5: "Spd"}
TECH_ORDER = (1, 5, 4, 2, 3)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIL = os.path.join(HERE, "logs", "guildcamp")
COSTS = os.path.join(HERE, "data", "guild_camp_costs.json")
STOP = os.path.join(HERE, "data", "guildcamp_stopped")


DONATE_BTN_INFO = (368, 338)             # Info panel "Donate"
SILVER_BOX = (600, 323)                  # Donate dialog: silver amount, in K
SILVER_DONATE = (721, 323)               # the silver "Donate" (the gold one at y 386 is never pressed)
DONATE_LEFT = (500, 343, 760, 365)       # "Today you can still donate Silver:N"
DONATE_CLOSE = (767, 218)
LEVEL_BOX = (250, 196, 345, 216)         # Info "Level 4"
ENTER_BOX = (420, 325, 535, 370)         # Barracks -> Guild Camp "Enter" (strictly left of Upgrade)


def _type_number(bot, x, y, value):
    g = bot.g
    g.click(x, y)
    time.sleep(0.3)
    for key, code, vk in (("End", "End", 35),) + (("Backspace", "Backspace", 8),) * 12:
        g.s.send("Input.dispatchKeyEvent", type="rawKeyDown", key=key, code=code,
                 windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
        g.s.send("Input.dispatchKeyEvent", type="keyUp", key=key, code=code,
                 windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
    g.type_text(str(value))
    time.sleep(0.4)


CAPS = os.path.join(HERE, "data", "guild_donate_caps.json")


def silver_left():
    """Today's silver donation left by the server: the TOrganizationDevotion cap for our level
    (data/guild_donate_caps.json; Lv.101 5,095,000) less counter 15 of SC_Counter_CounterRet (silver
    donated today, sent at login and after a donation); None without both since today's reset."""
    import json
    import state
    import statehook
    day = statehook.day_start()
    seen = [d["counters"][15] for _t, _n, d, _p in statehook.messages(day, {"SC_Counter_CounterRet"}) or []
            if d and 15 in (d.get("counters") or {})]
    if not seen:
        d = state.latest("SC_Counter_CounterRet", since=day)
        seen = [d["counters"][15]] if d and 15 in (d.get("counters") or {}) else []
    lv = (statehook.wallet() or {}).get("level")
    try:
        cap = json.load(open(CAPS, encoding="utf-8"))["caps"].get(str(lv))
    except (OSError, ValueError):
        cap = None
    return None if not seen or cap is None else max(0, cap - seen[-1])


def donate_silver(bot, log):
    """Donate today's allowance of SILVER (1000 silver = 10 feats = 10 guild assets): it
    levels the guild (Treasure Tree unlocks at Lv5) and buys Guild Camp feats. With the server's
    numbers (silver_left) the dialog isn't opened once less than 1K is left."""
    import re
    import ocr
    srv = silver_left()
    if srv is not None and srv < 1000:
        log.append(f"silver donation done today (server: {srv:,} left)")
        return
    bot.g.click(*DONATE_BTN_INFO)
    time.sleep(2)
    img = bot.shot()
    if "donate" not in ocr.read(img, (560, 190, 700, 215)).lower():
        log.append("donate dialog not found")
        return
    # all of today's allowance (Keshav 10-25: "donate all the guild silver daily"): one donation left
    # 42,040 of it on 10-25 and 24,990 on 10-24, so donate again until under 1K is left
    total = 0
    for _ in range(4):
        # the server's allowance first: the dialog's "3,456,000" OCRs as "34560C", so every day a few
        # small donations were made and ~3.4M of the allowance was left (10-25..28)
        left = silver_left()
        if left is None:
            m = re.search(r"Silver\s*:?\s*([\d,]+)", ocr.read(bot.shot(), DONATE_LEFT))
            left = int(m.group(1).replace(",", "")) if m else 0
        if left < 1000:
            break
        k = left // 1000
        _type_number(bot, *SILVER_BOX, k)
        t = time.time()
        bot.g.click(*SILVER_DONATE)              # silver only; the daily cap bounds the amount
        if statehook.wait_for("SC_Organization_DonateRet", t, timeout=5) is None:
            log.append(f"no reply to a {k}K donation")
            break
        statehook.wait_for("SC_Counter_CounterRet", t, timeout=3)   # counter 15 moves
        total += k
    after = silver_left()
    after = f"{after:,} left (server)" if after is not None else ocr.read(bot.shot(), DONATE_LEFT).strip()
    log.append(f"donated {total:,}K silver ({after})" if total else "silver donation already used today")
    bot.g.click(*DONATE_CLOSE)
    time.sleep(1)


def _costs():
    try:
        with open(COSTS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"upgrade": {}, "tech": {}}


def _upgrade_cost(cur_level):
    """Assets (OrgMoney) required to upgrade guild from cur_level -> cur_level + 1
    (TUIOrgActivityUpgrade.UpdateUI reads row for target level cur_level + 1)."""
    return _costs().get("upgrade", {}).get(str(cur_level + 1))


def _tech_cost(next_level, skill_type):
    """Feats (OrgExploit) required to learn skill_type at next_level
    (TTechnologyItem.GetSkillConsume reads row for level + 1)."""
    return _costs().get("tech", {}).get(str(next_level), {}).get(str(skill_type))


BUILDING_NAMES = {1: "Main", 2: "Defense", 3: "Beast", 4: "Conquest"}


def _guild_info():
    import state
    return statehook.latest("SC_Organization_GetGulidInfoRet") or state.latest("SC_Organization_GetGulidInfoRet") or {}


REFUSED = os.path.join(HERE, "data", "guildcamp_buildings_refused.json")


def _buildings_refused():
    try:
        with open(REFUSED, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _building_refused_blocks(refused, bt, blv, funds):
    """True when building bt at blv was recently refused for insufficient guild assets and
    funds haven't grown meaningfully (+max(250K, 15%)) since."""
    entry = refused.get(f"{bt}:{blv}")
    if entry is None:
        return False
    if isinstance(entry, dict):
        rf = int(entry.get("funds") or 0)
        ts = float(entry.get("ts") or 0)
    else:
        rf, ts = int(entry or 0), 0.0
    need_jump = max(250_000, int(rf * 0.15))
    if funds < rf + need_jump:
        return True
    if ts and time.time() - ts < 2 * 3600:
        return True
    return False


def _note_building_refused(bt, blv, funds):
    d = _buildings_refused()
    d[f"{bt}:{blv}"] = {"funds": int(funds or 0), "ts": time.time()}
    with open(REFUSED, "w", encoding="utf-8") as f:
        json.dump(d, f)


def _silver_reserve(g=None):
    """Minimum Silver to keep before donating to Guild: 15M when all camp buffs are maxed at
    guild level & formation gear isn't fortify-capped (so fortify/beastraise/dailytask/wings
    never starve), else 5M (still above 1 fortify press)."""
    import config
    high = int(config.get("resources.guildcamp_silver_reserve", 15_000_000))
    low = int(config.get("resources.guildcamp_silver_reserve_low", 5_000_000))
    g = g if g is not None else _guild_info()
    try:
        from modules import fortify
        need_fortify = fortify._all_capped() is not True
    except Exception:
        need_fortify = True
    if need_fortify and not _can_learn_tech(g) and (g.get("exploit") or 0) >= 500_000:
        return high
    return low


def _camp_levels():
    import state
    d = statehook.latest("SC_Organization_GetCampRet") or state.latest("SC_Organization_GetCampRet") or {}
    return dict(d.get("camps") or {})


def _can_upgrade_guild(g):
    glv = g.get("level")
    funds = g.get("funds")
    if not glv or funds is None:
        return False
    if not ((g.get("power") or 0) >= 2 or g.get("members") == 1):
        return False
    need = _upgrade_cost(glv)
    return bool(need) and funds >= need


def _can_learn_tech(g):
    glv = g.get("level")
    exploit = g.get("exploit")
    if not glv or exploit is None:
        return False
    levels = {b["type"]: b.get("level", 0) for b in (g.get("bonuses") or [])}
    for t in TECH_ORDER:
        lv = levels.get(t, 0)
        if lv < glv:
            need = _tech_cost(lv + 1, t)
            if need is not None and exploit >= need:
                return True
    return False


def _guard_silver(s0, what):
    s1 = (statehook.wallet() or {}).get("silver")
    if s0 is not None and s1 is not None and s1 < s0:
        import notify
        msg = f"silver dropped during {what} ({s0:,} -> {s1:,})"
        open(STOP, "w").write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
        notify.send("Ninja World bot", msg + ": guildcamp stopped.", key="guildcamp-silver", every=0)
        return msg
    return None


def ready(bot):
    g = _guild_info()
    left = silver_left()
    avail = (statehook.wallet() or {}).get("silver") or 0
    reserve = _silver_reserve(g)
    if left is None or (left >= 1000 and avail >= reserve + 1000):
        return True
    if lv100.stopped(NAME):
        return False
    if _can_upgrade_guild(g) or _can_learn_tech(g):
        return True
    camps = _camp_levels()
    glv = g.get("level") or 0
    funds = g.get("funds") or 0
    if glv and ((g.get("power") or 0) >= 2 or g.get("members") == 1):
        refused = _buildings_refused()
        for bt in (2, 4):
            blv = camps.get(bt)
            if blv and blv < glv and not _building_refused_blocks(refused, bt, blv, funds):
                return True
    return False


def _upgrade_and_learn(head):
    import direct
    g = _guild_info()
    glv = g.get("level") or 0
    funds = g.get("funds")
    exploit = g.get("exploit")
    bonuses = g.get("bonuses") or []
    upgraded = 0
    if direct.available("__nwOrgUpgrade") and glv and funds is not None and ((g.get("power") or 0) >= 2 or g.get("members") == 1):
        for _ in range(10):
            need = _upgrade_cost(glv)
            if not need or funds < need:
                break
            before = lv100.money()
            s0 = (statehook.wallet() or {}).get("silver")
            t0 = time.time()
            rc = direct.call("__nwOrgUpgrade", 1)
            if rc != 0:
                head.append(f"upgrade not sent ({rc})")
                break
            r = statehook.wait_for("SC_Organization_UpGradeRet", t0, timeout=6)
            time.sleep(0.6)
            if lv100.guard(NAME, before, "guild camp upgrade"):
                head.append("STOP: money moved on guild camp upgrade")
                return glv, True
            bad = _guard_silver(s0, "guild camp upgrade")
            if bad:
                head.append("STOP: " + bad)
                return glv, True
            if not r or r.get("error"):
                head.append(f"upgrade refused ({(r or {}).get('error_text') or r or 'no reply'})")
                break
            glv = r["level"]
            funds = r["funds"]
            upgraded += 1
        if upgraded:
            head.append(f"upgraded +{upgraded} -> Lv {glv} (assets {funds:,})")
        camps = _camp_levels()
        refused = _buildings_refused()
        b_ups = []
        for bt in (2, 4):
            blv = camps.get(bt)
            if not blv:
                continue
            for _ in range(25):
                if blv >= glv or _building_refused_blocks(refused, bt, blv, funds):
                    break
                before = lv100.money()
                s0 = (statehook.wallet() or {}).get("silver")
                t0 = time.time()
                rc = direct.call("__nwOrgUpgrade", bt)
                if rc != 0:
                    head.append(f"building {BUILDING_NAMES[bt]} not sent ({rc})")
                    break
                r = statehook.wait_for("SC_Organization_UpGradeRet", t0, timeout=6)
                time.sleep(0.5)
                if lv100.guard(NAME, before, f"guild building {BUILDING_NAMES[bt]} upgrade"):
                    head.append("STOP: money moved on guild building upgrade")
                    return glv, True
                bad = _guard_silver(s0, f"guild building {BUILDING_NAMES[bt]} upgrade")
                if bad:
                    head.append("STOP: " + bad)
                    return glv, True
                if not r or r.get("error") or r.get("type") != bt:
                    if r and r.get("error"):
                        _note_building_refused(bt, blv, funds)
                        refused[f"{bt}:{blv}"] = {"funds": int(funds or 0), "ts": time.time()}
                    head.append(f"building {BUILDING_NAMES[bt]} refused ({(r or {}).get('error_text') or r or 'no reply'})")
                    break
                blv = r["level"]
                funds = r["funds"]
                b_ups.append(f"{BUILDING_NAMES[bt]}->{blv}")
        if b_ups:
            head.append(f"buildings {', '.join(b_ups[:8])}{'...' if len(b_ups) > 8 else ''} (assets {funds:,})")
    learned = []
    if direct.available("__nwOrgTech") and glv and exploit is not None:
        levels = {t: 0 for t in TECH_ORDER}
        for b in bonuses:
            if b.get("type") in levels:
                levels[b["type"]] = b.get("level", 0)
        for _ in range(35):
            cand = None
            for t in sorted(TECH_ORDER, key=lambda k: (levels[k], TECH_ORDER.index(k))):
                lv = levels[t]
                if lv >= glv:
                    continue
                need = _tech_cost(lv + 1, t)
                if need is not None and exploit >= need:
                    cand = (t, lv + 1, need)
                    break
            if not cand:
                break
            t, next_lv, _need = cand
            before = lv100.money()
            s0 = (statehook.wallet() or {}).get("silver")
            t0 = time.time()
            rc = direct.call("__nwOrgTech", t)
            if rc != 0:
                head.append(f"tech {TECH_NAMES[t]} not sent ({rc})")
                break
            r = statehook.wait_for("SC_Organization_UpGradeGuildTechRet", t0, timeout=6)
            time.sleep(0.4)
            if lv100.guard(NAME, before, "guild tech learn"):
                head.append("STOP: money moved on guild tech learn")
                return glv, True
            bad = _guard_silver(s0, "guild tech learn")
            if bad:
                head.append("STOP: " + bad)
                return glv, True
            if not r or r.get("error"):
                head.append(f"tech {TECH_NAMES[t]} refused ({(r or {}).get('error_text') or r or 'no reply'})")
                break
            levels[t] = r["level"]
            exploit = r["exploit"]
            learned.append(f"{TECH_NAMES[t]}->{r['level']}")
        if learned:
            head.append(f"learned {len(learned)} tech ({', '.join(learned[:8])}{'...' if len(learned) > 8 else ''}; feats {exploit:,})")
    return glv, False


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _donate_silver_direct(log):
    import direct
    srv = silver_left()
    if srv is not None and srv < 1000:
        log.append(f"silver donation done today (server: {srv:,} left)")
        return False
    reserve = _silver_reserve()
    total = 0
    for _ in range(4):
        left = silver_left()
        if left is None or left < 1000:
            break
        avail = (statehook.wallet() or {}).get("silver") or 0
        spare = avail - reserve
        if spare < 1000:
            log.append(f"silver donation skipped: holding {reserve // 1_000_000}M reserve (silver {avail:,}, {left:,} cap left)")
            break
        k = min(left // 1000, spare // 1000, 50000)
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwOrgDonateSilver", k)
        if rc == 3:
            log.append(f"silver donation stopped: insufficient silver for {k:,}K")
            break
        if not _ok(rc):
            log.append(f"silver donation not sent ({rc})")
            break
        r = statehook.wait_for("SC_Organization_DonateRet", t, timeout=5)
        if lv100.guard(NAME, before, "guild silver donate"):
            log.append("STOP: gold/coupons fell on guild silver donate")
            return True
        if not r or r.get("error"):
            log.append(f"silver donation refused/no reply ({r})")
            break
        total += k
        deadline = time.time() + 3.0
        got_c15 = False
        while time.time() < deadline:
            if any(d and 15 in (d.get("counters") or {}) for _t, _n, d, _p in statehook.messages(t, {"SC_Counter_CounterRet"}) or []):
                got_c15 = True
                break
            time.sleep(0.1)
        if not got_c15:
            log.append("silver donation: counter 15 not refreshed, stopping loop")
            break
    after = silver_left()
    after_s = f"{after:,} left (server)" if after is not None else "ok"
    if total:
        log.append(f"donated {total:,}K silver (direct; {after_s})")
    elif srv is None:
        log.append("silver donation waiting for counter reset")
    elif after is not None and after >= 1000:
        pass
    else:
        log.append(f"silver donation already used today ({after_s})")
    return total > 0


def run(bot):
    import direct
    if (not lv100.stopped(NAME)
            and direct.available("__nwOrgInfo")
            and direct.available("__nwOrgCampInfo")
            and direct.available("__nwOrgDonateSilver")):
        t0 = time.time()
        if _ok(direct.call("__nwOrgInfo")):
            statehook.wait_for("SC_Organization_GetGulidInfoRet", t0, timeout=4)
        t1 = time.time()
        if _ok(direct.call("__nwOrgCampInfo")):
            statehook.wait_for("SC_Organization_GetCampRet", t1, timeout=4)
        head = []
        donated = _donate_silver_direct(head)
        if donated:
            t2 = time.time()
            if _ok(direct.call("__nwOrgInfo")):
                statehook.wait_for("SC_Organization_GetGulidInfoRet", t2, timeout=4)
        g = _guild_info()
        glv = g.get("level")
        head.append(f"guild Lv {glv}" if glv else "guild")
        new_glv, stopped = _upgrade_and_learn(head)
        if new_glv:
            glv = new_glv
        g = _guild_info()
        bonuses = g.get("bonuses") or []
        if stopped:
            return "; ".join(head)
        if glv and bonuses and all(b.get("level", 0) >= glv for b in bonuses):
            return "; ".join(head) + f"; all {len(bonuses)} camp buffs at Lv {glv} (max for guild level)"
        return "; ".join(head)
    t_open = time.time()
    if not ui.open_icon(bot, "guild", "title_guild"):
        ui.to_town(bot)
        return "guild window not found"
    statehook.wait_for("SC_Organization_GetGulidInfoRet", t_open, timeout=3)
    time.sleep(0.8)
    import direct
    import ocr
    head = []
    donate_silver(bot, head)
    g = _guild_info()
    glv = g.get("level")
    bonuses = g.get("bonuses") or []
    level = f"Lv {glv}" if glv else ocr.read(bot.shot(), LEVEL_BOX)
    head.append(f"guild {level.strip()}")
    if not lv100.stopped(NAME) and (direct.available("__nwOrgUpgrade") or direct.available("__nwOrgTech")):
        new_glv, stopped = _upgrade_and_learn(head)
        if new_glv:
            glv = new_glv
        g = _guild_info()
        bonuses = g.get("bonuses") or bonuses
        ui.to_town(bot)
        if stopped:
            return "; ".join(head)
        if glv and bonuses and all(b.get("level", 0) >= glv for b in bonuses):
            return "; ".join(head) + f"; all {len(bonuses)} camp buffs at Lv {glv} (max for guild level)"
        return "; ".join(head)
    if glv and bonuses and all(b.get("level", 0) >= glv for b in bonuses):
        ui.to_town(bot)
        return "; ".join(head) + f"; all {len(bonuses)} camp buffs at Lv {glv} (max for guild level)"
    img = bot.shot()
    enter = vision.find(img, "guild_camp_enter", 0.72, region=ENTER_BOX) or ui.find_text(img, ENTER_BOX, "Enter")
    if not enter:
        ui.to_town(bot)
        # This guild's panel has no Guild Camp entry at all - a stable state, not a stuck window.
        # Saying "not found" made the loop retry every 10 min (5 runs x 28 s on 10-24, and it
        # counts toward the three-in-a-row reload path); the daily check is enough.
        return "; ".join(head) + "; no Guild Camp card on the guild panel (next look tomorrow)"
    bot.g.click(enter[0], enter[1])
    if not ui.wait_tpl(bot, "title_guild_camp", 8):
        ui.to_town(bot)
        return "Guild Camp not found"
    time.sleep(1)
    img = bot.shot()
    locks = vision.find_all(img, "camp_need_lv", 0.85)
    open_cards = [name for name, (x, y) in CARDS.items()
                  if not any(abs(lx - x) < 120 and abs(ly - y) < 30 for lx, ly, _ in locks)]
    if open_cards:
        os.makedirs(TRAIL, exist_ok=True)
        img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-unlocked.png"))
    ui.to_town(bot)
    if open_cards:
        return "; ".join(head) + f"; UNLOCKED: {', '.join(open_cards)} no longer locked; learn button not mapped yet (screenshot saved)"
    return "; ".join(head) + "; camp attributes locked until the camp reaches Lv10"
