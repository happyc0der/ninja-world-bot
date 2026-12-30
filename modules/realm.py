"""Realms (top bar Realm): fight every round that can be fought (uses vitality; Keshav
2026-10-20, and 10-22: "realms consists of multiple screens, after doing all the daily tasks
challenge and clear (there is a skip battle option too so be careful) all of them").

Mapped 2026-10-22: one page per realm (Purplewind, Time, Frost, Magicwind, Greenspring at
Lv.95), paged with the arrows at (298,492) / (966,492); the last page says "Next page is
available at Lv.100".
A page has 5 rounds (tiles at x 390/511/633/754/876, y 492); a cleared round wears a red KO
badge. Selecting a round shows its centre button: Challenge (lit when it can be fought) and
"Cont. CHL" (VIP: never). Once every round of the last page is KO the centre button is
"Reset", which costs gold ("Do you want to spend %0 Gold to reset Dungeon Challenge
attempts?", 500): never.
Challenge asks "Whether to skip battles and display results directly?" (free; the box "Don't
remind me again" was ticked 10-22, so it may not show). Its text is read first: confirmed only
if it says nothing of a skip card, gold, coupons, spending or consuming; else cancelled and the
fight plays. A story stage on auto-play blocks every fight ("Auto playing the stage"): the module
waits for it. A loss stops realms for the day (lost_day). A whole pass (with REPLAY_KO, every
round of every realm once) is not repeated until the character's level changes (new rounds
unlock by level) or the next day; two refused challenges (no result screen; anything but
auto-play) also end the day.
Every new screen is saved to logs/realm/.

Only for the gear we need (Keshav 10-28: "realms (only for the gear we need)"): each realm's rounds
award one S.Wpn from its pool (game data, data/realm_awards.json: Purplewind tier 1 ... Greenspring and
Water tier 5, Lotus up to 6, Aqua up to 7). targets(): per formation ninja and S.Wpn slot, the best
piece that ninja can wear (S.Wpn quality <= the ninja's quality, from the server: Neji is blue, so only
Katana / Dark Mirror; Naruto purple) - wanted as the piece and as its enhance copies. A run fights only
the best wanted realm with rounds left today (highest target tier first); the other pages are skipped. Vitality
comes after the Daily Task and Jinchuriki reserves (vitalityplan).
"""
import json
import os
import re
import time

import ocr
import ui
import vision
import vitalityplan
from bot import server_day

NAME = "realm"
EVERY = 1800
MAX_PER_RUN = 30                       # a whole pass (5 realms x 5 rounds) fits in one run
REPLAY_KO = True       # Keshav 10-22: "challenge and clear all of them" daily; the earlier realms
                       # keep Challenge lit on KO'd rounds (a cost dialog stops it: see below)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIL = os.path.join(HERE, "logs", "realm")
STATE = os.path.join(HERE, "data", "realm_state.json")

TILES = [390, 511, 633, 754, 876]        # round tiles' centres (x), y = TILE_Y
TILE_Y = 492
LEFT, RIGHT = (298, 492), (966, 492)
NAME_BOX = (820, 140, 1010, 175)         # "Purplewind Realm"
CENTRE_BOX = (560, 370, 830, 415)        # Challenge / Cont. CHL / Reset
LEVEL_BOX = (100, 52, 160, 72)           # town: "Lv.95"
AUTOPLAY_BOX = (130, 104, 300, 124)      # town: "Stage auto-play in progress"
COSTS = ("card", "gold", "coupon", "spend", "consume")


def trail(img, label):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{label}.jpg"), quality=75)


def load():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


UNLOCK = {1: 30, 2: 50, 3: 70, 4: 80, 5: 90, 6: 100, 7: 110, 8: 1001, 9: 1025}   # realm page -> character level
AWARDS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "realm_awards.json")


