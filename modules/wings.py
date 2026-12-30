"""Ninja Wings (Functions -> Ninja Wings; TProcessorWing): team-wide stat bonus.

1. Firewing Cave Normal (`10001`, Lv.110, 0 gold, 0 VIP):
   - If `history_stage > cur_stage`: `AUTO_FIGHT` (`__nwWingAct(8, 10001)`) sweeps all cleared stages
     in one packet daily (free, no VIP/Kaguya gate!).
   - Otherwise `FIGHT` (`__nwWingAct(7, 10001)`) clears remaining Normal stages up to stage 20
     (stopping on error or 2 consecutive non-advances). Awards 50 Colorful Plumes/day!
2. Free Colorful Plume Enhance (`__nwWingAct(2, 0)`):
   - **QUADRUPLE GUARDED**: AS3 bytecode returns 3 with NO packet sent if `FWing.ColorfulFeather <= 0`;
     Python checks `colorful_feather > 0`, probes 1-by-1 verifying `new_feather == f0 - 1`, and
     runs `lv100.guard` after every press!
3. Daily Silver Enhance (`__nwWingAct(1, 0)` or `SILVER_BTN` fallback): up to 20 presses/day within
   `BUDGET = 12_000_000`.
NEVER: `op=3` (AUTO_STRENGTHEN 1000g) or `op=9` (RESET 200g) — hard-blocked in direct.py & AS3 bytecode.
"""
import json
import os
import struct
import time

import config
import lv100
import progression
import statehook
import ui

NAME = "wings"
EVERY = 3 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "wings_state.json")
SILVER_BTN = (749, 500)
PRESSES = 20
BUDGET = 12_000_000
SILVER_FLOOR = int(config.get("resources.wings_silver_floor", 10_000_000))
LOW_SILVER_FLOOR = int(config.get("resources.wings_low_silver_floor", 3_000_000))
LOW_PRICE_CAP = 200_000                  # presses 1-4 (50K..200K = 500K/day; 70-220 BP/M ROI)
PRICE_AT = 26
PRESSES_AT = 30
NORMAL_CAMP = 10001
NORMAL_MAX_STAGES = 20
MAX_PLUMES_PER_RUN = 100


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f)


def _floor_for(need):
    return LOW_SILVER_FLOOR if need <= LOW_PRICE_CAP else SILVER_FLOOR


def _silver_ok(need):
    """Keep Silver above tiered floor (3M for cheap 50K-200K presses, 10M for 250K-500K) so wings
    never starves fortify, beastraise, eightgates, or dailytask, and yield while Daily Task has an
    active unfinished Fortify Ninja Tool quest."""
    silver = (statehook.wallet() or {}).get("silver")
    floor = _floor_for(need)
    if silver is not None and silver - need < floor:
        return False
    try:
        from modules import dailytask
        q = (dailytask._server_state() or {}).get("quest") or {}
        if q.get("name") == "fortify ninja tool" and (q.get("have") or 0) < (q.get("need") or 0):
            return False
    except Exception:
        pass
    return True


def ready(bot):
    from bot import server_day
    if lv100.stopped(NAME):
        return False
    st = _state()
    day = server_day()
    if st.get("cave_day") != day:
        return True
    if st.get("done") != day:
        if st.get("day") != day:
            need = 50_000
        else:
            need = st.get("price") or (500_000 if st.get("spent") else 50_000)
        if _silver_ok(need):
            return True
    info = statehook.latest("SC_Wing_LoadInfoRet") or {}
    # Prefer saved st["colorful_feather"] if it's newer than the cached LoadInfoRet
    if st.get("feather_ts", 0) >= (info.get("_t") or 0):
        return (st.get("colorful_feather") or 0) > 0
    return (info.get("colorful_feather") or 0) > 0


def _price(p):
    return struct.unpack_from(">I", p, PRICE_AT)[0] if p and len(p) >= PRICE_AT + 4 else None


def _left(p):
    # SC_Wing_CommonRet (COIN_STRENGTHEN): [30..34]=CoinCount (left), [34..38]=CoinExp
    if not p or len(p) < PRESSES_AT + 4:
        return None
    left = struct.unpack_from(">I", p, PRESSES_AT)[0]
    return left if left <= PRESSES else None


