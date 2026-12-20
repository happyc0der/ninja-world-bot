#!/bin/sh
# Tab pass over the bottom-bar windows (coordinates read off grid sheets).
T="uv run -q python experiments/tabs.py"
$T b_team "452,600" equipment:417:97 accessories:508:97 inv_equipment:800:115 inv_items:903:115 inv_accessories:1000:115 details:663:393 title:663:543
$T b_formation "587,600" senjutsu:655:115 occult:747:115 forbidden_lab:837:115 skill:967:85 awakened:1033:85 vanguard:287:493 assaulter:392:493 support:495:493
$T b_bag "650,600" all:337:143 equipment:337:175 material:337:208 jade:337:242 swpn:337:275 accessories:337:308 badge:337:342 temp_vault:337:372
$T b_swpn "715,600" equip:563:110 enhance:655:110 convert:758:110 upgrade:862:110 disassembly:965:110
$T b_summon "780,600" boost:375:63 transform:483:63 refine:592:63 intro:373:200
$T b_fortify "845,600" fortify:322:140 refine:428:140 inherit:530:140 makeequip:637:140 socket:740:140 enchant:845:140 update:948:140
$T b_mail "907,600" inbox:445:147 outbox:553:147
$T b_spiritual_beast "975,600" formation:355:95 beast:435:95 raise:522:95 evolve:605:95 practice:688:95 devour:772:95 ability:853:95
$T b_potency "1108,600" boost:695:112 reincarnation:798:112
$T b_sability "520,600" tou_scroll:557:397
