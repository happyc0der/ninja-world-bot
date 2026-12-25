"""Sell stale loot from the bag (Keshav, 2026-10-20; server-driven 2026-10-24).

- ACCESSORIES (Keshav, 23:20): "delete all the copies and keep only one" - every duplicate
  beyond the first is sold. The copies are counted per TEMPLATE on the server's own bag
  (statehook.bag()), so two different accessories that share a name (Mist Bracelet is both the
  Bracelet slot's 14850023 and the Hand Chain's 14850027) never lose their last copy. Except
  KEEP_DUPLICATES (Keshav 10-22: spare Yaksa Power / Branded Agility are worth putting on more
  ninjas; "only keep those if we have it"): those are never sold.
- EQUIPMENT in the bag whose level is below the character's level tier, floor(level/10)*10:
  below 90 at Lv93, below 100 once he reaches Lv100 ("the definition will change").
- S.WEAPONS are not sold here: modules/bagspace.py sells only the ones no formation ninja wears or
  feeds (Keshav 10-25: "either sell or use them if possible"). Materials, jades, items and badges
  are never sold. Gear worn by the characters is never touched (only the bag is read).

Each slot's name and level come from its tooltip (bagread.hover + changed-region OCR), read
twice: an item is sold only when both reads agree, and an accessory only while the server's
count says a spare is left. Selling is irreversible, so until Keshav approves a first list
(data/sell_policy.json {"enabled": true}) run() only reports the candidates. The sell click uses
the item menu's "Sell" line and a confirm whose text mentions selling; anything mentioning gold
is cancelled.
"""
import json
import os
import re
import time

import bagread
import ocr
import statehook
import ui


def _known_level():
    """The server's level, or the last one it gave (progression keeps it; levels never go down):
    the town OCR of the level corner reads nothing at times (10-25 09:59 sellstale was "stuck")."""
    import progression
    try:
        return progression.level()
    except Exception:
        return None

NAME = "sellstale"
KEEP_DUPLICATES = ("yaksa power", "branded agility")
EVERY = 30 * 60               # looked at every half hour; ready() decides whether it runs
NEAR_FULL = 12                # free bag slots below which the bag has to be cleared

TABS = {"equipment": (318, 176), "accessories": (318, 305)}
QTY_OK, QTY_CANCEL = (572, 423), (687, 423)   # the "Items quantity" sell dialog (quantity defaults to 1)
LEVEL_BOX = (100, 52, 160, 72)              # "Lv.93" top left
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = os.path.join(HERE, "data", "sell_policy.json")
REPORT = os.path.join(HERE, "data", "sell_candidates.json")
TRAIL = os.path.join(HERE, "logs", "sell")


def enabled():
    import config
    try:
        with open(config.data_path("sell_policy.json"), encoding="utf-8-sig") as f:
            return bool(json.load(f).get("enabled"))
    except (OSError, ValueError):
        return False


def ready(bot):
    """When __nwSellItem is live, proactively clean stale gear/duplicate accessories anytime
    (costs no UI hovers). Otherwise wait until NEAR_FULL."""
    import direct, lv100
    if not statehook.live():
        return False
    level = statehook.level() or _known_level()
    if level and enabled() and not lv100.stopped(NAME) and statehook.bag() is not None:
        # Fast check via server bag before calling CDP direct.available
        tier = min(level, 120) // 10 * 10
        planned = _planned_templates()
        if _spares() or any(
            it.get("category") == "equipment" and not it.get("temporary")
            and (it.get("template") or 0) not in planned
            and (statehook.items().get(it.get("template") or 0) or {}).get("major") == 2
            and ((statehook.items().get(it.get("template") or 0) or {}).get("level") or 999) < tier
            and not (it.get("gems") or []) and (it.get("enchant") or 0) == 0
            and ((statehook.items().get(it.get("template") or 0) or {}).get("quality") or 99) < 5
            for it in statehook.bag().values()
        ):
            if direct.available("__nwSellItem"):
                res = _direct_sell(None, tier, False)
                if res is not None:
                    return bool(res[0])
    w = statehook.wallet() or {}
    cap, held = w.get("bag_capacity"), statehook.bag_held()
    if not cap or held is None:
        return False
    if cap - held >= NEAR_FULL:
        return False
    return bool(_spares())


def _spares():
    """{name: how many accessory stacks the server says are spare} - per template, every copy
    beyond the first; None without the tap. A name shared by two templates adds both templates'
    spares, so the last copy of either template is never sold. The temporary bag's copies don't
    count: they are not in the tab this module clicks (10-25: 6 of the 14 accessories were there)."""
    b = statehook.bag()
    if b is None:
        return None
    per = {}
    for it in b.values():
        t = it.get("template") or 0
        name = (it.get("name") or "").strip()
        if it.get("temporary"):
            continue
        if 14850000 <= t < 14860000 and name:         # accessories (S.Wpns are 148400xx)
            per[(name, t)] = per.get((name, t), 0) + 1
    out = {}
    for (name, _t), c in per.items():
        if any(k in name.lower() for k in KEEP_DUPLICATES):
            continue
        out[name] = out.get(name, 0) + max(0, c - 1)
    return {n: c for n, c in out.items() if c > 0}


