"""Template matching on game screenshots.

Templates live in tpl/*.png and are cut from game screenshots (1 px = 1 game
coordinate) taken at 150% Windows scaling. Game.shot() tags each screenshot with
the page's devicePixelRatio; when the window is on a monitor with another scale
(e.g. 175%), the downscaled pixels differ slightly, so:

1. an exact copy for that scale (tpl/dpr175/<name>.png) is used if one exists;
2. otherwise both images are lightly blurred (evens out resampling) and a match
   must also beat the next-best spot by MARGIN; a strong match is then saved as
   the exact copy for that scale, so it's exact from the next time on.
"""
import functools
import json
import os

import cv2
import numpy as np

TPL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tpl")
BASE_DPR = 150
BLUR = 3
MARGIN = 0.15     # blurred match must beat the next-best location by this much
LEARN_AT = 0.8    # blurred score needed to save an exact copy for the new scale


@functools.lru_cache(maxsize=None)
def _load(path):
    return cv2.imread(path, cv2.IMREAD_COLOR)


def template(name, dpr=BASE_DPR):
    """Template image for a scale; (image, exact) where exact=False means it's the 150% one."""
    p = os.path.join(TPL_DIR, f"dpr{dpr}", f"{name}.png")   # an exact copy for this scale wins,
    if os.path.exists(p):                                     # also at 150% for templates cut at 175%
        img = _load(p)
        if img is not None:
            return img
    img = _load(os.path.join(TPL_DIR, f"{name}.png"))
    if img is None:
        raise FileNotFoundError(f"template tpl/{name}.png")
    return img


template.cache_clear = _load.cache_clear  # callers clear the cache after re-cutting templates


_BASE_DPR_FILE = os.path.join(TPL_DIR, "base_dpr.json")
_base_dpr_cache = None


def _base_dprs():
    global _base_dpr_cache
    if _base_dpr_cache is not None:
        return _base_dpr_cache
    try:
        with open(_BASE_DPR_FILE, encoding="utf-8") as f:
            _base_dpr_cache = json.load(f)
    except FileNotFoundError:
        _base_dpr_cache = {}
    return _base_dpr_cache


@functools.lru_cache(maxsize=512)
def _has_exact_cached(name, dpr):
    if os.path.exists(os.path.join(TPL_DIR, f"dpr{dpr}", f"{name}.png")):
        return True
    return _base_dprs().get(name, BASE_DPR) == dpr


def has_exact(name, dpr):
    """True when tpl/<name>.png (or tpl/dpr<dpr>/<name>.png) was cut at this scale."""
    return _has_exact_cached(name, dpr)


def save_template(screen, box, name):
    """Cut `box` (game coords) from a Game.shot() screenshot into tpl/<name>.png.

    Records the scale it was cut at, so on other scales the blurred fallback (and
    self-learning) is used instead of exact matching.
    """
    dpr = dpr_of(screen)
    screen.crop(box).save(os.path.join(TPL_DIR, f"{name}.png"))
    if dpr != BASE_DPR:
        d = os.path.join(TPL_DIR, f"dpr{dpr}")
        os.makedirs(d, exist_ok=True)
        screen.crop(box).save(os.path.join(d, f"{name}.png"))
    m = _base_dprs()
    if dpr == BASE_DPR:
        m.pop(name, None)
    else:
        m[name] = dpr
    with open(_BASE_DPR_FILE, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1, sort_keys=True)
    global _base_dpr_cache
    _base_dpr_cache = m
    _load.cache_clear()
    _has_exact_cached.cache_clear()
    _half_gray_template.cache_clear()


def dpr_of(screen):
    return int(screen.info.get("dpr", BASE_DPR)) if hasattr(screen, "info") else BASE_DPR


def to_cv(pil_img):
    if pil_img.mode != "RGB":
        pil_img = pil_img.convert("RGB")
    return cv2.cvtColor(np.asarray(pil_img), cv2.COLOR_RGB2BGR)


def _prep(screen, region):
    if not region:
        return to_cv(screen), 0, 0
    # crop before converting: converting the whole screen for every small search was most of
    # a click's safety check
    x1, y1, x2, y2 = region
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(screen.width, x2), min(screen.height, y2)
    return to_cv(screen.crop((x1, y1, max(x1, x2), max(y1, y2)))), x1, y1


def _blur(a):
    return cv2.GaussianBlur(a, (BLUR, BLUR), 0)


