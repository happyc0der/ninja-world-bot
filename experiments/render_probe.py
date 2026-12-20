"""Register the render patch, reload, and report which markers the injected script set."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cdp, render
s = cdp.Session(cdp.game_page())
print("script id:", render.register(s, wmode="direct"))
s.send("Page.reload", ignoreCache=False)
time.sleep(12)
tree = s.send("Page.getFrameTree")["frameTree"]
for c in tree.get("childFrames", []):
    ctx = s.send("Page.createIsolatedWorld", frameId=c["frame"]["id"], worldName="nwp")["executionContextId"]
    r = s.send("Runtime.evaluate", contextId=ctx, returnByValue=True,
               expression="[location.host, [...document.documentElement.attributes].map(a => a.name).filter(n => n.startsWith('data-nw')).join(','), !!document.querySelector('object,embed')]")
    print(c["frame"]["url"].split("?")[0][:70], r["result"].get("value"))
print("params:", render.embed_params(s))