def _spare_left(spares, name):
    """How many more of this tooltip name may be sold (the server's count, matched leniently)."""
    if spares is None:
        return 1                                      # no tap: the old one-per-name rule
    if name in spares:
        return spares[name]
    import difflib
    best = max(spares, key=lambda n: difflib.SequenceMatcher(None, n.lower(), (name or "").lower()).ratio(),
               default=None)
    if best and difflib.SequenceMatcher(None, best.lower(), (name or "").lower()).ratio() >= 0.8:
        return spares[best]
    return 0


def char_level(img):
    """Character level from the town corner ("Lv.95"), for when the tap has no level. At 1x OCR
    read nothing for 95 (10-22 13:40: fortify's cap and this module both failed), so a bigger scale
    first, like realm.level. At 4x the current client's "Lv.98" reads "w.9S"/"LFS" (10-24: every
    sellstale run then said "couldn't read the character level" and sold nothing), so 2x is tried
    first and the usual confusions are mapped back. run() prefers statehook.level(): the corner
    read "" again on 10-25 09:59 while the server said 98."""
    for scale in (2, 4, 1):
        txt = ocr.read(img, LEVEL_BOX, scale=scale)
        for a, b in (("O", "0"), ("S", "8"), ("s", "8"), ("B", "8"), ("l", "1"), ("I", "1")):
            txt = txt.replace(a, b)
        m = re.search(r"(\d{2,3})", txt)
        if m:
            return int(m.group(1))
    return None


def tooltip(bot, x, y):
    """(name, level, text) from the slot's tooltip, or (None, None, '') for an empty slot."""
    bot.g.move(900, 610)
    time.sleep(0.4)
    before = bot.shot()
    bagread.hover(bot, x, y)
    after = bot.shot()
    box = bagread.tooltip_box(before, after, x, y)
    if not box:
        return None, None, ""
    lines = [t for t, _ in ocr.lines(after, box)]
    text = " | ".join(lines)
    # the name: the first line that isn't a "Label:" / "Label: value" line or a bare number
    name = next((t.strip() for t in lines if t.strip() and ":" not in t and not re.fullmatch(r"[\d\s,.]+", t)
                 and not re.search(r"level|type|price|set\(|effect", t, re.I)), None)
    m = re.search(r"(?:Required|Use)?\s*Level\s*:?\s*(\d{1,3})", text, re.I)
    return name, (int(m.group(1)) if m else None), text


def _sell(bot, x, y, name=None):
    """Click the item, its "Sell" line, then confirm the quantity dialog. Returns "sold" or why not."""
    bot.g.click(x, y)
    time.sleep(0.8)
    img = bot.shot()
    hit = ui.find_text(img, (x - 60, y - 60, x + 140, y + 100), "Sell")
    if not hit:                                  # the caller's tooltip hover may still be open
        hit = ui.find_text(bot.shot(), (x - 140, y - 120, x + 160, y + 120), "Sell")
    if not hit:
        os.makedirs(TRAIL, exist_ok=True)
        bot.shot().save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-no-sell.jpg"), quality=75)
        bot.g.move(900, 610)
        return "no Sell line"
    bot.g.click(*hit)
    time.sleep(1.2)
    # The dialog is static, so up to three reads (2026-10-21: OCR of the whole dialog missed its
    # words on 3 of 4 real sell dialogs, and a live frame can read differently from the next).
    for _ in range(3):
        img = bot.shot()
        text = ocr.read(img, (480, 190, 790, 450)).lower()         # the dialog only (players walk behind it)
        title = ocr.read(img, (540, 193, 720, 216)).lower()            # "Items quantity"
        line = " ".join(t for t, _ in ocr.groups(img, (460, 300, 810, 430))).lower()   # "Selling X *1 can get N Silver"
        gold = "gold" in text or "gold" in line
        # The silver line is small: at 1x it read "ocosf_k3" on 10-24 and two sells were cancelled
        # ("Selling Mist Ring ... can get" only came out of the wider box, "Se'iing...ecanget").
        # Letters only, and "sil" as the stub of "Silver:"/"silvek"/"sil???" - the one word every
        # sell dialog carries however OCR mangles it. A gold dialog is caught above by "gold".
        # On 10-25 09:23 the line read nothing but "items 0k 006) cancel" and a Mist Gloves sale was
        # cancelled, so the dialog naming the item we clicked is proof enough as well.
        letters = "".join(ch for ch in text + " " + line if ch.isalpha())
        item = "".join(ch for ch in (name or "").lower() if ch.isalpha())
        known = ("sil" in letters or "selling" in letters or "canget" in letters
                 or (len(item) >= 6 and item[:6] in letters))
        if gold or ("items quantity" in title and known):
            break
        time.sleep(0.6)
    os.makedirs(TRAIL, exist_ok=True)
    img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-sell-dialog.jpg"), quality=75)
    if gold or "items quantity" not in title or not known:
        bot.g.click(*QTY_CANCEL)                       # not the sell dialog we know: back out
        time.sleep(1)
        return f"unexpected dialog: cancelled (title {title!r}, line {line[:50]!r}, gold {gold})"
    bot.g.click(*QTY_OK)                               # "Items quantity ... Selling X *1 can get N Silver"
    time.sleep(1.5)
    if "items quantity" in ocr.read(bot.shot(), (480, 190, 780, 220)).lower():
        bot.g.click(*QTY_CANCEL)
        return "dialog didn't close: cancelled"
    return "sold"


