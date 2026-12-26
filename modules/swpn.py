"""S.Wpn swaps (secret weapons): put the best piece in each formation ninja's four S.Wpn slots
(docs/swpn.md; Keshav 10-25: "continue to improve it"). A swap is free and bag-neutral: the old
piece goes back to the bag. The plan is swpnplan.plan() (per slot, the best total over the
formation, each ninja capped by its quality, no ninja downgraded).

Each swap is the client's own hero mount (statehook __nwMount = TProcessorHeros.
Perform_CS_MountEquipment, CS_Heros_Mount [hero][uid0][uid1]) and is confirmed by SC_Heros_Mount
(error 0, same hero and piece). Never: unequipping (it strips a slot), the S.Wpn window's Enhance
with missing materials (gold or coupons), Upgrade (gold), Disassembly (destroys, no confirm).
Formation only; the bench is never touched.
"""
import time

import statehook
import swpnplan

NAME = "swpn"
EVERY = 30 * 60
import os
ENHANCE_FRAG = 14107138
ENHANCE_STOP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "swpn_enhance_stopped")
_COMBINE_BACKOFF_UNTIL = [0.0]


def _frag_combines():
    qty = sum(int(it.get("quantity") or 0) for it in (statehook.bag() or {}).values()
              if it.get("template") == ENHANCE_FRAG and not it.get("temporary"))
    return qty // 20


def ready(bot):
    import direct
    if not statehook.live():
        return False
    if (not os.path.exists(ENHANCE_STOP) and time.time() >= _COMBINE_BACKOFF_UNTIL[0]
            and direct.available("__nwSWpnCombine") and _frag_combines() >= 1):
        return True
    p, e = swpnplan.plan(), swpnplan.enhance_plan()
    return bool(p) or bool(e)


def _combine_frags(log):
    import direct, lv100
    if os.path.exists(ENHANCE_STOP) or time.time() < _COMBINE_BACKOFF_UNTIL[0] or not direct.available("__nwSWpnCombine"):
        return 0
    cnt = min(_frag_combines(), 99)
    if cnt < 1:
        return 0
    before = lv100.money()
    t = time.time()
    rc = direct.call("__nwSWpnCombine", cnt)
    r = statehook.wait_for("SC_TalismanCombinResponse", t, timeout=5) if direct.ok(rc) else None
    if lv100.guard("swpn_enhance", before, "S.Wpn fragment combine"):
        log.append("STOP: gold/coupons fell on fragment combine")
        return 0
    if r and not r.get("error"):
        log.append(f"combined {cnt * 20} Enhance Fragments -> +{cnt} S.Wpn Enhance Talisman")
        time.sleep(0.5)
        return cnt
    _COMBINE_BACKOFF_UNTIL[0] = time.time() + 3600
    log.append(f"fragment combine refused ({r})")
    return 0


def _wallet():
    w = statehook.wallet() or {}
    return w.get("gold"), w.get("coupons")


