"""Check what bot mode can see: page size, game iframe position, and a screenshot."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json
import sys

import cdp

out = sys.argv[1] if len(sys.argv) > 1 else "shot.png"
s = cdp.Session(cdp.game_page())
info = s.eval("""(() => {
  const f = [...document.querySelectorAll('iframe, embed, object')].map(e => {
    const r = e.getBoundingClientRect();
    return {tag: e.tagName, x: r.x, y: r.y, w: r.width, h: r.height};
  });
  return {inner: [innerWidth, innerHeight], dpr: devicePixelRatio,
          visibility: document.visibilityState, frames: f};
})()""")
print(json.dumps(info, indent=1))
img = s.screenshot()
img.save(out)
print("screenshot", img.size, "->", out)
s.close()
