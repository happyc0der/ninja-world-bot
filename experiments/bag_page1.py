"""Hover every slot of the bag's page 1 and print the names, next to what statehook.bag() lists.
Read-only: opens the window, moves the cursor, leaves."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game  # noqa: E402

game._take_lock(wait=2400)
import bagread  # noqa: E402
import bot as B  # noqa: E402
import statehook as S  # noqa: E402
import ui  # noqa: E402
from modules import bag  # noqa: E402

b = B.Bot()
print("town:", ui.to_town(b))
print("bag icon:", ui.open_icon(b, "bag"))
time.sleep(1.5)
names = []
for i, (x, y) in enumerate(bagread.SLOTS):
    name = bagread.item_name(b, x, y)
    names.append(name)
    print(i, (x, y), repr(name))
b.shot().save(os.path.join("shots", "bag-page1b.png"))
print("server normal items:", [v.get("name") for v in (S.bag() or {}).values()
                               if v.get("category") == "normal"])
print("wanted now:", [v.get("name") for v in (S.bag() or {}).values()
                      if bag.wanted(v.get("name") or "")])
ui.to_town(b)
