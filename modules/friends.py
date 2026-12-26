"""Friends: vitality gifts (Vitality = military orders, the scarce EXP resource; docs/vitality.md).

The Friend window (the person icon by the minimap, top right) has, at the bottom:
- "Send All": gives Vitality to every friend (CS_Friend_Share_C2S [2][0][0], no dialog). Free:
  verified 10-22 19:19, vitality 1211 before and after, SC_Friend_Share_S2C error 0 for 2
  friends, "Power attempts sent today: 2/30". Sending gains us nothing directly, but friends who
  get one tend to send back.
- "Claim Vitality": a panel listing gifts received today, with "Claim All"
  (CS_Friend_Get_Present_C2S [2][0][0]); each gift is 2 Vitality, 10 claims a day
  ("Power attempts claimed today 0/10").
Game config (client code, TProcessorFriend.ResourcesPerform_UIDispatch): 60111005 GiveCountMax = 30,
60111007 GetCountMax = 10, 60111006 OneTimesNum = 2 (Vitality per gift). So friends can add up to
20 Vitality a day, a third more than the ~60/day income once the stock is below 80.

Server messages (decoded here, read from the state hook; nothing is guessed from OCR):
- SC_Friend_Get_Share_Info_S2C (sent when the window opens): [i16 n] friends we gave to today
  ([u32, u32] id each), then [i16 n] gifts received today ([u32, u32] id, UTF name, u32 level,
  u32 IsGet).
- SC_Friend_Share_Message_S2C: a friend just sent one (id, name, level, IsGet), even with the
  window closed: the module comes back for it.
- SC_Friend_Share_S2C / SC_Friend_Get_Present_S2C: [u32 error] for Send All / Claim All.
Nothing here costs gold; no gold/coupon dialog exists on these paths. Duel, Recommends (adding
strangers) and Search are never pressed. If a send ever lowered our own Vitality, sending stops
for good (data/friends_state.json "send_costs") and Keshav gets a notification.
"""
import json
import os
import time

import ocr
import statehook
import ui
import vision
from bot import server_day

NAME = "friends"
EVERY = 30 * 60

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "friends_state.json")
ICON = (1164, 92)                   # the person icon left-below "Maps" (same game coords at any scale)
ICON_REGION = (1090, 0, 1259, 140)
TITLE_BOX = (560, 80, 720, 115)      # "Friend"
BOTTOM_BTNS = (430, 505, 860, 540)   # Claim Vitality / Send All / Recommends / Search
CLAIM_PANEL_BTN = (715, 462, 815, 497)   # "Claim All" in the Claim Vitality panel
SENT_LINE = (430, 480, 700, 505)     # "Power attempts sent today:2/30"
GIVE_MAX, GET_MAX, PER_GIFT = 30, 10, 2
NO_TAP_EVERY = 2 * 3600              # without the tap: look every 2 h


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    keep = {"send_costs": st.get("send_costs", False)}
    if st.get("day") != server_day():
        st = dict(keep, day=server_day(), opened=0, sent=0, claimed=0, received=0, added=0)
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _str(r):
    return statehook._str(r)


def share_info(payload):
    """SC_Friend_Get_Share_Info_S2C -> {"given": [ids], "received": [{id, name, level, got}]}."""
    r = statehook.Buf(payload)
    given = [(r.u32(), r.u32()) for _ in range(r.i16())]
    received = []
    for _ in range(r.i16()):
        received.append(dict(id=(r.u32(), r.u32()), name=_str(r), level=r.u32(), got=bool(r.u32())))
    return {"given": given, "received": received}


def friend_list(payload):
    """SC_Friend_LoadFriendResult (login): [u32 error][u16 n] x (u8 type, u32+u32 id, UTF name,
    u8 country, u32 level) (TUnstreamizerFriendDigest). Type 1 = friend."""
    r = statehook.Buf(payload)
    if r.u32():
        return None
    out = []
    for _ in range(r.u16()):
        out.append(dict(type=r.u8(), id=(r.u32(), r.u32()), name=_str(r), country=r.u8(), level=r.u32()))
    return out


def _error(name, after, timeout=5):
    """The u32 error of the first `name` reply after `after`: 0 = done; None = no reply / no tap."""
    d = statehook.wait_for(name, after, timeout)
    if d is None or not d.get("_raw"):
        return None
    return statehook.Buf(d["_raw"]).u32()


