"""Bag: open loot boxes and use silver / coupon / vitality items (Keshav, 2026-10-20).

Since 10-26 (Keshav: "I still see it going across every item in the bag instead of using state db")
the run reads the bag from the server (statehook.bag(): stack, template, quantity) and uses each
wanted stack through the bag's own Use sender (statehook nwUseItem, as modules/useitems.py), no
hovering, no clicks. Only items whose Use in the bag window is the plain one are sent: the window's
popup (TProcessorWindowUserAssets.ProcessorPopupMenuUseInventoriesCopy) gives Item-tab stacks of
most sub-types the quantity dialog (1..the stack) and its OK hands (stack, qty) to the same
ProcessorUseInventory; the sub-types in SPECIAL_MINORS go elsewhere (EXP scrolls to the Team window,
name change, bag extend, jades, Magic, the pick-one gift window GiftReward 9002, ...) and are never
sent, nor are items above the main character's level (the window refuses them) or the unlock gift
14120383. Pick-one boxes stay for Keshav. A refused use (SC_Backpack_UseAppliance error) is kept
for the day in data/bag_refused.json so it isn't retried every lap (10-25..26 the Eye of the Red
Lotus title pack read "used" five times and never left the bag). Gold/coupons are checked after
every use (useitems._call: a fall stops item use for good). The old tooltip flow below runs only
when the sender isn't in this game load.

Fallback flow: items move (sorting, new loot), so every run reads each slot's name from its tooltip
(bagread.item_name) and decides by name, never by position. After a use the items shift,
so the same slot is read again.

- Used: names with silver / coupon / vitality / box / chest / pack / gift / pouch, unless
  they also match NEVER (recruit proofs, skip and refresh cards, jades, shards...).
- Clicking an item opens a small menu: only a line reading exactly "Use" is clicked, never
  "Sell" or "Show" ("Show" pastes the item into the chat box).
- In the use dialog: pick-one boxes ("choose"/"select"/"optional") are cancelled and logged,
  so Keshav picks; any dialog mentioning gold is cancelled; otherwise Max, then Confirm/OK.

Untested on a real box as of 2026-10-20 (the bag had none); trail in logs/bag/.
"""
import json
import os
import time

import bagread
import ocr
import ui

NAME = "bag"
EVERY = 4 * 3600

WANT = ("silver", "coupon", "vitality", "box", "chest", "pack", "gift", "pouch",
        # 11-16 (Keshav: "a lot of unclaimed loot in the bag"): a Vigor item = +1 Eight Gates Vigor
        # (tested 297 -> 298; 779 sat in the bag while a node needed 560); "Colorful Soul*5" = a pack
        "vigor", "soul*", "fruit")
NEVER = ("recruit", "refresh", "skip", "auto-play", "auto play", "awakening", "jade", "shard",
         "collection", "proof", "rune", "talisman", "stone")
PICK_ONE = ("choose", "select", "optional", "pick one")
# The bag window's interior: every bag dialog is centred inside it. A wider box also read the town
# icons behind the window ("Gold Digger", "Top-Up"), so every silver card looked like a gold dialog
# and was cancelled (10-25 09:42: "Lv.2 Silver Card: dialog mentions gold: cancelled").
DIALOG = (260, 50, 800, 555)
MAX_USES = 40
# The bag window's tabs (left column; centres read from shots/bag-page1.png on 10-25). The window
# reopens on the tab it was last left on, so a run must open the tab its items live in.
TABS = {"normal": (345, 145), "material": (345, 209), "gem": (345, 242),
        "treasure": (345, 275), "accessory": (345, 306)}
TAB_WORDS = {"normal": ("item",), "material": ("material",), "gem": ("jade",),
             "treasure": ("wpn", "weapon"), "accessory": ("accessor",)}
