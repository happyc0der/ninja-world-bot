"""Eight Gates (Functions -> Eight Gates), Keshav 2026-10-21: automate it.

The gate map shows the current gate ("Gate of Opening 1-2"), Vigor (76 on 2026-10-21) and,
over the next node (the glowing one), "Force +150 / Requirement 120 Vigor". Opening a node
spends Vigor only, so the bot clicks it as soon as Vigor covers the requirement.
Vigor comes from "Lee's Guide" (button top left; mapped 2026-10-21, costs from the game's
config via the game-state session): 20 attempts a day shared by three guides. Gentle Guide
costs SILVER, rising with each press of the day: 100K, 200K, 200K, 300K, 300K, 400K, 400K,
500K, 500K, 600K, 700K, 800K, 900K, 1M, 1.5M ... 5M. Each press asks "Would you like to spend
<N>Silver to guide Gentle Guide?" and then shows a treasure (e.g. Purple: Vigor 18 +
S.Ability) with "Stop" ("Receive current rewards directly": free) beside "Double" (100 gold)
and "100% Double" (200 gold). The bot uses all 20 daily attempts on Gentle Guide (Keshav 10-22:
"i want all 20 attempts to be gentle guide and use silver for it"; ~24.9M silver a day), the
cost judged by the Attempts counter, not the dialog's number (OCR split "100000" into "1"),
and takes each treasure with Stop.
Never: Nightmare / Hellish Guide (50 / 100 gold-or-coupons), Purchases, Double, "Don't remind
me again".
"""
import os
import re
import time

import ocr
import ui

NAME = "eightgates"
EVERY = 2 * 60 * 60

VIGOR_BOX = (520, 183, 650, 205)
GUIDE_TOGGLE = (91, 105)                 # "Lee's Guide" <-> "Open the Eight Gates"
GENTLE = (395, 500)
ATTEMPTS_BOX = (500, 70, 650, 100)       # "Attempts: 19" (a tighter box reads nothing)
GENTLE_COST = [100_000, 200_000, 200_000, 300_000, 300_000, 400_000, 400_000, 500_000, 500_000,
               600_000, 700_000, 800_000, 900_000, 1_000_000, 1_500_000, 2_000_000, 2_500_000,
               3_000_000, 4_000_000, 5_000_000]
# Keshav 11-04 (docs/bp-plan.md): 14 of the 20 presses cost 7.2M of the 24.9M; the silver saved goes to chakra
import config
MAX_GUIDE_COST = int(config.get("resources.eightgates_max_guide_cost", 5_000_000))
MAP_BOX = (495, 130, 1150, 530)
TRAIL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "eightgates")


def _open(bot):
    if not ui.open_function(bot, "Eight Gates"):
        return False
    time.sleep(1)
    bot.g.move(1230, 600)
    time.sleep(0.5)
    return "eight gates" in ocr.read(bot.shot(), (540, 10, 720, 42)).lower()


def _num(text):
    nums = re.findall(r"\d+", text)          # the box can include the word "Vigor": no O->0 here
    return int(nums[-1]) if nums else None


def _orange_number(img, box):
    """The number in outlined orange text ("Requirement 120 Vigor"), which plain OCR can't
    read: keep only the orange pixels, black on white, and read a few mask strengths."""
    import collections
    import numpy as np
    from PIL import Image, ImageFilter
    c = img.convert("RGB").crop(box)
    a = np.asarray(c).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    votes = collections.Counter()
    for lo, d, thicken in ((110, 60, False), (120, 70, True), (100, 60, False)):
        m = (r > lo) & (r - b > d) & (r > g + 30)
        out = Image.fromarray(np.where(m, 0, 255).astype("uint8")).resize((c.width * 4, c.height * 4), Image.LANCZOS)
        if thicken:
            out = out.filter(ImageFilter.MinFilter(3))
        pad = Image.new("L", (out.width + 80, out.height + 80), 255)
        pad.paste(out, (40, 40))
        pad = pad.convert("RGB")
        m2 = re.search(r"(\d{2,4})\D{0,3}V", ocr.read(pad, (0, 0, pad.width, pad.height), scale=1))
        if m2:
            votes[int(m2.group(1))] += 1
    best = votes.most_common(1)
    return best[0][0] if best and best[0][1] >= 2 else None    # two readings must agree


