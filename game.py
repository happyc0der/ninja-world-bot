"""Game-level helpers on top of cdp.py.

All coordinates are game coordinates: CSS pixels inside the game iframe
(0..~1259 x 0..650), independent of window size and display scaling.
"""
import base64
import io
import os
import sys
import time

import cv2
import numpy as np
from PIL import Image

import cdp
import safety


# One lock for every checkout (the main repo and git worktrees), so a script run from a
# worktree waits for the bot's module like any other script.
# Not under %LOCALAPPDATA%: Claude Desktop is a packaged (MSIX) app and Windows redirects its child
# processes' writes there to a private copy, so a script started from a Claude session and the bot
# started by Task Scheduler locked different files and clicked at the same time (10-22 17:38-20:00).
_LOCK_PATH = os.path.join(os.path.expanduser("~"), ".ninjaworldbot", "game.lock")
os.makedirs(os.path.dirname(_LOCK_PATH), exist_ok=True)
_lock_handle = None
# A script waiting for the game leaves this note (its pid and time, refreshed every 30 s) and the
# bot doesn't start another module while it's fresh: the bot re-takes the lock milliseconds after
# each module, so waiting scripts starved (10-22: a 40-min wait never got in).
_WANT_PATH = os.path.join(os.path.dirname(_LOCK_PATH), "want")
WANT_FRESH = 120


def _want(write):
    try:
        if write:
            with open(_WANT_PATH, "w") as f:
                f.write(f"{os.getpid()} {time.time():.0f}")
        elif os.path.exists(_WANT_PATH) and open(_WANT_PATH).read().split()[0] == str(os.getpid()):
            os.remove(_WANT_PATH)
    except (OSError, IndexError):
        pass


def script_waiting():
    """True while another process's want-note is fresh (the bot then skips its next module)."""
    try:
        pid, t = open(_WANT_PATH).read().split()
        return pid != str(os.getpid()) and time.time() - float(t) < WANT_FRESH
    except (OSError, ValueError):
        return False


def _take_lock(wait=600):
    """One process drives the game at a time (two scripts clicking at once wreck each other)."""
    global _lock_handle
    if _lock_handle:
        return
    import msvcrt
    f = open(_LOCK_PATH, "a+")
    f.seek(0)
    end = time.time() + wait
    noted = 0.0
    try:
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                _lock_handle = f
                return
            except OSError:
                if time.time() >= end:
                    f.close()
                    raise RuntimeError("another script is driving the game")
                if time.time() - noted > 30:         # ask the bot to pause between modules
                    _want(True)
                    noted = time.time()
                time.sleep(1)
    finally:
        if noted:
            _want(False)


def try_lock(urgent=False):
    """The bot's take: no wait, and not while a script has asked for the game (except for a
    module whose time window is open: events don't wait for tests). True if held."""
    if not urgent and script_waiting():
        return False
    try:
        _take_lock(wait=0)
        return True
    except RuntimeError:
        return False


def release_lock():
    """The bot loop holds the lock only while a module runs, so manual scripts fit in between."""
    global _lock_handle
    if not _lock_handle:
        return
    import msvcrt
    try:
        _lock_handle.seek(0)
        msvcrt.locking(_lock_handle.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    _lock_handle.close()
    _lock_handle = None


_AUDIT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "clicks")


_audit_count = 0


def _audit(img, gx, gy):
    """Every bot click: when, where, which module/function, and the screen just before it
    (logs/clicks/, newest 3000 kept) - so any unexpected action can be traced afterwards."""
    global _audit_count
    try:
        os.makedirs(_AUDIT_DIR, exist_ok=True)
        frames, f = [], sys._getframe(2)   # not inspect.stack(): it reads every caller's source (0.5 s a click)
        while f and len(frames) < 4:
            frames.append(f.f_code)
            f = f.f_back
        caller = " < ".join(f"{os.path.basename(c.co_filename)}:{c.co_name}"
                            for c in frames if "site-packages" not in c.co_filename)
        stamp = time.strftime("%m%d-%H%M%S") + f"{time.time() % 1:.2f}"[1:]
        name = f"{stamp}-{int(gx)}x{int(gy)}.jpg"
        small = img.copy()
        from PIL import ImageDraw
        d = ImageDraw.Draw(small)
        d.ellipse((gx - 9, gy - 9, gx + 9, gy + 9), outline=(255, 0, 255), width=3)
        small.resize((630, 325)).save(os.path.join(_AUDIT_DIR, name), quality=70)
        clog = os.path.join(_AUDIT_DIR, "clicks.log")
        with open(clog, "a", encoding="utf-8") as f:
            f.write(f"{stamp} ({int(gx)},{int(gy)}) {caller} -> {name}\n")
        _audit_count += 1
        if _audit_count >= 50:
            _audit_count = 0
            files = sorted(x for x in os.listdir(_AUDIT_DIR) if x.endswith(".jpg"))
            for x in files[:-1500]:
                os.remove(os.path.join(_AUDIT_DIR, x))
            if os.path.exists(clog) and os.path.getsize(clog) > 10 * 2**20:
                os.replace(clog, clog + ".old")
    except Exception:
        pass