def _friends_count():
    d = statehook.latest("SC_Friend_LoadFriendResult")
    if not d or "_raw" not in d:
        return None
    try:
        fl = friend_list(d["_raw"])
    except Exception:
        return None
    return None if fl is None else sum(1 for f in fl if f["type"] == 1)


def _gift_waiting(st):
    """A friend sent Vitality since we last looked (the tap shows it even with the window shut)."""
    ms = statehook.messages(st.get("checked_at", 0), {"SC_Friend_Share_Message_S2C"})
    return bool(ms)


import config
MAX_FRIENDS = int(config.get("resources.max_friends", 40))
ADDS_PER_DAY = 30         # the whole server is ~30 players (12-03: Battle Points ranking), so a day covers it


def _want_adds(st):
    n = _friends_count()
    return n is not None and n < MAX_FRIENDS and st.get("added", 0) < ADDS_PER_DAY and not st.get("adds_done")


def ready(bot):
    return _should_open(_state())


def _should_open(st):
    if _want_adds(st):
        return True
    if st.get("claimed", 0) >= GET_MAX and (st.get("send_costs") or st.get("sent_done")):
        return False
    if not st.get("opened"):
        return True                             # first look today: gifts sent while we were away
    if not statehook.live():
        return time.time() - st.get("checked_at", 0) >= NO_TAP_EVERY
    return _gift_waiting(st) or (not st.get("send_costs") and not st.get("sent_done"))


def _open(bot):
    if not ui.to_town(bot):
        return None
    hit = vision.find(bot.shot(), "icon_friends", 0.9, region=ICON_REGION)
    t = time.time()
    bot.g.click(*(hit[:2] if hit else ICON))
    d = statehook.wait_for("SC_Friend_Get_Share_Info_S2C", t, timeout=5)
    time.sleep(1.0)
    img = bot.shot()
    if d is None and "friend" not in ocr.read(img, TITLE_BOX).lower():
        return None
    try:
        return share_info(d["_raw"]) if d and "_raw" in d else {}
    except Exception:
        return {}


def _send_all(bot, st, info, log, new_friends=False):
    if st.get("send_costs"):
        return
    friends = _friends_count()
    given = len(info.get("given", [])) if info else None
    # new_friends: added since the login list (which _friends_count reads), so they haven't had today's
    # gift yet: Send All again gives it to them, the likeliest prompt for them to add Pajeet back
    if not new_friends and given is not None and friends is not None and given >= min(GIVE_MAX, friends):
        st["sent_done"] = True
        log.append(f"vitality already sent to all {friends} friends today")
        return
    btn = ui.find_text(bot.shot(), BOTTOM_BTNS, "Send All")
    if not btn:
        log.append("Send All not found")
        return
    before = statehook.vitality()
    t = time.time()
    bot.g.click(*btn)
    err = _error("SC_Friend_Share_S2C", t)
    time.sleep(1.0)
    after = statehook.vitality()
    if before is not None and after is not None and after < before:
        st["send_costs"] = True                 # never seen; the client code says it's free
        import notify
        notify.send("Ninja World bot", f"Friends: Send All lowered Vitality {before} -> {after}; sending stopped",
                    key="friends-send-costs", every=86400)
        log.append(f"Send All lowered vitality {before} -> {after}: sending stopped for good")
        return
    if err == 0:
        st["sent_done"] = True
        st["sent"] = st.get("sent", 0) + 1
        line = ocr.read(bot.shot(), SENT_LINE).replace("|", " ").strip()
        log.append(f"sent vitality to every friend ({line or 'ok'})")
    elif err is None:
        log.append("Send All: no reply from the server")
    else:
        st["sent_done"] = True                  # e.g. today's 30 already used
        log.append(f"Send All: error {err} {statehook.error_text(err)}".strip())


