"""Jinchuriki Battle (Functions -> "Jinchuriki Battle", Lv.90; docs/jinchuriki-battle.md, mapped
live 10-25: shots/jb-*.png). Keshav 10-25: "automate jinchuriki battle too".

A PvP territory map: 200 pages of 9 tailed beasts; a player holds one at a time and it drops Points
every 5 minutes (spent in the feature's Mall). The page comes from SC_SummonBattle_Field_Ret (sent
on open and on every page change): each beast's holder (0/0 = empty), end time, our Points and the
page holding our beast (my_page). A cell's "Info" opens its panel (client-only): the occupation
length (8H / 16H / 24H = 20 / 40 / 60 Vitality, measured live 10-25) and one button: "Capture" on an
empty beast, "Snatch" on someone else's (a PvP fight: NEVER), the release on ours.
Each run:
1. Our beast (my_page > 0): once its end time has passed, release it (its panel's button, then the
   confirm), checked by SC_SummonBattle_Finish_Ret (seconds held, Points); before that, nothing.
2. No beast: page through the map (the arrow: one page request each, up to PAGES_PER_RUN, carrying
   on from where the last run stopped) to the first empty beast, highest output first (slot 1 is a
   page's best), tick 24H, press "Capture" (only when the panel's button says that), checked
   by SC_SummonBattle_Occupy_Ret error 0 and fight 0, then the page showing us in that slot.
Gold and coupons are checked after every press (lv100.guard: data/jbattle_stopped); Vitality may
fall by the option's cost only.
3. The Mall (Keshav 10-25): the Points go to Colorful Spar up to a stock of SPAR_STOCK, then to
   Jade of Sage, by the client's own buy (statehook nwSummonBuy), each confirmed.
Never: "Snatch", the other Mall rows, options on someone else's beast.
"""
import json
import os
import time

import lv100
import ocr
import statehook
import ui

NAME = "jbattle"
EVERY = 30 * 60
STATE = os.path.join(lv100.HERE, "data", "jbattle_state.json")
import config
TITLE = (540, 10, 720, 44)                  # "Jinchuriki Battle"
# each slot's "Info" button (slot 1 = the page's best: the 10-tails statue in the middle)
SLOT_CELL = {1: (624, 322), 2: (273, 333), 3: (483, 480), 4: (317, 583), 5: (941, 329), 6: (71, 400),
             7: (798, 480), 8: (985, 583), 9: (1170, 467)}
NEXT_PAGE = (705, 507)
MY_BEAST = (225, 80)                        # "My Jinchuriki": the page holding our beast
PANEL_X = (796, 95)
PANEL_BUTTON = (560, 490, 690, 525)         # Occupy / Snatch / release
OPTION = {8: (508, 333), 16: (508, 382), 24: (508, 436)}
HOURS, VITALITY = 24, {8: 20, 16: 40, 24: 60}
OCCUPY_LABELS = ("capture", "occupy")
PAGES_PER_RUN = 40


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"))


REGEN_PER_H = 2             # Vitality regenerates +1 every 30 min below 80 (docs/vitality.md)


def reserve():
    """Vitality kept back for the next capture (Keshav 10-27: "keep 60 Vitality for one 24 h
    Jinchuriki Battle capture a day; fights get the rest"): 60 while no beast of ours is held.
    During a hold (Keshav 12-04 "yes, daily captures"): 60 less the regeneration still due before the
    hold ends, so the stock reaches 60 as it expires and the next capture follows at once. Until
    12-04 it was 0 during a hold: fights spent everything, the next capture waited ~1 day to save 60
    again, and captures came every ~1.5 days (11-29, 12-01, 12-02). The 12:00/18:00 Extra Vitality
    (5, not stacking) isn't counted, so the stock arrives a little early rather than late."""
    if lv100.stopped(NAME):
        return 0
    need = VITALITY[HOURS]
    held = _state().get("held") or {}
    end = held.get("end") or (held.get("since", 0) + held.get("hours", HOURS) * 3600 if held else 0)
    left_h = (end - time.time()) / 3600
    if left_h <= 0:
        return need
    return max(0, need - int(left_h * REGEN_PER_H))


def spendable():
    """What stage fights may spend (vitalityplan: less the Daily Task and Jinchuriki reserves)."""
    import vitalityplan
    return vitalityplan.spendable("stages")


