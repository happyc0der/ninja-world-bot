"""Ninja Gacha (Functions -> "Gacha"; game code Recruit; research docs/gacha.md). Keshav 10-25:
"automate the gacha function which involves drawing and then clicking through the cards to get the
bonus, the bonus is usually very strong".

A draw spends Common recruit scrolls (14111471: 1 a draw, 10 for a x10; from the Daily Task's 60-point
chest, the Gacha shop at 10 shop points each, and the milestone gifts) and gives ninja cards. The bonus
is the card album ("Archive"): Activate a card (its first copy: a flat stat for the whole army) and
Ascend it with more copies (+% for that ninja). Every step here is the client's own sender
(statehook nwRecruit*, docs/gacha.md section 4), each answered by the server:
1. the card table (SC_Recruit_Info_Ret: every card held with activated / star / copies, Ninjutsu
   score, shop points) and the milestone gifts (SC_Recruit_WarOrder_Info_Ret);
2. shop: Common scrolls for every 10 shop points (SC_Recruit_Buy_Ret);
3. draws: x10 while the main bag holds 10+ scrolls, else x1, one at a time, each checked by
   SC_Recruit_Draw_Ret and the scroll stack falling by exactly that many;
4. Activate every card with activated 0 and copies >= 1; Ascend every activated card below 5 stars
   whose copies cover the next star (3/6/10/15/21), the formation's cards first;
5. milestone gifts (normal track only) the server lists as claimable; they can hold more scrolls.
The senders exist only once the Gacha windows are built in a game load (they return 4 before): the
module opens Gacha by its Functions entry first. Gold and coupons are checked after every send
(lv100.guard: data/gacha_stopped). Never: a draw without its scrolls in the main bag, the time-limited
tab, the top-up gift track, the Mall's 150-gold scroll, the album's Recovery.
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "gacha"
EVERY = 30 * 60
STATE = os.path.join(lv100.HERE, "data", "gacha_state.json")
SCROLL = 14111471
STAR_NEED = [3, 6, 10, 15, 21]               # copies for 1-5 stars (TConfigValue 99400002)


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ready_cards(cards):
    act = [c for c in cards if not c["active"] and c["copies"] >= 1]
    up = [c for c in cards if c["active"] == 1 and c["star"] < 5 and c["copies"] >= STAR_NEED[c["star"]]]
    return act, up


def ready(bot):
    if lv100.stopped(NAME):
        return False
    st = _state()
    if lv100.count(SCROLL) >= 1:
        return True
    if time.time() < st.get("next", 0):
        return False
    act, up = _ready_cards(st.get("cards") or [])
    return bool(act or up or (st.get("point") or 0) >= 10 or st.get("gifts_ready") or not st.get("seen"))


def _built(bot, log):
    """The Gacha windows exist in this load (opening them once builds them): True / False."""
    import direct
    if not direct.available("__nwRecruitInfo"):
        log.append("the Gacha senders aren't in this game load (next reload)")
        return False
    for _ in range(2):
        t = time.time()
        rc = direct.call("__nwRecruitInfo")
        if rc == 0:
            return True
        if not ui.open_function(bot, "Gacha"):
            log.append("Gacha not found in Functions")
            ui.to_town(bot)
            return False
        statehook.wait_for("SC_Recruit_Info_Ret", t, timeout=6)
        time.sleep(1.5)
        ui.to_town(bot)
    return direct.call("__nwRecruitInfo") == 0


def _info(t):
    i = statehook.wait_for("SC_Recruit_Info_Ret", t, timeout=6)
    w = statehook.wait_for("SC_Recruit_WarOrder_Info_Ret", t, timeout=3)
    return i, w


def _send(name, args, reply, what, log):
    """One checked send: the reply (error 0), or None after logging why it stopped."""
    import direct
    before = lv100.money()
    t = time.time()
    rc = direct.call(name, *args)
    if rc != 0:
        log.append(f"{what}: not sent ({rc})")
        return None
    r = statehook.wait_for(reply, t, timeout=6)
    if lv100.guard(NAME, before, what):
        log.append("STOP: gold/coupons moved on " + what)
        raise RuntimeError("money")
    if not r or r.get("error"):
        log.append(f"{what}: refused ({(r or {}).get('error_text') or r})")
        return None
    return r


def _merge(cards, changed):
    by = {c["hero"]: c for c in cards}
    for c in changed or []:
        by[c["hero"]] = c
    return list(by.values())


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/gacha_stopped; delete it to resume)"
    st = _state()
    log, drawn, acts, ups, gifts = [], [], 0, 0, 0
    if not _built(bot, log):
        st["next"] = time.time() + 3 * 3600
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        return "; ".join(log)
    i, w = _info(time.time() - 8)
    if not i or i.get("error"):
        st["next"] = time.time() + 3600
        json.dump(st, open(STATE, "w", encoding="utf-8"))
        return f"no card table from the server ({i})"
    cards, point, score, i2 = i["cards"], i["point"], i.get("score"), None
    team = [h["hero"] for h in statehook.team() or []]
    try:
        # shop points -> Common scrolls (10 points each)
        if point >= 10:
            qty = min(point // 10, 99)
            have = lv100.count(SCROLL)
            if _send("__nwRecruitBuy", (SCROLL, qty), "SC_Recruit_Buy_Ret", f"buying {qty} scrolls", log):
                time.sleep(1)
                log.append(f"bought {lv100.count(SCROLL) - have} scrolls with shop points")
        for _ in range(60):                                   # draws, then cards, then gifts: again
            for _ in range(50):
                have = lv100.count(SCROLL)
                n = 10 if have >= 10 else 1 if have >= 1 else 0
                if not n:
                    break
                r = _send("__nwRecruitDraw", (n,), "SC_Recruit_Draw_Ret", f"a x{n} draw", log)
                if not r:
                    break
                time.sleep(1)
                if have - lv100.count(SCROLL) != n:
                    log.append(f"STOP: a x{n} draw took {have - lv100.count(SCROLL)} scrolls")
                    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + log[-1])
                    raise RuntimeError("scrolls")
                drawn += [c["hero"] for c in r["cards"]]
                cards = _merge(cards, r["cards"])
            act, up = _ready_cards(cards)
            up.sort(key=lambda c: (c["hero"] not in team, c["star"]))
            for c in act:
                r = _send("__nwRecruitActivate", (c["hero"],), "SC_Recruit_Activate_Ret", f"activating {c['hero']}", log)
                if r:
                    acts += 1
                    cards = _merge(cards, r["cards"])
            for c in up:
                r = _send("__nwRecruitUpStar", (c["hero"],), "SC_Recruit_UpStar_Ret", f"ascending {c['hero']}", log)
                if r:
                    ups += 1
                    cards = _merge(cards, r["cards"])
            t = time.time()
            import direct
            direct.call("__nwRecruitInfo")
            i2, w = _info(t)
            if i2 and not i2.get("error"):
                cards, point, score = i2["cards"], i2["point"], i2.get("score")
            claim = [g for g in (w or {}).get("gifts", []) if g["reward"] == 0]
            for g in claim:
                if _send("__nwRecruitGift", (g["id"],), "SC_Recruit_WarOrder_Reward_Ret", f"gift {g['id']}", log):
                    gifts += 1
            act, up = _ready_cards(cards)
            if not claim and not act and not up and lv100.count(SCROLL) < 1:
                break
    except RuntimeError:
        pass
    st.update(cards=cards, point=point, seen=True, score=score,
              gifts_ready=bool(w and any(g["reward"] == 0 for g in w.get("gifts", []))),
              next=time.time() + 6 * 3600)
    json.dump(st, open(STATE, "w", encoding="utf-8"))
    if drawn and not getattr(bot, "direct_only", False):
        ui.to_town(bot)                                       # a draw's result popup (only when UI was open)
    held = len(cards)
    active = sum(1 for c in cards if c["active"])
    return (f"{len(drawn)} cards drawn, {acts} activated, {ups} stars, {gifts} gifts; album {active}/{held} "
            f"active, Ninjutsu {st['score']}, shop points {point}, scrolls {lv100.count(SCROLL)}"
            + ("; " + "; ".join(log) if log else ""))
