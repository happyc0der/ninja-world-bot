"""Read text from game screenshots with Windows' built-in OCR (no extra install, ~50 ms).

Flash draws text as pixels, so modules used to need a template per word. ocr.read(img, box)
returns the words in that box; ocr.lines(img, box) returns [(text, (x1, y1, x2, y2)), ...] in
game coordinates. Small game text reads better scaled up, so the crop is enlarged first.
"""
import asyncio
import threading

import cv2
import numpy as np
from PIL import Image
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

_engine = None
_loop = None
_loop_lock = threading.Lock()


def _get_engine():
    global _engine
    if _engine is None:
        _engine = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
        if _engine is None:
            raise RuntimeError("Windows OCR engine unavailable; install English OCR capability (Language.OCR~~~en-US~0.0.1.0)")
    return _engine


def _run_ocr(bmp):
    global _loop
    with _loop_lock:
        if _loop is None or _loop.is_closed():
            _loop = asyncio.new_event_loop()
        return _loop.run_until_complete(_recognize(bmp))


def _bitmap(img_or_arr):
    if isinstance(img_or_arr, np.ndarray):
        arr = img_or_arr
        h, w = arr.shape[:2]
        bgra = cv2.cvtColor(arr, cv2.COLOR_RGB2BGRA)
    else:
        rgb = img_or_arr if img_or_arr.mode == "RGB" else img_or_arr.convert("RGB")
        w, h = rgb.width, rgb.height
        bgra = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGRA)
    dw = DataWriter()
    try:
        dw.write_bytes(np.ascontiguousarray(bgra).tobytes())
        return SoftwareBitmap.create_copy_from_buffer(dw.detach_buffer(), BitmapPixelFormat.BGRA8, w, h)
    finally:
        try:
            dw.close()
        except Exception:
            pass


async def _recognize(bmp):
    return await _get_engine().recognize_async(bmp)


def lines(img, box=None, scale=3):
    """[(text, (x1, y1, x2, y2)), ...] for each text line in `box` (game coordinates)."""
    x0, y0 = (box[0], box[1]) if box else (0, 0)
    crop = img.crop(box) if box else img
    arr = np.asarray(crop if crop.mode == "RGB" else crop.convert("RGB"))
    big = cv2.resize(arr, (crop.width * scale, crop.height * scale), interpolation=cv2.INTER_CUBIC)
    bmp = _bitmap(big)
    try:
        res = _run_ocr(bmp)
    finally:
        try:
            bmp.close()
        except Exception:
            pass
    out = []
    for ln in res.lines:
        rs = [w.bounding_rect for w in ln.words]
        x1 = min(r.x for r in rs) / scale + x0
        y1 = min(r.y for r in rs) / scale + y0
        x2 = max(r.x + r.width for r in rs) / scale + x0
        y2 = max(r.y + r.height for r in rs) / scale + y0
        out.append((ln.text, (x1, y1, x2, y2)))
    return out


def read(img, box=None, scale=3):
    """All text in `box` as one string (lines joined by ' | ')."""
    return " | ".join(t for t, _ in lines(img, box, scale))


def groups(img, box=None, scale=3, gap=10):
    """Text split into word groups: words closer than `gap` game px on a line belong together.
    Separates neighbouring buttons that OCR reads as one line ("Go   Finish" -> "Go", "Finish")."""
    x0, y0 = (box[0], box[1]) if box else (0, 0)
    crop = img.crop(box) if box else img
    arr = np.asarray(crop if crop.mode == "RGB" else crop.convert("RGB"))
    big = cv2.resize(arr, (crop.width * scale, crop.height * scale), interpolation=cv2.INTER_CUBIC)
    bmp = _bitmap(big)
    try:
        res = _run_ocr(bmp)
    finally:
        try:
            bmp.close()
        except Exception:
            pass
    out = []
    for ln in res.lines:
        cur = None
        for w in ln.words:
            r = w.bounding_rect
            x1, y1 = r.x / scale + x0, r.y / scale + y0
            x2, y2 = (r.x + r.width) / scale + x0, (r.y + r.height) / scale + y0
            if cur and x1 - cur[1][2] < gap:
                cur = (cur[0] + " " + w.text, (cur[1][0], min(cur[1][1], y1), x2, max(cur[1][3], y2)))
            else:
                if cur:
                    out.append(cur)
                cur = (w.text, (x1, y1, x2, y2))
        if cur:
            out.append(cur)
    return out


def number(img, box, scale=4, light=170):
    """A number drawn in light text (top-bar gold/coupons): keep only bright pixels as black
    on white, enlarge, OCR, return the digits as an int (None if nothing readable)."""
    import re
    crop = img.crop(box).convert("L")
    big = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    bw = big.point(lambda v: 0 if v >= light else 255).convert("RGB")
    pad = Image.new("RGB", (bw.width + 40, bw.height + 40), "white")
    pad.paste(bw, (20, 20))
    bmp = _bitmap(pad)
    try:
        res = _run_ocr(bmp)
    finally:
        try:
            bmp.close()
        except Exception:
            pass
    digits = re.sub(r"\D", "", " ".join(ln.text for ln in res.lines).replace("O", "0").replace("o", "0"))
    return int(digits) if digits else None