def _hours():
    """24 when the Vitality ("Orders": the server's military_orders + Extra) covers a 24 h capture
    (60), else None. 10-27 06:32-09:48 every run paged 40 pages pressing Capture with 0 Vitality,
    each refused "Not enough Orders"."""
    import vitalityplan
    v = vitalityplan.spendable("jbattle")            # the Daily Task's reserve comes first (Keshav 10-28)
    return HOURS if v is not None and v >= VITALITY[HOURS] else None


def ready(bot):
    if lv100.stopped(NAME):
        return False
    if time.time() < _state().get("next", 0):
        return False
    return _hours() is not None or _state().get("held") is not None


def _open(bot):
    t = time.time()
    if not ui.open_function(bot, "Jinchuriki Battle"):
        return None
    return statehook.wait_for("SC_SummonBattle_Field_Ret", t, timeout=8)


def _page(bot, click):
    t = time.time()
    bot.g.click(*click)
    return statehook.wait_for("SC_SummonBattle_Field_Ret", t, timeout=6)


def _panel(bot, slot):
    """Open a beast's Info panel; the button's label (letters only, lower case) or ''."""
    bot.g.click(*SLOT_CELL[slot])
    time.sleep(1.5)
    img = bot.shot()
    return "".join(ch for ch in ocr.read(img, PANEL_BUTTON).lower() if ch.isalpha()), img


def _close_panel(bot):
    bot.g.click(*PANEL_X)
    time.sleep(1)


def _release(bot, page, mine, log):
    label, img = _panel(bot, mine["slot"])
    if label in ("snatch",) + OCCUPY_LABELS or not label:
        _close_panel(bot)
        log.append(f"our beast's panel shows '{label}': nothing pressed")
        return False
    before = lv100.money()
    t = time.time()
    bot.g.click((PANEL_BUTTON[0] + PANEL_BUTTON[2]) / 2, (PANEL_BUTTON[1] + PANEL_BUTTON[3]) / 2)
    time.sleep(1.5)
    img = bot.shot()
    # "Confirmed to released tailed beast?": its OK (a gold dialog would carry "gold": never)
    groups = [(g.strip().lower(), b) for g, b in ocr.groups(img, lv100.CENTRE) if g.strip()]
    words = " ".join(g for g, _ in groups)
    if "gold" in words or "coupon" in words:
        lv100.cancel(bot, groups)
        log.append("the release asked for gold: cancelled")
        return False
    ok = next((b for g, b in groups if g in ("ok", "confirm", "yes")), None)
    if ok:
        bot.g.click((ok[0] + ok[2]) / 2, (ok[1] + ok[3]) / 2)
    r = statehook.wait_for("SC_SummonBattle_Finish_Ret", t, timeout=6)
    if lv100.guard(NAME, before, "a release"):
        log.append("STOP: money moved on a release")
        return False
    log.append(f"released page {page} slot {mine['slot']}: {r}" if r else "release: no reply")
    return bool(r)


def _ours(since, page, slot):
    """Our name on that slot in the field the client asks for right after an occupy (10-28 20:48 the
    reply's third word was 1, read as "a fight", while the field showed Pajeet on page 4 slot 8)."""
    me = config.char_name()
    f = statehook.wait_for("SC_SummonBattle_Field_Ret", since, timeout=4) or {}
    return bool(me) and f.get("my_page") == page and any(b["slot"] == slot and b["name"] == me
                                                         for b in f.get("beasts", []))


