"""Christmas Carnival's "Christmas Match" tab (event 2026, 12/9-12/23; mapped 12-10, automated 12-11:
Keshav "always automate all the new menus"; docs/menus.md).

Five-plus daily tasks give Christmas Hearts (free heart opens); each heart opened on the 40-cell grid
gives rewards and Christmas Badges; badges buy items in the Christmas Shop. From the game data
(ActivityTask rows, key 51) the tasks are: 1 Attack Stage x5, 2 Arena Battle x5, 3 Trial x1,
5 Cumulative Consumption 1,000 gold, 6 Fortify Equipment x10, 11 Top up Gold. The bot only ever takes
1, 2, 3 and 6, whose work it does anyway (stages, arena, trials, fortify): no extra Vitality, no gold.

Tab 3, Christmas Tree Wish (from 12/14, found 12-17): one free wish a day ("Today's Free Attempts");
the bot clicks the ornament marked "Click to wish" only while the server's free count is > 0 (the
client's own check: free while Count > 0, else a 200-gold buy, whose confirmation would be cancelled).
"Auto Wish" (10x, 2,000 gold) is never pressed.

Every request is the window's own: TProcessorChristmas2016.ProcessorOnGetBoxUp(2, op, a, 0) through
statehook __nwXmas (direct.ALLOWED: ops 5 exchange, 6 accept, 7 finish only), confirmed by
SC_AllActivity_Ret error 0, with gold and coupons checked after each. A heart is opened only by
clicking its cell, so the client's own check picks the free open (FreeCount > 0) and would otherwise
raise its gold confirmation, which is cancelled; the bot clicks a cell only while the server says
hearts > 0. "Open All" (3,000 gold), "Reset" and the Top-up gift are never pressed.

The grid is a pairs game (found 12-17, TUIChristmas2_2016.MovieEnd): each heart turns over one cell;
the second cell of a turn either shows the same picture (both are won and leave the grid) or both
turn face down again. Until 12-17 the bot always turned the first face-down cell, so it flipped the
same two non-matching cells every day and won nothing. It now remembers every picture it has seen
(data/xmasmatch_state.json) and plays the pair rules in `_pick`.
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "xmasmatch"
EVERY = 20 * 60
EVENT = 2026
INFO = "SC_Christmas2_2016_LoadInfoRet"
WISH_INFO = "SC_Christmas3_2016_LoadInfoRet"
WISH_TAB = (65, 280)                            # the "Xmas Sale" balloon: Christmas Tree Wish
WISH_X, WISH_Y = (260, 348, 435, 522, 610), 528 # the five ornaments under the tree
FREE_TASKS = {1: 5, 2: 5, 3: 1, 6: 10}          # task id -> count needed (game data, 12-11)
TOP_BOX = (300, 60, 1259, 300)                  # the town's top icon rows: "Christmas coming"
MATCH_TAB = (110, 205)                          # the "Christmas Match" balloon on the window's left
CLOSE_X = (1093, 44)
# heart cells: 8 columns x 5 rows, cell i = row * 8 + col (the server's cell list order)
CELL_X0, CELL_DX, CELL_Y0, CELL_DY = 449, 56, 268, 53.3
WON = 0xFFFFFFFF                                # a cell's value once its pair is won (STATUS_GETED -1)
STATE = os.path.join(lv100.HERE, "data", "xmasmatch_state.json")
# what the badges buy, best for Battle Points first (item id -> why); each up to its shop limit
WANT = [
    (14107121, "Feather Crystal x10: RI1/wings"),
    (14101115, "Colorful Soul*10 x5: Ninja Stars"),
    (14120057, "Tsunade's Dice 50 Wins Pack: 4x Lv5 core jades + S.Wpn talismans"),
    (14107010, "Colorful Spar x10: enchant milestones"),
    (14107119, "Jade of Sage x10: jade research"),
    (14107003, "Fairy x20: Senjutsu"),
    (14107082, "Samsara Stone x20: Rinne Six Paths stars"),
]


def _event_open():
    from modules import freebies
    run = freebies.running()
    return run is None or EVENT in run


def _info(since=None):
    import state
    return state.latest(INFO, since=since, today=True)


def ready(bot):
    if lv100.stopped(NAME) or not _event_open():
        return False
    vis = statehook.event_vis(EVENT)
    if vis is False:
        return False
    d = _info()
    if not d or "tasks" not in d:
        return True                              # nothing read today yet
    for t in d["tasks"]:
        if t["id"] in FREE_TASKS and (t["status"] == 0 or t["process"] >= FREE_TASKS[t["id"]] and t["status"] == 1):
            return True
    if d["hearts"] > 0 and 0 in d["cells"]:
        return True
    if _wish_due(d):
        return True
    if _buys(d):
        return True
    # progress only arrives with the window's state (status 1 = taken, 12-11): only re-check
    # after 2 h if event ring isn't explicitly off
    lit = statehook.event_lit(EVENT)
    if lit is False:
        return False
    return bool(any(t["id"] in FREE_TASKS and t["status"] == 1 for t in d["tasks"]) and time.time() - d["_t"] > 2 * 3600)


def _wish_due(d):
    """Tab 3 is open (the tab list's state 1) and today's free wish isn't known to be used."""
    import state
    if not any(t["id"] == 3 and t["state"] == 1 for t in d.get("tabs", [])):
        return False
    w = state.latest(WISH_INFO, today=True)
    return not w or w.get("free", 0) > 0


def _wish(bot, log):
    """Today's free wishes on the Christmas Tree Wish tab (the window's own ornament click)."""
    t = time.time()
    bot.g.click(*WISH_TAB)
    w = statehook.wait_for(WISH_INFO, t, timeout=8)
    if not w:
        return log.append("the Christmas Tree Wish tab didn't answer")
    made = 0
    while w.get("free", 0) > 0 and made < 5:
        i = next((k for k, s in enumerate(w["sweets"]) if s["status"] == 1), None)
        if i is None:
            break
        money, t0 = lv100.money(), time.time()
        bot.g.click(WISH_X[i], WISH_Y)
        r = statehook.wait_for("SC_AllActivity_Ret", t0, timeout=6)
        time.sleep(1.5)
        dlg = lv100.dialog(bot.shot())
        if dlg:                                  # a gold confirmation: the wish wasn't free
            lv100.cancel(bot, dlg)
            log.append("a wish asked for gold: cancelled")
            break
        if lv100.guard(NAME, money, "a Christmas wish"):
            raise RuntimeError("gold/coupons fell on a Christmas wish")
        if not r or r.get("error"):
            log.append(f"wish: {statehook.error_text(r['error']) if r else 'no reply'}")
            break
        made += 1
        t = time.time()
        bot.g.click(*MATCH_TAB)                  # a tab switch fetches the wish tab's state again
        time.sleep(1.5)
        bot.g.click(*WISH_TAB)
        w = statehook.wait_for(WISH_INFO, t, timeout=8) or dict(w, free=w["free"] - 1)
    log.append(f"Christmas Tree Wish: {made} free wish(es); Wishing Stars {w.get('stars')}, free left {w.get('free')}")


FALLBACK_WANT = [
    (14121092, "Fate Treasure: Xmas fallback"),
    (14111425, "Talent Refine Stone: Xmas fallback"),
]


def _buys(d):
    """[(shop position, entry, label)] affordable now, saving badges for the top in-stock WANT
    item until Dec 23 (20:00 server time, or after all free tasks and hearts are spent)."""
    import datetime as dt
    from bot import SERVER_TZ, server_day
    day = server_day()
    has_free_left = ((d.get("hearts") or 0) > 0 and 0 in (d.get("cells") or [])) or any(
        t["id"] in FREE_TASKS and t["status"] in (0, 1) for t in (d.get("tasks") or []))
    late_last_day = day == "2026-12-23" and dt.datetime.now(SERVER_TZ).hour >= 20
    shop = d.get("shop") or []
    if day < "2026-12-23" or (day == "2026-12-23" and has_free_left and not late_last_day):
        top = next(
            (e for item, _label in WANT for e in shop
             if any(it[1] == item for it in e["items"]) and e["limit"] > 0),
            None,
        )
        if top is not None and d["badges"] < top["price"]:
            return []
    plan = list(WANT)
    if day >= "2026-12-22" and (not has_free_left or late_last_day or d["badges"] < 50):
        plan.extend(FALLBACK_WANT)
    out = []
    for item, label in plan:
        for i, e in enumerate(shop):
            if any(it[1] == item for it in e["items"]) and e["limit"] > 0 and e["price"] <= d["badges"]:
                out.append((i + 1, e, label))
    return out


def _open(bot):
    """Town -> the Christmas icon -> the Christmas Match tab; the tab's fresh state, or None."""
    if not ui.to_town(bot):
        return None
    from modules import freebies
    hit = freebies.xmas_icon(bot.shot())
    if not hit:
        return None
    bot.g.click(hit[0], hit[1] - 28)
    time.sleep(3.5)
    return _reload(bot)                          # via tab 1: the window can open on the Match tab itself


CARNIVAL_TAB = (65, 95)                         # the "Christmas Carnival" balloon (tab 1)


def _memory(cells):
    """{cell index: picture} of face-down cells seen before, or {} when the grid was laid out anew
    (fewer won cells than last time: a reset)."""
    try:
        with open(STATE, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    if cells.count(WON) < s.get("won", 0):
        return {}
    return {int(k): v for k, v in s.get("known", {}).items() if cells[int(k)] != WON}


def _load_extra():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _remember(known, cells, pairs):
    prev = _load_extra()
    pairs += prev.get("pairs", 0)
    data = {"known": {str(k): v for k, v in sorted(known.items())}, "won": cells.count(WON),
            "pairs": pairs, "t": time.strftime("%Y-%m-%d %H:%M:%S")}
    if prev.get("task6_bag_off"):
        data["task6_bag_off"] = prev["task6_bag_off"]
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def _mark_task6_bag_off(day):
    data = _load_extra()
    data["task6_bag_off"] = day
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def _bag_fortify_task6(d, log):
    """Xmas Task 6 (Fortify Equipment x10, Dec 21-23): when all formation gear is capped, fortify a
    low-level spare bag piece (lv <= 15, tiny silver, 0 gold) via __nwFortifyBag. Marks today off
    if the server rejects bag-item fortify."""
    import direct
    from bot import server_day
    from modules import fortify
    day = server_day()
    if day > "2026-12-23" or _load_extra().get("task6_bag_off") == day:
        return
    t6 = next((t for t in d.get("tasks") or [] if t["id"] == 6), None)
    if not t6 or t6["status"] != 1 or t6["process"] >= FREE_TASKS[6]:
        return
    if not (direct.available("__nwFortifyBag") and direct.available("__nwSmithyCD")):
        return
    my_lv = (statehook.wallet() or {}).get("level") or 0
    if not my_lv:
        return
    in_team = {h["hero"] for h in (statehook.team() or []) if h.get("in_team")}
    for hid, h in (statehook.equipment() or {}).items():
        if in_team and hid not in in_team:
            continue
        for eq in h.get("items") or []:
            if eq.get("kind") == "equipment" and (eq.get("level") or 0) < my_lv:
                return                               # formation piece still upgradeable: never steal CD
    bag = statehook.bag() or {}
    cands = [it for it in bag.values()
             if it.get("category") == "equipment" and not it.get("temporary")
             and (it.get("level") or 0) <= 15 and it.get("uid")]
    if not cands:
        return
    cands.sort(key=lambda it: (it.get("level") or 0, it.get("uid")))
    t_cd = time.time()
    direct.call("__nwSmithyCD")
    statehook.wait_for("SC_Account_CharBaseInfoUpdate", t_cd, timeout=3)
    cd = fortify._cooldown()
    need = FREE_TASKS[6] - t6["process"]
    done = 0
    ci = 0
    used_name = cands[0].get("name")
    for _ in range(need + len(cands)):
        if done >= need or ci >= len(cands):
            break
        if cd is not None and cd > fortify.CD_LIMIT:
            break
        cand = cands[ci]
        uid = cand["uid"]
        before, t0 = lv100.money(), time.time()
        rc = direct.call("__nwFortifyBag", uid[0], uid[1])
        if rc == 3:
            ci += 1                              # this spare piece reached Lv.20 cap; try next
            continue
        r = statehook.wait_for("SC_SmithyStrengthenResponse", t0, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, "xmas task 6 bag fortify", silver_max=50_000):
            raise RuntimeError("money moved unexpectedly on xmas task 6 bag fortify")
        if rc != 0 or not r or r.get("error"):
            _mark_task6_bag_off(day)
            log.append(f"task 6 bag fortify skipped (rc={rc}, r={(r or {}).get('error_text') or r})")
            break
        used_name = cand.get("name")
        done += 1
        cd = r.get("cooldown")
        time.sleep(0.25)
    if done:
        log.append(f"task 6 bag fortify x{done} ({used_name}, direct)")


def _pick(cells, known):
    """The cell to turn next. A turn's first cell: one of a remembered pair, else one never seen.
    Its second cell: the remembered mate of the face-up picture, else one never seen."""
    down = [i for i, c in enumerate(cells) if c == 0]
    unseen = [i for i in down if i not in known] or down
    up = [i for i, c in enumerate(cells) if c not in (0, WON)]
    if up:
        mate = [i for i in down if known.get(i) == cells[up[0]]]
        return (mate or unseen or [None])[0]
    seen = {}
    for i in down:
        if i in known:
            seen.setdefault(known[i], []).append(i)
    pair = [v[0] for v in seen.values() if len(v) >= 2]
    return (pair or unseen or [None])[0]


def _turned(raw):
    """SC_AllActivity_Ret for a heart open (TProcessorChristmas2016.ProcessorAllRet, op 1): [i32 event]
    [i32 error][u32 tab][i16][u32 op][u32 cell, 1-based][i32 picture][u32 the turn's first cell,
    1-based, 0 = this was the first][u32 badges won] -> (cell, picture, first or None, badges)."""
    import struct
    if len(raw) < 34:
        return None
    _ev, err, tab = struct.unpack_from(">iiI", raw, 0)
    op, cell, pic, first, badges = struct.unpack_from(">IIiII", raw, 14)
    if err or tab != 2 or op != 1 or not 1 <= cell <= 40:
        return None
    return cell - 1, pic, (first - 1 if first else None), badges


def _reload(bot, fresh=True):
    """The Match tab's state from the server: a click on the tab already shown sends nothing (12-11:
    the accepts read back as untaken), so tab 1 first, then the Match tab."""
    if fresh:
        bot.g.click(*CARNIVAL_TAB)
        time.sleep(1.5)
    t = time.time()
    bot.g.click(*MATCH_TAB)                      # a tab switch: the server sends the tab's state
    d = statehook.wait_for(INFO, t, timeout=8)
    return d if d and "tasks" in d else None


def _send(op, a, log, what):
    import direct
    money, t = lv100.money(), time.time()
    rc = direct.call("__nwXmas", 2, op, a, 0)
    if rc is None:
        log.append(f"{what}: no sender in this game load")
        return None
    r = statehook.wait_for("SC_AllActivity_Ret", t, timeout=6)
    if lv100.guard(NAME, money, what):
        raise RuntimeError(f"gold/coupons fell on {what}")
    if not r:
        log.append(f"{what}: no reply")
        return None
    if r.get("error"):
        log.append(f"{what}: refused ({statehook.error_text(r['error']) or r['error']})")
        return False
    time.sleep(0.8)
    return True


def run(bot):
    if lv100.stopped(NAME):
        return "stopped (data/xmasmatch_stopped; delete it to resume)"
    if not _event_open():
        return "Christmas Carnival not running"
    log = []
    try:
        d = _open(bot)
        if not d:
            return "the Christmas Match tab didn't open"
        # 1. finish the free tasks that are done, 2. take the free ones not yet taken
        for t in d["tasks"]:
            need = FREE_TASKS.get(t["id"])
            if need and t["status"] == 1 and t["process"] >= need:
                if _send(7, t["id"], log, f"finish task {t['id']}"):
                    log.append(f"task {t['id']} finished ({t['process']}/{need})")
        for t in d["tasks"]:
            if t["id"] in FREE_TASKS and t["status"] == 0:
                if _send(6, t["id"], log, f"accept task {t['id']}"):
                    log.append(f"task {t['id']} accepted")
                    t["status"] = 1
        _bag_fortify_task6(d, log)
        d = _reload(bot) or d                    # the hearts the finishes gave
        finished_after = False
        for t in d["tasks"]:
            need = FREE_TASKS.get(t["id"])
            if need and t["status"] == 1 and t["process"] >= need:
                if _send(7, t["id"], log, f"finish task {t['id']}"):
                    log.append(f"task {t['id']} finished ({t['process']}/{need})")
                    finished_after = True
        if finished_after:
            d = _reload(bot) or d
        # 3. open hearts while the server gives free opens (the client's own click; gold checked),
        # by the pair rules with every picture seen remembered
        opened, pairs, cells = 0, 0, list(d["cells"])
        known = _memory(cells)
        for k, c in enumerate(cells):
            if c not in (0, WON):
                known[k] = c                     # the face-up first cell of an unfinished turn
        while d["hearts"] > 0 and 0 in cells and opened < 40:
            i = _pick(cells, known)
            if i is None:
                break
            x, y = CELL_X0 + CELL_DX * (i % 8), CELL_Y0 + CELL_DY * (i // 8)
            money, t0 = lv100.money(), time.time()
            bot.g.click(x, y)
            r = statehook.wait_for("SC_AllActivity_Ret", t0, timeout=6)
            time.sleep(1.5)
            dlg = lv100.dialog(bot.shot())
            if dlg:                               # a gold confirmation: the open wasn't free
                lv100.cancel(bot, dlg)
                log.append("heart open asked for gold: cancelled, stopping")
                break
            if lv100.guard(NAME, money, "a heart open"):
                raise RuntimeError("gold/coupons fell on a heart open")
            if not r or r.get("error"):
                log.append(f"heart {i + 1}: {('refused ' + str(r.get('error'))) if r else 'no reply'}")
                break
            opened += 1
            d = dict(d, hearts=d["hearts"] - 1)
            raw = [m for m in (statehook.messages(t0, {"SC_AllActivity_Ret"}) or []) if _turned(m[3])]
            got = _turned(raw[-1][3]) if raw else None
            if not got or got[0] != i:
                log.append(f"heart {i + 1}: reply not read ({got}); stopping")
                break
            _, pic, first, badges = got
            if i in known and known[i] != pic:
                log.append(f"cell {i + 1} showed {pic}, remembered {known[i]}: the grid moved")
            known[i] = pic
            if first is None:
                cells[i] = pic
            elif known.get(first) == pic:
                cells[i] = cells[first] = WON
                known.pop(i), known.pop(first)
                pairs += 1
                log.append(f"pair won: cells {first + 1}+{i + 1} (picture {pic}, +{badges} badges)")
            else:
                cells[i] = cells[first] = 0
            _remember(known, cells, 0)
            time.sleep(1.5)                      # the turn-back animation before the next click
        if opened:
            _remember(known, cells, pairs)
            log.append(f"opened {opened} heart(s), {pairs} pair(s); {len(known)} pictures remembered")
            d = _reload(bot) or d                # the badges they gave
        # 4. badges into the shop, best first
        bought = []
        for _ in range(60):
            buys = _buys(d)
            if not buys:
                break
            pos, e, label = buys[0]
            if not _send(5, pos, log, f"exchange {label}"):
                break
            bought.append(label.split(":")[0])
            e["limit"] -= 1
            d = dict(d, badges=d["badges"] - e["price"])
        if bought:
            log.append("bought " + ", ".join(bought))
        if _wish_due(d):
            _wish(bot, log)
        log.append(f"tasks {[(t['id'], t['process'], t['status']) for t in d['tasks'] if t['id'] in FREE_TASKS]}; "
                   f"hearts {d['hearts']}, badges {d['badges']}, {d['cells'].count(0)} cells closed")
        return "; ".join(log)
    except RuntimeError as e:
        with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(e))
        return f"STOP: {e}"
    finally:
        import ocr
        if any(w in ocr.read(bot.shot(), (150, 0, 1259, 330)).lower() for w in ("christmas", "carnival", "xmas")):
            bot.g.click(*CLOSE_X)                # the window's red X (in town that spot is Activity)
            time.sleep(1.2)
        ui.to_town(bot)
