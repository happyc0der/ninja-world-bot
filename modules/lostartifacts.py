"""Lost Mystery & Sacred Artifacts (TProcessorLostShenQiMain, unlocked at 1RI Lv.1 / 1001).

Verified from TApplication.swf + new.bin:
- 1 free maze/day (BeginMiGongCishu < 1), 12x12 grid (0,0) -> (11,11), 30 starting AP.
- Exact 100/100 Naruto Q&A answers in data/lostartifacts.json (TNinjiaQuestions).
- Sacred Artifact Forge (14840037..40 Lv.10 + 100 Lost Jade -> 14840041..44) and
  LevelUp (14100019 Talisman + 14111282 Lost Jade + 14111311 Artifacts Core for Lv.11+)
  are 100% item-only (zero gold).
- STRICT F2P: NEVER calls Buy_Skip, Buy_Reset, or op 0/1 (skip/change); AS3 guards enforce
  BeginMiGongCishu < 1 && CurGameState == 0 for start and op in (2, 100) for deal.
"""
import collections
import json
import os
import time

import lv100
import statehook
import ui
from bot import server_day

NAME = "lostartifacts"
EVERY = 30 * 60
DATA_PATH = os.path.join(lv100.HERE, "data", "lostartifacts.json")
STATE = os.path.join(lv100.HERE, "data", "lostartifacts_state.json")

TALISMAN_ID = 14100019
LOST_JADE_ID = 14111282
CORE_ID = 14111311
NPC_FIGHT_EVENTS = {24200001, 24200019, 24200020}
BAD_EVENTS = {24200005, 24200006, 24200007, 24200008}  # Remove 1..3 Actions, Random Teleport
GOOD_EVENTS = {24200002, 24200003, 24200004, 24200009, 24200010, 24200011, 24200012, 24200013, 24200014}
_DB = None


def _db():
    global _DB
    if _DB is None:
        try:
            _DB = json.load(open(DATA_PATH, encoding="utf-8"))
        except (OSError, ValueError):
            _DB = {}
    return _DB


def _state():
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != server_day():
        st = {"day": server_day(), "maze_done": False, "next": 0}
    return st


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _bag_qty(tpl):
    return sum(int(it.get("quantity") or 0) for it in (statehook.bag() or {}).values()
               if it.get("template") == tpl and not it.get("temporary"))


def _artifact_candidates():
    """Return (forges, upgrades) across worn formation + main bag treasures."""
    db = _db()
    forge_tbl = db.get("forge") or {}
    up_tbl = db.get("upgrade") or {}
    lost_jade = _bag_qty(LOST_JADE_ID)
    talisman = _bag_qty(TALISMAN_ID)
    core = _bag_qty(CORE_ID)

    items_all = []
    gear = statehook.equipment() or {}
    for h in statehook.team() or []:
        for it in (gear.get(h["hero"]) or {}).get("items", []):
            if it.get("kind") == "treasure":
                items_all.append((h["hero"], it))
    for it in (statehook.bag() or {}).values():
        if it.get("category") == "treasure" and not it.get("temporary"):
            items_all.append((0, it))

    forges, upgrades = [], []
    for hero_id, it in items_all:
        tpl = str(it.get("template") or 0)
        lv = int(it.get("level") or 0)
        if tpl in forge_tbl:
            rec = forge_tbl[tpl]
            if lv >= rec["need_level"] and lost_jade >= rec["cost_lost"]:
                forges.append((hero_id, it, rec))
        elif tpl in up_tbl and lv < 20:
            # TProcessoriShenQiUpgrade.UpdateView reads row `lv` for upgrading lv -> lv+1
            cost = up_tbl[tpl].get(str(lv))
            if (cost and talisman >= cost["talisman"]
                    and lost_jade >= cost["lost_jade"]
                    and core >= cost["core"]):
                upgrades.append((hero_id, it, cost))
    return forges, upgrades


def _do_artifacts(log, st):
    import direct
    if time.time() < st.get("art_next", 0):
        return 0, False
    did = 0
    if direct.available("__nwMazeForge"):
        for _ in range(4):
            forges, _ = _artifact_candidates()
            if not forges:
                break
            hero_id, it, rec = forges[0]
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwMazeForge", it["uid"][0], it["uid"][1], hero_id)
            r = statehook.wait_for("S2C_MAZE_Forge_Sacre", t, timeout=6) if direct.ok(rc) else None
            if lv100.guard(NAME, before, f"forge artifact {it['template']}"):
                log.append("STOP: gold/coupons fell on artifact forge")
                return did, True
            if not r or r.get("error"):
                st["art_next"] = time.time() + 3600
                log.append(f"artifact forge refused ({r})")
                break
            did += 1
            log.append(f"forged {it.get('name', it['template'])} -> {rec['artifact']}")
            time.sleep(0.5)
    if direct.available("__nwMazeLevelUp") and time.time() >= st.get("art_next", 0):
        for _ in range(10):
            _, upgrades = _artifact_candidates()
            if not upgrades:
                break
            # Upgrade worn pieces before bag pieces, lowest level first
            upgrades.sort(key=lambda x: (x[0] == 0, int(x[1].get("level") or 0)))
            hero_id, it, cost = upgrades[0]
            before = lv100.money()
            t = time.time()
            rc = direct.call("__nwMazeLevelUp", it["uid"][0], it["uid"][1], hero_id)
            r = statehook.wait_for("S2C_MAZE_Sacre_Level_Up", t, timeout=6) if direct.ok(rc) else None
            if lv100.guard(NAME, before, f"upgrade artifact {it['template']}"):
                log.append("STOP: gold/coupons fell on artifact upgrade")
                return did, True
            if not r or r.get("error"):
                st["art_next"] = time.time() + 3600
                log.append(f"artifact upgrade refused ({r})")
                break
            did += 1
            log.append(f"upgraded {it.get('name', it['template'])} +{int(it.get('level') or 0) + 1}")
            time.sleep(0.5)
    return did, False


