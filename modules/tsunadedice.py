"""Tsunade's Dice (More Events, event 4, 11-14 to 11-18; client TProcessorDice; Keshav 11-14:
"yes automate tsunade's dice"). A higher-or-lower dice game: each day gives 3 free guesses
(Life) and 3 free fault tolerances (CanBeWrong); wins build a streak whose 10/20/... chests are
collected. Learned live on 11-14:

- "Beat her" starts a round (SC_Dice_StartRet: [i32 error][u16 n][n x u32 my dice][u32 Life]);
- "Bigger" / "Smaller" guess whether MY total beats hers (17 vs her 7 lost on "Smaller"), answered
  by SC_Dice_ChoiceRet: [i32 error][u16 n][n x u32 her dice][i32 result: 0 win, 1 loss];
- a win deals the next round by itself (another StartRet) without using a guess;
- a loss opens "Are you sure to use today's fault tolerance opportunity?": OK uses a free one
  (SC_Dice_BuyWrongRet error 0) and keeps the streak; Abandon streak ends it. With no free one
  left the same dialog asks for gold (WrongGold 100), so OK is pressed only while the server's
  CanBeWrong is above 0 AND the dialog's text has no "gold" in it; else Abandon streak.
- Never: the "Use 100 gold per Fault Tolerance" box, a start with Life 0 (the client then offers a
  life for DiceGold gold), the paid WinPrice start.
The load reply SC_Dice_LoadInfoRet, per TUnstreamizerDice: [i32 error][u32 id][u32 begin][u32 end]
[u16 n][n x utf][u32 CurResult][u32 WinCount][u16 a][a x u32][u16 b][b x u32][u32 Life][u32 DiceGold]
[u32 CanBeWrong][u32 WrongGold][u32 WinPrice] ...
"""
import json
import os
import struct
import time

import lv100
import ocr
import statehook
import ui

NAME = "tsunadedice"
EVERY = 3 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(HERE, "data", "tsunadedice_state.json")
EVENT = 4
BEAT = (700, 455)
BIGGER, SMALLER = (585, 478), (818, 478)
OK, ABANDON = (650, 384), (773, 384)
DIALOG = (575, 255, 845, 315)
COLLECT = (299, 172)
CLOSE = (981, 126)
ROUNDS = 40


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def running():
    r = statehook.latest("SC_Dice_OpenActivityRet")
    p = (r or {}).get("_raw")
    if not p or len(p) < 5:
        return False
    return p[0] == 1 and struct.unpack_from(">I", p, 1)[0] > time.time()


def ready(bot):
    from bot import server_day
    if lv100.stopped(NAME) or not running():
        return False
    return _state().get("done") != server_day()


def decode_load(p):
    try:
        if struct.unpack_from(">i", p, 0)[0] != 0:
            return None
        at = 16
        n = struct.unpack_from(">H", p, at)[0]
        at += 2
        for _ in range(n):
            at += 4 + struct.unpack_from(">I", p, at)[0]
        result, wins = struct.unpack_from(">iI", p, at)
        at += 8
        lists = []
        for _ in range(2):
            k = struct.unpack_from(">H", p, at)[0]
            lists.append(list(struct.unpack_from(f">{k}I", p, at + 2)))
            at += 2 + 4 * k
        life, dice_gold, wrong, wrong_gold = struct.unpack_from(">4I", p, at)
        return {"result": result, "wins": wins, "mine": lists[0], "hers": lists[1], "life": life,
                "wrong": wrong, "wrong_gold": wrong_gold}
    except struct.error:
        return None


def _dice(p):
    """(dice list, the u32/i32 after it) from a StartRet or ChoiceRet payload, or None."""
    try:
        if struct.unpack_from(">i", p, 0)[0] != 0:
            return None
        n = struct.unpack_from(">H", p, 4)[0]
        d = list(struct.unpack_from(f">{n}I", p, 6))
        return d, struct.unpack_from(">i", p, 6 + 4 * n)[0]
    except struct.error:
        return None


def _wait(t, name, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        got = statehook.messages(t, [name]) or []
        if got:
            return got[-1][3]
        time.sleep(0.4)
    return None


def run(bot):
    from bot import server_day
    t = time.time()
    if not ui.open_event(bot, "ev_tsunade_dice"):
        ui.to_town(bot)
        return "Tsunade's Dice not in More Events"
    p = _wait(t, "SC_Dice_LoadInfoRet", 10)
    s = decode_load(p) if p else None
    if not s:
        ui.to_town(bot)
        return "the Dice window didn't open (no load reply from the server)"
    time.sleep(2)
    life, wrong, mine = s["life"], s["wrong"], s["mine"] if s["mine"] and s["result"] < 0 else None
    wins = losses = forgiven = 0
    why = ""
    for _ in range(ROUNDS):
        if not mine:
            if life <= 0:
                break
            before, t = lv100.money(), time.time()
            bot.g.click(*BEAT)
            r = _wait(t, "SC_Dice_StartRet")
            if lv100.guard(NAME, before, "a Dice start"):
                return "STOP: gold/coupons changed on a start"
            got = _dice(r) if r else None
            if not got:
                why = "start not confirmed"
                break
            mine, life = got
            time.sleep(1.5)
        before, t = lv100.money(), time.time()
        bot.g.click(*(BIGGER if sum(mine) * 2 > 7 * len(mine) else SMALLER))   # above the average total: Bigger
        r = _wait(t, "SC_Dice_ChoiceRet")
        got = _dice(r) if r else None
        if not got:
            why = "guess not confirmed"
            break
        _hers, result = got
        if result == 0:
            wins += 1
            r = _wait(t, "SC_Dice_StartRet", 8)      # the win deals the next round by itself
            nxt = _dice(r) if r else None
            mine = nxt[0] if nxt else None
            time.sleep(1.5)
            if lv100.guard(NAME, before, "a Dice guess"):
                return "STOP: gold/coupons changed on a guess"
            continue
        losses += 1
        mine = None
        time.sleep(4)                                  # the reveal, then the dialog
        text = ocr.read(bot.shot(), DIALOG).lower()
        free = wrong > 0 and "gold" not in text and "fault" in text
        t = time.time()
        bot.g.click(*(OK if free else ABANDON))
        r = _wait(t, "SC_Dice_BuyWrongRet", 6)
        if lv100.guard(NAME, before, "a Dice fault tolerance"):
            return "STOP: gold/coupons changed on a fault tolerance"
        if free and r and struct.unpack_from(">i", r, 0)[0] == 0:
            wrong -= 1
            forgiven += 1
        time.sleep(1.5)
    before = lv100.money()
    bot.g.click(*COLLECT)                              # streak chests (free; nothing when none is due)
    time.sleep(2)
    if lv100.guard(NAME, before, "Collect"):
        return "STOP: gold/coupons changed on Collect"
    if life <= 0 and not mine:
        st = _state()
        st["done"] = server_day()
        json.dump(st, open(STATE, "w", encoding="utf-8"))
    bot.g.click(*CLOSE)
    time.sleep(1)
    ui.to_town(bot)
    return (f"{wins} wins, {losses} losses ({forgiven} forgiven free); guesses left {life}, "
            f"free tolerances left {wrong}" + (f"; {why}" if why else ""))
