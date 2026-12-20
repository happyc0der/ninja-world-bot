"""Guild Treasure Tree (Guild -> Treasure Tree tab; unlocked at guild Lv5), mapped 2026-10-21.

- Fruits (2 silver, 2 EXP) show "Ripe" when ready; clicking a ripe one picks it (10 picks a
  day; Lv.5 fruit = 18,600 silver / EXP). They regrow as Lv.1 fruit.
- "Inject Chakra" (5 a day): feeds the tree EXP (93 at a time), then a 2-hour countdown with
  a ">>" skip next to it (gold: never pressed). A higher tree level grows better fruit.
- The Mystic Fruit and "Water All" (members' trees; the guild has no other members) are left.
"""
import time

import ocr
import ui
import vision

NAME = "treasuretree"
EVERY = 10 * 60      # Keshav: inject chakra every time its 2-hour cooldown ends

TAB = (921, 122)
FRUITS = [(445, 180), (460, 255), (740, 176), (720, 266)]
INJECT_BOX = (412, 428, 510, 458)
PICKS_BOX = (412, 383, 610, 401)


def _open(bot):
    if not vision.find(bot.shot(), "title_guild", 0.8):
        if not ui.to_town(bot):
            return False
        pos = ui.find_icon(bot.shot(), "guild")
        if not pos:
            return False
        bot.g.click(*pos)
        time.sleep(2.5)
    if not vision.find(bot.shot(), "title_guild", 0.8):
        return False
    bot.g.click(*TAB)
    time.sleep(2.5)
    bot.g.move(1150, 470)
    time.sleep(0.5)
    return "pick remains" in ocr.read(bot.shot(), PICKS_BOX).lower()


