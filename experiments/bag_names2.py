import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B, ui, bagread  # noqa
b = B.Bot(); ui.to_town(b); ui.open_icon(b, "bag"); time.sleep(1.5)
names = {}
for page in (1, 2):
    if page == 2:
        b.g.click(*bagread.PAGE_NEXT); time.sleep(1.2)
    for i, (x, y) in enumerate(bagread.SLOTS):
        n = bagread.item_name(b, x, y)
        names[f"{page}-{i}"] = n
        print(page, i, n, flush=True)
        if page == 2 and n is None and i > 3 and names.get(f"2-{i-1}") is None:
            break
json.dump(names, open("shots/map/bagtask/bag_names2.json", "w", encoding="utf-8"), indent=1)
ui.to_town(b)