def _claim_all(bot, st, info, log):
    received = info.get("received", []) if info else None
    if received is not None:
        st["received"] = len(received)
        got = sum(1 for g in received if g["got"])
        waiting = [g for g in received if not g["got"]]
        st["claimed"] = max(st.get("claimed", 0), got)
        if not waiting:
            log.append(f"no vitality gift waiting ({got}/{GET_MAX} claimed today)")
            return
        if got >= GET_MAX:
            log.append(f"{len(waiting)} gift(s) waiting but today's {GET_MAX} claims are used")
            return
    btn = ui.find_text(bot.shot(), BOTTOM_BTNS, "Claim Vitality")
    if not btn:
        log.append("Claim Vitality not found")
        return
    bot.g.click(*btn)
    time.sleep(1.5)
    img = bot.shot()
    claim = ui.find_text(img, CLAIM_PANEL_BTN, "Claim All")
    if not claim:
        log.append("Claim All not found")
        return
    if received is None and not ui.active(img, CLAIM_PANEL_BTN, min_sat=60):
        log.append("Claim All inactive (no tap; nothing to claim)")
        return
    before = statehook.vitality()
    t = time.time()
    bot.g.click(*claim)
    err = _error("SC_Friend_Get_Present_S2C", t)
    time.sleep(1.0)
    after = statehook.vitality()
    if err == 0:
        n = len([g for g in (received or []) if not g["got"]])
        n = min(n, GET_MAX - st.get("claimed", 0)) if received is not None else None
        if n:
            st["claimed"] = st.get("claimed", 0) + n
        gained = f"{before} -> {after}" if before is not None and after is not None else f"+{(n or 0) * PER_GIFT} expected"
        log.append(f"claimed {n if n is not None else '?'} vitality gift(s) (vitality {gained})")
    elif err is None:
        log.append("Claim All: no reply from the server")
    else:
        log.append(f"Claim All: error {err} {statehook.error_text(err)}".strip())


def add_recommended(bot, st, log):
    """More friends = more Vitality gifts (10 claims of 2 a day, but only 2 friends on 10-25). Keshav
    10-25: "yes add anyone you want the game is dead anyways". The window's Recommends list (the
    client's own request, statehook __nwFriendRecommend) is read from its reply, and each player on
    it who isn't a friend yet is added (statehook nwFriendAdd: the bytes the client writes to add
    one player), each confirmed by SC_Friend_ProcessFriendRet, up to MAX_FRIENDS / ADDS_PER_DAY.
    Nothing here costs anything; gold is checked anyway."""
    import direct
    if not _want_adds(st) or not direct.available("__nwFriendAdd"):
        return
    t = time.time()
    direct.call("__nwFriendRecommend")
    d = statehook.wait_for("SC_Friend_LoadRecommendFriendResult", t, timeout=5)
    recs = friend_list(d["_raw"]) if d and "_raw" in d else None
    if not recs:
        log.append("no recommended players" if recs == [] else "no recommend list")
        return
    have = {tuple(f["id"]) for f in (friend_list((statehook.latest("SC_Friend_LoadFriendResult") or {}).get("_raw", b"")) or [])} \
        if (statehook.latest("SC_Friend_LoadFriendResult") or {}).get("_raw") else set()
    g0 = (statehook.wallet() or {}).get("gold")
    added = []
    for f in recs:
        if tuple(f["id"]) in have or (_friends_count() or 0) + len(added) >= MAX_FRIENDS \
                or st.get("added", 0) >= ADDS_PER_DAY:
            continue
        t = time.time()
        rc = direct.call("__nwFriendAdd", f["id"][0], f["id"][1])
        if rc != 0:
            log.append(f"add not sent ({rc})")
            break
        err = _error("SC_Friend_ProcessFriendRet", t)
        g1 = (statehook.wallet() or {}).get("gold")
        if g0 is not None and g1 is not None and g1 < g0:
            log.append("STOP: gold dropped while adding friends")
            st["adds_done"] = True
            break
        if g1 is not None and g0 is not None and g1 > g0:
            g0 = g1
        if err is None:
            log.append(f"no reply to adding {f['name']}: stopped")
            break
        if err:
            log.append(f"adding {f['name']} refused ({statehook.error_text(err)})")
            st["adds_done"] = True                # a refusal (list full, a limit): again tomorrow
            break
        added.append(f"{f['name']} Lv{f['level']}")
        st["added"] = st.get("added", 0) + 1
        time.sleep(0.6)
    if added:
        log.append(f"added {len(added)} friends ({', '.join(added[:6])}{'...' if len(added) > 6 else ''})")


def _me():
    return config.char_name()