def _planned_templates():
    """Template IDs referenced by makeequip_plan.json — never sell planned gear."""
    out = set()
    try:
        import config
        with open(config.data_path("makeequip_plan.json"), encoding="utf-8") as f:
            plan = json.load(f)
        for tier in ("hunting", "hunting_4pc", "purple_flame", "demonic", "demonic_4pc"):
            cfg = plan.get(tier) or {}
            out.update(cfg.get("armor") or [])
            out.update((cfg.get("weapon_of") or {}).values())
    except (OSError, ValueError):
        pass
    return out


def _direct_sell(bot, tier, sell):
    """Server-driven stale-loot sell (no bag hovers/OCR); returns (found, log) or None if unavailable."""
    import direct
    import lv100
    if not direct.available("__nwSellItem") or lv100.stopped(NAME):
        return None
    b = statehook.bag()
    if b is None:
        return None
    meta = statehook.items()
    team_list = statehook.team() or []
    gear = statehook.equipment() or {}
    any_missing_acc = any(
        sum(1 for it in (gear.get(h["hero"]) or {}).get("items", []) if it["kind"] == "accessory") < 8
        for h in team_list
    )
    any_missing_eq = any(
        sum(1 for it in (gear.get(h["hero"]) or {}).get("items", []) if it["kind"] == "equipment") < 6
        for h in team_list
    )
    acc_swap_uids = set()
    try:
        from modules import accessories
        acc_swap_uids = {tuple(s["uid"]) for _h, _hid, s, _c in (accessories.swap_plan() or []) if s and s.get("uid")}
    except Exception:
        pass
    protected_mats = set(range(14300198, 14300208)) | {14300218} | set(range(99001001, 99001009)) | {99002009}
    items = [it for it in b.values() if not it.get("temporary")]
    acc_groups = {}
    found, log = [], []
    for it in items:
        t = it.get("template") or 0
        m = meta.get(t) or {}
        name = (it.get("name") or "").strip()
        if (14850000 <= t < 14860000 and m.get("can_sell", True) and name
                and not any(k in name.lower() for k in KEEP_DUPLICATES)):
            acc_groups.setdefault(t, []).append(it)
    to_sell = []
    if not any_missing_acc:
        for t, grp in acc_groups.items():
            grp_sorted = sorted(grp, key=lambda x: (-len(x.get("gems") or []), -(x.get("enchant") or 0),
                                                    -(x.get("extra_holes") or 0), -(x.get("level") or 0), x.get("uid")))
            for extra in grp_sorted[1:]:
                if ((extra.get("gems") or []) or (extra.get("enchant") or 0) > 0
                        or (extra.get("level") or 0) > 0
                        or tuple(extra["uid"]) in acc_swap_uids):
                    continue
                to_sell.append(("accessories", extra, "duplicate", (meta.get(t) or {}).get("level")))
    planned = _planned_templates()
    if not any_missing_eq:
        for it in items:
            t = it.get("template") or 0
            m = meta.get(t) or {}
            req_lv = m.get("level")
            if (it.get("category") == "equipment" and m.get("major") == 2 and m.get("can_sell", True)
                    and t not in planned and t not in protected_mats
                    and req_lv is not None and req_lv < tier
                    and not (it.get("gems") or []) and (it.get("enchant") or 0) == 0
                    and (it.get("level") or 0) == 0
                    and (m.get("quality") or 0) < 5):
                to_sell.append(("equipment", it, f"Lv{req_lv} < {tier}", req_lv))
    bag_opened = False
    for tab, it, why, disp_lv in to_sell:
        name = (it.get("name") or str(it["template"])).strip()
        found.append({"tab": tab, "slot": -1, "name": name, "level": disp_lv, "why": why})
        if not sell:
            continue
        q = max(1, min(it.get("quantity") or 1, 9999))
        before = lv100.money()
        t0 = time.time()
        rc = direct.call("__nwSellItem", it["uid"][0], it["uid"][1], q)
        if rc == 4 and bot is not None and not bag_opened:
            bag_opened = True
            if ui.open_icon(bot, "bag"):
                time.sleep(2)
            ui.to_town(bot)
            t0 = time.time()
            rc = direct.call("__nwSellItem", it["uid"][0], it["uid"][1], q)
        r = statehook.wait_for("SC_Backpack_SellItem", t0, timeout=6) if rc == 0 else None
        time.sleep(0.4)
        if lv100.guard(NAME, before, f"selling {name}"):
            log.append(f"STOP: gold/coupons moved selling {name}")
            break
        if rc != 0 or not r or r.get("error"):
            log.append(f"{name} ({why}): refused (rc={rc}, {r})")
            continue
        log.append(f"{name} ({why}): sold (direct)")
    return found, log