def _next_step(cx, cy, ev_map, visited):
    """Pick an adjacent cardinal move on 12x12 grid toward (11,11), avoiding known bad events."""
    goal = (11, 11)
    if (cx, cy) == goal:
        return None
    # Dijkstra over grid: normal step=10, good event=6, bad event=60, already-visited=12
    import heapq
    pq = [(0, cx, cy, None)]
    best = {(cx, cy): 0}
    while pq:
        cost, x, y, first = heapq.heappop(pq)
        if (x, y) == goal:
            return first
        if cost > best.get((x, y), 10**9):
            continue
        # Prefer moving right/down first when tied
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nx, ny = x + dx, y + dy
            if not (0 <= nx <= 11 and 0 <= ny <= 11):
                continue
            eid = ev_map.get((nx, ny), 0)
            step = 60 if eid in BAD_EVENTS else (6 if eid in GOOD_EVENTS and (nx, ny) not in visited else (12 if (nx, ny) in visited else 10))
            nc = cost + step
            if nc < best.get((nx, ny), 10**9):
                best[(nx, ny)] = nc
                heapq.heappush(pq, (nc, nx, ny, first or (nx, ny)))
    # Fallback greedy step toward (11, 11)
    if cx < 11:
        return (cx + 1, cy)
    return (cx, cy + 1)


def _get_info():
    import direct
    t = time.time()
    if not direct.ok(direct.call("__nwMazeInfo")):
        return None
    return statehook.wait_for("S2C_MAZE_Get_Info", t, timeout=6)


def _get_events():
    import direct
    ev_map = {}
    if direct.available("__nwMazeEvents"):
        t = time.time()
        if direct.ok(direct.call("__nwMazeEvents")):
            r = statehook.wait_for("S2C_MAZE_Get_Event_Info", t, timeout=4)
            for x, y, eid in (r or {}).get("events") or []:
                ev_map[(int(x), int(y))] = int(eid)
    return ev_map


def ready(bot):
    import direct
    if lv100.stopped(NAME) or not statehook.live() or (statehook.level() or 0) < 1001:
        return False
    if not direct.available("__nwMazeInfo"):
        return False
    st = _state()
    if time.time() >= st.get("art_next", 0):
        forges, upgrades = _artifact_candidates()
        if forges or upgrades:
            return True
    if st.get("maze_done") or time.time() < st.get("next", 0):
        return False
    return True


