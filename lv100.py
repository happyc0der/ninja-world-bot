"""Shared pieces of the Lv.100 modules (samsara, sixpaths, jutsulab, awaken; docs/lv100-functions.md):
money guards, bag counts, the fight loop and the "a dialog appeared" check.

Every action in those windows is free or costs silver/items; gold and coupons must never move. Each
module snapshots (gold, coupons) before a press and calls guard() after it: any change writes the
module's stop file and sends a toast, and the module ends.
"""
import os
import time

import ocr
import statehook
import ui

HERE = os.path.dirname(os.path.abspath(__file__))
CENTRE = (380, 180, 880, 460)          # where the game's confirm dialogs sit


def stop_path(name):
    return os.path.join(HERE, "data", f"{name}_stopped")


def stopped(name):
    return os.path.exists(stop_path(name))


def money():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons"), w.get("silver")


def guard(name, before, what, silver_max=None):
    """None, or why the module must stop: gold or coupons fell since `before` (money()). Writes
    data/<name>_stopped and sends a toast. Silver isn't checked: the bot's DirectWorker spends it
    on fortify presses and chakra practices at the same time (10-25: a Samsara fight "took" 866,031),
    so a module's own silver costs are checked against the server's counts instead."""
    time.sleep(0.6)                     # the CharBaseInfoUpdate follows the reply
    now = money()
    problem = None
    # only a fall is spending: a quest reward ADDED 50 coupons on 11-14 and stopped thanksgiving
    if any(b is not None and n is not None and n < b for b, n in zip(before[:2], now[:2])):
        problem = f"gold/coupons changed during {what} ({before[0]}/{before[1]} -> {now[0]}/{now[1]})"
    if problem:
        import notify
        with open(stop_path(name), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + problem)
        notify.send("Ninja World bot", f"{name}: {problem}: stopped.", key=f"{name}-money", every=0)
    return problem


def count(template):
    return sum(it.get("quantity") or 0 for it in (statehook.bag() or {}).values()
               if it["template"] == template and not it.get("temporary"))


def dialog(img):
    """The OCR groups of a confirm dialog in the middle of the screen (a Cancel button), or None."""
    groups = [(t.strip().lower(), b) for t, b in ocr.groups(img, CENTRE) if t.strip()]
    if any(t.startswith("cancel") for t, _ in groups):
        return groups
    return None


def cancel(bot, groups):
    for t, (x1, y1, x2, y2) in groups:
        if t.startswith("cancel"):
            bot.g.click((x1 + x2) / 2, (y1 + y2) / 2)
            time.sleep(1)
            return True
    return False


def button(img, box, label, slack=2):
    """Centre of the text group in `box` that reads `label` (letters only, case-blind), allowing at
    most `slack` stray letters around it ("C_ Challenge"): with the default 2, "Challenge" never
    matches "Auto Challenge", "Practise" never "Practise in Bulk", "Explore" never "Free Explore"."""
    norm = lambda s: "".join(ch for ch in s.lower() if ch.isalpha())
    want = norm(label)
    best = None
    for t, (x1, y1, x2, y2) in ocr.groups(img, box):
        n = norm(t)
        if want in n and len(n) - len(want) <= slack and (best is None or len(n) < best[0]):
            best = (len(n), ((x1 + x2) / 2, (y1 + y2) / 2))
    return best[1] if best else None


LONG_FIGHT = 90        # seconds of battle before one Skip Card (Keshav's long-fight rule, as in Trials)


def fight(bot, context, back, timeout=300):
    """Play a fight out after its reply arrived: SKIP only where it's free (ui.battle_step and
    data/skip_policy.json), a Skip Card only once the battle has run LONG_FIGHT seconds (Keshav
    10-25: skip cards "only for long fights"; fights.skip_with_card confirms nothing but a skip-card
    dialog with cards owned and no gold), confirm the result panel, until `back(img)` (the feature's
    window or town) shows again. Returns "win" / "lose" / None (no result panel seen)."""
    from modules import arena, fights
    import direct
    t, res, quiet, battle_t, card_tried = time.time(), None, None, None, False
    while time.time() - t < timeout:
        img = bot.shot()
        s = fights.state(img)
        if s in ("battle", "victory", "failure"):
            quiet = None
        if s == "battle":
            battle_t = battle_t or time.time()
            if not card_tried and time.time() - battle_t > LONG_FIGHT:
                card_tried = True
                if fights.skip_with_card(bot, img, []):
                    continue
            ui.battle_step(bot, context, img)
        r = arena.result_screen(img)
        if r:
            res = res or r
            bot.g.click(*arena.result_confirm(img))
            time.sleep(0.6)
            continue
        if s in ("victory", "failure"):
            res = res or ("win" if s == "victory" else "lose")
            h = (fights.find(img, "failure_confirm") or fights.find(img, "victory_confirm")
                 or fights.find(img, "confirm_text") or ui.find_text(img, (440, 220, 820, 480), "Confirm"))
            if h:
                bot.g.click(h[0], h[1])
                time.sleep(0.6)
                continue
        if res is not None and s not in ("battle", "victory", "failure"):
            if (back(img) or ui.has_town_bar(img)
                    or (direct.available("__nwBattleActive") and direct.call("__nwBattleActive") is False)):
                break
        if time.time() - t > 8 and (back(img) or ui.in_town(img)):
            quiet = quiet or time.time()
            if time.time() - quiet > 2:
                break
        time.sleep(1)
    return res


def title(img, box, word):
    return word.lower() in ocr.read(img, box).lower()