def add_players(bot, st, log):
    """Friends from the server's own player lists (12-03, Keshav "yes, build it"): Recommends had been
    empty every day since at least 11-26 and the 4 friends never sent a gift (0/10 claimed daily), so
    the arena board's players (ids: the existing nwFriendAdd) and the Battle Points ranking's (names:
    nwFriendAddByName, the window's own Add-by-name; strongest first) are added too. A friend link is
    one-way (whitelist), so gifts need them to add Pajeet back: run() then sends today's gift to the
    new friends. Each add is confirmed by SC_Friend_ProcessFriendRet; gold is checked; names tried
    today (added, unknown, refused) aren't tried again. Returns the number added."""
    import direct
    import random
    import state
    add_recommended(bot, st, log)
    if not _want_adds(st):
        return 0
    fl = friend_list((statehook.latest("SC_Friend_LoadFriendResult") or {}).get("_raw", b"")) or []
    have_ids = {tuple(f["id"]) for f in fl}
    tried = set(st.get("tried", [])) | {f["name"] for f in fl} | {_me()}
    board = (state.latest("SC_Arena_Update") or {}).get("board", [])
    ranked = sorted((state.latest("SC_FightingShow_ALLFightRankRet") or {}).get("players", []),
                    key=lambda p: -p["power"])
    todo = [("id", p) for p in board if tuple(p["id"]) not in have_ids and p["name"] not in tried]
    todo += [("name", p) for p in ranked if p["name"] not in tried
             and not any(q["name"] == p["name"] for _k, q in todo)]
    g0 = (statehook.wallet() or {}).get("gold")
    added, missing = [], []
    for kind, p in todo:
        if (_friends_count() or 0) + st.get("added", 0) >= MAX_FRIENDS or st.get("added", 0) >= ADDS_PER_DAY:
            break
        if kind == "name" and not direct.available("__nwFriendAddByName"):
            continue
        tried.add(p["name"])
        time.sleep(random.uniform(1.5, 3.0))         # a person's pace between adds
        t = time.time()
        rc = direct.call("__nwFriendAdd", *p["id"]) if kind == "id" else direct.call("__nwFriendAddByName", p["name"])
        if rc == 3:
            continue                                  # already a friend (the client's own list)
        if rc == 5:
            log.append("the friend list is full")
            st["adds_done"] = True
            break
        if rc != 0:
            log.append(f"add not sent ({rc})")
            break
        if kind == "name":
            q = statehook.wait_for("SC_Friend_InquiryFriendIDRet", t, timeout=5)
            if q is None:
                log.append(f"no reply to looking up {p['name']}: stopped")
                break
            if q.get("error"):
                missing.append(p["name"])             # renamed or gone: no add follows
                continue
        err = _error("SC_Friend_ProcessFriendRet", t)
        g1 = (statehook.wallet() or {}).get("gold")
        if g0 is not None and g1 is not None and g1 < g0:
            log.append("STOP: gold dropped while adding friends")
            st["adds_done"] = True
            break
        if g1 is not None and g0 is not None and g1 > g0:
            g0 = g1
        if err is None:
            log.append(f"no reply to adding {p['name']}: stopped")
            break
        if err:
            log.append(f"adding {p['name']} refused ({statehook.error_text(err)})")
            continue
        added.append(f"{p['name']} Lv{p['level'] % 1000}")
        st["added"] = st.get("added", 0) + 1
    else:
        st["adds_done"] = True                        # everyone on the lists tried today
    st["tried"] = sorted(tried)
    if added:
        log.append(f"added {len(added)} friends ({', '.join(added[:8])}{'...' if len(added) > 8 else ''})")
    if missing:
        log.append(f"not found by name: {', '.join(missing)}")
    return len(added)


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _open_direct():
    import direct
    if not direct.available("__nwFriendShareInfo"):
        return None
    t = time.time()
    if not _ok(direct.call("__nwFriendShareInfo")):
        return None
    d = statehook.wait_for("SC_Friend_Get_Share_Info_S2C", t, timeout=5)
    if d is None or "_raw" not in d:
        return None
    try:
        return share_info(d["_raw"])
    except Exception:
        return {}


