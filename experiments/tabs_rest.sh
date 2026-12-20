#!/bin/sh
# Sub-pages of the remaining windows (views only: no claim, buy, challenge or top-up buttons).
T="uv run -q python experiments/tabs.py"
F="571,35"
$T fn_endless_trial "$F;492,370" sixpath:892:555
$T fn_global_arena "$F;809,290" ranking:1127:210
$T fn_ninjutsu_collection "$F;352,370" upgrade_rewards:268:158
$T fn_realm_rounds "697,35" round1:383:497 round2:512:497 round3:633:497 round4:753:497 round5:875:497
$T fn_master_slave_global "$F;619,370" rank:808:313
$T fn_jinchuriki "$F;293,370" info:273:333
$T cats_giveback "842,125" details:997:131
$T cats_giveback "842,125" record:997:157
$T svip "55,175" daily_benefit:737:137
$T daily_task "1017,35" target_task:262:78 current_points:770:82
$T rank "293,180" ninja_number:375:543 pve_bp:487:543 pvp_bp:583:543 pvp_spd:688:543 pvp_unit_bp:797:543
$T momentary_sakura "519,120" single:750:170 accumulative:850:170
$T cornucopia "712,120" details:898:183
$T cornucopia "712,120" reward_record:968:183
$T cornucopia "712,120" history:773:570
