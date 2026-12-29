"""Alien Invasion / Plane (act=46, TProcessorAlien): full 20-chapter 100-stage FREE-SKIP automation.

Verified from SWF + live 01000000.bin (TPlaneInvasionConfig):
- SC_Plane_LoadRet list1 holds ONLY previously beaten stages:
    srvStatus == 0 -> sweepable today (AllClean)!
    srvStatus == 1 -> already swept/done today!
- Normal Chapters 1-10 drop 14111315 (Alien fragment); Stage-5 ID unlocks hero exchange
  (NOTE official DB typo on Ch.10 stage 5: 21810005, NOT 21820005!).
- SR Chapters 11-20 (21831001..21840005) drop 14111393 (Alien Awakening fragment).
- BattleType_Alien has 100% FREE SKIP (data/skip_policy.json: "alien": "free").
- Zero gold paths anywhere. Combat pushes run only on main loop (not WORKER_DIRECT).
"""
import json
import os
import time

import lv100
import statehook
import ui

NAME = "alien"
EVERY = 2 * 3600
STATE = os.path.join(lv100.HERE, "data", "alien_state.json")
ALIEN_FRAG = 14111315
MAX_LOSSES = 2
MAX_FIGHTS_PER_RUN = 15

# (chapter_name, [stage1..stage5], exchange_frag_cost_or_0)
CHAPTERS = (
    ("Ch1 Curse lab", (21811001, 21811002, 21811003, 21811004, 21811005), 15000),
    ("Ch2 Suikazan", (21812001, 21812002, 21812003, 21812004, 21812005), 18000),
    ("Ch3 Battlefield hospital", (21813001, 21813002, 21813003, 21813004, 21813005), 21000),
    ("Ch4 Samurai", (21814001, 21814002, 21814003, 21814004, 21814005), 24000),
    ("Ch5 Kirigakure", (21815001, 21815002, 21815003, 21815004, 21815005), 27000),
    ("Ch6 Kumogakure", (21816001, 21816002, 21816003, 21816004, 21816005), 30000),
    ("Ch7 Naka Shrine", (21817001, 21817002, 21817003, 21817004, 21817005), 35000),
    ("Ch8 Kannabi Bridge", (21818001, 21818002, 21818003, 21818004, 21818005), 40000),
    ("Ch9 Mount Myoboku", (21819001, 21819002, 21819003, 21819004, 21819005), 45000),
    ("Ch10 Valley of the End", (21820001, 21820002, 21820003, 21820004, 21810005), 50000),
    ("SR Ch11 Curse lab", (21831001, 21831002, 21831003, 21831004, 21831005), 0),
    ("SR Ch12 Suikazan", (21832001, 21832002, 21832003, 21832004, 21832005), 0),
    ("SR Ch13 Battlefield hospital", (21833001, 21833002, 21833003, 21833004, 21833005), 0),
    ("SR Ch14 Samurai", (21834001, 21834002, 21834003, 21834004, 21834005), 0),
    ("SR Ch15 Kirigakure", (21835001, 21835002, 21835003, 21835004, 21835005), 0),
    ("SR Ch16 Kumogakure", (21836001, 21836002, 21836003, 21836004, 21836005), 0),
    ("SR Ch17 Naka Shrine", (21837001, 21837002, 21837003, 21837004, 21837005), 0),
    ("SR Ch18 Kannabi Bridge", (21838001, 21838002, 21838003, 21838004, 21838005), 0),
    ("SR Ch19 Mount Myoboku", (21839001, 21839002, 21839003, 21839004, 21839005), 0),
    ("SR Ch20 Valley of the End", (21840001, 21840002, 21840003, 21840004, 21840005), 0),
)