def _ripe(img):
    labels = [((x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in ocr.groups(img, (400, 140, 790, 300))
              if t.strip().lower().startswith("ripe")]
    return [f for f in FRUITS if any(abs(lx - f[0] - 18) < 30 and abs(ly - f[1] + 13) < 22 for lx, ly in labels)]


def _tree():
    """(picks left, injects left, inject cooldown end, {fruit index: mature time}) from the login
    SC_Organization_ShowRet plus the pick/inject replies since; None without the tap or before
    today's snapshot (docs/speed-polling.md). On 10-22 every pick after 14:19 was refused (881)
    while the module logged "picked": the counters were already 0."""
    import statehook as S
    t = S.latest("SC_Organization_ShowRet", since=S.day_start())
    if not t or "picks_left" not in t:
        return None
    picks, injects, cd = t["picks_left"], t["injects_left"], t["inject_cd"]
    mature = {i: f["mature"] for i, f in enumerate(t["fruits"])}  # 0-based (TBasicTreasureTree)
    for _t, name, d, _p in S.messages(t["_t"], {"SC_Organization_PickUserFruitRet", "SC_Organization_AddExpRet"}) or []:
        if not d or d.get("error"):
            continue                                   # refused: nothing changed
        if name.endswith("PickUserFruitRet"):
            picks -= 1
            mature[d["index"]] = d["mature"]
        else:
            injects -= 1
            cd = d["inject_cd"]
    gf_mature = t.get("guild_fruit_mature") or 0
    gf_picks = t.get("guild_fruit_picks") or 0
    gf_picked = t.get("picked_guild_fruit") or 0
    for _t, _n, d, _p in S.messages(t["_t"], {"SC_Organization_PickGuildFruitRet"}) or []:
        if d and not d.get("error"):
            gf_picked = 1
    return picks, injects, cd, mature, gf_mature, gf_picks, gf_picked


def _guild_fruit_ready(st, now=None):
    if st is None:
        return False
    now = time.time() if now is None else now
    _p, _i, _c, _m, gf_mature, gf_picks, gf_picked = st
    return bool(gf_mature and gf_mature <= now and gf_picks > 0 and not gf_picked)


def ready(bot):
    import direct
    st = _tree()
    if st is None:
        return True                                    # no server data: look, as before
    picks, injects, cd, mature = st[:4]
    now = time.time()
    if _EMPTY[0] == repr(st):
        return _guild_fruit_ready(st, now) and direct.available("__nwGuildFruitPick")
    return ((picks > 0 and any(m <= now for m in mature.values()))
            or (injects > 0 and cd <= now)
            or (_guild_fruit_ready(st, now) and direct.available("__nwGuildFruitPick")))


_EMPTY = [None]                          # the server state a run found nothing to do in


def _confirmed(since, name):
    import statehook as S
    return sum(1 for _t, _n, d, _p in S.messages(since, {name}) or [] if d and not d.get("error"))


def run(bot):
    import direct
    import lv100
    t0 = time.time()
    st = _tree()
    log = []
    if _guild_fruit_ready(st) and direct.available("__nwGuildFruitPick"):
        before = lv100.money()
        tg = time.time()
        rc = direct.call("__nwGuildFruitPick")
        r = __import__("statehook").wait_for("SC_Organization_PickGuildFruitRet", tg, timeout=5) if rc == 0 else None
        if lv100.guard(NAME, before, "picking the Guild Mystic Fruit"):
            return "STOP: gold/coupons changed picking Guild Mystic Fruit"
        if r and not r.get("error"):
            log.append("picked Guild Mystic Fruit")
        else:
            log.append(f"Guild Mystic Fruit pick refused ({rc}, {r})")
        st = _tree()
        if st and not ((st[0] > 0 and any(m <= time.time() for m in st[3].values())) or (st[1] > 0 and st[2] <= time.time())):
            return "; ".join(log)
    if direct.available("__nwOrgTreeShow") and direct.available("__nwOrgPickFruit") and direct.available("__nwOrgInjectChakra"):
        import statehook as S
        ts = time.time()
        rc_show = direct.call("__nwOrgTreeShow")
        if rc_show is True or (type(rc_show) is int and rc_show == 0):
            S.wait_for("SC_Organization_ShowRet", ts, timeout=4)
        st = _tree()
        if st:
            picks, injects, cd, mature = st[:4]
            now = time.time()
            picked_d = 0
            for idx in sorted(mature):
                if picks <= 0:
                    break
                if mature[idx] <= now:
                    before = lv100.money()
                    tp = time.time()
                    rc = direct.call("__nwOrgPickFruit", idx)
                    r = S.wait_for("SC_Organization_PickUserFruitRet", tp, timeout=5) if rc == 0 else None
                    if lv100.guard(NAME, before, f"picking fruit {idx}", silver_max=0):
                        return "STOP: gold/coupons changed picking fruit"
                    if r and not r.get("error"):
                        picked_d += 1
                        picks -= 1
            injected_d = False
            if injects > 0 and cd <= time.time():
                before = lv100.money()
                ti = time.time()
                rc = direct.call("__nwOrgInjectChakra")
                r = S.wait_for("SC_Organization_AddExpRet", ti, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, "injecting tree chakra", silver_max=0):
                    return "STOP: gold/coupons changed injecting tree chakra"
                injected_d = bool(r and not r.get("error"))
            if picked_d:
                log.append(f"picked {picked_d} fruit (direct)")
            if injected_d:
                log.append("injected chakra (direct)")
            if not log:
                _EMPTY[0] = repr(_tree())
            return "; ".join(log) or "nothing picked or injected (direct)"
    if not _open(bot):
        ui.to_town(bot)
        return "; ".join(log + ["Treasure Tree not found"])
    if st is None or st[0] > 0:
        for fx, fy in _ripe(bot.shot()):
            bot.g.click(fx, fy)
            time.sleep(1.8)
    hit, img = None, None
    for _ in range(4):
        # the button sits where the cooldown and its gold ">>" skip show the rest of the time:
        # only text that names the button counts, never one with a countdown in it (10-25 20:48
        # the server had an inject due and the exact "Inject Chakra" read missed the button)
        img = bot.shot()
        for text, (x1, y1, x2, y2) in ocr.groups(img, INJECT_BOX):
            t = text.lower()
            if ("inject" in t or "chakra" in t) and ":" not in t and not any(ch.isdigit() for ch in t):
                hit = ((x1 + x2) / 2, (y1 + y2) / 2)
        if hit:
            break
        time.sleep(1)
    left = ocr.read(img, (412, 460, 610, 480))
    # decide on the tree as it is now: the snapshot read before opening can be hours old (10-25
    # 11:03 and 12:02 left an active Inject Chakra button unpressed), so take the one the opening
    # brought if any, and the button + "Today's inject remains: N" on screen otherwise
    import statehook as S
    S.wait_for("SC_Organization_ShowRet", t0, timeout=2)
    fresh = _tree() if (S.latest("SC_Organization_ShowRet", since=t0)
                        or S.latest("SC_Organization_ShowRet", since=S.day_start())) else None
    if fresh:
        can_inject = fresh[1] > 0 and fresh[2] <= time.time()
    else:
        can_inject = bool(left.strip()) and not left.strip().endswith("0")
    if hit and can_inject:
        bot.g.click(*hit)
        time.sleep(2)
    elif can_inject:
        img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-treasuretree-noinject.png")
        log.append("an inject is due (server) but the Inject Chakra button wasn't read (screen saved)")
    ui.to_town(bot)
    picked = _confirmed(t0, "SC_Organization_PickUserFruitRet")
    injected = _confirmed(t0, "SC_Organization_AddExpRet")
    if picked:
        log.append(f"picked {picked} fruit")
    if injected:
        log.append("injected chakra")
    if not log:
        _EMPTY[0] = repr(_tree())            # don't come back until the server's tree state changes
    return "; ".join(log) or "nothing picked or injected (server)"
