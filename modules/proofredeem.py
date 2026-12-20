"""Proof Redeem: Mid Recruit Proofs upward into Epic for Six Paths Pain (Keshav 11-21: every resource into
Battle Points; 603 Mid proofs piled up with no worthwhile Name Hall recruit).

The Treasure Hunt window's Proof Redeem (TProcessorNewProofChange) converts upward only: 5 Mid -> 1
Advanced, 5 Advanced -> 1 Epic, one conversion per CS_TreasureMap_NewProof [u32 from][u32 to]
(sent by statehook nwProofChange, the bytes its sendChangeMsg writes; no gold or coupon path).
Epic proofs are Six Paths Pain's bottleneck (648). Advanced proofs are converted only above
KEEP_ADVANCED (the Itachi recruit's 320), so that goal isn't undone. Each step must show
SC_TreasureMap_NewProof error 0, the source down by RATE and the target up by one, gold and
coupons unchanged; anything else stops the module for good (data/proofredeem_stopped).
"""
import time

import lv100
import statehook

NAME = "proofredeem"
EVERY = 4 * 3600
PRIMARY, MID, ADVANCED, EPIC = 14107059, 14107060, 14107061, 14107062
RATE = 5
KEEP_ADVANCED = 320
PER_RUN = 200


ITACHI_IDS = {11200009, 11210009, 11300055, 11300068, 11400055, 11400068}
SIX_PATHS_PAIN_IDS = {11210012, 11300071, 11400071}


def _keep_advanced():
    """Keep 320 Advanced only if base Itachi isn't owned; 0 while Six Paths Pain isn't owned yet;
    672 afterward for Illusion God Itachi. Fail-closed without roster."""
    owned = {h["hero"] for h in statehook.roster() or []}
    if not owned:
        return KEEP_ADVANCED
    if not (owned & ITACHI_IDS):
        return KEEP_ADVANCED
    if not (owned & SIX_PATHS_PAIN_IDS):
        return 0
    return 672


def _steps():
    steps = []
    if lv100.count(PRIMARY) >= RATE:
        steps.append((PRIMARY, MID))
    if lv100.count(MID) >= RATE:
        steps.append((MID, ADVANCED))
    if lv100.count(ADVANCED) - _keep_advanced() >= RATE:
        steps.append((ADVANCED, EPIC))
    return steps


def ready(bot):
    import direct
    return not lv100.stopped(NAME) and direct.available("__nwProofChange") and bool(_steps())


def _stop(msg):
    with open(lv100.stop_path(NAME), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg)
    return "STOP: " + msg


def run(bot):
    import direct
    if lv100.stopped(NAME):
        return "stopped (data/proofredeem_stopped; delete it to resume)"
    done = {PRIMARY: 0, MID: 0, ADVANCED: 0}
    for _ in range(PER_RUN):
        steps = _steps()
        if not steps:
            break
        src, dst = steps[0]
        a0, b0, money, t = lv100.count(src), lv100.count(dst), lv100.money(), time.time()
        rc = direct.call("__nwProofChange", src, dst)
        if rc == 4:
            return "the bag isn't built in this game load yet"
        r = statehook.wait_for("SC_TreasureMap_NewProof", t, timeout=6)
        for _w in range(12):                     # the bag updates trail the reply
            time.sleep(0.4)
            if lv100.count(dst) != b0:
                time.sleep(0.4)
                break
        a1, b1 = lv100.count(src), lv100.count(dst)
        if lv100.guard(NAME, money, "a Proof Redeem"):
            return "STOP: gold/coupons fell on a Proof Redeem"
        if not r:
            return (f"no reply to a Proof Redeem ({rc}); {done[PRIMARY]} Primary, "
                    f"{done[MID]} Mid and {done[ADVANCED]} Advanced steps done")
        if r.get("error"):
            return (f"Proof Redeem refused ({r.get('error_text') or r['error']}); {done[PRIMARY]} Primary, "
                    f"{done[MID]} Mid and {done[ADVANCED]} Advanced steps")
        if (a0 - a1, b1 - b0) != (RATE, 1):
            return _stop(f"{src} {a0}->{a1}, {dst} {b0}->{b1} on one Redeem ({RATE} -> 1 expected)")
        done[src] += 1
    return (f"Proof Redeem: {done[PRIMARY]} x (5 Pri -> 1 Mid), {done[MID]} x (5 Mid -> 1 Adv), "
            f"{done[ADVANCED]} x (5 Adv -> 1 Epic); Pri {lv100.count(PRIMARY)}, Mid {lv100.count(MID)}, "
            f"Adv {lv100.count(ADVANCED)}, Epic {lv100.count(EPIC)}")