def _in_wings(img, after=0.0):
    import ocr
    from modules import fights
    if fights.state(img) in ("battle", "victory", "failure"):
        return False
    if after and statehook.latest("SC_Wing_LoadInfoRet", since=after):
        return True
    return "wing" in ocr.read(img, (420, 15, 840, 110)).lower()


def _dismiss_popup(bot):
    """Dismiss FUIWindowInformationSure modal popup shown after AUTO_FIGHT / rewards.
    Cancels immediately if any dialog mentions gold or coupons (never clicks OK blindly)."""
    import ocr
    img = bot.shot()
    groups = ocr.groups(img, (400, 180, 860, 520))
    text = " ".join(g[0] for g in groups).lower()
    if "gold" in text or "coupon" in text:
        for txt, box in groups:
            if txt.strip().lower() in ("cancel", "close"):
                bot.g.click((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
                time.sleep(0.8)
                break
        return False
    for word in ("ok", "confirm", "sure", "close"):
        for txt, box in groups:
            if txt.strip().lower() == word:
                bot.g.click((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
                time.sleep(0.8)
                return True
    return False


def _camp(info, cid=NORMAL_CAMP):
    for c in (info or {}).get("campaigns") or []:
        if c.get("id") == cid:
            return c
    return {}


def _load(timeout=6):
    import direct
    if not direct.available("__nwWingLoad"):
        return None
    t = time.time()
    direct.call("__nwWingLoad")
    return statehook.wait_for("SC_Wing_LoadInfoRet", t, timeout=timeout)


def _cave(bot, info, st, log, opened_ui=True, fought_out=None):
    from bot import server_day
    import direct
    if not direct.available("__nwWingAct"):
        return info
    c = _camp(info)
    cur_s = int(c.get("cur_stage") or 0)
    hist_s = int(c.get("history_stage") or 0)
    # 1. Sweep previously cleared Normal stages via free AUTO_FIGHT (op=8, 10001)
    if hist_s > cur_s:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwWingAct", 8, NORMAL_CAMP)
        r = statehook.wait_for("SC_Wing_CommonRet", t, timeout=8) if rc == 0 else None
        time.sleep(0.6)
        problem = lv100.guard(NAME, before, "Firewing Cave auto-fight")
        if problem:
            log.append("STOP: " + problem)
            return info
        if r and not r.get("error"):
            cur_s = int(r.get("cur_stage") or hist_s)
            log.append(f"cave auto-fight -> stage {cur_s} (plumes={r.get('colorful_feather', '?')})")
            if opened_ui:
                time.sleep(0.8)
                _dismiss_popup(bot)
            info = _load(5) or info
            if r.get("colorful_feather") is not None:
                info["colorful_feather"] = r["colorful_feather"]
        else:
            log.append(f"cave auto-fight refused ({rc}, {r})")
    # 2. Fight remaining Normal stages via free FIGHT (op=7, 10001)
    wins, losses, fights = 0, 0, 0
    for _ in range(NORMAL_MAX_STAGES + 2):
        c = _camp(info)
        cur_s = int(c.get("cur_stage") or 0)
        if cur_s >= NORMAL_MAX_STAGES or fights >= NORMAL_MAX_STAGES:
            break
        if os.environ.get("WINGS_ONE_FIGHT") and fights >= 1:
            break
        ok_try, why_try = progression.can_try("wings_cave", cur_s, retry="growth")
        if not ok_try:
            log.append(f"cave stage {cur_s} paused ({why_try})")
            st["cave_day"] = server_day()
            break
        if getattr(bot, "direct_only", False):
            raise ui.NeedsUI("wings cave battle")
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwWingAct", 7, NORMAL_CAMP)
        if rc != 0:
            log.append(f"cave fight not sent (rc={rc})")
            break
        r = statehook.wait_for("SC_Wing_CommonRet", t, timeout=8)
        fights += 1
        if r and r.get("error"):
            log.append(f"cave fight stopped ({r.get('error_text') or r['error']})")
            st["cave_day"] = server_day()
            break
        if fought_out is not None:
            fought_out[0] = True
        # Wait out battle until back on Ninja Wings window (or town when launched zero-UI)
        t_after = (r.get("_t") if r else t) + 0.5
        back_fn = (lambda img, a=t_after: _in_wings(img, after=a)) if opened_ui else (
            lambda img, a=t_after: ui.in_town(img) or _in_wings(img, after=a))
        res = lv100.fight(bot, "wings", back_fn)
        if opened_ui:
            time.sleep(0.8)
            _dismiss_popup(bot)
        problem = lv100.guard(NAME, before, "Firewing Cave fight")
        if problem:
            log.append("STOP: " + problem)
            return info
        fresh = statehook.latest("SC_Wing_LoadInfoRet", since=t_after) or _load(5)
        if fresh:
            new_s = int(_camp(fresh).get("cur_stage") or 0)
            if new_s > cur_s:
                progression.record("wings_cave", cur_s, "win")
                wins += 1
                losses = 0
                cur_s = new_s
            else:
                progression.record("wings_cave", cur_s, "loss")
                losses += 1
            info = fresh
            if losses >= 2:
                log.append(f"cave stopped after 2 non-advances at stage {cur_s} (last fight={res})")
                st["cave_day"] = server_day()
                break
        else:
            break
    if wins:
        log.append(f"cave fought {wins} stage(s) won (cur={cur_s})")
    if _camp(info).get("cur_stage", 0) and (losses >= 2 or wins >= NORMAL_MAX_STAGES):
        st["cave_day"] = server_day()
    return info


def _plumes(info, log):
    """Spend free Colorful Plumes via op=2 (ONLY while colorful_feather > 0, guarded in AS3 + Python)."""
    import direct
    if not direct.available("__nwWingAct"):
        return info
    feather = int((info or {}).get("colorful_feather") or 0)
    used = 0
    while feather > 0 and used < MAX_PLUMES_PER_RUN:
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwWingAct", 2, 0)
        if rc == 3:
            log.append("plume guard blocked op=2 (FWing.ColorfulFeather == 0)")
            feather = 0
            break
        r = statehook.wait_for("SC_Wing_CommonRet", t, timeout=6) if rc == 0 else None
        time.sleep(0.25)
        problem = lv100.guard(NAME, before, "Wing plume enhance")
        if problem:
            log.append("STOP: " + problem)
            return info
        if not r or r.get("error"):
            log.append(f"plume enhance stopped ({rc}, {(r or {}).get('error_text') or r})")
            break
        new_f = r.get("colorful_feather")
        if new_f is None or new_f != feather - 1:
            msg = f"Wing plumes {feather} -> {new_f} on 1 op=2 press"
            with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
            import notify
            notify.send("Ninja World bot", f"wings stopped: {msg}", key="wings-stop", every=0)
            log.append("STOP: " + msg)
            return info
        feather = int(new_f)
        info["colorful_feather"] = feather
        if r.get("cur_exp") is not None:
            info["cur_exp"] = r["cur_exp"]
        used += 1
    if used:
        log.append(f"{used} Colorful Plume enhances (plumes left {feather})")
        _load(4)
    return info


def run(bot):
    from bot import server_day
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/wings_stopped; delete it to resume)"
    st = _state()
    day = server_day()
    if st.get("day") != day:
        st = {"day": day, "spent": 0, "price": None}
    bp0 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    log = []
    done, left, why = 0, None, ""
    spent, price = st.get("spent", 0), st.get("price")
    opened_ui = False
    did_fight = [False]
    try:
        # Wave L: try zero-UI load first (TProcessorWing.UpdateUI is null-guarded in SWF)
        info = _load(6)
        if not info or info.get("error"):
            opened_ui = True
            t = time.time()
            if not ui.open_function(bot, "Ninja Wings"):
                return "Ninja Wings not found in Functions"
            info = statehook.wait_for("SC_Wing_LoadInfoRet", t, timeout=10)
            if not info or info.get("error"):
                return "the Ninja Wings window didn't open (no reply from the server)"
            time.sleep(2)
        if price is None and info.get("coin_price"):
            price = info["coin_price"]

        # 1. Free Colorful Plumes (op=2, quadruple guarded)
        if not lv100.stopped(NAME) and (info.get("colorful_feather") or 0) > 0:
            info = _plumes(info, log)

        # 2. Daily Silver Enhance (op=1)
        use_direct = direct.available("__nwWingAct")
        if st.get("done") != day and not lv100.stopped(NAME) and not (not use_direct and not opened_ui):
            if price is not None and spent + price > BUDGET:
                st["done"] = day
                log.append(f"today's {BUDGET:,} silver budget is used ({spent:,})")
            else:
                for _ in range(PRESSES):
                    cur_need = price or 50_000
                    if not _silver_ok(cur_need):
                        sil = (statehook.wallet() or {}).get("silver")
                        fl = _floor_for(cur_need)
                        why = (f"silver floor ({sil:,} - {cur_need:,} < {fl:,})"
                               if sil is not None and sil - cur_need < fl
                               else "yielding silver to Daily Task (fortify)")
                        break
                    before = lv100.money()
                    t = time.time()
                    if use_direct:
                        rc = direct.call("__nwWingAct", 1, 0)
                        got = [statehook.wait_for("SC_Wing_CommonRet", t, timeout=6)] if rc == 0 else []
                        got = [g for g in got if g]
                    else:
                        bot.g.click(*SILVER_BTN)
                        got = []
                        for _w in range(10):
                            got = statehook.messages(t, ["SC_Wing_CommonRet"]) or []
                            if got:
                                break
                            time.sleep(0.5)
                    problem = lv100.guard(NAME, before, "a Silver Enhance")
                    if problem:
                        why = "STOP: " + problem
                        break
                    if not got:
                        why = "no reply (no presses left, or the button moved)"
                        break
                    g = got[-1]
                    if isinstance(g, dict):
                        if g.get("error"):
                            why = f"refused ({g.get('error_text') or g['error']})"
                            break
                        done += 1
                        spent += price or 50_000
                        price, left = g.get("price"), g.get("count_left")
                        if g.get("colorful_feather") is not None:
                            info["colorful_feather"] = g["colorful_feather"]
                    else:
                        p = g[3]
                        if struct.unpack_from(">I", p, 0)[0] != 0:
                            why = f"refused ({p[:8].hex()})"
                            break
                        done += 1
                        spent += price or 50_000
                        price, left = _price(p), _left(p)
                    if left == 0:
                        break
                    if price is None or spent + price > BUDGET:
                        why = (f"next press {price:,} silver would pass today's {BUDGET:,} budget"
                               if price else "no price in the reply")
                        break
                    time.sleep(0.4)
                st.update(spent=spent, price=price)
                if left == 0 or why.startswith("next press") or (why.startswith("no reply") and done == 0):
                    st["done"] = day

        # 3. Firewing Cave Normal (10001) - run after plumes & silver enhance
        st["colorful_feather"] = int((info or {}).get("colorful_feather") or 0)
        st["feather_ts"] = time.time()
        _save(st)
        if st.get("cave_day") != day and not lv100.stopped(NAME):
            info = _cave(bot, info, st, log, opened_ui=opened_ui, fought_out=did_fight)
        st["colorful_feather"] = int((info or {}).get("colorful_feather") or 0)
        st["feather_ts"] = time.time()
        _save(st)
    finally:
        try:
            _save(st)
        except Exception:
            pass
        if opened_ui or did_fight[0]:
            ui.to_town(bot)
    bp1 = (statehook.latest("SC_Account_UserFightVauleRet") or {}).get("pve")
    parts = []
    if done or left is not None:
        parts.append(f"{done} Silver Enhance presses (presses left {left})")
    parts.extend(log)
    if why:
        parts.append(why)
    if bp0 and bp1 and bp1 != bp0:
        parts.append(f"Battle Points {bp0:,} -> {bp1:,}")
    return "; ".join(parts) or "nothing to do"