def targets():
    """{(hero, slot): (target S.Wpn template, its tier, the realm pages offering it)} from the server's
    gear and hero records: per formation ninja and S.Wpn slot, the highest-tier piece in an unlocked
    realm's pool that the ninja can wear (S.Wpn quality <= the ninja's quality: Neji is blue (3), so
    only Katana / Dark Mirror and no fan or gourd at all; Naruto purple (4)). The target is worth
    drops while it isn't worn yet or as its own enhance copies (an Enhance step costs +0 copies of the
    same piece; a +0 tier-5 piece (840) is still weaker than a tier-2 at +6 (1,200)). None without
    the server's data."""
    import statehook
    import swpnplan
    team, lv = statehook.team(), (statehook.wallet() or {}).get("level")
    if not team or not lv:
        return None
    pools = {p["page"]: p["award"] for p in json.load(open(AWARDS, encoding="utf-8"))["realms"].values()
             if lv >= UNLOCK.get(p["page"], 999)}
    table = swpnplan.table()
    tier = lambda tpl: (table.get(str(tpl)) or {}).get("tier") or 0
    out = {}
    for h in team:
        hq = swpnplan._hero_quality(h)
        for sl in set(swpnplan.SLOT_OF_MINOR.values()):
            best = max(((tier(t), t) for pool in pools.values() for t in pool
                        if swpnplan.slot(t) == sl and swpnplan.quality(t) <= hq), default=None)
            if best:
                pages = [pg for pg, pool in pools.items() if best[1] in pool]
                fewest = min(len(pools[pg]) for pg in pages)       # the best odds for that piece
                out[(h["hero"], sl)] = (best[1], best[0], sorted(pg for pg in pages if len(pools[pg]) == fewest))
    return out


def wanted_pages():
    """Realm pages to spend on, best first: the pages offering the formation's S.Wpn targets
    (targets()), the higher the target tier the earlier (Vitality is scarce: 5 rounds x 3 per realm).
    An empty list when nothing is wanted; None without the server's data."""
    t = targets()
    if t is None:
        return None
    rank = {}
    for _tpl, tier, pages in t.values():
        for pg in pages:
            rank[pg] = max(rank.get(pg, 0), tier)
    return sorted(rank, key=lambda pg: (-rank[pg], -pg))


