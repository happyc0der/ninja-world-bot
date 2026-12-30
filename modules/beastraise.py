"""Spiritual Beast -> Raise (Keshav 2026-10-21: automate raising the beasts), mapped 2026-10-21.

The tab has 4 raise slots (2x2). Three are open; the bottom-right one reads "Buy slot to
raise" and is never touched. A beast is raised by dragging it from the bar at the bottom
(Main, Support, ...) onto an empty slot ("Drag a spiritual beast to a slot to raise it"),
which opens "Raise Mode":
  Common Training    8 h   800 EXP   80,000 silver
  Advanced Training 12 h  1200 EXP  160,000 silver
  Epic Training     16 h  1600 EXP  320,000 silver
Each has "Extra EXP" checkboxes: N/A (ticked by default) or 20-180 Gold for 1.2-1.8x EXP.
All three give the same 100 EXP an hour; Keshav raises for 16 hours (10-22), so the bot takes
Epic Training and presses "Raise Now" only after confirming N/A is ticked and every gold box
is empty. A finished slot shows "Claim", which gives the beast the EXP.
Dragging a beast that's already raising opens nothing, so both team beasts are simply tried.
Never: Cancel Raise, Speed Up / accelerate, Leap All, Buy slot to raise, Expand.
"""
import time

import ocr
import ui

NAME = "beastraise"
EVERY = 30 * 60

RAISE_TAB = (522, 98)
BEAST_TAB = (437, 98)
TAB_CHECK = (330, 480, 580, 500)        # "Drag the pet to the Raising Slot to raise"
SLOTS = {"top left": ((320, 190, 620, 330), (470, 280)),
         "top right": ((625, 190, 920, 330), (770, 280)),
         "bottom left": ((320, 335, 620, 470), (470, 420))}
BEASTS = {"Main": (395, 543), "Support": (485, 543)}
MODE_TITLE = (560, 125, 700, 152)        # "Raise Mode"
TICK_X = 715                             # the Epic Training column (Common 424, Advanced 569)
TICK_YS = (368, 392, 414, 437)           # N/A, then the three gold options
RAISE_NOW = (771, 479)                   # Epic's (Common 481, Advanced 626)
MODE_CLOSE = (851, 154)


def _open(bot):
    if not ui.to_town(bot):
        return False
    pos = ui.find_icon(bot.shot(), "spiritual_beast")
    if not pos:
        return False
    bot.g.click(*pos)
    # never press the tab on the bare town: its spot is an event icon there (11-05 06:33 a slow window
    # let this open the Anniversary shop, which cost three modules and a reload)
    end = time.time() + 12
    while ui.in_town(bot.shot()):
        if time.time() > end:
            return False
        time.sleep(0.5)
    time.sleep(1)
    return _tab(bot)


def _tab(bot):
    bot.g.click(*RAISE_TAB)
    time.sleep(2.5)
    bot.g.move(1150, 470)
    time.sleep(0.5)
    return "raising slot" in ocr.read(bot.shot(), TAB_CHECK).lower()


def _empty(img, box):
    return "beasttoaslot" in ocr.read(img, box).lower().replace(" ", "")


def _raise_now(bot):
    """In Raise Mode: Epic Training (16 h) with no gold extra, or nothing."""
    img = bot.shot()
    if "raise mode" not in ocr.read(img, MODE_TITLE).lower():
        return False
    ticks = [ui.ticked(img, TICK_X, y) for y in TICK_YS]
    if ticks[0] < 8 or max(ticks[1:]) > 2:
        bot.g.click(*MODE_CLOSE)
        time.sleep(1.5)
        return False
    bot.g.click(*RAISE_NOW)
    time.sleep(3)
    if "raise mode" in ocr.read(bot.shot(), MODE_TITLE).lower():
        bot.g.click(*MODE_CLOSE)          # still open: not raised
        time.sleep(1.5)
        return False
    return True


def _beast_db():
    import json, os
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data",
                           "beast_levels.json"), encoding="utf-8") as f:
        return json.load(f)["beasts"]