def _requirement(img):
    """(required vigor, node centre) from the label over the next node: "Requirement 120 Vigor"."""
    groups = ocr.groups(img, MAP_BOX)
    for t, (x1, y1, x2, y2) in groups:
        if t.lower().replace(" ", "").startswith(("requirement", "reauirement", "requlrement", "requitement")):
            need = _orange_number(img, (int(x1) - 4, int(y1) - 6, int(x1) + 131, int(y2) + 6))
            return need, ((x1 + x2) / 2 + 10, y2 + 30)
    for t, (x1, y1, x2, y2) in groups:            # OCR can skip the line: it sits under "Force +150"
        if re.search(r"\+\s*\d", t):
            box = (int(x1) - 4, int(y2) + 1, int(x1) + 131, int(y2) + 22)
            return _orange_number(img, box), (x1 + 44, y2 + 45)
    return None, None


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=80)


TOGGLE_BOX = (25, 90, 160, 122)          # reads "Lee's Guide" on the gate map, "Open the Eight Gates" on the guide
STOP = (418, 514)                         # "Stop" on a treasure (Double 100 gold is at x 630: never)


def _on_guide(img):
    return "open" in ocr.read(img, TOGGLE_BOX).lower()


def _take(bot, img):
    """A treasure waiting: "Stop" = receive it (free). Returns True if taken. The caption under it
    ("Receive current rewards directly") proves it is Stop; the button's own word only reads in a
    wider crop (12-15..12-17 the old 110x35 crop read nothing, a treasure stayed up, it covered the
    Gentle Guide button and no press was made for 3 days)."""
    if "receivecurrent" not in ocr.read(img, (300, 535, 520, 575)).lower().replace(" ", ""):
        return False
    hit = ui.find_text(img, (330, 480, 500, 540), "Stop")
    if hit and abs(hit[0] - STOP[0]) > 30:
        return False                              # not where Stop sits: don't click blind
    bot.g.click(*(hit or STOP))
    time.sleep(3)
    return True


def _silver_floor(last_opened):
    """Silver floor below which Gentle Guides pause.
    While below node 10000025 (Gate 1 Hero Talent +24% Force/+8% DMG/+6% Avoid-Inj + Ninja Talent
    Slot 1 unlock; ~260-950 BP/M ROI), allow guides down to 2M silver. After 10000025, 550M."""
    return 2_000_000 if (0 < int(last_opened or 0) < 10000025) else 550_000_000


def _guide_cap():
    """(max_cost_per_press, max_daily_presses) scaled to current silver reserve:
    While below node 10000025 (Gate 1 Ultimate + Gate 2-1 Ninja Talent Slot 1), run up to 9 presses
    <=500K (2.9M/day) down to 2M silver. Otherwise: >=850M: all 20; 550M-850M: 9 <=500K; <550M: 0."""
    import state, statehook
    silver = (statehook.wallet() or {}).get("silver")
    if silver is None:
        return 0, 0
    m = state.latest("S2C_Eight_Inner_Gates_Mission") or {}
    node = int(m.get("last_opened") or 0)
    if 0 < node < 10000025 and silver >= _silver_floor(node):
        return 500_000, 9
    if silver < 550_000_000:
        return 0, 0
    if silver >= 850_000_000:
        return MAX_GUIDE_COST, GUIDES
    return 500_000, 9


