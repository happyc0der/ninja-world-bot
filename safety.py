"""Rules the bot must never break, checked before every click.

- Never use Auto-battle (spends vitality; Keshav 2026-10-20) or press SKIP in battles (Keshav, 2026-10-20: skip cards are saved;
  the bot has time to watch fights).
- Never click anything that spends real money or gold: Recharge, Top-Up,
  Mall, 1st Top-Up, Recharge Rebates.
- Keshav is assumed idle (2026-10-20: "assume I am always idle", "I don't want to waste fortify
  time"): typing or clicking elsewhere on the PC doesn't count. Only a real click inside the
  game window does: the bot lets go and waits GAME_CLICK_GRACE seconds after his last one.
- NEVER_YIELD (Keshav 10-29: "make it so that bot never gives me control. it should run
  continously without me"): his clicks in the game don't stop the bot either; it never hands over.
"""
import ctypes
import ctypes.wintypes as wt
import threading
import time

import config
import vision

IDLE_MINUTES = 1  # only with ALWAYS_IDLE off: no keyboard/mouse input anywhere for this long
BACK_SECONDS = 5  # input this recent means the user is back: the bot lets go mid-task
ALWAYS_IDLE = bool(config.get("safety.always_idle", True))
NEVER_YIELD = config.never_yield()
GAME_CLICK_GRACE = int(config.get("safety.game_click_grace", 20))

# Templates whose on-screen area must never receive a click.
FORBIDDEN = ["skip", "recharge", "recharge_top", "buy_pack", "mall", "first_topup", "recharge_rebates",
             "janken_win_gold", "gold_retrieve_all", "gold_retrieve", "topup_small",
             "gold_spin", "ferris_top_up", "ancient_top_up", "auto_play", "refresh_rewards", "smash_all",
             "late_checkin", "stamp_purchase", "snap_up", "bargain_top_up",
             "autobattle_btn", "autobattle_start", "autobattle_maximum",
             "auto_gold_revive", "skipcard_confirm", "ramen_make_gold", "arena_add",
             "autoplay_accelerate", "guild_dismiss", "guild_transfer"]  # Accelerate spends speed-up cards  # Auto-battle spends vitality


# Fixed spots that must never be clicked (game coords; the HUD doesn't move):
# the "+" beside the avatar's Vitality bar opens "spend %1 Gold to buy 10 Vitality" (docs/vitality.md).
FORBIDDEN_BOXES = {"vitality +": (146, 82, 172, 104)}

# Generic buttons that are only forbidden in one dialog: template -> that dialog's template.
FORBIDDEN_IF = {"skipcard_confirm": "skipcard_dialog"}


class Forbidden(Exception):
    pass


_allowed = set()


class allowing:
    """Temporarily permit forbidden templates in a context where they're free, e.g.
    `with safety.allowing("skip"):` in Ninja Crusade, where SKIP costs nothing."""

    def __init__(self, *names):
        self.names = set(names)

    def __enter__(self):
        _allowed.update(self.names)

    def __exit__(self, *exc):
        _allowed.difference_update(self.names)


DIALOG_REGION = (380, 180, 880, 440)      # where the game's confirm dialogs sit
CANCEL_WORDS = ("cancel", "close", "no")


def cost_dialog(screen):
    """The groups of a gold-cost confirm dialog on `screen` ([(text, box)]), or None: "gold" in
    its text and both a Confirm/OK and a Cancel button. (The word alone isn't enough: Fortify
    always shows "2x Fortify Cost 10 Gold".) 10-22 19:18 a probe clicking blind in town raised
    "Do you want to spend 5 Gold or Coupons to add 1 challenge chance?" twice."""
    import ocr
    groups = [(t.lower(), b) for t, b in ocr.groups(screen, DIALOG_REGION) if t.strip()]
    words = " ".join(t for t, _ in groups)
    if "gold" not in words:
        return None
    if not any(t.startswith(("confirm", "ok", "yes")) for t, _ in groups):
        return None
    if not any(t.startswith("cancel") for t, _ in groups):
        return None
    return groups


