"""Read-only look at the Titles window: which titles the client shows as owned/expired/equipped,
and equip the live title 10817 (Eye of the Red Lotus, expires tonight) over the dead 10818.

The equip press is the client's own CS_Title_EquipTitle_Req path (a title row's equip button);
the reply SC_Title_EquipTitle_Ret (u32 error) is read. Run: experiments/title_look.py
"""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui, ocr, statehook as S  # noqa

b = B.Bot()
lst = S.latest("SC_Title_LoadTitleList_Ret")
raw = lst["_raw"]
err, equip = struct.unpack_from(">II", raw, 0)
r = raw[8:]
n = struct.unpack_from(">H", r, 0)[0]
owned = []
for i in range(n):
    tid, endt = struct.unpack_from(">II", r, 2 + i * 8)
    owned.append((tid, endt))
print("owned:", owned, "equipped:", equip)

# open the Titles window: Team panel -> title? The Heros processor owns it; try the
# character/portrait click path: click own avatar, then the title button.
ui.to_town(b)
img = b.shot()
# the avatar's frame top-left; its title text sits under the name (OCR 'Title' unlikely) --
# instead open via the Team window's title tab if present
if not ui.open_panel_item(b, "team", "team_panel", None):
    print("team window didn't open")
print(ocr.read(b.shot(), (150, 0, 1259, 200))[:200])