def _all_beasts():
    """(beasts_list, open_slots) from latest SC_TongLingAnimal_Back, or (None, 0)."""
    import statehook
    d = statehook.latest("SC_TongLingAnimal_Back")
    if not d or d.get("beasts") is None:
        return None, 0
    return list(d.get("beasts") or []), int(d.get("open_slots") or 0)


def _usable_scrolls(min_rarity=0):
    """[(bag_item, template_id, rarity)] for usable main-bag beast scrolls (minor=107)."""
    import statehook
    db = _beast_db()
    by_name = {v.get("name", "").strip().lower(): (int(k), int(v.get("rarity") or 0))
               for k, v in db.items() if v.get("name")}
    main_lv = (statehook.wallet() or {}).get("level") or 0
    items_meta = statehook.items()
    out = []
    for it in (statehook.bag() or {}).values():
        if it.get("temporary") or (it.get("quantity") or 0) <= 0:
            continue
        m = items_meta.get(it.get("template")) or {}
        if m.get("minor") != 107 or not m.get("usable") or not statehook.level_meets(main_lv, m.get("level") or 0):
            continue
        nm = (m.get("name") or it.get("name") or "").strip().lower()
        match = by_name.get(nm)
        if match and match[1] > min_rarity:
            out.append((it, match[0], match[1]))
    return sorted(out, key=lambda x: (-x[2], x[1]))


def _best_scrolls(beasts, open_slots):
    """[(bag_item, template_id, rarity)] for main-bag beast scrolls strictly higher rarity than
    our weakest owned beast, only when a FREE slot exists (NEVER expands slots)."""
    if beasts is None or len(beasts) >= open_slots:
        return []
    db = _beast_db()
    min_rarity = min((int((db.get(str(b.get("template"))) or {}).get("rarity") or 0) for b in beasts), default=0)
    return _usable_scrolls(min_rarity)


_DEPLOY_REFUSED = {}      # tuple(uid) -> expiry_ts (avoid retrying refused duplicate/pos deploys)
_DEVOUR_RETRY_AT = [0.0]
_RAISE_SILVER_FLOOR = [0]  # dynamic backoff after server error 13 (Not enough silver)


def _devour_pair(beasts, open_slots):
    """(dst, src, scroll_tuple) to free 1 slot via SILVER-ONLY devour (mode=0), or None.
    Strict safety: bag full + usable R5+ scroll + non-Main low-rarity src (rarity<=2, pos in (0,2,3,4),
    raise_slot==0) + idle R5+ dst (raise_slot==0, live error 402 if raising!) + silver >= 50M.
    NEVER devours rarity >= 3 or Main (pos==1)."""
    import statehook
    if not beasts or len(beasts) < open_slots or time.time() < _DEVOUR_RETRY_AT[0]:
        return None
    if ((statehook.wallet() or {}).get("silver") or 0) < 50_000_000:
        return None
    scrolls = _usable_scrolls(4)  # rarity >= 5
    if not scrolls:
        return None
    db = _beast_db()
    def _rar(b):
        return int((db.get(str(b.get("template"))) or {}).get("rarity") or 0)
    srcs = [b for b in beasts if str(b.get("template")) in db and 1 <= _rar(b) <= 2
            and (b.get("position") or 0) in (0, 2, 3, 4) and not b.get("raise_slot")]
    if not srcs:
        return None
    # Prefer benched (pos==0), then lowest rarity and level
    src = min(srcs, key=lambda b: (0 if (b.get("position") or 0) == 0 else 1, _rar(b), int(b.get("level") or 0)))
    dsts = [b for b in beasts if _rar(b) >= 5 and tuple(b["uid"]) != tuple(src["uid"])
            and not b.get("raise_slot")
            and int(b.get("level") or 0) < int((db.get(str(b.get("template"))) or {}).get("max_level") or 99)]
    if not dsts:
        return None
    dst = max(dsts, key=lambda b: (_rar(b), 1 if b.get("position") == 1 else 0))
    return dst, src, scrolls[0]