def _occupy(bot, st, d, log):
    """Page forward from the window's page to the first page with an empty beast and occupy its best one."""
    if _hours() is None:
        import state
        state.need(NAME, "vitality", "Vitality for a 24 h capture", statehook.vitality(), VITALITY[HOURS])
        log.append(f"Vitality {statehook.vitality()}: saving up to the {VITALITY[HOURS]} a 24 h capture needs; no paging")
        st["next"] = time.time() + 1800
        return
    page = first = d["beasts"][0]["page"] if d.get("beasts") else 1
    # every page from the one the window opens on (there's no jump to a page: a saved "resume from
    # page 41" made each run turn 40 pages from page 1 and stop at 41 unlooked, 10-27/28, 19 runs)
    for _ in range(PAGES_PER_RUN):
        empties = [b for b in d.get("beasts", []) if b["empty"]]
        if empties:
            best = min(empties, key=lambda b: b["slot"])
            label, img = _panel(bot, best["slot"])
            # an empty beast's button reads "Capture" (10-26 live; the client calls it BTN_Occupy);
            # someone else's reads "Snatch" (never): only on a slot the server lists as empty
            if label not in OCCUPY_LABELS:
                _close_panel(bot)
                log.append(f"page {page} slot {best['slot']}: the panel says '{label}', not Capture")
            else:
                hours = _hours()
                if hours is None:
                    _close_panel(bot)
                    log.append(f"Vitality {statehook.vitality()}: below the {VITALITY[HOURS]} a 24 h capture needs")
                    st["next"] = time.time() + 1800
                    return
                bot.g.click(*OPTION[hours])
                time.sleep(0.6)
                before = lv100.money()
                vit0 = (statehook.wallet() or {}).get("military_orders")
                t = time.time()
                bot.g.click((PANEL_BUTTON[0] + PANEL_BUTTON[2]) / 2, (PANEL_BUTTON[1] + PANEL_BUTTON[3]) / 2)
                r = statehook.wait_for("SC_SummonBattle_Occupy_Ret", t, timeout=6)
                if lv100.guard(NAME, before, "an occupy"):
                    log.append("STOP: money moved on an occupy")
                    return
                vit1 = (statehook.wallet() or {}).get("military_orders")
                if not r or r.get("error"):
                    why = (r or {}).get("error_text") or str(r)
                    log.append(f"page {page} slot {best['slot']}: occupy refused ({why})")
                    _close_panel(bot)
                    if "order" in why.lower() or "vitality" in why.lower():
                        st["next"] = time.time() + 1800     # every page would refuse the same
                        return
                elif r.get("fight") and not _ours(t, page, best["slot"]):
                    log.append(f"page {page} slot {best['slot']}: the occupy started a fight (someone took it first)")
                    lv100.fight(bot, "jbattle", lambda im: lv100.title(im, TITLE, "jinchuriki"))
                    st["next"] = time.time() + 3600
                    return
                else:
                    import state
                    state.clear_need(NAME, "vitality")
                    st["held"] = dict(page=page, slot=best["slot"], since=time.time(), hours=hours)
                    st["next"] = time.time() + hours * 3600 + 120
                    log.append(f"occupied page {page} slot {best['slot']} (level {best.get('level')}) for "
                               f"{hours}h; Vitality {vit0} -> {vit1}")
                    if vit0 is not None and vit1 is not None and vit0 - vit1 > VITALITY[hours]:
                        with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"Vitality {vit0} -> {vit1} for one occupy")
                        log.append(f"STOP: Vitality fell more than {VITALITY[hours]}")
                    return
        d = _page(bot, NEXT_PAGE)
        if not d or d.get("error"):
            log.append(f"page {page + 1}: no page reply ({d})")
            return
        page = d["beasts"][0]["page"] if d.get("beasts") else page + 1
        if page >= 200:
            break
    st.pop("scan", None)
    st["next"] = time.time() + 1800
    log.append(f"no empty beast on pages {first}-{page}")


SPAR, SAGE = 14107010, 14107119            # Mall: Colorful Spar 100 Points, Jade of Sage 200
PRICE = {SPAR: 100, SAGE: 200}
SPAR_STOCK = 1000                           # shops-plan: enchant needs ~575 more; the rest to Sage


