"""Open each event and cut the templates the freebies module needs (live, at the current scale).

Only opens windows and takes screenshots; clicks nothing inside them.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot as B  # noqa: E402
import ui  # noqa: E402
import vision  # noqa: E402

CUTS = {  # event -> {template: box in game coords}
    "ev_happy_scratch": {"title_happy_scratch": (300, 290, 560, 306), "topup_small": (514, 462, 576, 480)},
    "ev_gold_ferris_wheel": {"title_ferris_wheel": (888, 290, 1020, 308), "ferris_free_tag": (636, 504, 688, 524),
                             "gold_spin": (380, 548, 488, 578), "ferris_top_up": (910, 510, 1000, 538)},
    "ev_ancient_treasure": {"title_ancient_treasure": (896, 440, 1022, 462), "ancient_not_checked": (854, 234, 950, 262),
                            "ancient_top_up": (868, 474, 916, 526)},
    "ev_wheel_of_fate": {"title_wheel_of_fate": (330, 197, 424, 215), "wof_zero": (737, 224, 748, 238),
                         "auto_play": (872, 260, 948, 280)},
    "ev_egg_smash": {"title_egg_smash": (734, 326, 820, 342), "egg_hammers_1": (1106, 175, 1130, 189),
                     "refresh_rewards": (160, 300, 254, 370), "smash_all": (1096, 205, 1144, 221)},
    "ev_stamp_spree": {"title_stamp_spree": (314, 221, 484, 240), "stamp_click_checkin": (286, 241, 336, 263),
                       "late_checkin": (606, 198, 670, 254), "stamp_purchase": (874, 288, 950, 308),
                       "snap_up": (976, 406, 1034, 424)},
    "ev_daily_bargain": {"title_daily_bargain": (310, 288, 446, 306), "bargain_top_up": (426, 462, 504, 486)},
}

b = B.Bot()
os.makedirs("shots/cut", exist_ok=True)
for ev, cuts in CUTS.items():
    if not ui.open_event(b, ev):
        print(f"{ev}: not found")
        continue
    time.sleep(2)
    img = b.shot()
    img.save(f"shots/cut/{ev}.png")
    for name, box in cuts.items():
        vision.save_template(img, box, name)
    print(f"{ev}: cut {len(cuts)} at {vision.dpr_of(img)}%")
    ui.to_town(b)