def _needs_deploy_swap(beasts):
    if not beasts:
        return False
    db = _beast_db()
    now = time.time()
    ranked = sorted(beasts, key=lambda b: (int((db.get(str(b.get("template"))) or {}).get("rarity") or 0),
                                           int(b.get("level") or 0), int(b.get("template") or 0)), reverse=True)
    for want_pos, b in enumerate(ranked[:min(4, len(ranked))], start=1):
        if b.get("position") != want_pos:
            if _DEPLOY_REFUSED.get(tuple(b["uid"]), 0) > now:
                continue
            occ = next((x for x in beasts if x.get("position") == want_pos), None)
            if occ and occ.get("raise_slot") and now < (occ.get("raise_until") or 0):
                continue
            if b.get("raise_slot") and now < (b.get("raise_until") or 0):
                continue
            return True
    return False


def _refresh_beasts(strict=False):
    import direct, statehook
    if direct.available("__nwBeastLoad"):
        t = time.time()
        direct.call("__nwBeastLoad")
        d = statehook.wait_for("SC_TongLingAnimal_Back", t, timeout=4)
        if d:
            return list(d.get("beasts") or []), int(d.get("open_slots") or 0)
    if strict:
        return None, 0
    return _all_beasts()


def _sync_beasts(bot, log):
    """Use 1 higher-rarity beast scroll if a free slot exists, then deploy top-2 beasts
    (highest rarity -> Main pos 1, #2 -> Support pos 2). Zero gold; never expands slots."""
    import direct, lv100, statehook
    if lv100.stopped(NAME):
        return
    beasts, open_slots = _refresh_beasts()
    if beasts is None:
        return
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    db = _beast_db()
    # 0. Safe silver-only devour to make room for an R5+ bag scroll (NEVER devours rarity >= 3)
    devour_scroll = None
    if direct.available("__nwBeastDevour"):
        dp = _devour_pair(beasts, open_slots)
        if dp:
            dst, src, sc_tuple = dp
            sc_it, _sc_tid, _sc_rar = sc_tuple
            dname = (db.get(str(dst.get("template"))) or {}).get("name", dst.get("template"))
            sname = (db.get(str(src.get("template"))) or {}).get("name", src.get("template"))
            # Bench Support src before devouring (UI-null-safe Zhen_Xing_Take_Back)
            if (src.get("position") or 0) in (2, 3, 4):
                if not direct.available("__nwBeastTake"):
                    dp = None
                else:
                    before_t = lv100.money()
                    t_take = time.time()
                    rc_t = direct.call("__nwBeastTake", src["uid"][0], src["uid"][1])
                    rc_t_ok = rc_t is True or (type(rc_t) is int and rc_t == 0)
                    r_t = statehook.wait_for("SC_TongLingZhenXingTake_Back", t_take, timeout=5) if rc_t_ok else None
                    time.sleep(0.4)
                    if lv100.guard(NAME, before_t, f"benching {sname} before devour"):
                        log.append("STOP: gold/coupons moved benching beast for devour")
                        return
                    if not r_t or r_t.get("error"):
                        _DEVOUR_RETRY_AT[0] = time.time() + 4 * 3600
                        log.append(f"beast bench {sname} for devour refused ({rc_t}, {r_t})")
                        dp = None
                    else:
                        log.append(f"benched {sname} from pos {src.get('position')} for devour")
                        src["position"] = 0
        if dp:
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwBeastDevour", dst["uid"][0], dst["uid"][1], src["uid"][0], src["uid"][1])
            r = statehook.wait_for("SC_DevourBeast_Ret", t, timeout=6) if rc == 0 else None
            time.sleep(0.5)
            if lv100.guard(NAME, before, f"silver devour {sname} -> {dname}", silver_max=10_000_000):
                log.append("STOP: gold/coupons/silver exceeded guard on beast devour")
                return
            if rc == 0 and r and not r.get("error"):
                log.append(f"devoured {sname} -> {dname} (silver-only, Lv.{r.get('level') or '?'}) for {sc_it.get('name')}")
                beasts, open_slots = _refresh_beasts()
                devour_scroll = sc_tuple
            else:
                _DEVOUR_RETRY_AT[0] = time.time() + 4 * 3600
                log.append(f"beast devour {sname} -> {dname} refused ({rc}, {r})")
    # 1. Use 1 better scroll if a free slot exists (hold extras: never expand slots)
    scrolls = ([devour_scroll] if devour_scroll and len(beasts) < open_slots else []) or _best_scrolls(beasts, open_slots)
    if scrolls and direct.available("__nwUseItem"):
        it, tid, rar = scrolls[0]
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwUseItem", it["uid"][0], it["uid"][1], 1)
        if rc == 4:
            if ui.open_icon(bot, "bag"):
                time.sleep(2)
            ui.to_town(bot)
            t = time.time()
            rc = direct.call("__nwUseItem", it["uid"][0], it["uid"][1], 1)
        r = statehook.wait_for("SC_Backpack_UseAppliance", t, timeout=6) if rc == 0 else None
        time.sleep(0.6)
        if lv100.guard(NAME, before, f"using beast scroll {it.get('name')}"):
            log.append("STOP: gold/coupons moved using beast scroll")
            return
        if r and not r.get("error"):
            log.append(f"activated {it.get('name')} (rarity {rar})")
            beasts, open_slots = _refresh_beasts()
        else:
            log.append(f"beast scroll {it.get('name')} refused ({rc}, {r})")
    # 2. Deploy top min(4, len) beasts (pos 1 Main, pos 2-4 free Lv.90+ Support slots)
    if not (direct.available("__nwBeastTake") and direct.available("__nwBeastPut")):
        return
    ranked = sorted(beasts, key=lambda b: (int((db.get(str(b.get("template"))) or {}).get("rarity") or 0),
                                           int(b.get("level") or 0), int(b.get("template") or 0)), reverse=True)
    want = list(enumerate(ranked[:min(4, len(ranked))], start=1))
    now = time.time()
    cur_ok = all(b.get("position") == pos or _DEPLOY_REFUSED.get(tuple(b["uid"]), 0) > now for pos, b in want)
    if cur_ok:
        return
    def _take(b):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwBeastTake", b["uid"][0], b["uid"][1])
        rc_ok = rc is True or (type(rc) is int and rc == 0)
        r = statehook.wait_for("SC_TongLingZhenXingTake_Back", t, timeout=5) if rc_ok else None
        time.sleep(0.4)
        if lv100.guard(NAME, before, "taking off beast"):
            log.append("STOP: gold/coupons moved taking off beast")
            return False, "stopped"
        if not r or r.get("error"):
            return False, (r or {}).get("error_text") or (r or rc)
        return True, None
    def _put(b, pos):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwBeastPut", b["uid"][0], b["uid"][1], pos)
        rc_ok = rc is True or (type(rc) is int and rc == 0)
        r = statehook.wait_for("SC_TongLingZhenXingPut_Back", t, timeout=5) if rc_ok else None
        time.sleep(0.5)
        if lv100.guard(NAME, before, f"deploying beast pos {pos}"):
            log.append("STOP: gold/coupons moved deploying beast")
            return False, "stopped"
        if not r or r.get("error"):
            return False, (r or {}).get("error_text") or (r or rc)
        return True, None
    def _bname(b):
        return (db.get(str(b["template"])) or {}).get("name", b["template"])
    want_uids = {tuple(b["uid"]) for _p, b in want}
    occ_by_pos = {b.get("position"): b for b in beasts if b.get("position") in (1, 2, 3, 4)}
    prev_occ1 = occ_by_pos.get(1)
    def _is_raising(b):
        return bool(b and b.get("raise_slot") and now < (b.get("raise_until") or 0))
    # Free any slot holding a beast outside want (pos 4 -> 2 first, pos 1 last only if needed)
    for pos in (4, 3, 2):
        occ = occ_by_pos.get(pos)
        if occ and tuple(occ["uid"]) not in want_uids and not _is_raising(occ):
            ok, err = _take(occ)
            if ok:
                log.append(f"benched {_bname(occ)}")
                occ["position"] = 0
                occ_by_pos.pop(pos, None)
            elif err == "stopped":
                return
    # Assign each desired slot in priority order (1 = Main, then 2, 3, 4)
    for pos, target in want:
        tuid = tuple(target["uid"])
        if target.get("position") == pos or _DEPLOY_REFUSED.get(tuid, 0) > now or _is_raising(target):
            continue
        cur_occ = occ_by_pos.get(pos)
        if cur_occ and tuple(cur_occ["uid"]) != tuid:
            if _is_raising(cur_occ):
                continue
            ok, err = _take(cur_occ)
            if ok:
                cur_occ["position"] = 0
                occ_by_pos.pop(pos, None)
            elif err == "stopped":
                return
            else:
                log.append(f"slot {pos} swap deferred ({err})")
                continue
        old_pos = target.get("position") if target.get("position") in (1, 2, 3, 4) else None
        if old_pos:
            ok, err = _take(target)
            if err == "stopped":
                return
            if not ok:
                log.append(f"{_bname(target)} take from pos {old_pos} refused ({err})")
                if pos == 1 and prev_occ1 and 1 not in occ_by_pos and prev_occ1["position"] == 0:
                    if _put(prev_occ1, 1)[0]:
                        prev_occ1["position"] = 1
                        occ_by_pos[1] = prev_occ1
                continue
            occ_by_pos.pop(old_pos, None)
            target["position"] = 0
        ok, err = _put(target, pos)
        if ok:
            target["position"] = pos
            occ_by_pos[pos] = target
            lbl = "Main" if pos == 1 else f"Support {pos - 1}"
            if pos in (1, 2):
                _clear_role_timer("Main" if pos == 1 else "Support")
            log.append(f"{lbl} <- {_bname(target)}")
        elif err == "stopped":
            return
        else:
            _DEPLOY_REFUSED[tuid] = time.time() + 12 * 3600
            log.append(f"slot {pos} put {_bname(target)} refused ({err})")
            if old_pos and old_pos not in occ_by_pos:
                if _put(target, old_pos)[0]:
                    target["position"] = old_pos
                    occ_by_pos[old_pos] = target
                    log.append(f"restored pos {old_pos} <- {_bname(target)}")
            if pos == 1 and cur_occ and cur_occ["position"] == 0 and 1 not in occ_by_pos:
                if _put(cur_occ, 1)[0]:
                    cur_occ["position"] = 1
                    occ_by_pos[1] = cur_occ
                    log.append(f"restored Main <- {_bname(cur_occ)}")
    _refresh_beasts()
    time.sleep(0.5)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    if bp0 and bp1 and bp1 != bp0:
        log.append(f"BP {bp0:,} -> {bp1:,}")


