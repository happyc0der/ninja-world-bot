"""Look at every guild tab (views only: never Donate, Upgrade, Transfer, Dismiss)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ui  # noqa: E402
import vision  # noqa: E402

b = B.Bot()
os.makedirs("shots/map/guild", exist_ok=True)
if not ui.open_icon(b, "guild", "title_guild"):
    sys.exit("guild window not found")
time.sleep(1.5)
b.shot().save("shots/map/guild/0-barracks.png")
img = b.shot()
tab = vision.find(img, "guild_treasure_tree_tab", 0.85)
tabs = {"member": -310, "news": -210, "vault": -105, "treasure_tree": 0}  # x offsets from Treasure Tree
for name, dx in tabs.items():
    b.g.click(tab[0] + dx, tab[1])
    time.sleep(2)
    b.shot().save(f"shots/map/guild/tab-{name}.png")
    print("saved", name)
ui.to_town(b)
