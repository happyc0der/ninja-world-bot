"""Reload the game page to undo Flash slowdown (memory/CPU build up over hours).

Run from the "Ninja World (reload)" Start-menu shortcut, or: uv run python reload.py
Measured 2026-10-20: 996 MB / 108% CPU before, 338 MB / ~55% CPU after.
"""
import time

import perf
from game import Game


def main():
    before = perf.sample(3)
    g = Game()
    g.s.send("Page.reload", ignoreCache=False)
    time.sleep(10)
    end = time.time() + 120
    import vision
    while time.time() < end:
        try:
            g = Game()
            img = g.shot()
            if vision.find(img, "town_bar", 0.8):
                break
            hit = vision.find(img, "play_btn", 0.8)
            if hit:
                g.click(hit[0], hit[1])
        except Exception:
            pass
        time.sleep(3)
    time.sleep(5)
    after = perf.sample(3)
    print(f"before: {before}\nafter:  {after}")


if __name__ == "__main__":
    main()