def _beasts():
    """[(role, server record, data)] for the team beasts (position 1 Main, 2 Support), or None."""
    beasts, _slots = _all_beasts()
    if not beasts:
        return None
    data = _beast_db()
    roles = {1: "Main", 2: "Support"}
    return [(roles.get(b.get("position")), b, data.get(str(b.get("template")), {})) for b in beasts
            if b.get("position") in roles]


STATE = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.dirname(
    __import__("os").path.abspath(__file__))), "data", "beastraise_state.json")


def _local_until():
    import json
    try:
        return json.load(open(STATE, encoding="utf-8")).get("raised_until") or {}
    except (OSError, ValueError):
        return {}


def _note_raised(role, hours=16):
    import json
    cur = _local_until()
    cur[role] = time.time() + hours * 3600
    json.dump({"raised_until": cur}, open(STATE, "w", encoding="utf-8"))


def _clear_role_timer(role):
    import json
    cur = _local_until()
    if role in cur:
        cur.pop(role, None)
        json.dump({"raised_until": cur}, open(STATE, "w", encoding="utf-8"))


def _raise_direct(bot, log):
    """Raise eligible deployed team beasts (pos 1 Main, pos 2 Support) via __nwBeastRaise
    (Epic 16h silver, N/A extra EXP hardcoded in AS3, slots 1..3 only). Returns count raised,
    or None if __nwBeastRaise isn't available."""
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwBeastRaise"):
        return None
    all_b, _slots = _refresh_beasts(strict=True)
    if all_b is None:
        return None
    if not all_b:
        return 0
    used_slots = {int(b["raise_slot"]) for b in all_b if b.get("raise_slot")}
    free_slots = [s for s in (1, 2, 3) if s not in used_slots]
    if not free_slots:
        return 0
    db = _beast_db()
    roles = {1: "Main", 2: "Support"}
    raised = 0
    for b in sorted(all_b, key=lambda x: x.get("position") or 99):
        pos = b.get("position")
        if pos not in roles or not free_slots:
            continue
        role = roles[pos]
        info = db.get(str(b.get("template")), {})
        if not _raisable(b, info, role) or b.get("raise_slot"):
            continue
        slot = free_slots[0]
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwBeastRaise", b["uid"][0], b["uid"][1], slot)
        if rc is None:
            return None
        r = statehook.wait_for("SC_TongLingPeiYang_Back", t, timeout=6) if rc == 0 else None
        time.sleep(0.4)
        max_silver = 1_280_000 if int(info.get("rarity") or 0) >= 5 else 400_000
        if lv100.guard(NAME, before, f"direct raise {role}", silver_max=max_silver):
            log.append("STOP: gold/coupons/silver exceeded guard on beast raise")
            break
        if rc == 0 and r and not r.get("error"):
            free_slots.pop(0)
            _note_raised(role)
            _RAISE_SILVER_FLOOR[0] = 0
            raised += 1
            log.append(f"raised {role} slot {slot} (Epic 16h, direct)")
        else:
            if r and r.get("error") == 13:
                cur_s = (statehook.wallet() or {}).get("silver") or 0
                _RAISE_SILVER_FLOOR[0] = max(_RAISE_SILVER_FLOOR[0], cur_s + 1)
            log.append(f"direct raise {role} slot {slot} refused ({rc}, {r})")
    if raised:
        _refresh_beasts()
    return raised