def run(bot):
    level = statehook.level() or _known_level()
    if level:
        tier = min(level, 120) // 10 * 10
        sell = enabled()
        res = _direct_sell(bot, tier, sell)
        if res is not None:
            found, log = res
            with open(REPORT, "w", encoding="utf-8") as _rf:
                json.dump({"level": level, "tier": tier, "candidates": found, "at": time.strftime("%Y-%m-%d %H:%M")}, _rf, indent=1)
            if not sell:
                return f"LIST ONLY (tier {tier}): {len(found)} to sell: " + ", ".join(f"{c['name']} ({c['why']})" for c in found)
            return "; ".join(log) or f"nothing below Lv{tier}"
    if not statehook.live():
        return "tap not live: skipping UI sell (protects enchanted/planned gear)"
    if not ui.to_town(bot):
        return "town not found"
    level = statehook.level() or _known_level() or char_level(bot.shot())   # the tap's own number: the corner read "" twice
    if not ui.open_icon(bot, "bag"):
        ui.to_town(bot)
        return "bag not found"
    time.sleep(1.5)
    if not level:
        os.makedirs(TRAIL, exist_ok=True)
        bot.shot().save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-no-level.jpg"), quality=75)
        ui.to_town(bot)
        return "stuck: couldn't read the character level"
    tier = min(level, 120) // 10 * 10
    sell = enabled()
    spares = _spares()
    found, log = [], []
    if spares:
        log.append("server: " + ", ".join(f"{n} x{c}" for n, c in spares.items()) + " spare")
    for tab, pos in TABS.items():
        bot.g.click(*pos)
        time.sleep(1.2)
        seen = set()                                 # accessory names already kept (no tap)
        i, guard, page = 0, 0, 1
        while guard < 200:
            guard += 1
            if i >= len(bagread.SLOTS):
                if page >= 3:                        # three pages cover the 211-stack bag
                    break
                bot.g.click(*bagread.PAGE_NEXT)
                time.sleep(1.2)
                page += 1
                i = 0
                continue
            x, y = bagread.SLOTS[i]
            name, lv, _ = tooltip(bot, x, y)
            if name is None:
                break                                # first empty slot: the tab is done
            if tab == "equipment":
                tip_low = (name or "").lower() + " " + _.lower()
                protected = any(k in tip_low for k in ("enchant", "jade", "hunting soul", "demonic", "purple flame"))
                stale = lv is not None and lv < tier and not protected
                why = f"Lv{lv} < {tier}"
            else:
                # a real accessory tooltip has a Required Level line and an Accessory Type
                ok = lv is not None and "accessory" in _.lower()
                if ok and spares is not None:
                    stale = _spare_left(spares, name) > 0      # the server's count decides
                else:
                    stale = ok and name in seen and not any(k in name.lower() for k in KEEP_DUPLICATES)
                why = "duplicate"
                if ok:
                    seen.add(name)
            if stale:
                name2, lv2, _ = tooltip(bot, x, y)       # second read must agree
                if (name2, lv2) == (name, lv):
                    found.append({"tab": tab, "slot": i, "name": name, "level": lv, "why": why})
                    if sell:
                        res = _sell(bot, x, y, name)
                        log.append(f"{name} ({why}): {res}")
                        if res.startswith("sold"):
                            if spares is not None and spares.get(name):
                                spares[name] -= 1
                            continue                     # items shift left: read this slot again
            i += 1
    json.dump({"level": level, "tier": tier, "candidates": found, "at": time.strftime("%Y-%m-%d %H:%M")},
              open(REPORT, "w", encoding="utf-8"), indent=1)
    ui.to_town(bot)
    if not sell:
        return f"LIST ONLY (tier {tier}): {len(found)} to sell: " + ", ".join(f"{c['name']} ({c['why']})" for c in found)
    return "; ".join(log) or f"nothing below Lv{tier}"