def _enhance(bot, log, skip=()):
    """Free enhances of worn formation S.Wpns with their +0 copies in the bag (swpnplan.
    enhance_plan: only steps the copies cover in full). One press at a time through the client's
    own sender, type 0 (statehook nwSWpnEnhance), each re-checked against the server's bag first and
    followed by a gold/coupon check: any change stops it for good (data/swpn_enhance_stopped).
    `skip`: uids of worn pieces a pending swap will take off (no copies spent on them)."""
    import direct
    import ui
    if os.path.exists(ENHANCE_STOP):
        log.append("enhancing is stopped (data/swpn_enhance_stopped: a gold/coupon change; delete it to resume)")
        return
    if not direct.available("__nwSWpnEnhance"):
        return
    opened = False
    for h, piece, steps in swpnplan.enhance_plan() or []:
        if piece["uid"] in skip:
            continue
        for _ in range(steps):
            gear = statehook.equipment() or {}
            worn = next((it for it in (gear.get(h["hero"]) or {}).get("items", [])
                         if tuple(it["uid"]) == piece["uid"]), None)
            t = swpnplan.table().get(str(piece["template"]))
            if not worn or not t:
                log.append(f"{piece['name']}: no longer worn: enhance stopped")
                return
            lv = worn.get("level") or 0
            need = (t["levels"].get(str(lv + 1)) or [None])[0]
            own = sum(1 for it in (statehook.bag() or {}).values() if it["template"] == piece["template"]
                      and not it.get("temporary") and not (it.get("level") or 0))
            worn_all = [it for hh in (statehook.team() or [])
                        for it in (gear.get(hh["hero"]) or {}).get("items", []) if it.get("kind") == "treasure"]
            if swpnplan.talisman_allowed(worn_all, piece["template"]):
                own += sum(it["quantity"] for it in (statehook.bag() or {}).values()
                           if it["template"] == swpnplan.TALISMAN and not it.get("temporary"))
            if need is None or own < need:
                break                                # not fully covered: never a paid shortfall
            g0, c0 = _wallet()
            tm = time.time()
            rc = direct.call("__nwSWpnEnhance", piece["uid"][0], piece["uid"][1])
            if rc == 4 and not opened:                # the S.Wpn UI isn't built in this load
                opened = True
                if ui.open_icon(bot, "swpn"):
                    time.sleep(2)
                ui.to_town(bot)
                tm = time.time()
                rc = direct.call("__nwSWpnEnhance", piece["uid"][0], piece["uid"][1])
            if rc != 0:
                log.append(f"{piece['name']}: enhance not sent ({rc})")
                return
            r = statehook.wait_for("SC_TalismanUpgradeResponse", tm, timeout=5)
            time.sleep(1.0)
            g1, c1 = _wallet()
            if (g0 is not None and g1 is not None and g1 < g0) or (c0 is not None and c1 is not None and c1 < c0):
                log.append(f"STOP: gold/coupons dropped during an S.Wpn enhance ({g0}/{c0} -> {g1}/{c1})")
                import notify
                notify.send("Ninja World bot", f"Gold or coupons changed during an S.Wpn enhance "
                            f"({g0}/{c0} -> {g1}/{c1}): enhancing stopped.", key="swpn-gold", every=0)
                open(ENHANCE_STOP, "w").write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {g0}/{c0} -> {g1}/{c1}")
                raise StopIteration
            if not r or r.get("result") != 0:
                log.append(f"{piece['name']} +{lv}: enhance refused ({statehook.error_text((r or {}).get('result')) if r else 'no reply'})")
                return
            log.append(f"{h['name']} {piece['name']} +{lv} -> +{lv + 1} ({need} copies/talismans)")
            time.sleep(0.8)


def run(bot):
    import direct
    log, done = [], 0
    _combine_frags(log)
    plan = swpnplan.plan()
    if plan is None:
        return "no server data (state tap): nothing swapped"
    if not plan and not swpnplan.enhance_plan():
        if log:
            return "; ".join(log)
        return "every formation S.Wpn slot holds its best piece, and no copies cover an enhance"
    if plan and not direct.available("__nwMount"):
        return "the mount sender isn't in this game load (next reload): nothing swapped"
    team = {h["hero"] for h in statehook.team() or []}
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")

    def full():
        held, cap = statehook.bag_held(), (statehook.latest("SC_Account_CharInfoNtf") or {}).get("bag_capacity")
        return f"{held}/{cap}" if held is not None and cap and held >= cap else None

    if plan and full():
        # enhancing spends copies and frees slots; a swap may need one (10-25 11:04: 211/211)
        try:
            _enhance(bot, log, skip={old["uid"] for _h, _n, old, _g in plan if old})
        except StopIteration:
            return "; ".join(log)
        if full():
            log.append(f"bag full ({full()}): a swap may need a free slot; nothing swapped")
            plan = []
    for h, new, old, gain in plan:
        bag = statehook.bag() or {}
        it = bag.get(new["uid"])
        # re-checked against the server's own lists right before the call
        if h["hero"] not in team or not it or it.get("category") != "treasure" or it.get("temporary") \
                or swpnplan.quality(new["template"]) > swpnplan._hero_quality(h):
            log.append(f"{h['name']}: {new['name']} not mountable now: stopped")
            break
        t = time.time()
        direct.call("__nwMount", None, h["hero"], new["uid"][0], new["uid"][1])
        r = statehook.wait_for("SC_Heros_Mount", t, timeout=8)
        if not r or r.get("error") or r.get("hero") != h["hero"] or tuple(r.get("uid", ())) != new["uid"]:
            err = (r or {}).get("error")
            log.append(f"{h['name']}: {new['name']} not confirmed ({statehook.error_text(err) if err else r}): stopped")
            break
        done += 1
        log.append(f"{h['name']} {swpnplan.slot(new['template'])}: "
                   f"{(old['name'] + ' +' + str(old['level'])) if old else 'empty'} -> {new['name']} +{new['level']} ({gain:+d})")
        time.sleep(1.2)
    try:
        _enhance(bot, log)
    except StopIteration:
        pass
    time.sleep(1.5)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    bp = f"; Battle Points {bp0:,} -> {bp1:,}" if bp0 and bp1 else ""
    return f"{done} S.Wpn swaps: " + "; ".join(log or ["none needed"]) + bp