def _claim_finished_direct(bot, log):
    """Claim any finished raise slot via __nwBeastClaim (zero OCR).
    CRITICAL EXP-LOSS GUARD: CS_TongLingGet_Rep is BOTH Claim and Cancel Raise on the server,
    so ONLY send when a fresh _refresh_beasts() confirms raise_slot != 0 AND now >= raise_until + 15."""
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not direct.available("__nwBeastClaim"):
        return 0
    all_b, _slots = _refresh_beasts(strict=True)
    if not all_b:
        return 0
    now = time.time()
    finished = [b for b in all_b if b.get("raise_slot") and b.get("raise_until") and now >= b["raise_until"] + 15]
    if not finished:
        return 0
    claimed = 0
    opened_ui = False
    try:
        for b in finished:
            uid = tuple(b["uid"])
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwBeastClaim", uid[0], uid[1])
            if rc == 4:
                if not ui.to_town(bot):
                    break
                pos = ui.find_icon(bot.shot(), "spiritual_beast")
                if not pos:
                    break
                opened_ui = True
                bot.g.click(*pos)
                end = time.time() + 12
                while ui.in_town(bot.shot()):
                    if time.time() > end:
                        break
                    time.sleep(0.5)
                for _w in range(5):
                    time.sleep(1.5)
                    t = time.time()
                    rc = direct.call("__nwBeastClaim", uid[0], uid[1])
                    if rc != 4:
                        break
            if rc != 0:
                log.append(f"direct claim not sent ({rc})")
                break
            r = statehook.wait_for("SC_TongLingGet_Back", t, timeout=6)
            if lv100.guard(NAME, before, "beast raise claim"):
                log.append("STOP: gold/coupons moved on beast raise claim")
                break
            if r and not r.get("error"):
                claimed += 1
                if b.get("position") in (1, 2):
                    _clear_role_timer("Main" if b.get("position") == 1 else "Support")
                log.append(f"claimed slot {r.get('slot')} (+{r.get('exp')} EXP, direct)")
            else:
                log.append(f"direct claim refused ({r})")
    finally:
        if claimed:
            _refresh_beasts()
        if opened_ui:
            ui.to_town(bot)
    return claimed