class Game:
    yield_to_user = False  # the bot loop sets this: any real input aborts the running task

    def _check_user(self):
        if self.yield_to_user and safety.user_back():
            raise safety.UserBack()

    def __init__(self, lock=True):
        if lock:
            _take_lock()
        self.s = cdp.Session(cdp.game_page())
        self._last_shot = None                   # (time, image) of the latest shot()
        self._last_frame = None                  # (time, rect) cached 1.5s to cut CDP evals
        send = self.s.send

        def send_tracked(method, **params):      # any input or page action makes that shot stale
            if method.startswith(("Input.", "Page.")) and method != "Page.captureScreenshot":
                self._last_shot = None
                if method.startswith("Page."):
                    self._last_frame = None
            return send(method, **params)
        self.s.send = send_tracked

    REUSE_SHOT = 0.5   # seconds: a click right after a shot() with no input since checks that shot

    def _screen_for_click(self):
        """The screen a click is checked against: the caller's own shot if it's this fresh and
        nothing was sent to the game since (saves a 0.5 s capture per click), else a new one."""
        last = self._last_shot
        if last and time.time() - last[0] < self.REUSE_SHOT:
            return last[1]
        return self.shot()

    def frame(self, ttl=1.5):
        """Game iframe in viewport CSS px [x, y, w, h], plus devicePixelRatio."""
        now = time.time()
        last = self._last_frame
        if last and ttl > 0 and now - last[0] < ttl:
            return last[1]
        rect = self.s.eval("""(() => {
          if (scrollX || scrollY) scrollTo(0, 0);  // a stray wheel scrolls the outer page and hides the game
          // A recharge button opens the site's payment overlay and hides the game: close it, unhide the game.
          if (document.querySelector('.mfp-iframe') && window.jQuery && jQuery.magnificPopup) jQuery.magnificPopup.close();
          const fb = document.querySelector('.flash-bg');
          if (fb && getComputedStyle(fb).display !== 'none') fb.style.display = 'none';
          const gf = document.querySelector('#frame-game');
          if (!gf) return null;
          if (!document.querySelector('.mfp-iframe') && gf.style.visibility === 'hidden') {
            gf.style.visibility = 'visible'; gf.style.opacity = '1';
          }
          // The frame is 100% of the window width, so window resizes shift the game by
          // fractions of a pixel and blur templates. Pin it to the size templates were cut at.
          if (gf.style.width !== '1259.33px') { gf.style.width = '1259.33px'; gf.style.maxWidth = 'none'; }
          const r = gf.getBoundingClientRect();
          return [r.x, r.y, r.width, r.height, devicePixelRatio];
        })()""")
        if rect:
            self._last_frame = (now, rect)
        else:
            self._last_frame = None
        return rect

    def shot(self):
        """Screenshot of just the game, 1 pixel per game coordinate.

        Takes a plain viewport capture and crops it here. Don't pass `clip` or
        `scale` to Page.captureScreenshot: Chromium 87 applies those by briefly
        rescaling and scrolling the visible page, which made the client window
        flash to a small game on a white background.
        """
        self._check_user()
        try:
            import window
            if window.unminimize_behind():
                time.sleep(1.5)                  # minimized = no frames; restored behind other windows
        except Exception:
            pass
        rect = self.frame()
        if not rect:
            raise RuntimeError("no #frame-game")
        x, y, w, h, dpr = rect
        data = self.s.send("Page.captureScreenshot", format="jpeg", quality=90)["data"]  # PNG takes ~2 s, JPEG ~0.5 s; scores within 0.005
        img = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
        box = tuple(round(v * dpr) for v in (x, y, x + w, y + h))
        # always 1259 wide: the game is a fixed 1250x650 SWF and the templates are cut at 1259
        crop = img.crop(box)
        if crop.size == (1259, 650):
            out = crop
        elif crop.width > 0 and crop.height > 0:
            interp = cv2.INTER_AREA if (crop.width > 1259 or crop.height > 650) else cv2.INTER_CUBIC
            out = Image.fromarray(cv2.resize(np.asarray(crop), (1259, 650), interpolation=interp))
        else:
            out = crop.resize((1259, 650), Image.BICUBIC)
        out.info["dpr"] = round(dpr * 100)  # vision picks templates for this scale
        kept = out.copy()                     # the caller may draw on its copy
        kept.info["dpr"] = out.info["dpr"]
        self._last_shot = (time.time(), kept)
        return out

    def _page_xy(self, gx, gy):
        rect = self.frame()
        if not rect:
            raise RuntimeError("no #frame-game")
        x, y, *_ = rect
        return x + gx, y + gy

    def move(self, gx, gy):
        x, y = self._page_xy(gx, gy)
        self.s.send("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)

    def click(self, gx, gy, pause=0.08, check=True):
        """Click game coords. Every click is first screened by safety.check_click
        (never SKIP, Recharge, Top-Up, Buy, Mall...); it raises safety.Forbidden."""
        self._check_user()
        before = self._screen_for_click()
        if check:
            safety.check_click(before, gx, gy)
        _audit(before, gx, gy)
        x, y = self._page_xy(gx, gy)
        self.s.send("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        time.sleep(pause)
        self.s.send("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y,
                    button="left", clickCount=1)
        time.sleep(pause)
        self.s.send("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y,
                    button="left", clickCount=1)

    def drag(self, gx1, gy1, gx2, gy2, steps=10):
        """Press at one point, move with the button held, release at the other (Flash
        drag-and-drop, e.g. a Spiritual Beast onto a raise slot)."""
        self._check_user()
        before = self._screen_for_click()
        safety.check_click(before, gx1, gy1)
        safety.check_click(before, gx2, gy2)
        _audit(before, gx1, gy1)
        px, py = self._page_xy(gx1, gy1)
        qx, qy = self._page_xy(gx2, gy2)
        self.s.send("Input.dispatchMouseEvent", type="mouseMoved", x=px, y=py)
        time.sleep(0.1)
        self.s.send("Input.dispatchMouseEvent", type="mousePressed", x=px, y=py, button="left", clickCount=1)
        time.sleep(0.2)
        for k in range(1, steps + 1):
            self.s.send("Input.dispatchMouseEvent", type="mouseMoved", x=px + (qx - px) * k / steps,
                        y=py + (qy - py) * k / steps, button="left", buttons=1)
            time.sleep(0.04)
        time.sleep(0.2)
        self.s.send("Input.dispatchMouseEvent", type="mouseReleased", x=qx, y=qy, button="left", clickCount=1)

    def type_text(self, text):
        self.s.send("Input.insertText", text=text)

    def type_keys(self, text, delay=0.04):
        """Type `text` one key at a time (Flash text fields ignore insertText)."""
        for ch in text:
            vk = ord(ch.upper()) if ch.isalnum() else 0
            code = (f"Key{ch.upper()}" if ch.isalpha() else f"Digit{ch}" if ch.isdigit() else "")
            self.s.send("Input.dispatchKeyEvent", type="keyDown", key=ch, code=code, text=ch,
                        unmodifiedText=ch, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
            self.s.send("Input.dispatchKeyEvent", type="keyUp", key=ch, code=code,
                        windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
            time.sleep(delay)

    def clear_field(self, n=40):
        """Select-all + Backspace, then extra Backspaces, in the focused text field."""
        self.s.send("Input.dispatchKeyEvent", type="rawKeyDown", key="a", code="KeyA",
                    windowsVirtualKeyCode=65, modifiers=2)
        self.s.send("Input.dispatchKeyEvent", type="keyUp", key="a", code="KeyA",
                    windowsVirtualKeyCode=65, modifiers=2)
        for _ in range(n):
            self.s.send("Input.dispatchKeyEvent", type="rawKeyDown", key="Backspace",
                        code="Backspace", windowsVirtualKeyCode=8)
            self.s.send("Input.dispatchKeyEvent", type="keyUp", key="Backspace",
                        code="Backspace", windowsVirtualKeyCode=8)

    def key(self, key, code=None, vk=None):
        """Press a key, e.g. key('Escape', 'Escape', 27) or key('Enter', 'Enter', 13)."""
        for kind in ("rawKeyDown", "keyUp"):
            self.s.send("Input.dispatchKeyEvent", type=kind, key=key, code=code or key,
                        windowsVirtualKeyCode=vk or 0, nativeVirtualKeyCode=vk or 0)

    def close(self):
        self.s.close()