def _send_all_direct(st, info, log, new_friends=False):
    import direct, lv100
    if st.get("send_costs") or lv100.stopped(NAME) or not direct.available("__nwFriendSendAll"):
        return False
    friends = _friends_count()
    given = len(info.get("given", [])) if info else None
    if not new_friends and given is not None and friends is not None and given >= min(GIVE_MAX, friends):
        st["sent_done"] = True
        log.append(f"vitality already sent to all {friends} friends today")
        return True
    before = statehook.vitality()
    money0 = lv100.money()
    t = time.time()
    rc = direct.call("__nwFriendSendAll")
    if rc is None:
        return False
    if not _ok(rc):
        log.append(f"Send All: not sent ({rc})")
        return True
    err = _error("SC_Friend_Share_S2C", t)
    time.sleep(0.4)
    if lv100.guard(NAME, money0, "friend Send All"):
        st["send_costs"] = True
        log.append("STOP: gold/coupons fell on Send All")
        return True
    after = statehook.vitality()
    if before is not None and after is not None and after < before:
        st["send_costs"] = True
        import notify
        notify.send("Ninja World bot", f"Friends: Send All lowered Vitality {before} -> {after}; sending stopped",
                    key="friends-send-costs", every=86400)
        log.append(f"Send All lowered vitality {before} -> {after}: sending stopped for good")
        return True
    if err == 0:
        st["sent_done"] = True
        st["sent"] = st.get("sent", 0) + 1
        log.append("sent vitality to every friend (direct)")
    elif err is None:
        log.append("Send All: no reply from the server (direct)")
    else:
        st["sent_done"] = True
        log.append(f"Send All: error {err} {statehook.error_text(err)}".strip())
    return True


def _claim_all_direct(st, info, log):
    import direct, lv100
    if lv100.stopped(NAME) or not direct.available("__nwFriendClaimAll"):
        return False
    received = info.get("received", []) if info else None
    if received is not None:
        st["received"] = len(received)
        got = sum(1 for g in received if g["got"])
        waiting = [g for g in received if not g["got"]]
        st["claimed"] = max(st.get("claimed", 0), got)
        if not waiting:
            log.append(f"no vitality gift waiting ({got}/{GET_MAX} claimed today)")
            return True
        if got >= GET_MAX:
            log.append(f"{len(waiting)} gift(s) waiting but today's {GET_MAX} claims are used")
            return True
    before = statehook.vitality()
    money0 = lv100.money()
    t = time.time()
    rc = direct.call("__nwFriendClaimAll")
    if rc is None:
        return False
    if not _ok(rc):
        log.append(f"Claim All: not sent ({rc})")
        return True
    err = _error("SC_Friend_Get_Present_S2C", t)
    time.sleep(0.4)
    if lv100.guard(NAME, money0, "friend Claim All"):
        log.append("STOP: gold/coupons fell on Claim All")
        return True
    after = statehook.vitality()
    if err == 0:
        n = len([g for g in (received or []) if not g["got"]])
        n = min(n, GET_MAX - st.get("claimed", 0)) if received is not None else None
        if n:
            st["claimed"] = st.get("claimed", 0) + n
        gained = f"{before} -> {after}" if before is not None and after is not None else f"+{(n or 0) * PER_GIFT} expected"
        log.append(f"claimed {n if n is not None else '?'} vitality gift(s) (direct, vitality {gained})")
    elif err is None:
        log.append("Claim All: no reply from the server (direct)")
    else:
        log.append(f"Claim All: error {err} {statehook.error_text(err)}".strip())
    return True


def run(bot):
    import direct, lv100
    st = _state()
    if not _should_open(st):
        return f"nothing new (sent: {'yes' if st.get('sent_done') else 'no'}, claimed {st.get('claimed', 0)}/{GET_MAX})"
    log = []
    use_direct = (not lv100.stopped(NAME)
                  and direct.available("__nwFriendShareInfo")
                  and direct.available("__nwFriendSendAll")
                  and direct.available("__nwFriendClaimAll"))
    if use_direct:
        info = _open_direct()
        st["checked_at"] = time.time()
        if info is not None:
            try:
                st["opened"] = st.get("opened", 0) + 1
                _send_all_direct(st, info, log)
                _claim_all_direct(st, info, log)
                if add_players(bot, st, log):
                    _send_all_direct(st, info, log, new_friends=True)
            finally:
                _save(st)
            return "; ".join(log)
    try:
        info = _open(bot)
        st["checked_at"] = time.time()
        if info is None:
            return "Friend window not found"
        st["opened"] = st.get("opened", 0) + 1
        _send_all(bot, st, info, log)
        _claim_all(bot, st, info, log)
        if add_players(bot, st, log):
            _send_all(bot, st, info, log, new_friends=True)
    finally:
        _save(st)
        ui.to_town(bot)
    return "; ".join(log)