def _mall(points, log):
    """Keshav 10-25: Points on Colorful Spar first, then Jade of Sage. The client's own Mall buy
    (statehook nwSummonBuy: [u32 item][u32 qty], Points only), each confirmed by
    SC_SummonBattle_Buy_Ret error 0 and the bag; gold/coupons checked after each (lv100.guard)."""
    import direct
    if not points or points < PRICE[SPAR] or not direct.available("__nwSummonBuy"):
        return
    for item, want in ((SPAR, max(0, SPAR_STOCK - lv100.count(SPAR))), (SAGE, 999)):
        qty = min(points // PRICE[item], want, 999)
        if qty < 1:
            continue
        have, before, t = lv100.count(item), lv100.money(), time.time()
        rc = direct.call("__nwSummonBuy", item, qty)
        r = statehook.wait_for("SC_SummonBattle_Buy_Ret", t, timeout=6) if rc == 0 else None
        if lv100.guard(NAME, before, "a Mall buy"):
            log.append("STOP: money moved on a Mall buy")
            return
        if rc != 0 or not r or r.get("error"):
            log.append(f"Mall: {qty} x {item} not bought ({rc}, {r})")
            return
        time.sleep(1)
        got = lv100.count(item) - have
        points -= qty * PRICE[item]
        log.append(f"Mall: {got} {'Colorful Spar' if item == SPAR else 'Jade of Sage'} for {qty * PRICE[item]} Points")


def _run_direct(bot, st, log):
    """Zero-UI Jinchuriki Battle using __nwSummonField / __nwSummonOccupy / __nwSummonFinish."""
    import direct
    import state as _st_mod
    t0 = time.time()
    rc = direct.call("__nwSummonField", 1)
    d = statehook.wait_for("SC_SummonBattle_Field_Ret", t0, timeout=6) if rc == 0 else None
    if not d or d.get("error"):
        return False
    points0 = d.get("points")
    if d.get("my_page"):
        mp = d["my_page"]
        t1 = time.time()
        d2 = (statehook.wait_for("SC_SummonBattle_Field_Ret", t1, timeout=6)
              if direct.call("__nwSummonField", mp) == 0 else None)
        me = config.char_name()
        mine = next((b for b in (d2 or {}).get("beasts", []) if me and b["name"] == me), None)
        if not mine:
            log.append(f"my_page {mp} but our beast isn't on it (direct)")
            st["next"] = time.time() + 3600
        elif mine["end"] > time.time():
            st["held"] = dict(page=mp, slot=mine["slot"], end=mine["end"])
            st["next"] = mine["end"] + 90
            log.append(f"holding page {mp} slot {mine['slot']} until {time.strftime('%m-%d %H:%M', time.localtime(mine['end']))}"
                       f"; Points {d2.get('points')} (direct)")
        else:
            before = lv100.money()
            tf = time.time()
            rc_f = direct.call("__nwSummonFinish")
            rf = statehook.wait_for("SC_SummonBattle_Finish_Ret", tf, timeout=6) if rc_f == 0 else None
            if lv100.guard(NAME, before, "a direct release"):
                log.append("STOP: money moved on a direct release")
                _save(st)
                return True
            if rf:
                log.append(f"released page {mp} slot {mine['slot']} (direct): {rf}")
                st.pop("held", None)
                t_r = time.time()
                if direct.call("__nwSummonField", 1) == 0:
                    d = statehook.wait_for("SC_SummonBattle_Field_Ret", t_r, timeout=6) or d
                if not d.get("my_page"):
                    _occupy_direct(bot, st, d, log)
            else:
                log.append("release (direct): no reply")
                st["next"] = time.time() + 1800
    else:
        if st.get("held"):
            log.append(f"our beast on page {st['held'].get('page')} is gone; Points {points0} (direct)")
            st.pop("held", None)
        _occupy_direct(bot, st, d, log)
        st.setdefault("next", time.time() + 1800)
        if st["next"] < time.time():
            st["next"] = time.time() + 1800
    last = statehook.latest("SC_SummonBattle_Field_Ret") or d
    _mall(last.get("points"), log)
    _save(st)
    return True


def _occupy_direct(bot, st, d, log):
    import direct
    import state
    if getattr(state, "WORKER_DIRECT", False):
        log.append("worker_direct: skipping occupy (combat race guard)")
        return
    if _hours() is None:
        state.need(NAME, "vitality", "Vitality for a 24 h capture", statehook.vitality(), VITALITY[HOURS])
        log.append(f"Vitality {statehook.vitality()}: saving up to {VITALITY[HOURS]} (direct)")
        st["next"] = time.time() + 1800
        return
    page = first = d["beasts"][0]["page"] if d.get("beasts") else 1
    for _ in range(PAGES_PER_RUN):
        empties = [b for b in d.get("beasts", []) if b["empty"]]
        if empties:
            best = min(empties, key=lambda b: b["slot"])
            hours = _hours()
            if hours is None:
                st["next"] = time.time() + 1800
                return
            opt = {8: 1, 16: 2, 24: 3}[hours]
            field_id = best.get("field_id") or best.get("page") or page
            before = lv100.money()
            vit0 = (statehook.wallet() or {}).get("military_orders")
            t = time.time()
            rc = direct.call("__nwSummonOccupy", field_id, best["slot"], opt)
            r = statehook.wait_for("SC_SummonBattle_Occupy_Ret", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, "a direct occupy"):
                log.append("STOP: money moved on a direct occupy")
                return
            vit1 = (statehook.wallet() or {}).get("military_orders")
            if not r or r.get("error"):
                why = (r or {}).get("error_text") or str(r)
                log.append(f"page {page} slot {best['slot']}: occupy refused ({why}, direct)")
                if "order" in why.lower() or "vitality" in why.lower():
                    st["next"] = time.time() + 1800
                    return
            elif r.get("fight"):
                tf = time.time()
                direct.call("__nwSummonField", page)
                if not _ours(tf, page, best["slot"]):
                    log.append(f"page {page} slot {best['slot']}: occupy started a fight (direct)")
                    if not (getattr(state, "WORKER_DIRECT", False) or getattr(state, "DIRECT", None)
                            or getattr(bot, "direct_only", False)):
                        lv100.fight(bot, "jbattle", lambda im: lv100.title(im, TITLE, "jinchuriki"))
                    st["next"] = time.time() + 3600
                    return
                state.clear_need(NAME, "vitality")
                st["held"] = dict(page=page, slot=best["slot"], since=time.time(), hours=hours)
                st["next"] = time.time() + hours * 3600 + 120
                log.append(f"occupied page {page} slot {best['slot']} for {hours}h (direct); Vitality {vit0} -> {vit1}")
                if vit0 is not None and vit1 is not None and vit0 - vit1 > VITALITY[hours]:
                    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"Vitality {vit0} -> {vit1} for one occupy")
                    log.append(f"STOP: Vitality fell more than {VITALITY[hours]}")
                return
            else:
                state.clear_need(NAME, "vitality")
                st["held"] = dict(page=page, slot=best["slot"], since=time.time(), hours=hours)
                st["next"] = time.time() + hours * 3600 + 120
                log.append(f"occupied page {page} slot {best['slot']} for {hours}h (direct); Vitality {vit0} -> {vit1}")
                if vit0 is not None and vit1 is not None and vit0 - vit1 > VITALITY[hours]:
                    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"Vitality {vit0} -> {vit1} for one occupy")
                    log.append(f"STOP: Vitality fell more than {VITALITY[hours]}")
                return
        if page >= 200:
            break
        tp = time.time()
        d = (statehook.wait_for("SC_SummonBattle_Field_Ret", tp, timeout=6)
             if direct.call("__nwSummonField", page + 1) == 0 else None)
        if not d or d.get("error"):
            log.append(f"page {page + 1}: no page reply (direct)")
            return
        page = d["beasts"][0]["page"] if d.get("beasts") else page + 1
    st["next"] = time.time() + 1800
    log.append(f"no empty beast on pages {first}-{page} (direct)")


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/jbattle_stopped; delete it to resume)"
    st = _state()
    log = []
    if (direct.available("__nwSummonField") and direct.available("__nwSummonOccupy")
            and direct.available("__nwSummonFinish")):
        if _run_direct(bot, st, log):
            return "; ".join(log) or "nothing to do"
    d = _open(bot)
    if not d or d.get("error"):
        ui.to_town(bot)
        st["next"] = time.time() + 3600
        _save(st)
        return f"the Jinchuriki Battle window didn't open ({d})"
    occ_img = bot.shot()
    if "occupation finished" in ocr.read(occ_img, lv100.CENTRE).lower():
        cf = ui.find_text(occ_img, lv100.CENTRE, "Confirm") or (630, 360)
        bot.g.click(*cf)
        time.sleep(1.2)
    points0 = d.get("points")
    if d.get("my_page"):
        mp = d["my_page"]
        d2 = _page(bot, MY_BEAST) or {}
        me = config.char_name()
        mine = next((b for b in d2.get("beasts", []) if me and b["name"] == me), None)
        if not mine:
            log.append(f"my_page {mp} but our beast isn't on it")
            st["next"] = time.time() + 3600
        elif mine["end"] > time.time():
            st["held"] = dict(page=mp, slot=mine["slot"], end=mine["end"])
            st["next"] = mine["end"] + 90
            log.append(f"holding page {mp} slot {mine['slot']} until {time.strftime('%m-%d %H:%M', time.localtime(mine['end']))}"
                       f"; Points {d2.get('points')}")
        else:
            if _release(bot, mp, mine, log):
                d = _page(bot, MY_BEAST) or d
                st.pop("held", None)
                if not d.get("my_page"):
                    _occupy(bot, st, d, log)
            else:
                st["next"] = time.time() + 1800
    else:
        if st.get("held"):
            log.append(f"our beast on page {st['held'].get('page')} is gone (expired or taken); Points {points0}")
            st.pop("held", None)
        _occupy(bot, st, d, log)
        st.setdefault("next", time.time() + 1800)
        if st["next"] < time.time():
            st["next"] = time.time() + 1800
    # spend the Points (the newest page reply holds the balance; a release pays them out)
    last = statehook.latest("SC_SummonBattle_Field_Ret") or d
    _mall(last.get("points"), log)
    _save(st)
    ui.to_town(bot)
    return "; ".join(log) or "nothing to do"
