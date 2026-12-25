"""Minimal Chrome DevTools Protocol client for the Ninja World client in bot mode.

Bot mode = the client started with --remote-debugging-port=9333 (Start-menu
shortcut "Ninja World (bot mode)").
"""
import base64
import collections
import io
import itertools
import json
import time
import urllib.request

import websocket
from PIL import Image

import config

PORT = config.cdp_port()


def targets():
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=3) as r:
        return json.load(r)


def game_page():
    """The top-level page that hosts the game iframe."""
    for t in targets():
        if t["type"] == "page" and "/game/ninjaworld/play/" in t["url"]:
            return t
    raise RuntimeError("Game page not found; is the client open in bot mode and logged in?")


class Session:
    def __init__(self, target):
        # 30 s (was 15/10): with the client at Below Normal priority (11-24) a busy evening starves it,
        # and 11-25 20:01-20:42 five module runs failed on these timeouts
        # skip_utf8_validation: the library checked every frame byte by byte in Python (each
        # screenshot is ~700 KB of base64): 12% of the bot's CPU on 11-29, for our own browser
        self.ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=30,
                                              suppress_origin=True, skip_utf8_validation=True)
        self.ids = itertools.count(1)
        self.events = collections.deque(maxlen=4096)  # events that arrived while waiting for a reply

    def send(self, method, _timeout=30.0, **params):
        msg_id = next(self.ids)
        deadline = time.monotonic() + _timeout
        self.ws.send(json.dumps({"id": msg_id, "method": method, "params": params}))
        try:
            while True:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise websocket.WebSocketTimeoutException(f"{method}: deadline exceeded")
                self.ws.settimeout(max(0.05, rem))
                msg = json.loads(self.ws.recv())
                if msg.get("id") == msg_id:
                    if "error" in msg:
                        raise RuntimeError(f"{method}: {msg['error']}")
                    return msg["result"]
                if "method" in msg:
                    self.events.append(msg)
        finally:
            try:
                self.ws.settimeout(30)
            except Exception:
                pass

    def next_event(self, timeout=1.0):
        """Next queued or incoming event, or None after `timeout` seconds."""
        if self.events:
            return self.events.popleft()
        deadline = time.monotonic() + timeout
        try:
            while True:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    return None
                self.ws.settimeout(max(0.05, rem))
                msg = json.loads(self.ws.recv())
                if "method" in msg:
                    return msg
        except websocket.WebSocketTimeoutException:
            return None
        finally:
            try:
                self.ws.settimeout(30)
            except Exception:
                pass

    def screencast(self, seconds, action=None):
        """Every frame painted during `seconds` (PIL images of the whole viewport).

        `action` is called right after the screencast starts (e.g. a click). Each
        frame must be acknowledged or Chromium stops sending more.
        """
        self.events.clear()
        self.send("Page.startScreencast", format="jpeg", quality=80, everyNthFrame=1)
        if action:
            action()
        frames, end = [], time.time() + seconds
        while time.time() < end:
            msg = self.next_event(min(1.0, max(0.05, end - time.time())))
            if not msg or msg.get("method") != "Page.screencastFrame":
                continue
            p = msg["params"]
            self.send("Page.screencastFrameAck", sessionId=p["sessionId"])
            img = Image.open(io.BytesIO(base64.b64decode(p["data"]))).convert("RGB")
            frames.append((img, p["metadata"]))
        self.send("Page.stopScreencast")
        self.events.clear()
        return frames

    def eval(self, expr):
        res = self.send("Runtime.evaluate", expression=expr, returnByValue=True)
        return res["result"].get("value")

    def screenshot(self):
        data = self.send("Page.captureScreenshot", format="png")["data"]
        return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")

    def click(self, x, y):
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.send("Input.dispatchMouseEvent", type=kind, x=x, y=y,
                      button="none" if kind == "mouseMoved" else "left", clickCount=1)

    def close(self):
        self.ws.close()
