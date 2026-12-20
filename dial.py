"""Treasure Hunt timing dial: after Start, Space starts the pointer; a second Space while it is
in the red zone cuts the hunt by 5 minutes.

How the game decides (TProcessorWindowTreasureMapGame.OnStartDig, read 2026-10-21): the dial
is a MovieClip. The first Space does gotoAndPlay(1); the second wins if the clip's
currentFrame is within Min_Frame..Max_Frame = 45..50, then stop()s it on that frame (no
spin-down) and the client sends the result (CS_TreasureMap_StartReq, one byte win/lose). If
the clip reaches its end first, it's lost. The pointer turns ~2*pi/58-60 per frame from
straight up, and the red zone is drawn where frames 45-50 put it, so the zone's centre is the
target. At the ~27-30 fps the client really draws (30 native; fpsboost asks 60) that window
is ~0.2 s wide.

Why the old versions never landed: they timed the press from the time a screencast frame
ARRIVED, but frames arrive 0.13-0.21 s after they were captured (5+ dial frames), and
play_live once pressed at once on a wrapped angle. This version fits the pointer's angle
against each frame's CAPTURE time (metadata.timestamp, the same clock as time.time()),
predicts when it reaches the zone's centre and sends Space `lead` seconds early (key latency +
display delay). `lead` is recalibrated after every hunt from where the pointer stopped
(data/dial_calib.json; logs/treasure/<time>-live.json has every frame)."""
import base64
import io
import json
import math
import os
import time

import numpy as np

CENTER = (620, 257)
R_IN, R_OUT = 25, 95
FRAME = 2 * math.pi / 59         # ~one dial frame, for logs only (58-60 fit the logged angles)
WIN = (45, 50)                   # Min_Frame / Max_Frame: a Space in these frames wins
RESULT_BAND = (0, 266, 1259, 308)  # "Exploration successful! ..." / "Exploration failed. ..."
HERE = os.path.dirname(os.path.abspath(__file__))
CALIB = os.path.join(HERE, "data", "dial_calib.json")
LOGS = os.path.join(HERE, "logs", "treasure")


def _wrap(x):
    return (x + math.pi) % (2 * math.pi) - math.pi


def _angles(a, cx, cy, r_in, r_out, mask_fn, min_px=15, peak=True):
    """Angle of the masked pixels in the ring around (cx, cy) in array `a` (H x W x 3). With
    `peak`, the densest direction (a 3-degree histogram peak, refined by a local mean), so text
    or glow elsewhere in the ring doesn't pull it the way a plain mean did; without, the
    circular mean (the red zone is an even arc)."""
    x0, y0 = max(0, int(cx - r_out)), max(0, int(cy - r_out))
    sub = a[y0:int(cy + r_out), x0:int(cx + r_out)].astype(int)
    ys, xs = np.mgrid[y0:y0 + sub.shape[0], x0:x0 + sub.shape[1]]
    r = np.hypot(xs - cx, ys - cy)
    m = mask_fn(sub[..., 0], sub[..., 1], sub[..., 2]) & (r > r_in) & (r < r_out)
    if m.sum() < min_px:
        return None
    ang = np.arctan2(ys[m] - cy, xs[m] - cx)
    if not peak:
        return math.atan2(np.sin(ang).mean(), np.cos(ang).mean())
    hist, edges = np.histogram(ang, bins=120, range=(-math.pi, math.pi))
    peak = (edges[hist.argmax()] + edges[hist.argmax() + 1]) / 2
    near = ang[np.abs(_wrap(ang - peak)) < 0.12]
    return math.atan2(np.sin(near).mean(), np.cos(near).mean())


def _is_pointer(r, g, b):
    return (r > 225) & (g > 150) & (g < 235) & (b < 90)


def _is_zone(r, g, b):
    return (r > 170) & (g < 70) & (b < 70)


def pointer(img):
    return _angles(np.asarray(img.convert("RGB")), *CENTER, R_IN, R_OUT, _is_pointer)


def red_zone(img):
    return _angles(np.asarray(img.convert("RGB")), *CENTER, R_IN, R_OUT, _is_zone, peak=False)


def outcome(bot, timeout=3.0):
    """("won" | "failed" | "unread", screenshot): the result line runs across the whole map
    ("Exploration successful! Found the shortcut ... 5 minutes' ... deducted!") a moment after
    the press and goes ~2 s later; the pointer stays where it stopped meanwhile."""
    import ocr
    end, img = time.time() + timeout, None
    while time.time() < end:
        img = bot.shot()
        t = ocr.read(img, RESULT_BAND).lower()
        if "success" in t:
            return "won", img
        if "fail" in t:
            return "failed", img
        time.sleep(0.2)
    return "unread", img


def stopped_at(img):
    """The pointer's angle on the result screen, with the result line blanked out (its yellow
    letters cross the ring: the screencast frames right after the press read the text)."""
    a = np.asarray(img.convert("RGB")).copy()
    a[RESULT_BAND[1]:RESULT_BAND[3]] = 0
    return _angles(a, *CENTER, R_IN, R_OUT, _is_pointer)


def plan(points, goal, lead):
    """points: [(capture time, angle turned since rest), ...] of the moving pointer. Fits
    angle = a + w * t and returns (wall time to send Space, w) for reaching `goal` radians."""
    t = np.array([p[0] for p in points])
    d = np.array([p[1] for p in points])
    w, a = np.polyfit(t - t[0], d, 1)
    return t[0] + (goal - a) / w - lead, float(w)