def guide(bot, used=None):
    """Gentle Guide presses for Vigor (see the docstring). Returns how many were made. `used` = the
    server's presses today (S2C_Eight_Inner_Gates_Mission guides_used, sent when the gate map opens):
    the window's "Attempts: N" OCR read nothing on 10-25 13:36 / 15:37 and no press was made all
    afternoon; the counter is then only a fallback, and a press is confirmed by the server's reply."""
    import statehook
    img = bot.shot()
    if not _on_guide(img):                        # the window reopens on the guide while a treasure waits
        bot.g.click(*GUIDE_TOGGLE)
        time.sleep(2.5)
        bot.g.move(1230, 630)
        time.sleep(0.5)
        img = bot.shot()
    if _take(bot, img):                           # one left from an interrupted run
        bot.g.move(1230, 630)
        time.sleep(0.5)
        img = bot.shot()
    if not any("gentle" in t.lower() for t, _ in ocr.groups(img, (280, 525, 520, 600))):
        _trail(img, "guide-no-gentle")
        _to_map(bot)
        return 0
    max_cost, max_guides = _guide_cap()
    made = 0
    for _ in range(len(GENTLE_COST)):
        img = bot.shot()
        left = (20 - used) if used is not None else _num(ocr.read(img, ATTEMPTS_BOX))
        if left is None or left > 20 or left <= 0:
            break
        presses = 20 - left
        if presses >= max_guides or presses >= len(GENTLE_COST) or GENTLE_COST[presses] > max_cost:
            break
        bot.g.click(*GENTLE)
        time.sleep(2)
        img = bot.shot()
        text = " ".join(t for t, _ in ocr.groups(img, (440, 230, 820, 400))).lower()
        ok = ui.find_text(img, (500, 365, 620, 400), "confirm")
        if "silver to guide" not in text or "gentle" not in text or "gold" in text or "coupon" in text or not ok:
            _trail(img, "guide-dialog")
            c = ui.find_text(img, (630, 365, 740, 400), "cancel")
            if c:
                bot.g.click(*c)
            break
        t_press = time.time()
        bot.g.click(*ok)
        replied = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Cliffs", t_press, timeout=5)
        time.sleep(1.5 if replied else 3)
        if not _take(bot, bot.shot()):
            time.sleep(2)
            if not _take(bot, bot.shot()):
                _trail(bot.shot(), "guide-no-stop")
                break
        made += 1
        if used is not None:
            if not replied:
                _trail(bot.shot(), "guide-no-reply")
                break                             # the server didn't answer: don't loop blind
            used += 1
            continue
        # without server data, the counter, read up to 3 times: right after Stop the treasure
        # dialog is still fading (10-25 10:24: one press a run)
        for _try in range(3):
            now = _num(ocr.read(bot.shot(), ATTEMPTS_BOX))
            if now == left - 1:
                break
            time.sleep(0.7)
        if now != left - 1:
            _trail(bot.shot(), f"counter-{now}")
            break                                 # the counter didn't move: don't loop blind
    _to_map(bot)
    return made


def _to_map(bot):
    if _on_guide(bot.shot()):
        bot.g.click(*GUIDE_TOGGLE)                # back to the gate map
        time.sleep(2.5)
    bot.g.move(1230, 600)
    time.sleep(0.5)


def _pink(img):
    """Centre of the next node, the only pink one on the gate map (opened ones are blue, locked
    ones grey); None when no node is pink. Colour, not OCR: the small Vigor digits and the
    orange requirement label read as nothing on some frames (10-22 09:08)."""
    import numpy as np
    a = np.asarray(img.convert("RGB").crop(MAP_BOX)).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    ys, xs = np.nonzero((r > 200) & (b > 170) & (g < 130))
    if len(xs) < 50:
        return None
    return xs.mean() + MAP_BOX[0], ys.mean() + MAP_BOX[1]


GUIDES = 20                               # every Gentle Guide a day (11-15; was 14 under the 1M cap from 11-04)


