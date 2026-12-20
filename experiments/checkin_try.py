"""Run daily.checkin once (sign-in, sign-in pack, cumulative cells) and print what it did."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game
game._take_lock(wait=2400)
import bot as B, ui  # noqa
from modules import daily
b = B.Bot()
log = []
daily.checkin(b, log)
print(log)
ui.to_town(b)
