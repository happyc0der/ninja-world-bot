"""Shinobi Name Hall ("Ninja Club") recruits and advances from server data (docs/ninjas.md; Keshav
10-29: "automate all of them": the F2P ninjas, never gold).

The steps and their order are ninjagoals.GOALS. One is taken when ninjagoals.status() says the bag
alone covers its proofs and souls (General Recruit Proofs only for Pain's two steps, as the Name
Hall itself would take them) and Pajeet's level reaches its NeedLevel, and the server's hero list
says it isn't done yet. The send is the client's own Recruit / Upgrade confirm (statehook
nwEnlist = TProcessorSuperHero.HeroSLevel_CS_Enlist(type, base ninja)), sent with Ninja Club open
(its reply refreshes that window), and confirmed by SC_HeroSLevel_EnlistRet (error 0) and the new
hero list the server sends after it (SC_Account_CharInfoNtf).

The server refuses an advance while the ninja wears anything (10-29 11:23: "Please remove
equipment from the ninja first"), so its pieces come off first through the Ninjas window's own
unequip-all (statehook nwUnloadAll: CS_Heros_Dismount per collection, as BtnAllUnloadOnClick sends
them), confirmed by the replayed worn list (statehook.equipment) going empty; a refused advance
mounts them back on the old ninja.

An advance keeps the ninja's level (10-29 13:32: Nine-Tail Naruto came out Lv.97, the old
Naruto's level; the Ninja Club help's "the ninja's level will be equivalent to with the ninja's
upgrade level" read as a reset was wrong), so advances are taken like recruits, unless Keshav holds
one (data/namehall_policy.json "held": [goal names]). Its gear goes to the bag first (above):
- after an advance, every piece the ninja wore that the server moved to the bag is mounted back on
  the new form through the client's own hero mount (__nwMount), if the form's level reaches the
  piece's level (TProcessorWindowHeros.FilterEquipmentRequirementLevel: ninja level >=
  RequirementLevel); the rest stays in the bag for the accessories / makeequip / swpn modules.
Before an advance, the ninja's awakening skills come off (awaken.strip: error 1116 "Please remove
the Jinchuriki Awakening skill" refuses it otherwise); awaken puts the best ones on the new form.
A recruit leaves the new ninja on the bench: fielding it is Keshav's call (notified).
Never: the Name Hall's item buy (gold), a send the bag doesn't cover. Gold or coupons changing
stops the module for good (data/namehall_stopped).
"""
import json
import os
import time

import statehook

NAME = "namehall"
EVERY = 60 * 60
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = os.path.join(HERE, "data", "namehall_policy.json")
STATE = os.path.join(HERE, "data", "namehall_state.json")
STOPPED = os.path.join(HERE, "data", "namehall_stopped")
TITLE = (520, 5, 740, 50)
RETRY_AFTER = 24 * 3600        # a refused step waits a day
LEVELLED = ("equipment", "accessory")   # categories with a ninja-level requirement


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _heroes():
    """{hero id: login hero entry}, with the advances confirmed since that login applied
    (statehook._hero_list: the server sends no new hero list until the next login)."""
    info = statehook.latest("SC_Account_CharInfoNtf")
    return None if not info or "hero_list" not in info else {h["hero"]: h for h in statehook._hero_list(info)}


def _record_advance(g):
    """data/hero_advances.json gets base -> form at the form's level, for statehook._hero_list."""
    try:
        adv = json.load(open(statehook.ADVANCES_PATH, encoding="utf-8"))
    except (OSError, ValueError):
        adv = []
    adv = [a for a in adv if time.time() - a.get("t", 0) < 30 * 86400]
    lv = ((_heroes() or {}).get(g["hero"]) or {}).get("level", g["level"])   # an advance keeps the level
    adv.append({"from": g["hero"], "to": g["form"], "level": lv, "t": time.time(), "name": g["name"]})
    with open(statehook.ADVANCES_PATH, "w", encoding="utf-8") as f:
        json.dump(adv, f, indent=1)