def ready(bot):
    """Something to do by the server's numbers: Lee's Guide presses left today (S2C_Eight_Inner_Gates_Mission
    guides_used, a count that restarts at the daily reset) or Vigor for the next node (the newest Vigor
    from the Mission or a Blast_Award; the node's need from TEightInnerGates_Attr:
    statehook.GATE_NEED(last_opened + 1)). 10-26 it opened the map every 2 h with 20/20 guides used
    and 89 Vigor against the 280 the next node needs. Without the message it looks, as before."""
    import lv100
    import state
    import statehook
    if lv100.stopped(NAME):
        return False
    m = state.latest("S2C_Eight_Inner_Gates_Mission")
    if not m or "guides_used" not in m:
        return True
    if m["_t"] < statehook.day_start():
        return True                               # 1 free zero-UI __nwEightGatesInfo refresh each day
    try:
        import contextlib, sqlite3
        db_uri = "file:" + os.path.join(lv100.HERE, "data", "state.db").replace("\\", "/") + "?mode=ro"
        with contextlib.closing(sqlite3.connect(db_uri, uri=True, timeout=2)) as con:
            row = con.execute("SELECT 1 FROM ledger WHERE key='item:14111273' AND delta < 0 AND t > ? LIMIT 1", (m["_t"],)).fetchone()
        if row:
            return True                           # Vigor item used from bag since last mission read
    except Exception:
        pass
    used = m["guides_used"] if m["_t"] >= statehook.day_start() else 0
    award = state.latest("S2C_Eight_Inner_Gates_Blast_Award", since=m["_t"])
    vigor = award["vigor"] if award and "vigor" in award else m["vigor"]
    max_cost, max_guides = _guide_cap()
    silver = (statehook.wallet() or {}).get("silver") or 0
    last_opened = int(m.get("last_opened") or 0)
    floor = _silver_floor(last_opened)
    can_guide = (used < max_guides and used < len(GENTLE_COST)
                 and GENTLE_COST[used] <= max_cost and silver - GENTLE_COST[used] >= floor)
    next_node = max(last_opened + 1, 10000001)
    return can_guide or vigor >= statehook.GATE_NEED(next_node)


def _run_direct(bot):
    """Zero-UI Eight Gates via statehook callbacks (Gentle=1, Stop=1 hardcoded in AS3).
    Returns summary string, or None when direct callbacks aren't available (UI fallback)."""
    import direct, lv100, statehook
    if not (direct.available("__nwEightGatesInfo") and direct.available("__nwEightGatesGuide")
            and direct.available("__nwEightGatesStop") and direct.available("__nwEightGatesOpen")):
        return None
    if lv100.stopped(NAME):
        return "stopped (data/eightgates_stopped; delete it to resume)"
    t = time.time()
    rc = direct.call("__nwEightGatesInfo")
    if rc != 0:
        return None
    m = statehook.wait_for("S2C_Eight_Inner_Gates_Mission", t, timeout=6)
    if not m or "guides_used" not in m:
        return None
    used = m["guides_used"] if m["_t"] >= statehook.day_start() else 0
    vigor = int(m.get("vigor") or 0)
    last_opened = int(m.get("last_opened") or 0)
    log = []
    # Check & collect any lingering uncollected Blast Award treasure before guiding
    if direct.available("__nwEightBlastAward"):
        tb = time.time()
        if direct.ok(direct.call("__nwEightBlastAward")):
            ba = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Award", tb, timeout=4)
            if ba and "vigor" in ba:
                vigor = int(ba["vigor"])
            if ba and ba.get("boxes"):
                t_s0 = time.time()
                direct.call("__nwEightGatesStop")
                statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Double", t_s0, timeout=4)
                aw0 = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Award", t_s0, timeout=4)
                if aw0 and "vigor" in aw0:
                    vigor = int(aw0["vigor"])
                log.append("claimed pending Blast Award (Stop)")
    max_cost, max_guides = _guide_cap()
    pressed = 0
    retried_pending = False
    for _ in range(len(GENTLE_COST) + 1):
        if used >= max_guides or used >= len(GENTLE_COST) or GENTLE_COST[used] > max_cost:
            break
        silver = (statehook.wallet() or {}).get("silver") or 0
        cost = GENTLE_COST[used]
        floor = _silver_floor(last_opened)
        if silver - cost < floor:
            log.append(f"silver floor ({silver:,} - {cost:,} < {floor:,})")
            break
        before = lv100.money()
        t_g = time.time()
        rc_g = direct.call("__nwEightGatesGuide")
        r_g = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Cliffs", t_g, timeout=6) if rc_g == 0 else None
        if r_g and r_g.get("error"):
            if not retried_pending:
                # Possibly a pending treasure from an interrupted run: claim free Stop once, then retry
                retried_pending = True
                t_s0 = time.time()
                direct.call("__nwEightGatesStop")
                r_s0 = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Double", t_s0, timeout=4)
                if r_s0 and not r_s0.get("error"):
                    aw0 = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Award", t_s0, timeout=4)
                    if aw0 and "vigor" in aw0:
                        vigor = int(aw0["vigor"])
                    log.append("claimed pending treasure (Stop)")
                    continue
            log.append(f"guide refused ({r_g.get('error_text') or r_g['error']})")
            break
        if not r_g:
            log.append("guide no reply")
            break
        prob = lv100.guard(NAME, before, f"Gentle Guide #{used + 1}", silver_max=cost)
        if prob:
            return f"STOP: {prob}"
        # Claim treasure via free Stop (hardcoded u32 1 in AS3); client auto-requests Blast_Award
        t_s = time.time()
        direct.call("__nwEightGatesStop")
        statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Double", t_s, timeout=5)
        aw = statehook.wait_for("S2C_Eight_Inner_Gates_Blast_Award", t_s, timeout=5)
        if aw and "vigor" in aw:
            vigor = int(aw["vigor"])
        used += 1
        pressed += 1
        time.sleep(0.15)
    # Open every affordable gate node directly
    opened = 0
    for _ in range(12):
        next_node = (last_opened + 1) if last_opened else 10000001
        need = statehook.GATE_NEED(next_node)
        if need is None or vigor < need:
            break
        major = 20000001 + (next_node - 10000001) // 24
        if not (20000001 <= major <= 20000008):
            log.append(f"next node {next_node} mapped to invalid majorType {major}")
            break
        before = lv100.money()
        t_o = time.time()
        rc_o = direct.call("__nwEightGatesOpen", major)
        r_o = statehook.wait_for("S2C_Eight_Inner_Gates_Open_Gates", t_o, timeout=6) if rc_o == 0 else None
        prob = lv100.guard(NAME, before, f"open gate {next_node}", silver_max=0)
        if prob:
            return f"STOP: {prob}"
        if not r_o or r_o.get("error"):
            log.append(f"open {next_node} (major {major}) refused ({rc_o}, {r_o})")
            break
        opened += 1
        m2 = statehook.wait_for("S2C_Eight_Inner_Gates_Mission", t_o, timeout=5)
        if m2 and "vigor" in m2:
            vigor = int(m2["vigor"])
            last_opened = int(m2.get("last_opened") or next_node)
        else:
            last_opened = next_node
            vigor -= need
        time.sleep(0.15)
    next_need = statehook.GATE_NEED((last_opened + 1) if last_opened else 10000001)
    head = (f"{pressed} Gentle Guide presses; " if pressed else "") + f"opened {opened} node(s) (direct)"
    if next_need is not None:
        head += f"; next needs {next_need} Vigor"
    head += f"; Vigor {vigor}, guides used {used}/20, last {last_opened}"
    return "; ".join([head] + log)


