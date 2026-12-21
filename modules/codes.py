"""Redeem Discord #cdk codes in the in-game "Discord CDK" window (the Discord icon).

Codes live in data/cdk.json. Each code is tried once per server; the result is
stored in data/cdk_state.json with a crop of the game's response, so new
response types can be turned into templates. Rewards arrive as "CDK Rewards
Mail"; the mail module collects them.
"""
import json
import os
import time

import vision

NAME = "codes"
EVERY = 6 * 3600
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODES = os.path.join(HERE, "data", "cdk.json")
STATE = os.path.join(HERE, "data", "cdk_state.json")
CROPS = os.path.join(HERE, "data", "cdk_results")

INPUT = (640, 457)  # inside the box, left of the Daruma mascot that covers its right end
CLAIM = (545, 513)
RESULT_BOX = (430, 170, 830, 300)  # response text ("Received", ...) floats here after Claim


def server_id(bot):
    url = bot.g.s.eval("location.pathname")
    return url.split("/play/")[1].split("/")[0] if "/play/" in url else None


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def open_window(bot):
    if bot.find("title_discord_cdk", 0.85):
        return True
    hit = bot.find("icon_discord", 0.8)
    if not hit:
        return False
    bot.click(hit[0], hit[1], wait=2)
    return bool(bot.wait_for("title_discord_cdk", 8))


def ready(bot):
    import config
    try:
        sid = server_id(bot) if bot is not None and getattr(bot, "g", None) else config.server_id()
    except Exception:
        sid = config.server_id()
    if not sid:
        return False
    state = load(STATE, {})
    done = state.get(sid, {})
    return any(c["code"] not in done for c in load(CODES, {"codes": []})["codes"])


def try_code(bot, code):
    import statehook
    g = bot.g
    bot.click(*INPUT, wait=0.3)
    g.s.send("Input.dispatchKeyEvent", type="rawKeyDown", key="End", code="End",
             windowsVirtualKeyCode=35, nativeVirtualKeyCode=35)
    g.s.send("Input.dispatchKeyEvent", type="keyUp", key="End", code="End",
             windowsVirtualKeyCode=35, nativeVirtualKeyCode=35)
    for _ in range(40):
        g.s.send("Input.dispatchKeyEvent", type="rawKeyDown", key="Backspace",
                 code="Backspace", windowsVirtualKeyCode=8, nativeVirtualKeyCode=8)
        g.s.send("Input.dispatchKeyEvent", type="keyUp", key="Backspace",
                 code="Backspace", windowsVirtualKeyCode=8, nativeVirtualKeyCode=8)
    g.type_text(code)
    time.sleep(0.4)
    g.shot().crop((390, 437, 700, 477)).save(os.path.join(CROPS, f"typed-{code}.png"))  # proof of what was submitted
    x, y, w, h, dpr = g.frame()
    t0 = time.time()
    frames = g.s.screencast(5, lambda: g.click(*CLAIM))
    reply = statehook.wait_for("SC_Discord_CDKAwardRet", t0, timeout=2)
    shots = []
    for img, meta in frames:
        k = img.width / meta["deviceWidth"]
        shots.append(img.crop(tuple(round(v * k) for v in (x, y, x + w, y + h))).resize((round(w), round(h))))
    return shots, reply


def _label_reply(reply):
    if not reply:
        return None
    if not reply.get("error"):
        return "received"
    if reply.get("error_text"):
        et = reply["error_text"].lower()
        if any(w in et for w in ("used", "already", "claimed")):
            return "used"
        if any(w in et for w in ("invalid", "exist", "wrong", "expired")):
            return "invalid"
    return f"err:{reply['error']}" if reply.get("error") is not None else "unlabelled"


def run(bot, codes=None):
    import direct, lv100, statehook
    sid = server_id(bot)
    state = load(STATE, {})
    done = state.setdefault(sid, {})
    todo = [c["code"] for c in load(CODES, {"codes": []})["codes"]] if codes is None else codes
    todo = [c for c in todo if c not in done]
    if not todo:
        return "no new codes"
    if direct.available("__nwDiscordCDK") and not lv100.stopped(NAME):
        missed = []
        for code in todo:
            if not (1 <= len(code) <= 24 and code.isascii() and code.isalnum()):
                done[code] = {"tried": time.strftime("%Y-%m-%d %H:%M"), "result": "invalid"}
            else:
                before = lv100.money()
                t0 = time.time()
                rc = direct.call("__nwDiscordCDK", code)
                if rc is None:
                    return f"direct tap dropped before {code}"
                reply = statehook.wait_for("SC_Discord_CDKAwardRet", t0, timeout=5) if rc == 0 else None
                if lv100.guard(NAME, before, f"CDK {code}"):
                    return f"STOP: gold/coupons fell on CDK {code}"
                result = _label_reply(reply) if rc == 0 else f"refused:{rc}"
                if result is None:
                    missed.append(code)
                    time.sleep(0.6)
                    continue
                done[code] = {"tried": time.strftime("%Y-%m-%d %H:%M"), "result": result}
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=1)
            time.sleep(0.6)
        got = [c for c in todo if (done.get(c) or {}).get("result") == "received"]
        tail = f"; retry later: {missed}" if missed else ""
        return f"server {sid}: tried {len(todo)}, received {len(got)} {got}{tail} (direct)"
    os.makedirs(CROPS, exist_ok=True)
    for code in todo:
        if not open_window(bot):
            return f"Discord CDK window not found (stopped before {code})"
        shots, reply = try_code(bot, code)
        picks = shots[2::4] or [bot.shot()]
        for i, s in enumerate(picks):
            s.crop(RESULT_BOX).save(os.path.join(CROPS, f"{sid}-{code}-{i}.png"))
        result = None
        if reply:
            if not reply.get("error"):
                result = "received"
            elif reply.get("error_text"):
                et = reply["error_text"].lower()
                if any(w in et for w in ("used", "already", "claimed")):
                    result = "used"
                elif any(w in et for w in ("invalid", "exist", "wrong", "expired")):
                    result = "invalid"
        if result is None:
            for label in ("received", "used", "invalid"):
                if any(os.path.exists(os.path.join(HERE, "tpl", f"cdk_{label}.png")) and vision.find(s, f"cdk_{label}", 0.8) for s in shots):
                    result = label
                    break
        if result is None:
            result = f"err:{reply['error']}" if reply and reply.get("error") is not None else "unlabelled"
        done[code] = {"tried": time.strftime("%Y-%m-%d %H:%M"), "result": result}
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        time.sleep(1.5)
    # The window has no close button and only closes itself after a successful
    # claim; if it's still open (last code was used/invalid), reload the game.
    if bot.find("title_discord_cdk", 0.85):
        from modules import health
        health.reload_game(bot)
    got = [c for c in todo if done[c]["result"] == "received"]
    return f"server {sid}: tried {len(todo)}, received {len(got)} {got}"