def plan():
    """[(goal, None or why it waits)] for the affordable steps not done yet, in plan order; None
    without the tap."""
    import ninjagoals
    st, owned = ninjagoals.status(), _heroes()
    if st is None or owned is None:
        return None
    failed = _load(STATE, {}).get("failed", {})
    out = []
    for g, _parts, ready in st:
        if not ready or g["form"] in owned:
            continue
        why = None
        if time.time() - failed.get(g["name"], [0])[0] < RETRY_AFTER:
            why = f"refused {time.strftime('%m-%d %H:%M', time.localtime(failed[g['name']][0]))} " \
                  f"({failed[g['name']][1]}): retried a day later"
        elif g["act"] == "recruit" and g["hero"] in owned:
            continue
        elif g["act"] == "advance":
            h = owned.get(g["hero"])
            if h is None:
                why = "the base ninja isn't in the team list (not recruited, or in the Ninja Hotel)"
            elif g["name"] in _load(POLICY, {}).get("held", []):
                why = "held by policy (data/namehall_policy.json held)"
        out.append((g, why))
    return out


def ready(bot):
    if os.path.exists(STOPPED):
        return False
    p = plan()
    if not p:
        return False
    import notify
    for g, why in p:
        if why and "held by policy" in why:
            notify.send("Ninja World bot", f"{g['name']} is affordable in the Name Hall (no gold), but {why}.",
                        key=f"namehall-ok-{g['name']}", every=7 * 24 * 3600)
    return any(why is None for _g, why in p)


def _open(bot):
    import ocr
    import ui
    if not ui.to_town(bot):
        return False
    hit = ui.find_text(bot.shot(), (820, 50, 960, 80), "Club", exact=False)
    bot.g.click(*((hit[0], hit[1] - 25) if hit else (889, 40)))
    for _ in range(5):
        time.sleep(1.5)
        if "club" in ocr.read(bot.shot(), TITLE).lower():
            return True
    return False


def _remount(form, worn, log):
    """Mount back the pieces `worn` ([(uid, template, category)]) on `form` from the bag."""
    import direct
    heroes = _heroes() or {}
    new = heroes.get(form)
    if new is None:
        log.append("the new form isn't in the server's hero list: gear left in the bag")
        return
    # what the hero wears now, with every mount/dismount since the login replayed (the login's own
    # list still shows the pieces taken off before the advance)
    on = {tuple(it["uid"]) for it in ((statehook.equipment() or {}).get(form) or {}).get("items", [])}
    items, done, skipped = statehook.items(), 0, []
    for uid, tpl, cat in worn:
        name = items.get(tpl, {}).get("name", tpl)
        bag = statehook.bag() or {}
        if uid in on or uid not in bag:
            continue
        need = items.get(tpl, {}).get("level") or 0
        if cat in LEVELLED and need > new["level"]:
            skipped.append(f"{name} (Lv.{need})")
            continue
        t = time.time()
        direct.call("__nwMount", None, form, uid[0], uid[1])
        r = statehook.wait_for("SC_Heros_Mount", t, timeout=5)
        if not r or r.get("error") or r.get("hero") != form or tuple(r.get("uid", ())) != uid:
            err = (r or {}).get("error")
            log.append(f"{name} not confirmed ({statehook.error_text(err) if err else r}): re-mount stopped")
            return
        done += 1
        time.sleep(1.0)
    log.append(f"{done} pieces mounted back" + (f"; left in the bag (above Lv.{new['level']}): "
                                               + ", ".join(skipped) if skipped else ""))


def _unload(hero, n, log):
    """Every piece the ninja wears to the bag (statehook nwUnloadAll); None once the replayed worn
    list is empty, else why not."""
    import direct
    if not direct.available("__nwUnloadAll"):
        return "the unequip sender isn't in this game load (next reload)"
    held = statehook.bag_held()
    cap = (statehook.latest("SC_Account_CharInfoNtf") or {}).get("bag_capacity")
    if held is None or not cap or cap - held < n + 2:
        return f"the bag can't take its {n} pieces ({(cap or 0) - (held or 0)} free)"
    t = time.time()
    rc = direct.call("__nwUnloadAll", hero)
    if rc in (None, 2):
        return f"unequip not sent ({rc})"
    for _ in range(20):
        time.sleep(0.5)
        left = ((statehook.equipment() or {}).get(hero) or {}).get("items")
        if left == []:
            log.append(f"{n} pieces taken off (to the bag)")
            return None
    r = statehook.latest("SC_Heros_Dismount") or {}
    err = r.get("error") if r.get("_t", 0) >= t else None
    return f"the gear didn't come off ({statehook.error_text(err) if err else 'still worn'})"


