"""Reload the game page under the game lock (health.reload_game), then report whether the state
tap and the SEND_TEST callbacks came back in the new load. The bot process's fpsboost applies the
patch as the page loads, so the bot must already run the new statehook.py."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game  # noqa: E402

game._take_lock(wait=2400)
import bot as B  # noqa: E402
import statehook  # noqa: E402
from modules import health  # noqa: E402

b = B.Bot()
print("in town again:", health.reload_game(b))
for _ in range(30):
    if statehook.live():
        break
    time.sleep(2)
tap = statehook._get_tap()
print("state tap:", bool(tap))
if tap:
    found = tap.eval("(function(){var es=document.querySelectorAll('object,embed'),o=[];"
                     "for(var i=0;i<es.length;i++)o.push([typeof es[i].__nwDipInfo,typeof es[i].__nwDipOne,typeof es[i].__nwSmithyCD,typeof es[i].__nwFortify,typeof es[i].__nwEnterStage,typeof es[i].__nwDailyFinish,typeof es[i].__nwSend,typeof es[i].__nwMount,typeof es[i].__nwSWpnEnhance,typeof es[i].__nwSellItem,typeof es[i].__nwDepotToBag,typeof es[i].__nwMakeEquip,typeof es[i].__nwInherit,typeof es[i].__nwUseItem,typeof es[i].__nwUseExp]);return o})()")
    print("callbacks per Flash element:", found)
