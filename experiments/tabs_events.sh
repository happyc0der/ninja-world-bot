#!/bin/sh
# Inner tabs of the More Events windows (views only; never Buy, Top-Up, Spin, Draw or Claim).
T="uv run -q python experiments/tabs.py"
E="455,120"
$T ev_giveaways "$E;583,215" daily_topup:603:242 next_page:932:313
$T ev_happy_scratch "$E;647,215" winner_record:840:143
$T ev_happy_scratch "$E;647,215" lucky_card:750:173 fortune_card:853:177
$T ev_konoha_bank "$E;645,285" claim_rebates:362:113 event_details:603:185
$T ev_gold_ferris_wheel "$E;583,290" details:1073:230
$T ev_gold_ferris_wheel "$E;583,290" reward_log:1068:515
$T ev_progenitor "$E;253,370" reward:1073:125
$T ev_progenitor "$E;253,370" details:1073:150
$T ev_ancient_treasure "$E;323,370" reward_records:725:163
$T ev_ancient_treasure "$E;323,370" view_details:797:163
$T ev_wheel_of_fate "$E;385,370" details:885:167
$T ev_wheel_of_fate "$E;385,370" records:952:167
$T ev_wheel_of_fate "$E;385,370" wheel_shop:1073:327
$T ev_wheel_of_fate "$E;385,370" title_display:1073:368
$T ev_egg_smash "$E;450,370" record:1008:60
$T ev_egg_smash "$E;450,370" rewards:400:362
$T ev_egg_smash "$E;450,370" shop:807:562
$T ev_egg_smash "$E;450,370" big_prize:1047:417
