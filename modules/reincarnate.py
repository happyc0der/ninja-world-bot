"""Reincarnation (RI1) & Post-RI1 Akimichi Clan Badge (100100001, +2% Dodge permanent).

Triggers RI1 automatically the moment ALL three conditions hold:
  1. Main hero level 120 <= lv < 1000
  2. Main hero potency >= 100
  3. Feather Crystals (14107121) >= 50
Pre-RI1 safety strip: __nwUnloadAll(hero) + awaken.strip(hero) + verify 0 medals worn,
then __nwReincarnate(hero) (guarding FIsResourcesLoadCompleted & main starter ID range
11100001..11100024 in AS3 bytecode), followed by reload_game() so state refreshes to
11100007 / Lv.1008.
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "reincarnate"
EVERY = 60 * 60
STATE = os.path.join(lv100.HERE, "data", "reincarnate_state.json")
FEATHER_CRYSTAL = 14107121
AKIMICHI = 100100001


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _main_status():
    team = statehook.team() or []
    main = next((h for h in team if h.get("row") == 0), None)
    if not main:
        return None, 0, 0
    pot = (statehook.potency() or {}).get(main["hero"]) or {}
    return main, main.get("level") or 0, pot.get("potency") or 0


def _needs_emblem_sync(st, lv):
    import direct
    if lv < 1001 or not (direct.available("__nwEmblemInfo") and direct.available("__nwEmblemUnlock")):
        return False
    now = time.time()
    need_emblem = (not st.get("emblem_100100001") and now >= st.get("emblem_retry_after", 0))
    need_halo = (not st.get("halo_300100001") and now >= st.get("emblem_retry_after", 0))
    need_lv_check = (lv > int(st.get("emblem_checked_lv") or 0)
                     and now >= st.get("emblem_retry_after", 0))
    need_upgrade = (lv100.count(EMBLEM_UPG_MAT) > 0 and direct.available("__nwEmblemUpgrade")
                    and now >= st.get("emblem_upgrade_retry_after", 0))
    return need_emblem or need_halo or need_lv_check or need_upgrade


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    main, lv, pot = _main_status()
    if not main:
        return False
    st = _state()
    if st.get("pending_remount"):
        return True
    if 120 <= lv < 1000 and pot >= 100 and lv100.count(FEATHER_CRYSTAL) >= 50:
        eq_items = ((statehook.equipment() or {}).get(main["hero"]) or {}).get("items") or []
        if any(it.get("kind") == "medal" for it in eq_items):
            return False
        return direct.available("__nwReincarnate") and direct.available("__nwUnloadAll")
    return _needs_emblem_sync(st, lv)


def _ensure_emblem(bot, fn, *args, used_ui=None):
    import direct
    rc = direct.call(fn, *args)
    if rc == 4:
        if used_ui is not None:
            used_ui[0] = True
        if not ui.open_function(bot, "Emblem") and not ui.open_function(bot, "Clan Badge"):
            return 4
        for _w in range(5):
            time.sleep(1.5)
            rc = direct.call(fn, *args)
            if rc != 4:
                break
    return rc


EMBLEM_UPG_MAT = 14111404
HALO_STAGE1 = 300100001
EMBLEM_LOCK, EMBLEM_UNLOCKED, EMBLEM_CAN_UNLOCK = 0, 1, 2  # CONST_EMBLEM in TApplication.swf


def _sync_emblems(bot, st, log, used_ui=None):
    import direct
    t_info = time.time()
    rc = _ensure_emblem(bot, "__nwEmblemInfo", used_ui=used_ui)
    if rc != 0:
        if rc == 4:
            st["emblem_retry_after"] = time.time() + 6 * 3600
            _save(st)
        log.append(f"emblem info not sent ({rc})")
        return
    info = statehook.wait_for("SC_Emblem_Info_Ret", t_info, timeout=6)
    emblems = {e["id"]: e for e in (info or {}).get("emblems") or []}
    _m, cur_lv, _p = _main_status()
    if info and cur_lv:
        st["emblem_checked_lv"] = cur_lv
        _save(st)
    # Unlock any newly available free allowlisted Clan Badge (100100001..3) or Halo (300100001..10)
    for eid, eobj in sorted(emblems.items()):
        if eid in (AKIMICHI, HALO_STAGE1) or eobj.get("unlock") != EMBLEM_CAN_UNLOCK:
            continue
        if not (100100001 <= eid <= 100100003 or 300100001 <= eid <= 300100010):
            continue
        before_e = lv100.money()
        te = time.time()
        rc_e = _ensure_emblem(bot, "__nwEmblemUnlock", eid, used_ui=used_ui)
        re_u = statehook.wait_for("SC_Emblem_Unlock_Ret", te, timeout=6) if rc_e == 0 else None
        if lv100.guard(NAME, before_e, f"emblem unlock {eid}"):
            log.append(f"STOP: gold/coupons fell on emblem unlock {eid}")
            return
        if re_u and not re_u.get("error"):
            log.append(f"unlocked new emblem/halo {eid}")
        else:
            log.append(f"emblem {eid} unlock: {(re_u or {}).get('error_text') or re_u}")
    akimichi = emblems.get(AKIMICHI)
    # 1. Unlock & set Akimichi Clan Badge (+2% Dodge, free at 1RI1; unlock==2 is CAN_UNLOCK, unlock==1 is UNLOCKED!)
    if not st.get("emblem_100100001"):
        ak_state = (akimichi or {}).get("unlock")
        r = None
        if ak_state == EMBLEM_CAN_UNLOCK:
            before = lv100.money()
            t = time.time()
            rc_u = _ensure_emblem(bot, "__nwEmblemUnlock", AKIMICHI, used_ui=used_ui)
            if rc_u != 0:
                st["emblem_retry_after"] = time.time() + 3600
                _save(st)
                log.append(f"emblem unlock not sent ({rc_u})")
                return
            r = statehook.wait_for("SC_Emblem_Unlock_Ret", t, timeout=6)
            if lv100.guard(NAME, before, "emblem unlock"):
                log.append("STOP: gold/coupons fell on emblem unlock")
                return
            if r and not r.get("error"):
                ak_state = EMBLEM_UNLOCKED
            else:
                st["emblem_retry_after"] = time.time() + 3600
                _save(st)
                log.append(f"emblem unlock: {(r or {}).get('error_text') or r}")
        elif ak_state in (None, EMBLEM_LOCK):
            st["emblem_retry_after"] = time.time() + 6 * 3600
            _save(st)
            log.append(f"Akimichi Clan Badge still locked ({ak_state})")
        if ak_state == EMBLEM_UNLOCKED:
            if (info or {}).get("emblem_id") != AKIMICHI:
                before = lv100.money()
                t2 = time.time()
                rc2 = _ensure_emblem(bot, "__nwEmblemSet", AKIMICHI, used_ui=used_ui)
                r2 = statehook.wait_for("SC_Emblem_Set_Ret", t2, timeout=6) if rc2 == 0 else None
                if lv100.guard(NAME, before, "emblem set"):
                    log.append("STOP: gold/coupons fell on emblem set")
                    return
                if r2 and r2.get("emblem_id") == AKIMICHI:
                    st["emblem_100100001"] = True
                    st.pop("emblem_retry_after", None)
                    _save(st)
                else:
                    st["emblem_retry_after"] = time.time() + 3600
                    _save(st)
                log.append(f"Akimichi Clan Badge (+2% Dodge): unlock={r}, set={r2}")
            else:
                st["emblem_100100001"] = True
                st.pop("emblem_retry_after", None)
                _save(st)
                log.append("Akimichi Clan Badge (+2% Dodge): already active")
    # 2. Unlock & equip Stage 1 Halo (+1% Avoid-Injury; active Halo field is currid, NOT ring_id!)
    if not st.get("halo_300100001"):
        halo = emblems.get(HALO_STAGE1)
        h_state = (halo or {}).get("unlock")
        rh = None
        if h_state == EMBLEM_CAN_UNLOCK:
            before_hu = lv100.money()
            thu = time.time()
            rc_hu = _ensure_emblem(bot, "__nwEmblemUnlock", HALO_STAGE1, used_ui=used_ui)
            rh = statehook.wait_for("SC_Emblem_Unlock_Ret", thu, timeout=6) if rc_hu == 0 else None
            if lv100.guard(NAME, before_hu, "halo unlock"):
                log.append("STOP: gold/coupons fell on halo unlock")
                return
            if rh and not rh.get("error"):
                h_state = EMBLEM_UNLOCKED
            else:
                st["emblem_retry_after"] = time.time() + 3600
                _save(st)
                log.append(f"Stage 1 Halo unlock: {(rh or {}).get('error_text') or rh}")
        elif h_state != EMBLEM_UNLOCKED:
            st["emblem_retry_after"] = time.time() + 6 * 3600
            _save(st)
        if h_state == EMBLEM_UNLOCKED:
            if (info or {}).get("currid") != HALO_STAGE1:
                before_h = lv100.money()
                t3 = time.time()
                rc3 = _ensure_emblem(bot, "__nwEmblemSet", HALO_STAGE1, used_ui=used_ui)
                r3 = statehook.wait_for("SC_Emblem_Set_Ret", t3, timeout=6) if direct.ok(rc3) else None
                if lv100.guard(NAME, before_h, "halo set"):
                    log.append("STOP: gold/coupons fell on halo set")
                    return
                if r3 and r3.get("emblem_id") == HALO_STAGE1:
                    st["halo_300100001"] = True
                    _save(st)
                log.append(f"Stage 1 Halo (+1% Avoid-Injury): unlock={rh}, set={r3}")
            else:
                st["halo_300100001"] = True
                _save(st)
                log.append("Stage 1 Halo (+1% Avoid-Injury): unlocked and active")
    # 3. Spend Emblem upgrade materials (14111404) if held in bag
    have_upg = lv100.count(EMBLEM_UPG_MAT)
    if have_upg > 0 and direct.available("__nwEmblemUpgrade") and time.time() >= st.get("emblem_upgrade_retry_after", 0):
        cnt = min(have_upg, 100)
        before_u = lv100.money()
        t4 = time.time()
        rc4 = direct.call("__nwEmblemUpgrade", cnt)
        r4 = statehook.wait_for("SC_Emblem_Upgrade_Ret", t4, timeout=6) if rc4 == 0 else None
        if lv100.guard(NAME, before_u, "emblem upgrade"):
            log.append("STOP: gold/coupons fell on emblem upgrade")
            return
        if r4 and not r4.get("error"):
            st.pop("emblem_upgrade_retry_after", None)
            _save(st)
            log.append(f"emblem upgrade x{cnt}: ring_id={r4.get('ring_id')} exp={r4.get('ring_exp')}")
        else:
            st["emblem_upgrade_retry_after"] = time.time() + 3600
            _save(st)
            log.append(f"emblem upgrade x{cnt}: {rc4}, {r4}")


_unlock_akimichi = _sync_emblems


def _remount_pending(bot, st, log):
    import direct
    from modules import accessories, awaken, badges, swpn
    pm = st.get("pending_remount")
    if not pm:
        return
    main, _lv, _pot = _main_status()
    if not main:
        return
    new_hid = main["hero"]
    bag = statehook.bag() or {}
    if not bag:
        log.append("pending_remount waiting for post-reload bag snapshot")
        return
    mounted = 0
    for u in (pm.get("uids") or []):
        uid = tuple(u)
        if uid not in bag:
            continue
        t = time.time()
        rc = direct.call("__nwMount", None, new_hid, uid[0], uid[1])
        if direct.ok(rc):
            r = statehook.wait_for("SC_Heros_Mount", t, timeout=6)
            if r and not r.get("error"):
                mounted += 1
        time.sleep(0.2)
    log.append(f"remounted {mounted}/{len(pm.get('uids') or [])} stripped items onto {new_hid}")
    for mod in (swpn, accessories, badges, awaken):
        try:
            mod.run(bot)
        except Exception as e:
            log.append(f"post-RI {mod.NAME}: {e}")
    st.pop("pending_remount", None)
    _save(st)


def run(bot):
    import direct
    from modules import awaken, health, potency
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    main, lv, pot = _main_status()
    if not main:
        return "no main hero from server"
    st = _state()
    log = []
    if st.get("pending_remount"):
        _remount_pending(bot, st, log)
        if _needs_emblem_sync(st, lv):
            used_ui = [False]
            try:
                _sync_emblems(bot, st, log, used_ui=used_ui)
            finally:
                if used_ui[0]:
                    ui.to_town(bot)
        return "; ".join(log)
    if lv >= 1001:
        if _needs_emblem_sync(st, lv):
            used_ui = [False]
            try:
                _sync_emblems(bot, st, log, used_ui=used_ui)
            finally:
                if used_ui[0]:
                    ui.to_town(bot)
        return "; ".join(log or [f"already RI (Lv.{lv})"])

    fc = lv100.count(FEATHER_CRYSTAL)
    if not (lv >= 120 and pot >= 100 and fc >= 50):
        return f"RI1 waiting: Lv.{lv}/120, Potency {pot}/100, Feather Crystals {fc}/50"
    hid = main["hero"]
    eq_items = ((statehook.equipment() or {}).get(hid) or {}).get("items") or []
    if any(it.get("kind") == "medal" for it in eq_items):
        return "RI1 paused: medal/badge equipped (dismount before reincarnating)"
    used_ui = False
    try:
        # 1. Snapshot & strip equipment, talismans, accessories + awaken skills
        st["pending_remount"] = {
            "uids": [list(it["uid"]) for it in eq_items if it.get("uid")],
            "saved_at": time.time(),
        }
        _save(st)
        rc_u = direct.call("__nwUnloadAll", hid)
        if rc_u not in (0, 1, 2, 3):
            return f"RI1 strip returned {rc_u}: aborted"
        time.sleep(1.5)
        if ((statehook.equipment() or {}).get(hid) or {}).get("items"):
            return "RI1 aborted: gear still equipped after unload"
        if not awaken.strip(bot, hid, log):
            used_ui = True
            return "RI1 aborted: awakening skills still equipped"
        time.sleep(1.0)
        # 2. Ensure Potency Advance UI loaded (FIsResourcesLoadCompleted)
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwReincarnate", hid)
        if rc == 4:
            used_ui = True
            if not ui.to_town(bot):
                return "RI1 aborted: town not found"
            bot.g.click(*potency.ICON)
            for _w in range(5):
                time.sleep(1.5)
                t = time.time()
                rc = direct.call("__nwReincarnate", hid)
                if rc != 4:
                    break
        if rc != 0:
            return f"RI1 not sent ({rc})"
        r = statehook.wait_for("SC_NinjaReincarnation_Emergence_Ret", t, timeout=8)
        if lv100.guard(NAME, before, "reincarnation"):
            return "STOP: gold/coupons fell on RI1"
        if not r or r.get("error"):
            return f"RI1 refused ({r})"
        st["ri1_at"] = time.time()
        st["old_hero"] = r.get("old_hero")
        st["new_hero"] = r.get("new_hero")
        st["new_level"] = r.get("level")
        _save(st)
        log.append(f"RI1 SUCCESS: {r.get('old_hero')} -> {r.get('new_hero')} Lv.{r.get('level')}")
    finally:
        if used_ui:
            ui.to_town(bot)
    # Reload cleanly so SC_Account_CharInfoNtf refreshes hero ID and level
    if health.reload_game(bot, timeout=120):
        _remount_pending(bot, st, log)
    return "; ".join(log)