def _second_best(res, x, y, w, h):
    r = res.copy()
    r[max(0, y - h // 2):y + h // 2 + 1, max(0, x - w // 2):x + w // 2 + 1] = -1
    return float(r.max()) if r.size else -1.0


def _learn(name, dpr, img, x, y, t):
    """Save the exact pixels of a strong match as the template for this scale."""
    d = os.path.join(TPL_DIR, f"dpr{dpr}")
    os.makedirs(d, exist_ok=True)
    crop = img[y:y + t.shape[0], x:x + t.shape[1]]
    if crop.shape[:2] == t.shape[:2]:
        cv2.imwrite(os.path.join(d, f"{name}.png"), crop)
        _load.cache_clear()
        _has_exact_cached.cache_clear()
        _half_gray_template.cache_clear()


def find(screen, name, threshold=0.85, region=None):
    """Best match of template `name` in `screen` (PIL image).

    Returns (cx, cy, score) in game coordinates, or None below `threshold`.
    `region` = (x1, y1, x2, y2) limits the search area.
    """
    dpr = dpr_of(screen)
    img, ox, oy = _prep(screen, region)
    t = template(name, dpr)
    if img.shape[0] < t.shape[0] or img.shape[1] < t.shape[1]:
        return None
    if has_exact(name, dpr):
        res = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(res)
        if score < threshold:
            return None
        return ox + x + t.shape[1] / 2, oy + y + t.shape[0] / 2, float(score)
    res = cv2.matchTemplate(_blur(img), _blur(t), cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    if score < threshold or score - _second_best(res, x, y, t.shape[1], t.shape[0]) < MARGIN:
        return None
    if score >= LEARN_AT:
        _learn(name, dpr, img, x, y, t)
    return ox + x + t.shape[1] / 2, oy + y + t.shape[0] / 2, float(score)


def find_all(screen, name, threshold=0.85, region=None, min_dist=10):
    """All non-overlapping matches, best first: [(cx, cy, score), ...]."""
    dpr = dpr_of(screen)
    img, ox, oy = _prep(screen, region)
    t = template(name, dpr)
    if img.shape[0] < t.shape[0] or img.shape[1] < t.shape[1]:
        return []
    if has_exact(name, dpr):
        res = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
    else:
        res = cv2.matchTemplate(_blur(img), _blur(t), cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(res >= threshold)
    hits = sorted(((float(res[y, x]), x, y) for y, x in zip(ys, xs)), reverse=True)
    out = []
    for score, x, y in hits:
        cx, cy = ox + x + t.shape[1] / 2, oy + y + t.shape[0] / 2
        if all(abs(cx - a) > min_dist or abs(cy - b) > min_dist for a, b, _ in out):
            out.append((cx, cy, score))
    return out


# --- coarse-to-fine search (11-29, Keshav: lower the bot's CPU) ---------------------------------
# ui.ways_out runs every close-button template over the whole screen on every town check (17
# templates, ~55 ms each = ~0.94 s a check, thousands of checks a day). A half-size pass finds the
# candidates at about 1/16 of the cost; each candidate is then confirmed by the normal full-size
# find_all in a small region around it, so the answers keep the same templates and thresholds.
_HALF = {}


def _half_gray(screen):
    key = id(screen)
    hit = _HALF.get(key)
    if hit is not None and hit[0] is screen:
        return hit[1]
    a = to_cv(screen)
    small = cv2.resize(a, (a.shape[1] // 2, a.shape[0] // 2), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blur = _blur(gray)
    if len(_HALF) >= 2:
        _HALF.clear()
    _HALF[key] = (screen, (gray, blur))
    return gray, blur


@functools.lru_cache(maxsize=256)
def _half_gray_template(name, dpr):
    t = template(name, dpr)
    ts = cv2.resize(t, (max(1, t.shape[1] // 2), max(1, t.shape[0] // 2)), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(ts, cv2.COLOR_BGR2GRAY)
    return g, _blur(g)


COARSE_SLACK = 0.18   # half-size grayscale score may fall this far below threshold and still be checked


def find_all_fast(screen, name, threshold=0.85, min_dist=10):
    """find_all over the whole screen, through a half-size grayscale pre-pass confirmed at full BGR."""
    dpr = dpr_of(screen)
    t = template(name, dpr)
    (sg, sb), (tg, tb) = _half_gray(screen), _half_gray_template(name, dpr)
    if sg.shape[0] < tg.shape[0] or sg.shape[1] < tg.shape[1] or tg.shape[0] < 4 or tg.shape[1] < 4:
        return find_all(screen, name, threshold, min_dist=min_dist)
    exact = has_exact(name, dpr)
    res = cv2.matchTemplate(sg if exact else sb, tg if exact else tb, cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(res >= threshold - COARSE_SLACK)
    if not len(xs):
        return []
    out, done = [], []
    pad_x, pad_y = t.shape[1] // 2 + 6, t.shape[0] // 2 + 6
    for y, x in sorted(zip(ys, xs), key=lambda p: -res[p[0], p[1]]):
        cx, cy = 2 * x + t.shape[1] // 2, 2 * y + t.shape[0] // 2
        if any(abs(cx - a) < t.shape[1] and abs(cy - b) < t.shape[0] for a, b in done):
            continue
        done.append((cx, cy))
        region = (cx - t.shape[1] // 2 - pad_x, cy - t.shape[0] // 2 - pad_y,
                  cx + t.shape[1] // 2 + pad_x, cy + t.shape[0] // 2 + pad_y)
        for h in find_all(screen, name, threshold, region=region, min_dist=min_dist):
            if not any(abs(h[0] - o[0]) < min_dist and abs(h[1] - o[1]) < min_dist for o in out):
                out.append(h)
        if len(done) > 40:
            break
    return sorted(out, key=lambda h: -h[2])
