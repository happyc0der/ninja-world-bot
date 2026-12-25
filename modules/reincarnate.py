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
    if lv >= 1001 and not st.get("emblem_100100001") and direct.available("__nwEmblemUnlock"):
        if time.time() < st.get("emblem_retry_after", 0):
            return False
        return True
    return False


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


def _unlock_akimichi(bot, st, log, used_ui=None):
    import direct
    before = lv100.money()
    rc = _ensure_emblem(bot, "__nwEmblemInfo", used_ui=used_ui)
    if rc != 0:
        if rc == 4:
            st["emblem_retry_after"] = time.time() + 6 * 3600
            _save(st)
        log.append(f"emblem info not sent ({rc})")
        return
    time.sleep(1.0)
    t = time.time()
    rc = _ensure_emblem(bot, "__nwEmblemUnlock", AKIMICHI, used_ui=used_ui)
    if rc != 0:
        log.append(f"emblem unlock not sent ({rc})")
        return
    r = statehook.wait_for("SC_Emblem_Unlock_Ret", t, timeout=6)
    if lv100.guard(NAME, before, "emblem unlock"):
        log.append("STOP: gold/coupons fell on emblem unlock")
        return
    if r and r.get("error") and r["error"] != 0:
        log.append(f"emblem unlock: {r.get('error_text') or r['error']}")
    t2 = time.time()
    rc2 = _ensure_emblem(bot, "__nwEmblemSet", AKIMICHI, used_ui=used_ui)
    r2 = statehook.wait_for("SC_Emblem_Set_Ret", t2, timeout=6) if rc2 == 0 else None
    if lv100.guard(NAME, before, "emblem set"):
        log.append("STOP: gold/coupons fell on emblem set")
        return
    if r2 and r2.get("emblem_id") == AKIMICHI:
        st["emblem_100100001"] = True
        _save(st)
    log.append(f"Akimichi Clan Badge (+2% Dodge): unlock={r}, set={r2}")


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
        if rc == 0:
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
        if lv >= 1001 and not st.get("emblem_100100001") and time.time() >= st.get("emblem_retry_after", 0) and direct.available("__nwEmblemUnlock"):
            used_ui = [False]
            try:
                _unlock_akimichi(bot, st, log, used_ui=used_ui)
            finally:
                if used_ui[0]:
                    ui.to_town(bot)
        return "; ".join(log)
    if lv >= 1001:
        if not st.get("emblem_100100001") and time.time() >= st.get("emblem_retry_after", 0) and direct.available("__nwEmblemUnlock"):
            used_ui = [False]
            try:
                _unlock_akimichi(bot, st, log, used_ui=used_ui)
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
