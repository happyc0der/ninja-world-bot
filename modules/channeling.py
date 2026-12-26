"""Channeling Scrolls into the summoned beast (Keshav 11-19: "a lot of goodies in the bag that have still
not been consumed"; 124 scrolls held, from the VIP gift, events and chests).

Summon window -> Boost tab -> "Adv Boost" (TProcessorWindowPetLevel.Train, FType 2): the client lets it
through when scrolls x 10 + gold + coupons >= 10, then shows ConsumerConfirm_Pet_AdvCulture ("10 Gold or
Coupons ... Channeling Scrolls are spent first"), and the server takes a scroll while any is held. So a
press is made only with a scroll in the bag, the dialog's OK is pressed only when its text names the
scroll, its "don't remind me" box is never touched (ticked, later boosts would spend gold silently),
and every press must show SC_PetTrainResponse error 0, exactly one scroll fewer and gold/coupons
unchanged; anything else stops the module for good (data/channeling_stopped). Never Bulk Boost
(x50 gold), Rapid Boost (VIP) or the plain Boost (silver: the daily task's).
"""
import os
import time

import lv100
import ocr
import safety
import statehook
import ui

NAME = "channeling"
EVERY = 6 * 3600
SCROLL = None                      # template looked up by name (the bag lists it as "Channeling Scroll")
SOUL_PILL = 14100021               # Soul Refining Pill (Gold Soul Refine uses pills first)
SOUL_PER_RUN = 2000
ADV_BOOST = (730, 535)
SUMMON_TITLE = (560, 28, 710, 60)
PER_RUN = 150


def _scrolls():
    return sum(it["quantity"] for it in (statehook.bag() or {}).values()
               if (it.get("name") or "").strip().lower() == "channeling scroll" and it.get("category") == "normal")


def _soul_pills():
    return sum(it["quantity"] for it in (statehook.bag() or {}).values()
               if it.get("template") == SOUL_PILL and it.get("category") == "normal")


def _train_souls():
    """Spend Soul Refining Pills via TProcessorPet.ProcessorTrainSoul (uses pills before gold;
    first press batch=1 to verify exact 1-pill decrement and 0 gold/coupon change)."""
    import direct
    if not direct.available("__nwPetTrainSoul"):
        return ""
    pet = statehook.latest("SC_PetInfoResponse")
    if not pet or not pet.get("soul"):
        return ""
    used, probed = 0, False
    while used < SOUL_PER_RUN:
        have = _soul_pills()
        if have < 1:
            break
        batch = 1 if not probed else min(50, have, SOUL_PER_RUN - used)
        before, t = lv100.money(), time.time()
        rc = direct.call("__nwPetTrainSoul", batch)
        r = statehook.wait_for("SC_TrainSoulResponse", t, timeout=6) if rc == 0 else None
        time.sleep(0.5)
        after, left = lv100.money(), _soul_pills()
        if any(b is not None and a is not None and a < b for b, a in zip(before[:2], after[:2])):
            return _stop(f"gold/coupons {before[:2]} -> {after[:2]} on Soul Refine (batch {batch})")
        if not r or r.get("error"):
            note = f"; Soul Refine stopped ({(r or {}).get('error_text') or (r or {}).get('error') or 'no reply'})"
            return (f"{used} Soul Refining Pills used ({left} left)" if used else "") + note
        if left != have - batch:
            return _stop(f"Soul Refining Pills {have} -> {left} on batch {batch}")
        probed = True
        used += batch
        if os.environ.get("CHANNELING_ONE"):
            break
    return f"{used} Soul Refining Pills used ({_soul_pills()} left)" if used else ""