TAB_COL = (315, 372)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRAIL = os.path.join(HERE, "logs", "bag")
REFUSED = os.path.join(HERE, "data", "bag_refused.json")
# Item-tab sub-types (CATEGORYSECOND_*) whose bag-window Use is not the quantity dialog
SPECIAL_MINORS = {70, 71, 73, 74, 75, 76, 77, 78, 79, 90, 91, 98, 851, 852, 1010, 9002,
                  55}                    # 55 = PsychicBeastType: the pet-level check first
PSYCHIC_MINOR = 55                       # summoned-beast items: fruits pass (see _plain_use)
PICK_ONE_MINOR = 9002                    # GiftReward: the window to pick one reward
UNLOCK_GIFT = 14120383


# 11-17 survey (Keshav: "automate using all the resources in the bag which it can"): one of every
# plain-Use item was used. These give something and are opened even though NEVER would block them:
# Treasure Talisman -> Large EXP Scroll / jade boxes / silver (docs/bp-plan.md #11), Legendary Treasure
# -> Feather Crystal x2. Refused by the server (error 10, they're spent in their own windows):
# Collections, Lost Jade, Artifacts Core, Badge/Talent items, Chakra Skill Point, shards. Kept on
# purpose: Colorful Soul (Ninja Stars). Collections Fragments (14111309) credit FIllustrated.ChapterCount.
ALWAYS = ("treasure talisman", "legendary treasure", "collections fragments")


def wanted(name):
    n = name.lower()
    if any(w in n for w in ALWAYS):
        return True
    return any(w in n for w in WANT) and not any(w in n for w in NEVER)


def _trail(img, what):
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-{what}.jpg"), quality=75)


def _cancel(bot, img):
    hit = ui.find_text(img, DIALOG, "Cancel")
    if hit:
        bot.g.click(*hit)
    else:
        bot.g.move(900, 610)
    time.sleep(0.8)


def use_item(bot, x, y, name):
    bot.g.click(x, y)
    time.sleep(0.8)
    img = bot.shot()
    use = ui.find_text(img, (x - 60, y - 60, x + 140, y + 100), "Use")
    if not use:
        bot.g.move(900, 610)
        return "no Use"
    bot.g.click(*use)
    time.sleep(1.2)
    img = bot.shot()
    text = ocr.read(img, DIALOG).lower()
    if any(w in text for w in PICK_ONE):
        _trail(img, "pick-one")
        _cancel(bot, img)
        return "pick-one box: left for the user"
    if "gold" in text:
        _trail(img, "gold-dialog")
        _cancel(bot, img)
        return "dialog mentions gold: cancelled"
    m = ui.find_text(img, DIALOG, "Max")
    if m:
        bot.g.click(*m)
        time.sleep(0.4)
        img = bot.shot()
    for word in ("Confirm", "OK", "Use", "Sure"):
        hit = ui.find_text(img, DIALOG, word)
        if hit:
            bot.g.click(*hit)
            time.sleep(1.5)
            break
    _trail(bot.shot(), "used")
    return "used"


def _wanted_items():
    """The server's wanted stacks in the main bag (statehook.bag(): the login bag plus every change
    since) as [{"name", "category"}], or None without the tap. The category is the bag window's
    tab: a run must open that tab, because the window reopens on the last one used (sellstale
    leaves Accessories, and on 10-25 09:40 bag scanned that tab and reported 'nothing to open or
    use' while the Item tab held two silver-card stacks). The temporary bag is left out: those
    stacks are not in the tabs, and counting them made every run hover 72 slots for nothing."""
    import statehook
    b = statehook.bag()
    if b is None:
        return None
    return [{"name": it.get("name") or "", "category": it.get("category") or "normal"}
            for it in b.values()
            if not it.get("temporary") and wanted(it.get("name") or "")]


def _wanted_stacks():
    """Names only (for ready())."""
    items = _wanted_items()
    return None if items is None else [it["name"] for it in items]