def _raisable(b, info, role=None):
    """Below its max level and either idle (raise_slot == 0) or finished & unclaimed."""
    import statehook
    now = time.time()
    if b.get("raise_slot") and b.get("raise_until") and now >= b["raise_until"] + 15:
        return True
    if role and now < (_local_until().get(role) or 0):
        return False
    if (b.get("level") or 0) >= (info.get("max_level") or 99) or b.get("raise_slot"):
        return False
    silver = (statehook.wallet() or {}).get("silver")
    need = max(_RAISE_SILVER_FLOOR[0], 1_280_000 if int(info.get("rarity") or 0) >= 5 else 320_000)
    if silver is not None and silver < need:
        return False
    return True


def ready(bot):
    import lv100
    if lv100.stopped(NAME):
        return False
    all_b, open_slots = _all_beasts()
    if all_b is not None:
        if _devour_pair(all_b, open_slots) or _best_scrolls(all_b, open_slots) or _needs_deploy_swap(all_b):
            return True
    beasts = _beasts()
    if beasts is None:
        return True
    return any(_raisable(b, info, r) for r, b, info in beasts)


def _status():
    """One line per team beast for the log, from the server."""
    import datetime as dt
    out = []
    for role, b, info in _beasts() or []:
        name = f"{role} ({info.get('name', b.get('template'))} Lv{b.get('level')})"
        if b.get("raise_slot") and time.time() < b.get("raise_until", 0):
            out.append(f"{name} raising until {dt.datetime.fromtimestamp(b['raise_until']).strftime('%H:%M')}")
        elif b.get("raise_slot"):
            out.append(f"{name} finished & unclaimed (slot {b['raise_slot']})")
        elif (b.get("level") or 0) >= (info.get("max_level") or 99):
            out.append(f"{name} is at its max level (auto-evolve disabled)")
        else:
            out.append(f"{name} not raising")
    return "; ".join(out)