def ready(bot):
    import direct
    if lv100.stopped(NAME):
        return False
    if _scrolls() > 0:
        return True
    return _soul_pills() > 0 and direct.available("__nwPetTrainSoul") and bool((statehook.latest("SC_PetInfoResponse") or {}).get("soul"))


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    import notify
    notify.send("Ninja World bot", f"channeling stopped: {msg}", key="channeling-stop", every=0)
    return "STOP: " + msg


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/channeling_stopped; delete it to resume)"
    done, why, used_ui = 0, "", False
    if _scrolls() > 0 and direct.available("__nwPetTrainScroll"):
        probed = False
        while done < PER_RUN:
            have = _scrolls()
            if have < 1:
                why = "no scrolls left"
                break
            batch = 1
            before, t = lv100.money(), time.time()
            rc = direct.call("__nwPetTrainScroll", batch)
            if rc != 0:
                why = f"Adv Boost direct stopped (rc={rc})"
                break
            r = statehook.wait_for("SC_PetTrainResponse", t, timeout=6)
            deadline = time.time() + 1.5
            left = _scrolls()
            while left != have - batch and time.time() < deadline:
                time.sleep(0.2)
                left = _scrolls()
            after = lv100.money()
            if any(b is not None and a is not None and a < b for b, a in zip(before[:2], after[:2])):
                return _stop(f"gold/coupons {before[:2]} -> {after[:2]} on Adv Boost (direct batch {batch})")
            if not r or r.get("error"):
                why = f"Adv Boost refused ({(r or {}).get('error_text') or (r or {}).get('error') or 'no reply'})"
                break
            if left != have - batch:
                return _stop(f"scrolls {have} -> {left} on direct batch {batch}")
            probed = True
            done += batch
            if os.environ.get("CHANNELING_ONE"):
                break
    elif _scrolls() > 0:
        if not ui.open_icon(bot, "summon"):
            ui.to_town(bot)
            return "Summon not found"
        used_ui = True
        time.sleep(2.5)
        if "summon" not in ocr.read(bot.shot(), SUMMON_TITLE).lower():
            ui.to_town(bot)
            return "the Summon window didn't open"
        while done < PER_RUN:
            have = _scrolls()
            if have < 1:
                why = "no scrolls left"
                break
            before, t = lv100.money(), time.time()
            bot.g.click(*ADV_BOOST)
            time.sleep(1.2)
            r = statehook.wait_for("SC_PetTrainResponse", t, timeout=1)
            if not r:
                img = bot.shot()
                groups = lv100.dialog(img)
                text = " ".join(g[0] for g in groups or []).lower()
                okb = ui.find_text(img, safety.DIALOG_REGION, "OK") or ui.find_text(img, safety.DIALOG_REGION, "Confirm")
                if not groups or "channel" not in text or not okb:
                    if groups:
                        lv100.cancel(bot, groups)
                    return _stop(f"Adv Boost's dialog wasn't the scroll confirmation ({text[:120]!r})")
                t = time.time()
                with safety.allowing("cost_dialog"):
                    bot.g.click(*okb)
                r = statehook.wait_for("SC_PetTrainResponse", t, timeout=5)
            time.sleep(1.0)
            after, left = lv100.money(), _scrolls()
            if any(b is not None and a is not None and a < b for b, a in zip(before[:2], after[:2])):
                return _stop(f"gold/coupons {before[:2]} -> {after[:2]} on an Adv Boost")
            if not r or r.get("error"):
                why = f"Adv Boost refused ({(r or {}).get('error_text') or 'no reply'})"
                break
            if left != have - 1:
                return _stop(f"scrolls {have} -> {left} on an Adv Boost (one expected)")
            done += 1
            if os.environ.get("CHANNELING_ONE"):
                break
    if used_ui:
        ui.to_town(bot)
    soul_msg = _train_souls() if _soul_pills() > 0 else ""
    parts = []
    if done or (_scrolls() == 0 and not soul_msg):
        parts.append(f"{done} Adv Boosts with Channeling Scrolls ({_scrolls()} left)" + (f"; {why}" if why else ""))
    elif why:
        parts.append(why)
    if soul_msg:
        parts.append(soul_msg)
    return "; ".join(parts) or "nothing to use"
