"""Collections (TProcessorIllustrated): permanent team-wide % multiplier on activated Collections.

- Opens via `__nwOpenIllustrated` so UI widgets & FIsResourcesLoadCompleted initialize cleanly.
- Consumes free Collections Fragments (`FIllustrated.ChapterCount`) via `__nwCollUpgrade(batch)`,
  whose AS3 helper HARDCODES `type=1` (free fragments only; gold `type=2` is impossible).
- Probed with batch=1 first, confirming exact `chapter_count` decrement by 1 and zero gold/coupon
  change (lv100.guard).
- Does NOT force-exchange enchanted/gemmed gear (only un-enchanted, un-gemmed duplicates can be
  exchanged when explicitly added later; keeps Pajeet's spare enchanted gear safe).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "collections"
EVERY = 6 * 3600
STATE = os.path.join(lv100.HERE, "data", "collections_state.json")


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st["checked_today"] = False
    return st


def _save(st):
    from bot import server_day
    st["day"] = server_day()
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    import notify
    notify.send("Ninja World bot", f"collections stopped: {msg}", key="collections-stop", every=0)
    return "STOP: " + msg


def ready(bot):
    import direct
    if lv100.stopped(NAME):
        return False
    info = statehook.latest("SC_Illustrated_LoadInfoRet")
    has_work = bool(info and (info.get("chapter_count") or 0) > 0)
    if not has_work:
        st = _state()
        has_work = (st.get("chapter_count") or 0) > 0 or not st.get("checked_today")
    return has_work and direct.available("__nwOpenIllustrated")


def _load(timeout=5):
    import direct
    t = time.time()
    direct.call("__nwCollLoad")
    return statehook.wait_for("SC_Illustrated_LoadInfoRet", t, timeout=timeout)


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/collections_stopped; delete it to resume)"
    if not (direct.available("__nwOpenIllustrated") and direct.available("__nwCollUpgrade")):
        return "Collections senders not in this game load"
    st = _state()
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    log = []
    spent = 0
    cur_count = st.get("chapter_count", 0)
    cur_exp = st.get("exp", 0)
    try:
        ui.to_town(bot)
        t_open = time.time()
        direct.call("__nwOpenIllustrated", None, None)
        time.sleep(2.5)
        info = statehook.wait_for("SC_Illustrated_LoadInfoRet", t_open, timeout=4)
        if not info and direct.available("__nwCollLoad"):
            info = _load(5)
        if not info or info.get("error"):
            return f"Collections load failed ({info})"
        st["checked_today"] = True
        cur_count = int(info.get("chapter_count") or 0)
        cur_exp = int(info.get("exp") or 0)
        probed = False
        for _ in range(40):
            if cur_count < 1:
                break
            batch = 1 if not probed else min(cur_count, 50)
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwCollUpgrade", batch)
            r = statehook.wait_for("SC_Illustrated_UpgradeRet", t, timeout=6) if rc == 0 else None
            time.sleep(0.3)
            problem = lv100.guard(NAME, before, "Collections free upgrade")
            if problem:
                log.append("STOP: " + problem)
                return "; ".join(log)
            if not r or r.get("error"):
                log.append(f"upgrade stopped ({(r or {}).get('error_text') or r or rc})")
                break
            # ProcessorOnUpgradeRet automatically requests CS_LoadInfoReq; anchor wait after UpgradeRet
            since = r.get("_t", t)
            info2 = statehook.wait_for("SC_Illustrated_LoadInfoRet", since, timeout=5)
            if not info2 and direct.available("__nwCollLoad"):
                info2 = _load(4)
            if not info2 or info2.get("error"):
                log.append(f"post-upgrade load missing ({info2})")
                break
            new_count = int(info2.get("chapter_count") or 0)
            new_exp = int(info2.get("exp") or cur_exp)
            if not probed and new_count != cur_count - batch:
                log.append(_stop(f"Collections frags {cur_count} -> {new_count} on batch {batch}"))
                return "; ".join(log)
            probed = True
            spent += cur_count - new_count
            cur_count, cur_exp = new_count, new_exp
    finally:
        st.update(chapter_count=cur_count, exp=cur_exp)
        _save(st)
        ui.to_town(bot)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    parts = [f"spent {spent} frags ({cur_count} left, exp={cur_exp})"]
    if bp0 and bp1 and bp1 != bp0:
        parts.append(f"BP {bp0:,} -> {bp1:,}")
    parts.extend(log)
    return "; ".join(parts)