def _focus(wanted):
    """The wanted pages still holding a round not entered today (the server's SC_Enter_KillHeros /
    midnight notify), in wanted order; all of them without that data.
    When a wanted page (e.g. Page 8 Aqua) lies beyond the highest page reported in SC_Enter_KillHeros
    (e.g. Pages 1..6), prioritize `max_page + 1` (e.g. Page 7 Lotus) FIRST to clear & unlock it."""
    import state
    import statehook
    day = statehook.day_start()
    kh = max((d for d in (state.latest("SC_Enter_KillHeros", since=day),
                          state.latest("SC_LOBBY_KillHeros_Notify", since=day)) if d and "rounds" in d),
             key=lambda d: d["_t"], default=None)
    if kh is None:
        return list(wanted)
    max_page = max((r["round"] // 1000 % 100 for r in kh["rounds"]), default=0)
    frontier = (max_page + 1) if (max_page and any(pg > max_page for pg in wanted)) else None
    ordered = ([frontier] if frontier is not None else []) + list(wanted)
    if max_page and any(pg > max_page for pg in wanted):
        ordered.append(max_page)
    seen, out = set(), []
    for pg in ordered:
        if pg in seen:
            continue
        seen.add(pg)
        if pg == frontier or any(r["round"] // 1000 % 100 == pg and r["entered"] == 0 for r in kh["rounds"]):
            out.append(pg)
    return out


def ready(bot):
    """Skip when Vitality can't pay a round (3) or the server's realm counts (SC_Enter_KillHeros
    at the last open, the midnight SC_LOBBY_KillHeros_Notify) show every round entered today;
    a loss today waits for progression (docs/speed-polling.md). No data: look."""
    import progression
    import statehook
    st = load()
    lv = _server_level()
    wanted = wanted_pages()
    scan_key = [server_day(), lv, sorted(wanted or []), "v2"]
    if lv is not None and st.get("scanned") == scan_key:
        return False                      # this level/wanted pass was scanned today: nothing more to fight
    if st.get("lost_day") == server_day():
        return bool(st.get("lost_step")) and progression.can_try(NAME, st["lost_step"])[0]
    vit = vitalityplan.spendable("realm")      # after the Daily Task and Jinchuriki reserves
    if vit is not None and vit < 3:
        return False
    if wanted is not None and not wanted:
        return False                      # no S.Wpn from any realm is needed
    day = statehook.day_start()
    import state                                       # survives reloads (state.py)
    kh = max((d for d in (state.latest("SC_Enter_KillHeros", since=day),
                          state.latest("SC_LOBBY_KillHeros_Notify", since=day)) if d and "rounds" in d),
             key=lambda d: d["_t"], default=None)
    if kh is None:
        return True
    if wanted is None:
        return any(r["entered"] == 0 for r in kh["rounds"])
    return bool(_focus(wanted))


def in_realm(img):
    return bool(vision.find(img, "title_realms", 0.85, region=(540, 55, 740, 115)))


def autoplay(img):
    return "auto-play" in ocr.read(img, AUTOPLAY_BOX).lower().replace(" ", "-")


def level(img):
    m = re.search(r"(\d{2,3})", ocr.read(img, LEVEL_BOX, scale=4))
    return int(m.group(1)) if m else None


def _server_level():
    """Pajeet's level from the state tap (statehook.level(): the login snapshot or the level-up
    push), or None. The town OCR read nothing on 10-23, so realm stored [day, None] and skipped
    every later run with "nothing to fight at Lv.None today"."""
    import statehook
    return statehook.level()


def _mark_scanned(st, lv, wanted=None):
    """Remember that this level/wanted set was scanned today. Never store an unknown level."""
    if lv is None:
        return
    if wanted is None:
        wanted = wanted_pages()
    json.dump({**st, "scanned": [server_day(), lv, sorted(wanted or []), "v2"]}, open(STATE, "w", encoding="utf-8"))


def page_name(img):
    return " ".join(w for w in re.findall(r"[A-Za-z]+", ocr.read(img, NAME_BOX)) if len(w) > 2).lower()


def ko(img, x):
    """The tile's red KO badge: 66-129 red pixels on KO'd tiles (live shots and JPEG trails,
    2026-10-22), 0 on a tile's body. A miss only skips a round."""
    import numpy as np
    a = np.asarray(img.crop((x + 5, 452, x + 50, 478))).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return int(((r > 150) & (r - g > 80) & (r - b > 80)).sum()) >= 30


def challenge_lit(img):
    hit = vision.find(img, "realm_challenge", 0.85, region=CENTRE_BOX)
    if not hit:
        return None
    lit = ui.active(img, (int(hit[0]) - 35, int(hit[1]) - 10, int(hit[0]) + 35, int(hit[1]) + 10), 60)
    return (hit[0], hit[1]) if lit else None


def skip_dialog(bot, log):
    """Answer the "skip battles?" question if it shows: confirm only when free."""
    img = bot.shot()
    q = vision.find(img, "arena_skip_dialog", 0.85)
    if not q:
        return
    text = ocr.read(img, (int(q[0]) - 260, int(q[1]) - 60, int(q[0]) + 260, int(q[1]) + 100)).lower()
    if any(w in text for w in COSTS):
        trail(img, "skip-costs")
        c = ui.find_text(img, (int(q[0]) - 260, int(q[1]) + 60, int(q[0]) + 260, int(q[1]) + 160), "Cancel")
        if c:
            bot.g.click(*c)
        log.append("skip dialog asks for something: cancelled, fight plays")
        return
    ui.battle_step(bot, "realm", img)          # free: confirm (it remembers the choice)


def clear_stage(bot, log):
    """The realm round is a stage like the story ones: wait for it, then fight every group."""
    from modules import fights
    s, _ = fights.wait_state(bot, ("stage",), 45)
    if s != "stage":
        trail(bot.shot(), "no-stage")
        log.append("stage didn't load")
        return False
    for _ in range(fights.MAX_FIGHTS if hasattr(fights, "MAX_FIGHTS") else 12):
        result = fights.fight_once(bot, log, skip_context="realm")
        if result == "lost":
            return "lost"
        img = bot.shot()
        if in_realm(img) or fights.state(img) == "town" or result in ("cleared", "post-stage"):
            trail(img, "after-stage")
            return True
        if result == "stop":
            return False
    return False


def fight(bot, log):
    """After Challenge: a skipped fight shows its result directly, otherwise a stage loads.
    "lost", or anything else once the screen is back to the realm or the town (whether the
    round was cleared shows as its KO badge afterwards)."""
    from modules import fights
    end, waited = time.time() + 90, False
    while time.time() < end:
        img = bot.shot()
        s = fights.state(img)
        if s == "stage":
            r = clear_stage(bot, log)
            return "won" if r is True else r
        if s == "battle":
            ui.battle_step(bot, "realm", img)
        elif s == "victory":
            trail(img, "victory")
            fights.close_result(bot, img)
            return "won"
        elif s == "failure":
            trail(img, "lost")
            fights.close_result(bot, img)
            return "lost"
        elif s == "town" or in_realm(img):
            # no result screen: the game refused (its reason floats mid-screen for a moment,
            # e.g. "Auto playing the stage") - or the window closed and the stage is still
            # loading over the town (10-25 20:42: read as refused, the stage was left unfought
            # and every module after it failed "not in town" for 20 min): give it 8 s first
            if s == "town" and not waited:
                waited = True
                for _ in range(8):
                    time.sleep(1)
                    if fights.state(bot.shot()) in ("stage", "battle"):
                        break
                continue
            trail(img, "refused")
            return "back:" + ocr.read(img, (300, 250, 960, 320)).lower()
        time.sleep(1)
    trail(bot.shot(), "fight-timeout")
    return False


def _open(bot):
    return in_realm(bot.shot()) or ui.open_icon(bot, "realm", "title_realms")


def _first_page(bot):
    """Left arrow until the realm name stops changing."""
    name = page_name(bot.shot())
    for _ in range(8):
        bot.g.click(*LEFT)
        time.sleep(1.5)
        now = page_name(bot.shot())
        if now == name:
            break
        name = now
    return name


def _goto(bot, pages, want):
    """Back on page `want` (by its place in `pages`) after a fight reopened the window: from the
    page it reopened on, not from the first page (10-25: 25 replays took 13.5 min with 1-s fights,
    up to 9 arrow clicks of 1.5 s each per replay on the last page)."""
    now = page_name(bot.shot())
    if now == want:
        return True
    if now not in pages:
        now = _first_page(bot)
        if now not in pages:
            return False
    step = RIGHT if pages.index(want) > pages.index(now) else LEFT
    for _ in range(abs(pages.index(want) - pages.index(now))):
        bot.g.click(*step)
        time.sleep(1.5)
    return page_name(bot.shot()) == want


def run(bot):
    from modules import fights, quiz
    import progression
    st = load()
    if st.get("lost_day") == server_day():
        # auto progression: a lost round is tried again tomorrow, or today once our Battle Points
        # are 5% above what they were at the loss
        ok, why = progression.can_try(NAME, st["lost_step"]) if st.get("lost_step") else (False, "trying again tomorrow")
        if not ok:
            return f"lost today already: {why}"
    log0 = []
    if fights.state(bot.shot()) in ("stage", "battle", "victory", "failure"):  # resume a round left mid-way
        img = bot.shot()
        if fights.state(img) in ("victory", "failure"):
            fights.close_result(bot, img)
        if fights.state(bot.shot()) == "stage":
            clear_stage(bot, log0)
    if not ui.to_town(bot):
        return "town not found"
    img = bot.shot()
    if autoplay(img):
        return "a story stage is on auto-play (it blocks realm fights): later"
    lv = _server_level() or level(img) or quiz._last_level()
    wanted_all = wanted_pages()
    if lv is not None and st.get("scanned") == [server_day(), lv, sorted(wanted_all or []), "v2"]:
        return f"nothing to fight at Lv.{lv} today"
    if not _open(bot):
        ui.to_town(bot)
        return "Realms not found"
    time.sleep(1.5)
    # Keshav 10-22: for a wanted realm (e.g. Lotus Realm for Tier-6 S.Wpns), any spendable Vitality
    # >= 3 replays KO'd rounds daily (priority: daily > jinchuriki > wanted realms > stages).
    vit = vitalityplan.spendable("realm")      # after the Daily Task and Jinchuriki reserves
    from modules import fights as _fights
    wanted = wanted_all
    if wanted is not None:
        focus = _focus(wanted)
        wanted = set(focus[:1]) if focus else set()      # the best wanted realm with rounds left today
    replay_ko = REPLAY_KO and (vit is None or vit >= (3 if wanted else 80)) and _fights.replays_allowed()
    log, cleared, replayed, refused, pages = [], 0, 0, 0, [_first_page(bot)]
    for _ in range(10):                        # pages
        here = pages[-1]
        img = bot.shot()
        trail(img, f"page-{here.replace(' ', '-')}")
        was_ko = [ko(img, x) for x in TILES]
        pg_num = len(pages)
        # Always clear un-KO'd rounds on prerequisite pages < max(wanted_all) (e.g. Page 7 Lotus
        # to unlock Page 8 Aqua!), without skipping KO replays on the target page itself.
        unlock_needed = bool(wanted_all and pg_num < max(wanted_all) and any(not k for k in was_ko))
        if unlock_needed:
            open_rounds = [i for i in range(len(TILES)) if not was_ko[i]]
        elif wanted is not None and pg_num not in wanted:
            open_rounds = []                   # this realm's S.Wpns aren't needed
        else:
            open_rounds = [i for i in range(len(TILES)) if replay_ko or not was_ko[i]]
        for i in open_rounds:
            if cleared + replayed >= MAX_PER_RUN:
                break
            bot.g.click(TILES[i], TILE_Y)      # select the round
            time.sleep(1.2)
            img = bot.shot()
            hit = challenge_lit(img)
            if not hit:
                trail(img, f"round{i + 1}-not-challengeable")
                continue
            vit = vitalityplan.spendable("realm")      # after the Daily Task and Jinchuriki reserves
            if vit is not None and vit < 3:       # a round costs 3; at 0 a gold purchase is offered
                log.append(f"vitality {vit}: no more realm rounds until it regenerates")
                ui.to_town(bot)
                return f"{cleared} realm rounds cleared, {replayed} replayed; " + "; ".join(log[-8:])
            bot.g.click(*hit)
            time.sleep(1.5)
            img = bot.shot()
            text = ocr.read(img, (300, 180, 960, 470)).lower()
            if any(w in text for w in ("gold", "coupon", "spend", "purchase")):   # e.g. buying attempts
                c = ui.find_text(img, (300, 300, 960, 470), "cancel")
                if c:
                    bot.g.click(*c)
                trail(img, "cost-dialog")
                log.append("a cost dialog after Challenge: cancelled, stopping")
                ui.to_town(bot)
                return f"{cleared} realm rounds cleared; " + "; ".join(log[-8:])
            skip_dialog(bot, log)
            r = fight(bot, log)
            if r == "lost":
                step = f"{here} round {i + 1}"
                progression.record(NAME, step, "loss")
                json.dump({**st, "lost_day": server_day(), "lost_step": step}, open(STATE, "w", encoding="utf-8"))
                log.append(f"{here} round {i + 1} lost: no more tries today")
                ui.to_town(bot)
                return f"{cleared} cleared, {replayed} replayed; " + "; ".join(log[-8:])
            if isinstance(r, str) and r.startswith("back:"):
                if "auto" in r:                    # Keshav's story auto-play: try again later
                    ui.to_town(bot)
                    return f"{cleared} cleared, {replayed} replayed; story auto-play refuses realm fights: later"
                refused += 1
                log.append(f"{here} round {i + 1}: refused ({r[5:].strip()[:50]!r})")
                if refused >= 2:                   # (attempts used up, or a rule we don't know)
                    if any(k in r.lower() for k in ("vital", "vit", "enough vit")):
                        ui.to_town(bot)
                        return f"{cleared} cleared, {replayed} replayed; low vitality ({r[5:].strip()[:40]!r}): retry later"
                    _mark_scanned(st, lv, wanted_all)
                    ui.to_town(bot)
                    return f"{cleared} cleared, {replayed} replayed; challenges refused: done for today; " + "; ".join(log[-6:])
            if not (_open(bot) and _goto(bot, pages, here)):
                log.append("couldn't get back to the page")
                ui.to_town(bot)
                return f"{cleared} cleared, {replayed} replayed; " + "; ".join(log[-8:])
            time.sleep(1)
            if r != "won" and not (isinstance(r, str) and r.startswith("back:")):
                trail(bot.shot(), f"round{i + 1}-unfollowed")
            if was_ko[i]:
                replayed += r == "won"
            elif ko(bot.shot(), TILES[i]):
                cleared += 1
                log.append(f"{here} round {i + 1} cleared")
                progression.record(NAME, f"{here} round {i + 1}", "win")
            else:
                trail(bot.shot(), f"round{i + 1}-not-cleared")
                log.append(f"{here} round {i + 1}: challenged, not KO'd afterwards")
        bot.g.click(*RIGHT)
        time.sleep(1.5)
        name = page_name(bot.shot())
        if not name or name in pages:
            break                                   # the last page
        pages.append(name)
    if cleared + replayed < MAX_PER_RUN and (not wanted_all or max(wanted_all) <= len(pages) or (cleared == 0 and replayed == 0)):
        _mark_scanned(st, lv, wanted_all)
        if cleared + replayed == 0:
            log.append(f"pages {', '.join(pages)}: nothing challengeable")
    ui.to_town(bot)
    return f"{cleared} cleared, {replayed} replayed; " + "; ".join((log0 + log)[-8:])
