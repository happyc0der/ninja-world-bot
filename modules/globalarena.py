"""Global Arena (Functions -> Global Arena): cross-server arena, 20 free challenges a day.

The scene shows opponents as figures standing over "No.<rank> <name>" plates; our own plate
is bottom left ("Current Rank" top right). The bot challenges the opponent ranked closest
above us (the smallest step up), and the next one up after a win.

Every fight pays an Arena Token, even a loss (live 2026-10-20: two losses to No.923, one
token each), so all 20 are used daily. Never pressed: "Add" (buys challenges with gold), "Mall". Rewards ("Receive" chest) are
claimed only in the claim window shown top left; not automated yet.

Clicking an opponent opens the same "Whether to skip battles and display results
directly?" dialog as the Arena (mapped 2026-10-20 23:30): tick "Don't remind me again",
confirm, read the result panel (modules.arena.result_screen), press Confirm.
"""
import re
import time

import numpy as np

import ocr
import statehook
import ui
import vision
from modules import arena

NAME = "globalarena"
EVERY = 3600

CHANCE_BOX = (1085, 137, 1250, 158)     # "Challenges Chance : 20"
RANK_BOX = (1085, 80, 1250, 100)        # "Current Rank : 933"
SCENE = (0, 200, 1259, 625)
FIGURE_DY = -100                        # the figure stands ~100 px above its plate
MAX_FIGHTS = 20


def _number(text):
    m = re.search(r"(\d+)", text.replace("O", "0").replace("o", "0"))
    return int(m.group(1)) if m else None


def opponents(img):
    """[(rank, x, y)] for every "No.<rank>" plate in the scene."""
    out = []
    for text, (x1, y1, x2, y2) in ocr.groups(img, SCENE):
        m = re.match(r"\s*No\.?\s*(\d+)", text)
        if m:
            out.append((int(m.group(1)), (x1 + x2) / 2 + 60, (y1 + y2) / 2))   # figure sits right of the plate centre
    return out


def _fight(bot):
    """After clicking an opponent: the skip dialog, then the result panel. Returns
    'win' / 'lose' / 'no chances' / 'no fight'."""
    end = time.time() + 60
    while time.time() < end:
        time.sleep(0.5)
        img = bot.shot()
        cancel = vision.find(img, "skipcard_cancel", 0.8)
        if cancel and not vision.find(img, "arena_skip_dialog", 0.85):
            bot.g.click(cancel[0], cancel[1])    # "buy a challenge chance?": never buy
            return "no chances"
        hit = vision.find(img, "arena_skip_dialog", 0.85)
        if hit:
            box = np.asarray(img.crop((552, 329, 568, 345)).convert("L")).astype(int)
            if (box > 150).sum() < 8:
                bot.g.click(560, 337)            # tick "Don't remind me again"
                time.sleep(0.5)
            bot.g.click(hit[0] - 20, hit[1] + 118)
            continue
        res = arena.result_screen(img)
        if res:
            arena.trail(img, f"global-{res}")
            bot.g.click(*arena.result_confirm(img))
            return res
        did = ui.battle_step(bot, "global_arena", img)
        if did == "confirm":
            return "lose" if arena.failure_glow(img) > 800 else "win"
    arena.trail(bot.shot(), "global-no-result")
    return "no fight"


def _server(since):
    """(chances left, our rank, our power, {rank: rival power}) from the server's messages since
    `since` (SC_WorldMatch_Info: CurTimes; SC_WorldMatch_UserInfo: SelfRank and every plate), any
    part None without its message. 10-26 the OCR'd chance count came back empty after 3 fights and
    the run stopped with 17 left; and it always attacked the plate just above us (No.953, 324M
    power: 20 losses a day) while No.933 above us had 1.1M."""
    info = statehook.latest("SC_WorldMatch_Info", since=since)
    user = statehook.latest("SC_WorldMatch_UserInfo", since=since)
    chances = (info["chances"], info["_t"]) if info and "chances" in info else None
    if user and "rank" in user:
        me = user.get("me") or {}
        return chances, user["rank"], me.get("power"), {p["rank"]: p["power"] for p in user["rivals"]}
    return chances, None, None, {}


FIGHT_DAYS = set(range(2, 12)) | set(range(17, 27))   # TProcessorWorldMatch: fights 2nd-11th, 17th-26th


def ready(bot):
    """Only on fight days (server clock): on the claim days (12-13, 27-28) and the rest the scene
    has no fights (10-27/28: 'No.933: no fight', 'Global Arena not found'); globalarenareward
    takes the reward on its own days."""
    import datetime as dt
    import state
    from bot import SERVER_TZ
    if dt.datetime.now(SERVER_TZ).day not in FIGHT_DAYS:
        return False
    info = state.latest("SC_WorldMatch_Info", today=True)
    if info and info.get("chances") == 0:
        return False
    return True


def run(bot):
    t_open = time.time()
    if not ui.open_function(bot, "Global Arena"):
        ui.to_town(bot)
        return "Global Arena not found"
    statehook.wait_for("SC_WorldMatch_UserInfo", t_open, timeout=20)   # a cross-server hop
    time.sleep(2)
    log = []
    starts = []                                 # when each fight was started
    for _ in range(MAX_FIGHTS):
        img = bot.shot()
        srv, mine, power, rivals = _server(t_open)
        if srv is not None:                     # the server's count, less the fights started since it
            chances = max(0, srv[0] - sum(1 for t in starts if t > srv[1]))
        else:
            chances = _number(ocr.read(img, CHANCE_BOX).split(":")[-1])
        if mine is None:
            mine = _number(ocr.read(img, RANK_BOX).split(":")[-1])
        if chances is None:
            log.append("Global Arena scene not found (chances unreadable)")
            break
        if not chances:
            log.append(f"no challenges left ({chances})")
            break
        plates = [r for r in opponents(img) if mine is None or r[0] < mine]
        if not plates:
            log.append("no opponent above us found")
            break
        # the weakest rival above us by the server's power; without it, the nearest plate as before
        above = sorted(plates, key=lambda r: (rivals.get(r[0], float("inf")), -r[0]))
        rank, x, y = above[0]
        starts.append(time.time())
        bot.g.click(x, y + FIGURE_DY)
        res = _fight(bot)
        log.append(f"No.{rank}" + (f" ({rivals[rank] / 1e6:.1f}M)" if rank in rivals else "") + f": {res}")
        if res in ("no chances", "no fight"):
            break
        time.sleep(1.5)
    ui.to_town(bot)
    return "; ".join(log)