def _similar(a, b, cutoff=0.8):
    """Is `a` the tooltip's reading of server name `b`? The tooltip is often truncated or misread:
    the Kaguya pack's "Lv1 ... Pack" came back as "Kaguya Power LVI Daily" on 10-24 (and every
    such run reported "nothing to open or use" while the server listed the pack)."""
    import difflib
    na = "".join(ch for ch in a.lower() if ch.isalnum())
    nb = "".join(ch for ch in b.lower() if ch.isalnum())
    return bool(na and nb) and difflib.SequenceMatcher(None, na, nb).ratio() >= cutoff


def _wanted_ui(name, stacks):
    """wanted() by the tooltip's own name, or a close reading of a name the server listed."""
    if wanted(name):
        return True
    if not stacks or any(w in name.lower() for w in NEVER):
        return False
    return any(_similar(name, s) for s in stacks)


PICKS = os.path.join(HERE, "data", "pick_one.json")


def _picks():
    try:
        return {k: v for k, v in json.load(open(PICKS, encoding="utf-8")).items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def direct_pick():
    import direct
    return direct.available("__nwUsePick")


def _refused():
    import json
    from bot import server_day
    try:
        d = json.load(open(REFUSED, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d.get("templates", {}) if d.get("day") == server_day() else {}


def _refuse(template, why):
    import json
    from bot import server_day
    r = _refused()
    r[str(template)] = why
    json.dump({"day": server_day(), "templates": r}, open(REFUSED, "w", encoding="utf-8"))


def _plain_use(it, main_level):
    """Is this stack's Use in the bag window the quantity dialog (the one nwUseItem matches)?"""
    import statehook
    info = statehook.items().get(it["template"]) or {}
    if (info.get("minor") == PSYCHIC_MINOR and "fruit" in (it.get("name") or "").lower()
            and it.get("category") == "normal" and not it.get("temporary") and (it.get("quantity") or 0) > 0):
        # summoned-beast fruits (Keshav 11-16 "automate the fruits too"): the window's only check is
        # the summon's PetID >= the fruit's "level" (a pet id, 18100001), then the same quantity
        # dialog; 11-16 a Perfect Force Fruit came back error 0, got (1, 55, 1)
        return True
    return (it.get("category") == "normal" and not it.get("temporary") and info.get("usable")
            and info.get("minor") not in SPECIAL_MINORS and it["template"] != UNLOCK_GIFT
            and main_level is not None and statehook.level_meets(main_level, info.get("level") or 0)
            and (it.get("quantity") or 0) > 0)


def _direct_todo():
    """[(stack, why-not or None)] for every wanted main-bag stack the server lists, or None."""
    import statehook
    b = statehook.bag()
    if b is None:
        return None
    lv = (statehook.wallet() or {}).get("level")
    refused = _refused()
    out = []
    for it in b.values():
        if it.get("temporary") or not wanted(it.get("name") or ""):
            continue
        info = statehook.items().get(it["template"]) or {}
        if str(it["template"]) in refused:
            out.append((it, f"refused today ({refused[str(it['template'])]})"))
        elif info.get("minor") == PICK_ONE_MINOR:
            out.append((it, None if str(it["template"]) in _picks() and direct_pick() else
                        "pick-one box with no saved choice (data/pick_one.json)"))
        elif (lv is not None and not statehook.level_meets(lv, info.get("level") or 0)
              and not (info.get("minor") == PSYCHIC_MINOR and "fruit" in (it.get("name") or "").lower())):
            out.append((it, "level-locked"))
        elif not _plain_use(it, lv):
            out.append((it, "not a plain Use: left"))
        else:
            out.append((it, None))
    return out


def ready(bot):
    """Only when the bag holds something to use: with the sender, a wanted stack that is a plain
    Use and wasn't refused today; else (no sender) any wanted stack, as before (5 of 7 runs on
    10-22 hovered both pages for nothing)."""
    import direct
    import statehook
    if direct.available("__nwUseItem"):
        todo = _direct_todo()
        if todo is not None:
            return any(why is None for _it, why in todo)
    if not statehook.live():
        return False
    stacks = _wanted_stacks()
    return True if stacks is None else bool(stacks)


def _run_direct(bot):
    """Use every plain wanted stack through the bag's own Use (no hovering)."""
    from modules import useitems
    if os.path.exists(useitems.STOP):
        return "stopped (data/useitems_stopped: a gold/coupon change; delete it to resume)"
    todo = _direct_todo() or []
    log, state = [], {}
    for it, why in todo:
        if why:
            if not why.startswith(("refused", "level-locked")):
                log.append(f"{it.get('name')}: {why}")
            continue
        q = min(it["quantity"], 999)
        pick = _picks().get(str(it["template"]))
        try:
            if pick:
                k = int(pick["option"])
                r, info = useitems._call(bot, state, "__nwUsePick",
                                         (it["uid"][0], it["uid"][1], q, '{"%d":"%d"}' % (k, k)))
            else:
                r, info = useitems._call(bot, state, "__nwUseItem", (it["uid"][0], it["uid"][1], q))
        except useitems.Stop as e:
            log.append(str(e))
            break
        if not r:
            _refuse(it["template"], info)
            log.append(f"{it.get('name')}: {info}")
            continue
        log.append(f"{it.get('name')} x{q}: used")
    if state.get("opened"):
        ui.to_town(bot)
    return "; ".join(log) or "nothing to open or use"


def _open_tab(bot, category):
    """Open the bag window's tab for a category. False only when the label clearly reads as a
    different tab (a click on a tab always switches; OCR of the 8-px label can come back empty)."""
    xy = TABS[category]
    bot.g.click(*xy)
    time.sleep(1.0)
    label = ocr.read(bot.shot(), (TAB_COL[0], xy[1] - 12, TAB_COL[1], xy[1] + 12)).lower()
    return not label.strip() or any(w in label for w in TAB_WORDS[category])


def run(bot):
    import direct
    if direct.available("__nwUseItem") and _direct_todo() is not None:
        return _run_direct(bot)
    if not ui.open_icon(bot, "bag"):
        ui.to_town(bot)
        return "bag not found"
    time.sleep(1.5)
    wanted_items = _wanted_items()   # what the server lists (None: unknown)
    stacks = None if wanted_items is None else [it["name"] for it in wanted_items]
    tabs = [c for c in TABS if wanted_items is None or any(it["category"] == c for it in wanted_items)]
    if not tabs:
        tabs = ["normal"]            # unknown: the tab that holds silver cards, chests, vitality
    log, uses, seen = [], 0, 0
    for category in tabs:
        if not _open_tab(bot, category):
            log.append(f"{category} tab didn't open")
            continue
        for page in (1, 2):
            if page == 2:
                bot.g.click(*bagread.PAGE_NEXT)
                time.sleep(1.2)
            i, again = 0, 0
            while i < len(bagread.SLOTS) and uses < MAX_USES:
                x, y = bagread.SLOTS[i]
                name = bagread.item_name(bot, x, y)
                if name is None and page == 2 and i > 0:
                    break                               # the rest of page 2 is empty
                if name and _wanted_ui(name, stacks):
                    res = use_item(bot, x, y, name)
                    log.append(f"{name}: {res}")
                    seen += 1
                    if res == "used" and again < 2:
                        uses += 1
                        again += 1
                        continue                        # items shift: read this slot again
                i, again = i + 1, 0
            # Every wanted stack the server lists has been dealt with: the rest is other loot and
            # empty slots. A run hovered all 60 slots (~150 s) even when the first three held the
            # cards it was after (10-22 04:25, 10-23 04:24).
            if stacks is not None and seen >= len(stacks):
                break
        if stacks is not None and seen >= len(stacks):
            break
    ui.to_town(bot)
    if not log and stacks:
        return "nothing to open or use (server lists " + ", ".join(stacks[:6]) + ")"
    return "; ".join(log) or "nothing to open or use"
