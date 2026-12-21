"""Transform (Kakashi's Copy Academy), Keshav 2026-10-21: use the free daily transformation.

Not in the Functions panel: Functions -> Road to Hokage -> Daily Course -> the "Transform" row's
"Attack" opens Kakashi's Copy Academy. Its Transform tab shows "Today's Transformation N [+]"
(bought tries), "Free Transformation N" and ninja cards (Resurrected Madara, Warm Hinata, Hyuuga
Neji, Uzumaki Naruto, more pages). A recruited ninja's card opens "Transform" ("Each transformation
lasts 30 mins and is only displayed in the main scenes.") with Confirm / Cancel. Mapped live
2026-10-21; the game code (TProcessorCopyClassroom.OnCopyingHeroClick) only opens that window
while a free or bought try is left, else it says "Transformation tries used up.".
The bot confirms only while "Free Transformation" reads 1+ and the window shows the plain 30-min
line (a second transform the same day warns that it "costs transformation try").
Live 2026-10-21: card 1 (Resurrected Madara) with the free try; Free 1 -> 0, bought tries still 0,
gold unchanged (353). Once used, the Transform row leaves Daily Course until the next day.
The free count comes from the server when it can: SC_Counter_CounterRet counter 1
(CONST_COUNTER.KEY_CopyNum), sent as the Academy opens (not at login); the OCR'd label otherwise.
Never: the "+" next to Today's Transformation (buys tries with gold), Recruit S-Ninja, Power-Up.
"""
import re
import time

import ocr
import ui

NAME = "transform"
DAILY = True

LIST_BOX = (150, 40, 1110, 620)           # Hokage Path window
HOKAGE_TITLE = (540, 50, 710, 85)
DAILY_TAB = (436, 113)                    # fallback when OCR misses the tab's label
ACADEMY_TITLE = (490, 115, 750, 145)      # "Kakashi's Copy Academy"
FREE_BOX = (895, 203, 1025, 223)          # "Free Transformation 1"
CARD_XS = (548, 679, 811, 941)            # the four visible ninja cards
CARD_Y = 340
DIALOG_TEXT = (470, 415, 790, 437)        # "Each transformation lasts 30 mins ..."
CONFIRM = (540, 497)
CONFIRM_BOX = (490, 480, 600, 515)
CANCEL = (719, 497)
PAID_WORDS = ("cost", "try", "gold", "coupon", "buy")


def _free(img):
    m = re.search(r"(\d+)\s*$", ocr.read(img, FREE_BOX, scale=4).replace("O", "0").replace("l", "1"))
    return int(m.group(1)) if m else None


def _open(bot):
    """Hokage Path -> Daily Course -> Transform -> Attack. Returns "ok" once the Copy Academy
    shows, else why not."""
    for label in ("Hokage", "Road to Hokage"):         # OCR reads the label either way (or misses it;
        if ui.open_function(bot, label):               # "Road to Hokage" falls back to Top Kages' label)
            time.sleep(1.5)
            bot.g.move(1150, 470)
            if "hokage" in ocr.read(bot.shot(), HOKAGE_TITLE).lower():
                break
    else:
        return "Hokage Path not found"
    img = bot.shot()
    tab = ui.find_text(img, LIST_BOX, "Daily Course", exact=False) or DAILY_TAB
    bot.g.click(*tab)
    time.sleep(2)
    bot.g.move(1150, 470)
    img = bot.shot()
    row = ui.find_text(img, (300, 140, 560, 560), "Transform", exact=False)
    if not row:
        return "no Transform row in Daily Course (today's free one is used)"
    att = [((x1 + x2) / 2, (y1 + y2) / 2) for t, (x1, y1, x2, y2) in ocr.groups(img, (800, 140, 950, 560))
           if "attack" in t.lower() and abs((y1 + y2) / 2 - row[1]) < 25]
    bot.g.click(*(att[0] if att else (867, row[1] + 12)))
    time.sleep(3)
    bot.g.move(1150, 600)
    return "ok" if "academy" in ocr.read(bot.shot(), ACADEMY_TITLE).lower() else "Copy Academy not found"


def _free_server(since):
    """Free transformations left: counter 1 of the newest SC_Counter_CounterRet carrying it since
    `since`, or None."""
    import statehook
    hits = [d["counters"][1] for _t, _n, d, _p in statehook.messages(since, {"SC_Counter_CounterRet"}) or []
            if d and 1 in (d.get("counters") or {})]
    return hits[-1] if hits else None


def _ok(rc):
    return rc is True or (type(rc) is int and rc == 0)


def _run_direct():
    import direct, lv100, statehook
    if lv100.stopped(NAME) or not (direct.available("__nwCopyCounters") and direct.available("__nwCopyList") and direct.available("__nwCopyHero")):
        return None
    t = time.time()
    if not _ok(direct.call("__nwCopyCounters")):
        return None
    deadline = t + 5.0
    free = None
    while time.time() < deadline:
        free = _free_server(t)
        if free is not None:
            break
        time.sleep(0.1)
    if free is None:
        return "free count unreadable (direct)"
    if free <= 0:
        return "free transformation already used (direct)"
    t1 = time.time()
    if not _ok(direct.call("__nwCopyList")):
        return "copy list not sent (direct)"
    lst = statehook.wait_for("SC_CopyHero_LoadingHeroRet", t1, timeout=5)
    cards = (lst or {}).get("cards") or {}
    if not cards:
        return "no recruited ninja in copy list (direct)"
    card_id = next((cid for cid, st in cards.items() if st == 0), None)
    if card_id is None:
        return "all recruited ninjas already active (direct)"
    before = lv100.money()
    t2 = time.time()
    rc = direct.call("__nwCopyHero", card_id)
    if rc == 2:
        return "free transformation already used (AS3 guard)"
    if not _ok(rc):
        return f"transform not sent ({rc})"
    r = statehook.wait_for("SC_CopyHero_CopyingHeroRet", t2, timeout=5)
    if lv100.guard(NAME, before, "transform"):
        return "STOP: gold/coupons fell on transform"
    if r and not r.get("error"):
        return f"transformed into card {card_id} (free, direct)"
    return f"transform refused/no reply ({r})"


def run(bot):
    res = _run_direct()
    if res is not None:
        return res
    t_open = time.time()
    opened = _open(bot)
    if opened != "ok":
        ui.to_town(bot)
        return opened
    free = _free_server(t_open)
    if free is None:
        free = _free(bot.shot())
    if not free:
        ui.to_town(bot)
        return "free transformation already used" if free == 0 else "free count unreadable: left alone"
    for k, x in enumerate(CARD_XS, 1):                 # (card names are stylised; OCR can't read them)
        bot.g.click(x, CARD_Y)
        time.sleep(2.5)
        img = bot.shot()
        text = ocr.read(img, DIALOG_TEXT).lower()
        if not ui.find_text(img, CONFIRM_BOX, "Confirm"):
            continue                                  # not recruited / already this ninja: no dialog
        if not ("30" in text or "lasts" in text) or any(w in text for w in PAID_WORDS):
            img.save(f"logs/{time.strftime('%m%d-%H%M%S')}-transform-unexpected.png")
            bot.g.click(*CANCEL)
            time.sleep(1.5)
            ui.to_town(bot)
            return f"unexpected transform dialog ({text[:60]!r}): cancelled"
        bot.g.click(*CONFIRM)
        time.sleep(3)
        left = _free(bot.shot())
        ui.to_town(bot)
        return f"transformed into card {k} (free; free left: {left})"
    ui.to_town(bot)
    return "no recruited ninja on the first page"
