"""Small daily claims Keshav asked for (2026-10-21):

- Salary: click the profile photo -> Character Info -> Ninja Rank "Silver / Ability ... Receive"
  (the rank salary; a rank-up resets it, so it's checked every run).
- SVIP1 daily: the "SVIP1" button under the profile -> Wealth -> Daily Benefit "SVIP 1
  Claimable Daily Rewards" chest. Never "Buy" (gold) or the privilege "Claim" (not checked).
- Arena chest: Arena -> the chest top left; its label reads "OpenChest: hh:mm:ss" while
  counting down (rewards at 19:30) and "Receive" when ready.
"""
import json
import os
import re
import time

import ocr
import ui
from bot import server_day

NAME = "claims"
EVERY = 30 * 60

AVATAR = (60, 82)
SALARY_BOX = (830, 233, 910, 262)        # Character Info: "Receive" next to Silver / Ability
SVIP_BTN = (55, 168)
SVIP_CHEST = (878, 165)                  # Wealth: Daily Benefit "Rewards" chest
ARENA_CHEST = (497, 108)
STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "claims_state.json")


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day()}
    return st


def _close_popups(bot):
    for _ in range(3):
        outs = [o for o in ui.ways_out(bot.shot()) if not (o[0] > 1200 and o[1] < 50)]
        if not outs:
            return
        bot.g.click(outs[0][0], outs[0][1])
        time.sleep(1)


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def salary(bot, log):
    import direct, lv100, statehook
    if direct.available("__nwReceiveSalary") and not lv100.stopped(NAME):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwReceiveSalary")
        if _ok(rc):
            r = statehook.wait_for("SC_MilitaryRank_ReceiveSalaryRet", t, timeout=6)
            if lv100.guard(NAME, before, "military salary"):
                log.append("STOP: gold/coupons fell on military salary")
                return
            if r and r.get("result") == 0:
                if direct.available("__nwClearSalaryFlag"):
                    direct.call("__nwClearSalaryFlag")
                log.append("salary received (direct)")
            else:
                log.append(f"salary refused ({r})")
            return
    if not ui.to_town(bot):
        return
    bot.g.click(*AVATAR)
    time.sleep(2)
    img = bot.shot()
    if "character info" not in ocr.read(img, (540, 92, 730, 130)).lower():
        log.append("salary: Character Info not found")
        ui.to_town(bot)
        return
    hit = ui.find_text(img, SALARY_BOX, "Receive", exact=False)
    active = ui.active(img, SALARY_BOX, min_sat=140)
    if not hit and active:
        mr = statehook.latest("SC_MilitaryRank_MilitaryRankInfoRet") or {}
        claimed = statehook.latest("SC_MilitaryRank_ReceiveSalaryRet", since=mr.get("_t") or 0)
        if mr.get("salary_ready") and not (claimed and not claimed.get("error")):
            hit = (864, 246)
    if hit and active:
        before = ocr.read(img, (740, 228, 830, 262))
        bot.g.click(*hit)
        time.sleep(1.5)
        log.append(f"salary received ({before.replace('|', ' ').strip()})")
    else:
        log.append("salary: nothing to receive")
    ui.to_town(bot)


def svip(bot, log, st):
    import direct, lv100, statehook
    if st.get("svip"):
        return
    if direct.available("__nwConsumeVipDaily") and not lv100.stopped(NAME):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwConsumeVipDaily")
        if _ok(rc):
            r = statehook.wait_for("SC_ConsumeVip_AwardRet", t, timeout=5)
            if lv100.guard(NAME, before, "svip1 daily chest"):
                log.append("STOP: gold/coupons fell on svip1 daily chest")
                return
            if r and not r.get("error"):
                st["svip"] = True
                log.append("svip1 daily rewards claimed (direct)")
            elif r:
                et = (r.get("error_text") or "").lower()
                if any(w in et for w in ("already", "received", "claimed", "limit", "once")):
                    st["svip"] = True
                log.append(f"svip1 daily: {r.get('error_text') or r.get('error')} (direct)")
            else:
                log.append("svip1 daily: no reply (direct)")
            return
    if not ui.to_town(bot):
        return
    bot.g.click(*SVIP_BTN)
    time.sleep(2)
    if "wealth" not in ocr.read(bot.shot(), (520, 62, 680, 100)).lower():
        log.append("svip: Wealth not found")
        ui.to_town(bot)
        return
    bot.g.click(*SVIP_CHEST)
    time.sleep(2)
    text = ocr.read(bot.shot(), (300, 150, 960, 520)).lower()
    _close_popups(bot)
    st["svip"] = True
    log.append("svip1 daily rewards claimed" + (" (already claimed)" if "already" in text else ""))
    ui.to_town(bot)


