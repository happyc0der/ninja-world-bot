import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cdp, re
s = cdp.Session(cdp.game_page())
tree = s.send("Page.getFrameTree")["frameTree"]
child = tree["childFrames"][0]["frame"]["id"]
ctx = s.send("Page.createIsolatedWorld", frameId=child, worldName="nwprobe4")["executionContextId"]
expr = r"""Array.from(document.scripts).filter(function(x){return !x.src;}).map(function(x){return x.textContent;}).join('\n----\n')"""
r = s.send("Runtime.evaluate", contextId=ctx, returnByValue=True, expression=expr)
v = r["result"].get("value") or str(r)
v = re.sub(r'(token|sign|userIp|time|username)=[^&"\s]+', r'\1=...', v)
v = re.sub(r'"(token|sign|username|userIp)"\s*:\s*"[^"]*"', r'"\1":"..."', v)
print(v[:4000])
