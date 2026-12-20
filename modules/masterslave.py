"""Master/Slave (Functions -> Master&Slave, the local one), Keshav 2026-10-21: interactions
and EXP extraction.

Each slave slot shows: "Interact" (ready) or "Interact Cooldown hh:mm:ss", Working Time,
EXP waiting, and Extract / Press / Draining / Release.
- Extract: moves the slave's waiting EXP into Max EXP (free). Pressed whenever EXP > 0.
- Interact: 5 a day with a cooldown between them. Pressed when the row no longer reads
  "Cooldown" (OCR can't read the button's own label); it opens "Interaction" (Pacify /
  Trick tabs) and the bot picks Pacify -> "Sweet Words" (free; interactions 5 -> 4 live).
- Both are confirmed by the server's replies (SC_Mentorship_IntercationRet / SC_Mentorship_GetExpRet):
  on 10-26 the run logged "interacted (Sweet Words)" 38 times while the server answered one
  interaction (04:11): the cooldown timer misread and the clicks hit a closed button. A press with
  no reply is logged as such, and the next interaction waits for the reply's cooldown.
- Never: Press ("spend 10 Gold or Coupons to directly receive 1 hour of EXP"), Draining
  (not checked), Release (frees the slave), the slave portrait / Catch (catching needs a
  player beaten in the Arena; opens the Defeated list).
"""
import re
import time

import ocr
import ui

NAME = "masterslave"
EVERY = 15 * 60

SLOT_ROW = (270, 338, 420, 364)     # "Interact" / "Interact Cooldown 00:13:17"
INTERACT = (348, 351)
EXTRACT = (308, 438)
EXP_BOX = (330, 398, 420, 420)
TITLE = (510, 85, 750, 118)


def _title_ok(bot):
    t = ocr.read(bot.shot(), TITLE).lower().replace(" ", "")
    return "slavecontract" in t


def _open(bot):
    if _title_ok(bot):
        return True
    if not ui.open_function(bot, "Master Slave"):
        return False
    time.sleep(3)
    return _title_ok(bot)


def _exp(img):
    m = re.search(r"(\d+)", ocr.read(img, EXP_BOX, scale=4).replace("O", "0"))
    return int(m.group(1)) if m else 0


def _has_slave(img):
    return "working" in ocr.read(img, (270, 365, 330, 395)).lower()


def ready(bot):
    """Only with a slave (SC_Mentorship_LoadBaseDataRet at every login; all 51 on 10-22/23 had
    none, while the module opened the window every 15 min). No tap: look, as before."""
    import statehook
    m = statehook.latest("SC_Mentorship_LoadBaseDataRet")
    if not m or "slaves" not in m:
        return True
    if statehook.latest("SC_Mentorship_ArrestDiscipleRet", since=m["_t"]):
        return True                                    # caught one since the snapshot (slavecatch)
    return bool(m["slaves"])


def run(bot):
    import statehook
    if not _open(bot):
        ui.to_town(bot)
        return "Master/Slave not found"
    log = []
    img = bot.shot()
    if not _has_slave(img):
        ui.to_town(bot)
        return "no slave (catching needs a player beaten in the Arena)"
    timer = re.search(r"\d+:\d+", ocr.read(img, (328, 340, 420, 362), scale=4))
    if not timer:
        bot.g.click(*INTERACT)                      # opens "Interaction": Pacify / Trick tabs
        time.sleep(2.5)
        img = bot.shot()
        if "interaction" not in ocr.read(img, (560, 185, 700, 210)).lower():
            timer = True                            # nothing opened: still on cooldown
    if not timer:
        hit = ui.find_text(img, (590, 360, 720, 395), "Sweet Words") or (649, 377)
        t = time.time()
        bot.g.click(*hit)                           # Pacify -> Sweet Words (free)
        r = statehook.wait_for("SC_Mentorship_IntercationRet", t, timeout=5)
        time.sleep(1)
        if not _title_ok(bot):
            ui.to_town(bot)
            return "sweet words left an unexpected screen"
        log.append("interacted (Sweet Words)" if r else "Sweet Words pressed: no interaction (cooldown)")
    img = bot.shot()
    exp = _exp(img)
    if exp > 0:
        t = time.time()
        bot.g.click(*EXTRACT)
        r = statehook.wait_for("SC_Mentorship_GetExpRet", t, timeout=5)
        time.sleep(1)
        log.append(f"extracted {exp} EXP" if r else f"Extract pressed ({exp} EXP read): no reply")
    ui.to_town(bot)
    return "; ".join(log) or "interact on cooldown, no EXP yet"