def chest_ready(img):
    """The chest shows "Receive" across it when it can be opened (the countdown text below it
    is outlined and unreadable for OCR, so only "Receive" is looked for, with contrast)."""
    from PIL import ImageOps
    c = ImageOps.autocontrast(img.crop((430, 125, 565, 170)).convert("L")).convert("RGB")
    t = (ocr.read(c, scale=4) + " " + ocr.read(ImageOps.invert(c), scale=4)).lower()
    return "receive" in t or "recei" in t


def arena_chest(bot, log, st):
    import direct, lv100, state, statehook
    # checked every run (no day flag): yesterday's chest can still be waiting after midnight
    if direct.available("__nwArenaReward") and not lv100.stopped(NAME):
        arena = max((d for d in (statehook.latest("SC_Arena_Update") or state.latest("SC_Arena_Update"),
                                 statehook.latest("SC_Enter_Arena") or state.latest("SC_Enter_Arena")) if d),
                    key=lambda d: d["_t"], default=None)
        srv_box_ready = bool(arena and arena.get("box_type") == 1)
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwArenaReward")
        if rc == 2:
            if srv_box_ready:
                log.append("arena chest: direct returned 2 while server box_type==1; trying UI")
            else:
                st["chest_retry_at"] = time.time() + 3600
                log.append("arena chest: not ready (server BoxType != 1, direct)")
                return
        elif _ok(rc):
            r = statehook.wait_for("SC_Arena_GetReward_Ret", t, timeout=5)
            if lv100.guard(NAME, before, "arena chest"):
                log.append("STOP: gold/coupons fell on arena chest")
                return
            if r and not r.get("error"):
                st["arena_chest"] = True
                st["arena_chest_at"] = time.time()
                log.append("arena chest received (direct)")
            else:
                st["chest_retry_at"] = time.time() + 3600
                log.append(f"arena chest: refused/no reply ({r})")
            return
    if not ui.open_icon(bot, "arena", "title_arena"):
        log.append("arena chest: Arena not found")
        ui.to_town(bot)
        return
    time.sleep(1.5)
    if not chest_ready(bot.shot()):
        st["chest_retry_at"] = time.time() + 3600
        log.append("arena chest: not ready (opens at 19:30 game time); next look in an hour")
    else:
        bot.g.click(*ARENA_CHEST)
        time.sleep(2)
        _close_popups(bot)
        st["arena_chest"] = True
        st["arena_chest_at"] = time.time()
        log.append("arena chest received")
    ui.to_town(bot)


def _due():
    """{"salary", "svip", "chest"} -> True when the server says it's claimable, from the login
    messages (DB-backed via state.latest so brief tap blips don't force UI clicks); None if unseen."""
    import state
    import statehook as S
    day = S.day_start()
    rank = S.latest("SC_MilitaryRank_MilitaryRankInfoRet") or state.latest("SC_MilitaryRank_MilitaryRankInfoRet")
    vip = S.latest("SC_ConsumeVip_InfoRet") or state.latest("SC_ConsumeVip_InfoRet")
    arena = max((d for d in (S.latest("SC_Arena_Update") or state.latest("SC_Arena_Update"),
                             S.latest("SC_Enter_Arena") or state.latest("SC_Enter_Arena")) if d),
                key=lambda d: d["_t"], default=None)
    if not (rank and vip and arena) or "salary_ready" not in rank:
        return None
    st = _state()
    salary = ((rank["_t"] < day or rank["salary_ready"])
              and not (S.latest("SC_MilitaryRank_ReceiveSalaryRet", since=max(rank["_t"], day))
                       or state.latest("SC_MilitaryRank_ReceiveSalaryRet", since=max(rank["_t"], day)))
              and time.time() >= st.get("salary_retry_at", 0))
    svip = (vip["_t"] < day or vip.get("daily_award")) and not st.get("svip")
    claimed = S.latest("SC_Arena_GetReward_Ret") or state.latest("SC_Arena_GetReward_Ret")
    last = max(claimed["_t"] if claimed else 0, st.get("arena_chest_at", 0))
    chest = (arena.get("box_type") == 1 and arena["_t"] > last
             and time.time() >= st.get("chest_retry_at", 0))
    return dict(salary=bool(salary), svip=bool(svip), chest=bool(chest))


def ready(bot):
    import statehook
    due = _due()
    if due is None:
        return statehook.live()
    return any(due.values())


def run(bot):
    import statehook
    st = _state()
    log = []
    due = _due() or dict(salary=True, svip=True, chest=True)
    t0 = time.time()
    if due["salary"]:
        salary(bot, log)
        r = statehook.latest("SC_MilitaryRank_ReceiveSalaryRet", since=t0)
        if r is not None and log and "STOP" not in log[-1]:  # the server's word over the click
            log[-1] = "salary received" if r.get("result") == 0 else f"salary refused ({r.get('result')})"
            st.pop("salary_retry_at", None)
        elif r is None and log and "STOP" not in log[-1]:
            st["salary_retry_at"] = time.time() + 3600
    if due["svip"]:
        svip(bot, log, st)
    if due["chest"]:
        arena_chest(bot, log, st)
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    return "; ".join(log) or "nothing claimable (server)"