def run(bot):
    import lv100
    if lv100.stopped(NAME):
        return "stopped (data/beastraise_stopped; delete it to resume)"
    log = []
    # Claim finished slots FIRST so newly freed beasts are eligible for devour/swap/raise
    _claim_finished_direct(bot, log)
    _sync_beasts(bot, log)
    from modules import beastwash
    if beastwash.ready(bot):
        log.append("beastwash: " + beastwash.run(bot))
    # Check if raising is actually needed
    deployed = _beasts()
    if deployed is not None and not any(_raisable(b, info, r) for r, b, info in deployed):
        return "; ".join(log + [_status() or "no server data"])
    # Prefer zero-UI direct raise (slots 1..3, Epic 16h N/A hardcoded in AS3)
    dr = _raise_direct(bot, log)
    if dr is not None:
        return "; ".join(log + [_status() or "no server data"])
    if not _open(bot):
        ui.to_town(bot)
        return "; ".join(log + ["Raise tab not found"])
    claimed = 0
    img = bot.shot()
    for name, (box, _) in SLOTS.items():
        hit = ui.find_text(img, box, "Claim")
        if hit:
            bot.g.click(*hit)
            time.sleep(2)
            claimed += 1
    if claimed:
        log.append(f"claimed {claimed}")
        bot.g.click(*BEAST_TAB)            # the slots can keep showing "Claim" until redrawn
        time.sleep(2)
        if not _tab(bot):
            ui.to_town(bot)
            return "; ".join(log) + "; Raise tab didn't reopen"
        _refresh_beasts()
        time.sleep(1.5)
        from modules import beastwash
        if beastwash.ready(bot):
            log.append("beastwash: " + beastwash.run(bot))
            if not _open(bot):
                ui.to_town(bot)
                return "; ".join(log) + "; Raise tab didn't reopen after wash"
    skip = {role for role, b, info in _beasts() or []
            if (b.get("level") or 0) >= (info.get("max_level") or 99) or b.get("raise_slot")}
    raised_any = False
    for beast, src in BEASTS.items():
        if beast in skip:
            continue                                  # capped: the drag opens nothing
        img = bot.shot()
        free = [dst for name, (box, dst) in SLOTS.items() if _empty(img, box)]
        if not free:
            break
        bot.g.drag(*src, *free[0])
        time.sleep(2.5)
        if _raise_now(bot):
            _note_raised(beast)
            raised_any = True
            log.append(f"raised {beast} (Epic, 16 h)")
    if claimed or raised_any:
        _refresh_beasts()
    ui.to_town(bot)
    time.sleep(1)
    return "; ".join(log + [_status() or "no server data"])