def _state():
    from bot import server_day
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "losses": {}, "swept": False,
              "exchanged": st.get("exchanged", [])}
    if not isinstance(st.get("losses"), dict):
        st["losses"] = {}
    st.setdefault("exchanged", [])
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _load():
    import direct
    if not direct.available("__nwPlaneLoad"):
        return None
    t = time.time()
    if not direct.ok(direct.call("__nwPlaneLoad")):
        return None
    return statehook.wait_for("SC_Plane_LoadRet", t, timeout=6)


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live():
        return False
    if (statehook.level() or 0) < 1001 or not direct.available("__nwPlaneLoad"):
        return False
    return time.time() >= _state().get("next", 0)


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 1001:
        return "locked (requires RI1 Lv.1001)"
    if not direct.available("__nwPlaneLoad"):
        return "alien hooks unavailable"
    st = _state()
    log = []
    d = _load()
    if not d:
        st["next"] = time.time() + 1800
        _save(st)
        return "alien load failed"
    stages = list(d.get("stages") or [])
    beaten_ids = {s["id"] for s in stages}

    # 1. Daily zero-UI sweep: srvStatus == 0 means previously cleared & sweepable today!
    if (direct.available("__nwPlaneAllClean") and not st.get("swept")
            and any(s.get("status") == 0 for s in stages)):
        before = lv100.money()
        t = time.time()
        rc = direct.call("__nwPlaneAllClean")
        r = statehook.wait_for("SC_Plane_AllCleanRet", t, timeout=6) if direct.ok(rc) else None
        if lv100.guard(NAME, before, "alien all clean"):
            log.append("STOP: gold/coupons fell on alien sweep")
            _save(st)
            return "; ".join(log)
        if r and not r.get("error"):
            st["swept"] = True
            log.append(f"swept {len(r.get('stages') or [])} Alien stage(s)")
        else:
            log.append(f"alien sweep: {r}")

    # 2. Zero-UI hero exchange (Normal Ch 1-10 once all 5 stages beaten & fragments covered)
    if direct.available("__nwPlaneExchange"):
        for ch_name, sids, frag_cost in CHAPTERS:
            if not frag_cost:
                continue
            s5 = sids[-1]
            if s5 in st["exchanged"] or not all(sid in beaten_ids for sid in sids):
                continue
            if lv100.count(ALIEN_FRAG) < frag_cost:
                continue
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwPlaneExchange", s5)
            r = statehook.wait_for("SC_Plane_ExchangeRet", t, timeout=6) if rc == 0 else None
            if lv100.guard(NAME, before, f"alien exchange {s5}"):
                log.append("STOP: gold/coupons fell on alien exchange")
                _save(st)
                return "; ".join(log)
            if r and not r.get("error"):
                st["exchanged"].append(s5)
                log.append(f"exchanged {ch_name} hero ({s5})!")
            else:
                log.append(f"exchange {ch_name} ({s5}): {r}")

    # 3. Combat push across all 20 chapters (main loop ONLY; 100% FREE SKIP, BP-growth gated!)
    import progression
    fought = 0
    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    first_unbeaten = next((sid for sid in CHAPTERS[0][1] if sid not in beaten_ids), None)
    ch1_walled = (not beaten_ids and first_unbeaten is not None
                  and not progression.can_try("alien", first_unbeaten, retry="growth")[0])
    if not _direct_ctx and direct.available("__nwPlaneFight") and not ch1_walled:
        try:
            for ch_idx, (ch_name, sids, _cost) in enumerate(CHAPTERS):
                if fought >= MAX_FIGHTS_PER_RUN or lv100.stopped(NAME):
                    break
                # Don't waste fights/Flash RAM poking harder chapters before Ch1 is cleared
                if ch_idx > 0 and not beaten_ids and st["losses"].get(CHAPTERS[0][0], 0) >= 1:
                    break
                if st["losses"].get(ch_name, 0) >= MAX_LOSSES:
                    continue
                for sid in sids:
                    if sid in beaten_ids:
                        continue
                    if not progression.can_try("alien", sid, retry="growth")[0]:
                        break
                    if fought >= MAX_FIGHTS_PER_RUN or st["losses"].get(ch_name, 0) >= MAX_LOSSES or lv100.stopped(NAME):
                        break
                    before = lv100.money()
                    t = time.time()
                    rc = direct.call("__nwPlaneFight", sid)
                    r = statehook.wait_for("SC_Plane_FightRet", t, timeout=6) if rc == 0 else None
                    if lv100.guard(NAME, before, f"alien fight {sid}"):
                        log.append("STOP: gold/coupons fell on alien fight")
                        _save(st)
                        return "; ".join(log)
                    if not r or r.get("error"):
                        log.append(f"alien fight {sid}: refused ({r})")
                        st["losses"][ch_name] = MAX_LOSSES
                        break
                    fought += 1
                    lv100.fight(bot, NAME, ui.has_town_bar)
                    res_pkt = statehook.latest("SC_SingleBattleResult", since=t)
                    won = bool(res_pkt and not res_pkt.get("error") and res_pkt.get("win"))
                    if not res_pkt:
                        d2 = _load()
                        won = any(x["id"] == sid for x in ((d2 or {}).get("stages") or []))
                    if won:
                        progression.record("alien", sid, "win")
                        beaten_ids.add(sid)
                        log.append(f"cleared Alien {ch_name} {sid}!")
                    else:
                        progression.record("alien", sid, "loss")
                        st["losses"][ch_name] = st["losses"].get(ch_name, 0) + 1
                        log.append(f"lost Alien {ch_name} {sid} ({st['losses'][ch_name]}/{MAX_LOSSES})")
                        break
        finally:
            if fought:
                time.sleep(1.5)
                ui.to_town(bot)

    st["next"] = time.time() + (600 if fought >= MAX_FIGHTS_PER_RUN else 6 * 3600)
    _save(st)
    return "; ".join(log or [f"{len(beaten_ids)}/100 Alien stages cleared"])