def _check_cost_dialog(screen, gx, gy):
    if "cost_dialog" in _allowed:              # a flow Keshav approved (coupon ramen, arena chance)
        return
    if not (340 <= gx <= 920 and 140 <= gy <= 480):
        return                                 # outside DIALOG_REGION + 40 px margin: skips 103 ms OCR
    groups = cost_dialog(screen)
    if not groups:
        return
    x1 = min(b[0] for _, b in groups) - 40
    y1 = min(b[1] for _, b in groups) - 40
    x2 = max(b[2] for _, b in groups) + 40
    y2 = max(b[3] for _, b in groups) + 40
    if not (x1 <= gx <= x2 and y1 <= gy <= y2):
        return                                 # outside the dialog: dismisses it at most
    for t, (bx1, by1, bx2, by2) in groups:
        if bx1 - 15 <= gx <= bx2 + 15 and by1 - 12 <= gy <= by2 + 12 and t.startswith(CANCEL_WORDS):
            return
    raise Forbidden(f"click at ({gx:.0f},{gy:.0f}) inside a gold-cost dialog that isn't on Cancel")


def check_click(screen, gx, gy):
    """Raise Forbidden if (gx, gy) falls on a forbidden button in `screen`."""
    _check_cost_dialog(screen, gx, gy)
    for name, (x1, y1, x2, y2) in FORBIDDEN_BOXES.items():
        if x1 <= gx <= x2 and y1 <= gy <= y2 and name not in _allowed:
            raise Forbidden(f"click at ({gx:.0f},{gy:.0f}) would hit '{name}'")
    for name in FORBIDDEN:
        if name in _allowed:
            continue
        try:
            t = vision.template(name, vision.dpr_of(screen))
        except FileNotFoundError:
            continue
        h, w = t.shape[:2]
        # only a match covering the click can matter, so search just around it (the whole screen,
        # 31 templates, took 4.5 s per click at 150% on 10-22); 12 px more for the blur's edge
        region = (max(0, int(gx - w - 12)), max(0, int(gy - h - 12)), int(gx + w + 12), int(gy + h + 12))
        for cx, cy, _ in vision.find_all(screen, name, threshold=0.88, region=region):
            if abs(gx - cx) <= w / 2 + 4 and abs(gy - cy) <= h / 2 + 4:
                ctx = FORBIDDEN_IF.get(name)     # the whole-screen dialog check only when it matters
                if ctx and not vision.find(screen, ctx, 0.8):
                    continue
                raise Forbidden(f"click at ({gx:.0f},{gy:.0f}) would hit '{name}'")


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_seconds():
    """Seconds since the last real keyboard/mouse input on this PC.

    Input sent through the debug port does not count, so the bot can't keep
    itself 'busy'.
    """
    info = _LASTINPUTINFO(cbSize=ctypes.sizeof(_LASTINPUTINFO))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0


_last_game_click = 0.0
_watcher = None


def _watch_game_clicks():
    """Notes when a real left click lands on the game client's window (the bot's own clicks
    go through the debug port and never show up here)."""
    global _last_game_click
    user32 = ctypes.windll.user32
    user32.WindowFromPoint.argtypes = [wt.POINT]
    user32.WindowFromPoint.restype = wt.HWND
    user32.GetAncestor.restype = wt.HWND
    down = False
    while True:
        pressed = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        if pressed and not down:
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            root = user32.GetAncestor(user32.WindowFromPoint(pt), 2)  # GA_ROOT
            buf = ctypes.create_unicode_buffer(64)
            user32.GetWindowTextW(root, buf, 64)
            if buf.value == "plaync100.net":
                _last_game_click = time.time()
        down = pressed
        time.sleep(0.05)   # 20 Hz still sees every click (~100 ms long); was 100 Hz (11-29: CPU)


def since_game_click():
    """Seconds since Keshav last clicked inside the game window."""
    global _watcher
    if _watcher is None:
        _watcher = threading.Thread(target=_watch_game_clicks, daemon=True)
        _watcher.start()
    return time.time() - _last_game_click


def user_away():
    if NEVER_YIELD:
        return True
    if ALWAYS_IDLE:
        return since_game_click() >= GAME_CLICK_GRACE
    return idle_seconds() >= IDLE_MINUTES * 60


def require_idle(seconds=60):
    """For manual tests: exit unless Keshav has been away from keyboard/mouse this long."""
    idle = idle_seconds()
    if idle < seconds:
        raise SystemExit(f"not clicking: you were active {idle:.0f} s ago (need {seconds} s)")
    return idle


class UserBack(Exception):
    """Raised inside a bot task when Keshav touches the keyboard/mouse; the game is his again."""


def user_back():
    if NEVER_YIELD:
        return False
    if ALWAYS_IDLE:
        return since_game_click() < BACK_SECONDS
    return idle_seconds() < BACK_SECONDS
