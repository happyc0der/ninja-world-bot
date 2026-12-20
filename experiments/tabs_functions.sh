#!/bin/sh
# Sub-pages of the Functions-panel windows (coordinates read off grid sheets).
# Buttons that would start a fight, join a queue or register are left out.
T="uv run -q python experiments/tabs.py"
F="571,35"
$T fn_top_kages "$F;432,130" star_exchange:190:88
$T fn_elite_match "$F;497,130" ranking:837:233
$T fn_elite_match "$F;497,130" toast:395:483
$T fn_elite_match "$F;497,130" token_shop:487:483
$T fn_elite_match "$F;497,130" topstone_shop:580:483
$T fn_mount_myoboku "$F;560,135" colossus:417:168
$T fn_mount_myoboku "$F;560,135" reincarnated:397:422
$T fn_mount_myoboku "$F;560,135" senjutsu:393:483
$T fn_ninja_clash "$F;758,135" top_list:845:188
$T fn_ramen_shop "$F;822,135" friend:620:327 send:313:227 receive:313:293
$T fn_ninja_crusade "$F;362,210" plan1:217:143 plan2:217:173 plan3:217:205 plan4:217:235 plan5:217:263 normal:687:202 hard:738:202
$T fn_ninja_crusade "$F;362,210" purchases:725:362
$T fn_ninja_crusade "$F;362,210" search_rooms:725:477
$T fn_ninja_crusade "$F;362,210" shadow_clone:722:513
$T fn_ninja_crusade "$F;362,210" enhance:597:525
$T fn_occult "$F;430,210" acquire_material:378:542
$T fn_tournament "$F;497,210" ranking_reward:417:172
$T fn_tournament "$F;497,210" badge_shop:413:422
$T fn_tournament "$F;497,210" shippuden_ranking:413:458
$T fn_yggdrasil "$F;303,290" list:827:460
$T fn_yggdrasil "$F;303,290" doll_adventure:1107:308