def run(bot):
    import direct
    import state as _st_mod
    if lv100.stopped(NAME):
        return f"stopped (data/{NAME}_stopped)"
    if (statehook.level() or 0) < 1001:
        return "locked (requires 1RI Lv.1001)"
    if not direct.available("__nwMazeInfo"):
        return "lostartifacts hooks unavailable"

    log = []
    st = _state()
    _did_art, stopped = _do_artifacts(log, st)
    if _did_art or st.get("art_next"):
        _save(st)
    if stopped:
        _save(st)
        return "; ".join(log)

    _direct_ctx = (getattr(_st_mod, "WORKER_DIRECT", False) or getattr(_st_mod, "DIRECT", None)
                   or getattr(bot, "direct_only", False))
    if _direct_ctx:
        if not st.get("maze_done") and time.time() >= st.get("next", 0):
            raise ui.NeedsUI("Lost Mystery daily maze needs main loop")
        return "; ".join(log) if log else "done today"
    if st.get("maze_done") or time.time() < st.get("next", 0):
        return "; ".join(log or ["done today"])

    info = _get_info()
    if not info:
        st["next"] = time.time() + 1800
        _save(st)
        return "; ".join(log + ["maze info timeout"])

    if info["state"] == 0 and info["started"] >= 1:
        st["maze_done"] = True
        _save(st)
        return "; ".join(log + [f"maze already done today (pts {info['points']})"])

    if info["state"] == 0 and info["started"] == 0:
        before = lv100.money()
        ts = time.time()
        rc = direct.call("__nwMazeStart")
        rs = statehook.wait_for("S2C_MAZE_Start_Game", ts, timeout=6) if direct.ok(rc) else None
        if lv100.guard(NAME, before, "maze start"):
            return "STOP: gold/coupons fell on maze start"
        if not rs or rs.get("error"):
            st["next"] = time.time() + 1800
            _save(st)
            return "; ".join(log + [f"maze start refused ({rc}, {rs})"])
        log.append("started free daily Lost Mystery maze")
        time.sleep(0.5)
        info = statehook.latest("S2C_MAZE_Get_Info", since=ts) or _get_info() or info

    qs = _db().get("questions") or {}
    visited = set()
    fought = False
    steps = 0
    try:
        for _ in range(50):
            if lv100.stopped(NAME) or not info:
                break
            if info["state"] == 0:
                if info["started"] >= 1:
                    st["maze_done"] = True
                    log.append(f"maze completed ({steps} steps, pts {info.get('points', '?')})")
                break
            cx, cy = int(info["x"]), int(info["y"])
            visited.add((cx, cy))

            # 1. Pending Q&A
            if info["question_id"] > 0:
                ans = int(qs.get(str(info["question_id"]), 1))
                before = lv100.money()
                ta = time.time()
                rc = direct.call("__nwMazeAnswer", ans)
                ra = statehook.wait_for("S2C_MAZE_Answer_Question", ta, timeout=6) if direct.ok(rc) else None
                if lv100.guard(NAME, before, "maze answer"):
                    log.append("STOP: gold/coupons fell on maze answer")
                    break
                time.sleep(0.4)
                info = statehook.latest("S2C_MAZE_Get_Info", since=ta) or _get_info()
                continue

            # 2. Pending Event -> always op=2 (Play/Accept; NEVER 0/1 paid risk!)
            if info["event_id"] > 0:
                ev_id = int(info["event_id"])
                before = lv100.money()
                td = time.time()
                rc = direct.call("__nwMazeDeal", 2)
                rd = statehook.wait_for("S2C_MAZE_Deal_Event", td, timeout=6) if direct.ok(rc) else None
                if lv100.guard(NAME, before, "maze deal event"):
                    log.append("STOP: gold/coupons fell on maze event")
                    break
                if not rd or rd.get("error"):
                    log.append(f"maze deal event {ev_id} refused ({rc}, {rd})")
                    st["next"] = time.time() + 1800
                    break
                if rd.get("res_type") == 2 and rd.get("qid"):
                    ans = int(qs.get(str(rd["qid"]), 1))
                    ta = time.time()
                    direct.call("__nwMazeAnswer", ans)
                    statehook.wait_for("S2C_MAZE_Answer_Question", ta, timeout=6)
                    time.sleep(0.4)
                    info = statehook.latest("S2C_MAZE_Get_Info", since=ta) or _get_info()
                    continue
                if rd.get("res_type") == 2 and not rd.get("qid") and ev_id in NPC_FIGHT_EVENTS:
                    fought = True
                    lv100.fight(bot, NAME, ui.has_town_bar)
                    # Close LostShenQi window opened by TurnBackMiGong so Visible=false before next direct deal
                    time.sleep(1.0)
                    if direct.available("__nwMazeClose"):
                        direct.call("__nwMazeClose")
                        time.sleep(0.5)
                    ui.to_town(bot)
                else:
                    time.sleep(0.4)
                info = statehook.latest("S2C_MAZE_Get_Info", since=td) or _get_info()
                continue

            # 3. Goal reached or AP exhausted -> finish & claim awards
            if (cx, cy) == (11, 11) or int(info["ap"]) <= 0:
                before = lv100.money()
                to = time.time()
                rc = direct.call("__nwMazeOver")
                ro = statehook.wait_for("S2C_MAZE_Over_Game", to, timeout=6) if direct.ok(rc) else None
                if lv100.guard(NAME, before, "maze finish"):
                    log.append("STOP: gold/coupons fell on maze over")
                    break
                st["maze_done"] = True
                log.append(f"finished maze at ({cx},{cy}) after {steps} steps (pts {info['points']})")
                break

            # 4. Move one step toward (11, 11)
            ev_map = _get_events()
            nxt = _next_step(cx, cy, ev_map, visited)
            if not nxt:
                break
            before = lv100.money()
            tm = time.time()
            rc = direct.call("__nwMazeMove", nxt[0], nxt[1])
            rm = statehook.wait_for("S2C_MAZE_Move_Position", tm, timeout=6) if direct.ok(rc) else None
            if lv100.guard(NAME, before, f"maze move {nxt}"):
                log.append("STOP: gold/coupons fell on maze move")
                break
            if not rm or rm.get("error"):
                log.append(f"maze move {nxt} refused ({rc}, {rm})")
                st["next"] = time.time() + 1800
                break
            steps += 1
            time.sleep(0.35)
            info = statehook.latest("S2C_MAZE_Get_Info", since=tm) or _get_info()
    finally:
        if fought:
            time.sleep(1.0)
            if direct.available("__nwMazeClose"):
                direct.call("__nwMazeClose")
                time.sleep(0.5)
            ui.to_town(bot)

    if st.get("maze_done"):
        _do_artifacts(log, st)
    _save(st)
    return "; ".join(log or [f"maze {steps} steps (pts {(info or {}).get('points', '?')})"])