def run(bot):
    import statehook
    direct_res = _run_direct(bot)
    if direct_res is not None:
        return direct_res
    t = time.time()
    if not _open(bot):
        ui.to_town(bot)
        return "Eight Gates not found"
    m = statehook.wait_for("S2C_Eight_Inner_Gates_Mission", t, timeout=4) or {}
    pressed = guide(bot, m.get("guides_used"))
    opened = 0
    for _ in range(8):
        img = bot.shot()
        node = _pink(img)
        if node is None:
            _trail(img, "no-pink-node")
            break
        bot.g.click(*node)
        time.sleep(2.5)
        bot.g.move(1230, 600)                 # its hover tooltip covers the next node's label
        time.sleep(0.5)
        after = bot.shot()
        moved = _pink(after)
        if moved is not None and abs(moved[0] - node[0]) < 15 and abs(moved[1] - node[1]) < 15:
            break                              # still the pink one: not enough Vigor yet
        _trail(after, "opened")
        opened += 1
    need, _ = _requirement(bot.shot())        # for the log only (OCR, may be unreadable)
    ui.to_town(bot)
    m2 = statehook.latest("S2C_Eight_Inner_Gates_Mission") or m
    return ((f"{pressed} Gentle Guide presses; " if pressed else "") + f"opened {opened} node(s)"
            + (f"; next needs {need} Vigor" if need else "")
            + (f"; Vigor {m2.get('vigor')}, guides used {m2.get('guides_used')}/20" if m2 else "; no gate-map data"))