def run(bot):
    import direct
    import notify
    import ui
    p = plan()
    if p is None:
        return "no server data (state tap)"
    todo = [g for g, why in p if why is None]
    waiting = "; ".join(f"{g['name']}: {why}" for g, why in p if why)
    if not todo:
        return "nothing affordable" + (f" ({waiting})" if waiting else "")
    g = todo[0]
    owned = _heroes()
    before = owned.get(g["hero"]) if g["act"] == "advance" else None
    gear = (statehook.equipment() or {}).get(g["hero"]) if before else None
    worn = [(tuple(it["uid"]), it["template"], it["kind"]) for it in (gear or {}).get("items", [])]
    pre = []
    if before and any((statehook.latest("S2C_Awaken_Get_OnOff_Skill_Info") or {}).get("heroes", {}).get(g["hero"], (0, 0))):
        from modules import awaken          # error 1116 refuses an advance while one is worn
        if not awaken.strip(bot, g["hero"], pre):
            ui.to_town(bot)
            return f"{g['name']}: its awakening skills couldn't be taken off first ({'; '.join(pre)})"
        pre.append("awakening skills taken off (awaken puts them on the new form)")
    w = statehook.wallet() or {}
    gold, coupons = w.get("gold"), w.get("coupons")
    if not _open(bot):
        ui.to_town(bot)
        return "Ninja Club didn't open"
    if not direct.available("__nwEnlist"):
        ui.to_town(bot)
        return "the Name Hall sender isn't in this game load (next reload)"
    if worn:
        why = _unload(g["hero"], len(worn), pre)
        if why:
            _remount(g["hero"], worn, pre)
            ui.to_town(bot)
            return f"{g['name']}: {why}; " + "; ".join(pre)
    mode = 0 if g["act"] == "recruit" else 1
    for _ in range(3):              # 4 = its resources still loading: nothing was sent
        t = time.time()
        rc = direct.call("__nwEnlist", mode, g["hero"])
        if rc != 4:
            break
        time.sleep(2)
    if rc != 0:
        if worn:
            _remount(g["hero"], worn, pre)
        ui.to_town(bot)
        return f"{g['name']}: the Name Hall wasn't ready (nwEnlist {rc}): nothing sent; " + "; ".join(pre)
    r = statehook.wait_for("SC_HeroSLevel_EnlistRet", t, timeout=8)
    st = _load(STATE, {})
    if not r or r.get("error"):
        why = (r or {}).get("error_text") or (f"error {r.get('error')}" if r else "no reply")
        st.setdefault("failed", {})[g["name"]] = [time.time(), why]
        _save(st)
        if worn:
            _remount(g["hero"], worn, pre)
        ui.to_town(bot)
        return f"{g['name']} {g['act']} refused: {why}; " + "; ".join(pre)
    if mode == 1:
        _record_advance(g)
    info = statehook.wait_for("SC_Account_CharInfoNtf", t, timeout=10)
    time.sleep(1.5)
    w = statehook.wallet() or {}
    g1, c1 = w.get("gold"), w.get("coupons")
    if (gold is not None and g1 is not None and g1 < gold) or (coupons is not None and c1 is not None and c1 < coupons):
        open(STOPPED, "w").write(f"{time.ctime()}: gold {gold} -> {g1}, coupons {coupons} -> "
                                 f"{c1} after {g['name']}\n")
        notify.send("Ninja World bot", f"Gold or coupons changed during the Name Hall {g['act']} of "
                    f"{g['name']}: the module is stopped (data/namehall_stopped).", key="namehall-gold", every=0)
    log = pre + [f"{g['name']} {'recruited' if mode == 0 else 'advanced'} (server confirmed)"]
    new = (_heroes() or {}).get(g["form"])
    if new is None:
        log.append("the new ninja isn't in the hero list yet: it shows at the next login")
    else:
        log.append(f"now Lv.{new['level']}, " + (f"formation slot {new['position']}" if new["position"]
                                                 else "on the bench"))
    if worn:
        _remount(g["form"], worn, log)
    st.setdefault("done", {})[g["name"]] = time.time()
    st.get("failed", {}).pop(g["name"], None)
    _save(st)
    ui.to_town(bot)
    notify.send("Ninja World bot", "Name Hall: " + "; ".join(log), key=f"namehall-{g['name']}", every=0)
    return "; ".join(log) + (f" (waiting: {waiting})" if waiting else "")
