"""Raise the game's frame rate on our side (Keshav, 2026-10-20: client-side only,
explicitly allowed; it changes nothing the server sees, fights just play faster).

The game's loader SWF (index.swf) declares 30 frames/s in its header. This keeps a
DevTools connection open that intercepts index.swf as it downloads and rewrites that
header field in memory (nothing on disk changes). Interception lasts as long as the
connection, and applies on the next page load.

  uv run python fpsboost.py [FPS] [QUALITY] [--state]   defaults 60, MEDIUM (LOW/MEDIUM/HIGH/BEST/keep);
                                             --state adds statehook's message tap; then reload the game
"""
import base64
import gc
import os
import struct
import sys
import threading
import time
import zlib

import cdp
import statehook
import swfabc

PATTERN = "*narutous.plaync100.net/*.swf*"
PATCH = ("index.swf", "TApplication.swf")  # SWFs whose frame rate is rewritten; others pass through


CONSTS = {"index.swf": ("TMain", "STAGE_FrameRate"), "TApplication.swf": ("CONST_COMMON", "STAGE_FrameRate")}
# Render quality: the loader sets StageQuality.BEST, the game StageQuality.HIGH. At 60 fps
# Flash's single render thread hits 100% of a core and stays near 35 fps, so drawing has
# to get cheaper. Each name is used by exactly one property access (checked).
QUALITY_NAME = {"index.swf": "BEST", "TApplication.swf": "HIGH"}
QUALITY = "MEDIUM"           # not LOW: every screen template and OCR box was tuned on MEDIUM rendering
# the frame rate the bot loads the game at: the game's own 30 (Keshav 11-24: minimal resources; at the
# old 60, set 10-20 for faster fights, Flash's render thread held a whole core and still reached ~35)
BOT_FPS = 15  # low idle/menu default; bot.py boosts to 30 only inside HIGH_FPS_MODULES
# statehook.py's read-only message tap (every server message copied to the game frame for
# the bot to read). Tried live 2026-10-21 with Keshav's OK: loads fine, no idle CPU cost.
# On for the bot since 2026-10-22 (Keshav: "use the game state reader" where OCR falls short).
STATE_HOOK = True


def patch_swf(data, fps, name="index.swf"):
    """Set the SWF header frame rate and the code's STAGE_FrameRate constant (the game
    does stage.frameRate = STAGE_FrameRate). The constant gets its own new pool entry:
    the existing 30 is shared by ~40 unrelated constants. Returns (bytes, old_fps)."""
    try:
        new, done = swfabc.set_int_consts(data, {CONSTS[name]: int(fps)})
        if QUALITY:
            new = swfabc.replace_strings(new, {QUALITY_NAME[name]: QUALITY})
    except (ValueError, KeyError):
        return None, None
    body = bytearray(new[8:])
    nbits = body[0] >> 3
    off = (5 + nbits * 4 + 7) // 8
    body[off:off + 2] = struct.pack("<H", int(fps * 256))
    old = done.get(CONSTS[name])
    return new[:8] + bytes(body), old


class FpsBoost:
    def __init__(self, fps=60, target=None):
        self.fps = fps
        self.s = cdp.Session(target or cdp.game_page())
        self.s.ws.settimeout(30)
        self.s.send("Fetch.enable", patterns=[{"urlPattern": PATTERN, "requestStage": "Response"}])
        self.patched = 0
        self.stop = False

    def handle(self, ev):
        p = ev["params"]
        rid = p["requestId"]
        url = p["request"]["url"].split("?")[0]
        if not url.endswith(PATCH):
            try:
                self.s.send("Fetch.continueRequest", requestId=rid)
            except RuntimeError:  # "Invalid InterceptionId": the request went away (a reload)
                pass
            return
        try:
            body = self.s.send("Fetch.getResponseBody", requestId=rid)
            raw = base64.b64decode(body["body"]) if body.get("base64Encoded") else body["body"].encode("latin-1")
            src = raw
            if STATE_HOOK and url.endswith("TApplication.swf"):
                try:
                    src = statehook.patch(raw)
                    print(f"{time.strftime('%H:%M:%S')} TApplication.swf: state hook added", flush=True)
                except Exception as e:  # a game update moved things: load it without the hook
                    print("state hook skipped:", e, flush=True)
            new, old = patch_swf(src, self.fps, url.rsplit('/', 1)[-1])
            if not new:
                self.s.send("Fetch.continueRequest", requestId=rid)
                return
            headers = [h for h in p.get("responseHeaders", [])
                       if h["name"].lower() not in ("content-length", "content-encoding", "etag", "last-modified")]
            self.s.send("Fetch.fulfillRequest", requestId=rid, responseCode=p.get("responseStatusCode", 200),
                        responseHeaders=headers, body=base64.b64encode(new).decode())
            self.patched += 1
            print(f"{time.strftime('%H:%M:%S')} {url.rsplit('/', 1)[-1]}: frame rate {old:g} -> {self.fps:g} ({url})", flush=True)
            if url.endswith("TApplication.swf"):
                out_path = os.path.join(os.environ.get("TEMP", "."), "nwswf", "TApplication.swf")
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                with open(out_path, "wb") as f:
                    f.write(raw)  # keep a copy to inspect offline
            del body, raw, src, new
            gc.collect()
        except Exception as e:  # never leave the request hanging
            print("patch failed:", e, flush=True)
            try:
                self.s.send("Fetch.continueRequest", requestId=rid)
            except Exception:
                pass

    def run(self):
        while not self.stop:
            try:
                ev = self.s.next_event(1)
            except Exception:
                return            # the client went away (crash, close): alive() turns False
            if ev and ev.get("method") == "Fetch.requestPaused":
                try:
                    self.handle(ev)
                except Exception as e:   # one bad event must not end the thread: a dead thread
                    print("fps boost: event failed:", e, flush=True)   # leaves interception on,
                                         # every later game load hangs (black screen 10-22 06:20)

    def close(self):
        """Hand the paused requests back and drop the interception (before replacing this one)."""
        self.stop = True
        try:
            self.s.send("Fetch.disable")
        except Exception:
            pass
        try:
            self.s.ws.close()
        except Exception:
            pass

    def start_thread(self):
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        return self.thread

    def alive(self):
        return getattr(self, "thread", None) is not None and self.thread.is_alive()


if __name__ == "__main__":
    STATE_HOOK = "--state" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--state"]
    fps = float(args[0]) if args else 60
    if len(args) > 1:
        QUALITY = None if args[1].lower() == "keep" else args[1].upper()
    b = FpsBoost(fps)
    print(f"intercepting index.swf -> {fps:g} fps; reload the game to apply", flush=True)
    b.run()