def _calib():
    try:
        return json.load(open(CALIB, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {"lead": 0.06, "runs": []}


class _Reader:
    """Pointer / zone angles from a screencast frame (the whole viewport, JPEG) without resizing
    it to game pixels: the dial's centre and radii are mapped into the frame once."""

    def __init__(self, bot):
        self.x, self.y, self.w, self.h, _ = bot.g.frame()
        self.vw = bot.g.s.eval("innerWidth")

    def read(self, data):
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(data)))
        im.draft("RGB", (im.width // 2, im.height // 2))     # JPEG decode at half size: ~4x faster
        a = np.asarray(im.convert("RGB"))
        k = a.shape[1] / self.vw                              # frame pixels per CSS px
        sx, sy = self.w / 1259 * k, self.h / 650 * k          # frame pixels per game px
        cx, cy = (self.x + CENTER[0] * self.w / 1259) * k, (self.y + CENTER[1] * self.h / 650) * k
        n = max(4, int(15 * sx * sy))
        return (_angles(a, cx, cy, R_IN * sx, R_OUT * sx, _is_pointer, n),
                _angles(a, cx, cy, R_IN * sx, R_OUT * sx, _is_zone, n, peak=False))


def play_live(bot, log=None, commit=0.25, settle=0.4):
    """Start the dial and send the second Space so the pointer stops on the red zone's centre.
    Returns "won", "failed", "unread" (result line not seen), "no press" or "no dial"."""
    cal = _calib()
    lead = float(cal.get("lead", 0.06))
    if pointer(bot.shot()) is None:
        if log is not None:
            log.append("dial: no pointer")
        return "no dial"
    reader = _Reader(bot)
    s = bot.g.s
    s.events.clear()
    s.send("Page.startScreencast", format="jpeg", quality=70, everyNthFrame=1)
    rest, zone, until = None, None, time.time() + 1.5        # at rest: pointer straight up, zone
    while (rest is None or zone is None) and time.time() < until:   # read like the moving frames
        msg = s.next_event(0.2)
        if msg and msg.get("method") == "Page.screencastFrame":
            s.send("Page.screencastFrameAck", sessionId=msg["params"]["sessionId"])
            rest, zone = reader.read(msg["params"]["data"])
    if rest is None or zone is None:
        s.send("Page.stopScreencast")
        s.events.clear()
        if log is not None:
            log.append("dial: no pointer / zone in the screencast")
        return "no dial"
    goal = (zone - rest) % (2 * math.pi)                     # radians from rest to the zone's centre
    frames, moving, press, w, t_press = [], [], None, None, None
    t_start = time.time()
    bot.g.key(" ", "Space", 32)                              # gotoAndPlay(1)
    try:
        end = time.time() + 4.5                              # the clip lasts ~2-2.5 s
        while time.time() < end:
            msg = s.next_event(0.1)
            if not msg or msg.get("method") != "Page.screencastFrame":
                if press and time.time() > press + settle:
                    break
                continue
            p = msg["params"]
            s.send("Page.screencastFrameAck", sessionId=p["sessionId"])
            ts = p["metadata"].get("timestamp")
            a = reader.read(p["data"])[0] if ts else None
            d = (a - rest) % (2 * math.pi) if a is not None else None
            frames.append((round(ts - t_start, 4) if ts else None, round(time.time() - t_start, 4),
                           a and round(a, 4), d and round(d, 4)))
            if press:
                if time.time() > press + settle:
                    break
                continue
            if d is None or not 0.15 < d < goal or ts < t_start:   # still at rest, or noise
                continue
            moving.append((ts, d))
            if len(moving) < 3 or moving[-1][0] - moving[0][0] < 0.25:
                continue
            t_press, w = plan(moving, goal, lead)
            if t_press - time.time() < commit:               # close: stop refining, sleep, press
                time.sleep(max(0.0, t_press - time.time()))
                press = time.time()
                bot.g.key(" ", "Space", 32)
    finally:
        s.send("Page.stopScreencast")
        s.events.clear()
    # (no fit = no second Space: the clip runs out and counts as lost; a late Space could reach
    # something else in the game)
    # where it stopped: the result screen, the result line blanked (the clip stays on its frame)
    result, shot = outcome(bot) if press else ("no press", None)
    a = stopped_at(shot) if shot is not None else None
    stop = (a - rest) % (2 * math.pi) if a is not None else None
    off = (stop - goal) / FRAME if stop is not None else None   # frames past (+) / short of (-) the centre
    tag = time.strftime("%m%d-%H%M%S")
    rec = {"t_start": t_start, "rest": rest, "zone": zone, "goal": goal, "lead": lead, "w": w,
           "press": press and press - t_start, "planned": t_press and t_press - t_start,
           "result": result, "stop": stop, "off_frames": off, "frames": frames}
    os.makedirs(LOGS, exist_ok=True)
    json.dump(rec, open(os.path.join(LOGS, tag + "-live.json"), "w"), indent=0)
    if shot is not None:
        shot.save(os.path.join(LOGS, tag + "-result.jpg"), quality=80)
    if off is not None and w and abs(off) < 15:              # landed off by this much: adjust the lead
        cal["lead"] = round(min(0.3, max(-0.1, lead + 0.5 * (stop - goal) / w)), 4)
        cal.setdefault("runs", []).append({"at": time.strftime("%m-%d %H:%M"), "lead": lead, "w": round(w, 3),
                                           "off_frames": round(off, 2), "result": result})
        cal["runs"] = cal["runs"][-30:]
        os.makedirs(os.path.dirname(CALIB), exist_ok=True)
        json.dump(cal, open(CALIB, "w", encoding="utf-8"), indent=1)
    if log is not None:
        log.append(f"dial: {result} (w {w and round(w, 2)} rad/s, lead {lead:.3f}, "
                   f"stopped {off and round(off, 1)} frames from the zone centre)")
    return result
