"""Read bag items by name: hover a slot, find the tooltip as the box that changed, OCR it.

Items move around (sorting, new loot), so nothing is ever identified by position.
"""
import time

import numpy as np

import ocr

SLOTS = [(412 + 60 * c, 158 + 60 * r) for r in range(6) for c in range(6)]
PAGE_NEXT = (537, 529)
LABELS = ("Use Level", "Description", "Sale Price", "Level", "Quality")


def hover(bot, x, y):
    """A moving hover: Flash shows a tooltip only after the cursor moves over the item."""
    for dx in range(0, 12, 3):
        bot.g.move(x - 6 + dx, y - 3 + dx // 2)
        time.sleep(0.1)
    time.sleep(0.8)


def tooltip_box(before, after, x, y):
    """Bounding box of what changed between two shots, away from the slot itself."""
    a = np.asarray(before.convert("L")).astype(int)
    b = np.asarray(after.convert("L")).astype(int)
    d = np.abs(a - b) > 40
    d[max(0, y - 32):y + 32, max(0, x - 32):x + 32] = False      # the slot's own hover glow
    keep = np.zeros_like(d)                                      # only near the hovered slot: town
    keep[max(100, y - 240):y + 240, max(250, x - 380):min(1050, x + 400)] = True   # icons animate too
    d &= keep
    ys, xs = np.nonzero(d)
    if len(xs) < 400:
        return None
    return int(np.percentile(xs, 1)), int(np.percentile(ys, 1)), int(np.percentile(xs, 99)) + 4, int(np.percentile(ys, 99)) + 4


def item_name(bot, x, y, rest=(900, 610)):
    """Name of the item at slot (x, y), or None for an empty slot / no tooltip."""
    bot.g.move(*rest)
    time.sleep(0.4)
    before = bot.shot()
    hover(bot, x, y)
    after = bot.shot()
    box = tooltip_box(before, after, x, y)
    if not box:
        return None
    for text, _ in ocr.lines(after, box):
        t = text.strip()
        if t.endswith(":") and not t.startswith(LABELS) and len(t) > 3:
            return t[:-1].strip()
    first = ocr.lines(after, box)
    return first[0][0].strip(" :") if first else None
