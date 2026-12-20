"""Local rendering tweaks for the Flash game (visual only; nothing is sent to the server).

The game page embeds the SWF with swfobject.embedSWF(..., params) and quality "high"
and no wmode, so Flash renders and presents every frame on the CPU. These tweaks
inject a document-start script into the game frame that patches the embed params
(e.g. wmode=direct = GPU presentation) before Flash is created.

The injection lives only as long as the CDP session that registered it, so
register it, then reload the page while the session is still open.
"""
import json

GAME_HOST = "narutous.plaync100.net"


def patch_script(params):
    p = json.dumps(params)
    return f"""(() => {{
  if (location.host !== {json.dumps(GAME_HOST)}) return;
  const mark = (k) => {{ try {{ document.documentElement.setAttribute('data-nw-' + k, '1'); }} catch (e) {{}} }};
  mark('injected');
  const extra = {p};
  let real;
  const wrap = (so) => {{
    if (!so || so.__nwPatched || typeof so.embedSWF !== 'function') return so;
    const orig = so.embedSWF;
    so.embedSWF = function (url, id, w, h, ver, xi, flashvars, params, attrs, cb) {{
      mark('embed-patched');
      params = Object.assign({{}}, params || {{}}, extra);
      return orig.call(this, url, id, w, h, ver, xi, flashvars, params, attrs, cb);
    }};
    so.__nwPatched = true;
    return so;
  }};
  Object.defineProperty(window, 'swfobject', {{
    configurable: true,
    get() {{ return real; }},
    set(v) {{ mark('setter'); real = wrap(v); }},
  }});
}})();"""


def register(session, **params):
    """Register the embed patch (e.g. wmode="direct", quality="high") for future loads."""
    session.send("Page.enable")  # Chromium 87 only runs new-document scripts while Page is enabled
    return session.send("Page.addScriptToEvaluateOnNewDocument", source=patch_script(params))["identifier"]


def embed_params(session):
    """The game embed's current <param> values (read from the game frame)."""
    tree = session.send("Page.getFrameTree")["frameTree"]
    for c in tree.get("childFrames", []):
        if GAME_HOST in c["frame"].get("url", ""):
            ctx = session.send("Page.createIsolatedWorld", frameId=c["frame"]["id"],
                               worldName="nwrender")["executionContextId"]
            r = session.send("Runtime.evaluate", contextId=ctx, returnByValue=True, expression=(
                "(() => { const o = document.querySelector('object, embed'); if (!o) return null;"
                " const out = {}; for (const p of o.querySelectorAll('param'))"
                " if (p.name !== 'flashvars') out[p.name] = p.value; return out; })()"))
            return r["result"].get("value")
    return None
