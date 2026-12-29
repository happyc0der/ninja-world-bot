"""Direct sends: call one of the client's own sender methods instead of clicking (Keshav 2026-10-23:
"optimize the whole bot module for speed with these new clicks"; tested 10-22 on Chakra Practice,
docs/state-hook.md).

statehook.SENDERS lists which client methods the patched game exposes to the page; this file is
the only way the bot calls them. Every callback has an entry in ALLOWED with a check for each
argument; anything else is refused before it reaches the page. A missing callback (a game load
without the patch) returns None, so callers fall back to their click flow.

    if direct.call("__nwDipInfo") is None: ...click instead...
    r = direct.call_and_wait("__nwDipOne", (), "SC_BigDipper_UpgradeStartsInfoRet")
"""
import time

import statehook

# callback -> one check per argument (each returns True for an allowed value)
def _u32(v):
    return 0 <= v < 2 ** 32


def _i32(v):
    return -2 ** 31 <= v < 2 ** 31 and v == int(v)


ALLOWED = {
    "__nwDipInfo": (),          # CS_BigDipper_StartsInfoReq: read-only, what opening Chakra Practice sends
    "__nwDipOne": (),           # one Chakra practice, type 1 (never the x50)
    "__nwSmithyCD": (),         # CS_SmithyRequestColdTime: read-only, what opening Fortify sends
    "__nwStarPoint": (),        # S.Ability: the empty CS_GeneralStar_PointReq a click on the glowing point sends
    "__nwMem": (),              # Flash's own memory counters (no packet)
    "__nwGC": (),               # finish Flash's garbage collection now, then the counters (no packet)
    "__nwRes": (),              # how many resources each client cache holds (no packet; statehook.RES_REPOS)
    "__nwDisp": (),             # the display tree: objects, hidden ones, clips still playing, enterFrame listeners (no packet)
    "__nwHoldSet": (lambda v: v in (0, 1),),   # hidden windows' animations held (1) or all resumed (0); no packet
    "__nwHoldInfo": (),         # "on,held clips,frames,ms" (no packet)
    # Dynamic runtime FPS / stage quality scaling (no packet)
    "__nwSetFps": (lambda f: isinstance(f, int) and not isinstance(f, bool) and 4 <= f <= 30,),
    "__nwSetQuality": (lambda q: q in ("low", "medium"),),
    # Main Ninja Level free normal rewards (GIFTS_NORMAL = 1 only; NEVER GIFTS_TOPUP = 2)
    "__nwLeadGiftInfo": (),
    "__nwLeadGiftClaim": (lambda i: isinstance(i, int) and 11000000 <= i <= 42000000, lambda t: t == 1),
    # Summoned Beast Gold Soul Refine (channeling.py strictly caps batch to main-bag 14100021 pills)
    "__nwPetTrainSoul": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 50,),
    # Wave N+Q: Summoned Beast silver boost (type=1 hardcoded) & scroll boost (type=2, checks 14100017 in AS3).
    # Only times==1 is accepted by the server for non-VIP; other values silently drop and deadlock MaxTempValue=1.
    "__nwPetTrainSilver": (lambda t: isinstance(t, int) and not isinstance(t, bool) and t == 1,),
    "__nwPetTrainScroll": (lambda t: isinstance(t, int) and not isinstance(t, bool) and t == 1,),
    # Wave Q.2: Smash Egg free 12h board refresh (REQ_RESET=1 hardcoded, FreshTime <= GetServerTick() in AS3)
    "__nwCapsuleFreeReset": (),
    # Wave N: live highlight rings / DA / TT snapshot (read-only)
    "__nwRings": (),
    # Wave N: Daily Task zero-UI info / ladder reward / free-or-card refresh
    "__nwDailyInfo": (),
    "__nwDailyReward": (),
    "__nwDailyRefresh": (),
    # Wave N+P: Occult Techniques / Gather Spirits zero-UI harvest, record, free reset, upgrade
    "__nwMysticCollect": (),
    "__nwMysticReset": (),
    "__nwMysticRecord": (),
    "__nwMysticUpgrade": (lambda m: isinstance(m, int) and not isinstance(m, bool) and 1000000 <= m <= 8999999,),
    # Wave P: Xmas Task 6 bag-only low-level silver fortify (empty options = 0 gold; AS3 checks in bag & lv < 20)
    "__nwFortifyBag": (_u32, _u32),
    # Wave P: Elite Match zero-UI record refresh & hardcoded 10001 Plum Wine (10K silver ONLY)
    "__nwEliteRecReq": (),
    "__nwEliteToast": (),
    # Wave P: Six Paths Arcanum non-combat (info, claim all, 1x pill practice, normal promote)
    "__nwSixFairyAttr": (),
    "__nwSixFairyCustoms": (),
    "__nwSixFairyClaim": (),
    "__nwSixFairyPractice": (),
    "__nwSixFairyPromote": (),
    # Wave P: Samsara Land non-combat (free wheel spin, Samsara Stone upgrade)
    "__nwRebirthSpin": (),
    "__nwRebirthUpgrade": (),
    # Wave P: Top Kages zero-UI info refresh & free daily Practice (count=1 hardcoded in AS3)
    "__nwSevenKingInfo": (),
    "__nwSevenKingRespect": (lambda k: isinstance(k, int) and not isinstance(k, bool) and 0 <= k <= 9,),
    # Wave N: Forbidden Jutsu Lab zero-UI info, materials, silver basic research, jade research
    "__nwLabInfo": (),
    "__nwLabMaterials": (),
    "__nwLabBasicResearch": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 0 <= s <= 3,),
    "__nwLabJadeResearch": (
        lambda s: isinstance(s, int) and not isinstance(s, bool) and 0 <= s <= 3,
        lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 100,
    ),
    # Wave N: Treasure Hunt zero-UI silver refresh (CurRefreshTimes < 5 in AS3)
    "__nwTreasureRefresh": (),
    # Spiritual Beast refresh, deploy, claim, raise (Epic 16h N/A, slots 1..3), & silver-only stat wash
    "__nwBeastLoad": (),
    "__nwBeastPut": (_u32, _u32, lambda p: isinstance(p, int) and not isinstance(p, bool) and p in (1, 2, 3, 4)),
    "__nwBeastTake": (_u32, _u32),
    "__nwBeastClaim": (_u32, _u32),
    "__nwBeastRaise": (_u32, _u32, lambda s: isinstance(s, int) and not isinstance(s, bool) and s in (1, 2, 3)),
    "__nwBeastWash": (_u32, _u32),
    "__nwBeastWashConfirm": (_u32, _u32, lambda s: isinstance(s, int) and not isinstance(s, bool) and s in (0, 1)),
    # Wave K: Spiritual Beast silver-only devour (mode=0 hardcoded in AS3)
    "__nwBeastDevour": (_u32, _u32, _u32, _u32),
    # Wave I: Tavern F2P Bond recruits (0-gold soul-only warrior IDs allowlisted in AS3 too)
    "__nwTavernRecruit": (lambda wid: isinstance(wid, int) and not isinstance(wid, bool) and wid in (
        30150006, 30150028, 30150046, 30150004, 30150007, 30150002, 30150005, 30150010),),
    # Wave K: Tavern Mora direct silver-only start (mode=0) & free normal throw (0)
    "__nwTavernMoraStart": (lambda g: isinstance(g, int) and not isinstance(g, bool) and g in (30130002, 30130003, 30130004),),
    "__nwTavernMoraThrow": (),
    # Wave I: Ninja Bond (1<=soulType<=4 ONLY, NEVER 5=GoldCoin; batches = 10-soul units)
    "__nwOpenNinjaBond": (lambda x: x is None, lambda x: x is None),
    "__nwCloseNinjaBond": (lambda x: x is None,),
    "__nwNinjaBondInfo": (),
    "__nwNinjaBondAddExp": (
        lambda tid: isinstance(tid, int) and not isinstance(tid, bool) and 1 <= tid <= 70,
        lambda st: isinstance(st, int) and not isinstance(st, bool) and st in (1, 2, 3, 4),
        lambda n: isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 9999,
    ),
    # Wave K+L: Ninja Talent (upgrade checks 14111424, op=1 checks 14111425 in AS3; BOX_COUNT=6)
    "__nwOpenNinjaTalent": (lambda x: x is None, lambda x: x is None),
    "__nwTalentInfo": (),
    "__nwTalentUpgrade": (lambda n: isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 999,),
    "__nwTalentRefresh": (_i32, lambda p: isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 6,
                          lambda op: isinstance(op, int) and not isinstance(op, bool) and op in (1, 2, 3)),
    "__nwTalentSet": (_i32, lambda p: isinstance(p, int) and not isinstance(p, bool) and 0 <= p <= 6),
    # Wave I+T.2: Reincarnation (1RI/2RI/3RI hero range 11100001..11499999; never Sophistication_Req)
    "__nwReincarnate": (lambda h: isinstance(h, int) and not isinstance(h, bool) and 11100001 <= h <= 11499999,),
    # Wave K: Potency direct pill feed (allowlisted pill templates 14107017..14107022 only)
    "__nwPotencyAddExp": (
        lambda h: isinstance(h, int) and not isinstance(h, bool) and 11100000 <= h < 11700000,
        _u32, _u32,
        lambda q: isinstance(q, int) and not isinstance(q, bool) and 1 <= q <= 999,
        lambda t: isinstance(t, int) and not isinstance(t, bool) and 14107017 <= t <= 14107022,
    ),
    # Wave I: Badge / Medal enchant & refine (FIsResourcesLoadCompleted + null-guard patched)
    "__nwMedalUpgrade": (_u32, _u32),
    "__nwMedalRefine": (
        _u32, _u32,
        lambda op: isinstance(op, int) and not isinstance(op, bool) and op in (1, 2),
        lambda sl: isinstance(sl, int) and not isinstance(sl, bool) and 1 <= sl <= 4,
    ),
    # Wave I+T.2: Clan Badge / Emblem (100100001..100100003 & 300100001..300100010; zero-UI)
    "__nwEmblemInfo": (),
    "__nwEmblemUnlock": (lambda eid: isinstance(eid, int) and not isinstance(eid, bool) and (100100001 <= eid <= 100100003 or 300100001 <= eid <= 300100010),),
    "__nwEmblemSet": (lambda eid: isinstance(eid, int) and not isinstance(eid, bool) and (100100001 <= eid <= 100100003 or 300100001 <= eid <= 300100010),),
    "__nwEmblemUpgrade": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 999,),
    # Seek Truth / Truth-Seeker Ball (idx 0 silver or 2 frag; NEVER 1 or 3)
    "__nwOpenSpecialJade": (lambda x: x is None, lambda x: x is None),
    "__nwJadeLoad": (),
    "__nwJadeLevelUp": (lambda t: t in (0, 2),),
    "__nwJadeActive": (),
    # Ninja Wings & Firewing Cave (exact pairs enforced in ALLOWED_PAIR & AS3 bytecode)
    "__nwWingLoad": (),
    "__nwWingAct": (lambda op: op in (1, 2, 7, 8), lambda a: a in (0, 10001)),
    # Collections (nwCollUpgrade hardcodes free type=1 in AS3 bytecode)
    "__nwOpenIllustrated": (lambda x: x is None, lambda x: x is None),
    "__nwCollLoad": (),
    "__nwCollUpgrade": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 999,),
    "__nwCollExchange": (_u32, _u32),
    # Awaken dust -> Exploration Card (0 gold) + Wave K direct info & 16 zero-gold explores
    "__nwAwakenExchange": (lambda t: t in (1, 2, 3),),
    "__nwAwakenIdolumInfo": (),
    "__nwAwakenExplore": (lambda tid: isinstance(tid, int) and not isinstance(tid, bool) and tid in (
        11100001, 11100002, 11100003, 11100004, 11100005,
        11100006, 11100007, 11100008, 11100009, 11100010,
        11300000, 11400000, 12300000, 12400000, 13300000, 13400000),),
    # Guild Mystic Fruit #5 pick + Wave K Treasure Tree direct show/pick (0..3)/inject
    "__nwGuildFruitPick": (),
    "__nwOrgTreeShow": (),
    "__nwOrgPickFruit": (lambda i: isinstance(i, int) and not isinstance(i, bool) and i in (0, 1, 2, 3),),
    "__nwOrgInjectChakra": (),
    "__nwFortify": (_u32, _u32),  # nwFortify(uid hi, uid lo): the free press only (empty options)
    "__nwPunchHole": (_u32, _u32),  # Socket Jade + silver drill (SmithyWindowPunch: zero gold)
    # nwEnterStage(city, story stage): CS_Enter_Hurdle as a card click sends it; fights.py only
    # calls it for cleared replays whose city the server confirmed on a click entry
    "__nwEnterStage": (lambda c: 15100000 <= c < 15200000, lambda st: 15110000 <= st < 15200000),
    # nwDailyFinish(task): the free Finish (op 3) only; dailytask.py calls it for the server's
    # current task when its progress has reached the need
    "__nwDailyFinish": (lambda t: 16300000 <= t < 16400000,),
    "__nwDailyAccept": (lambda t: 16300000 <= t < 16400000,),    # Accept (op 1)
    "__nwDailyAbandon": (lambda t: 16300000 <= t < 16400000,),   # Give Up (op 2, free)
    "__nwOnlineClaim": (),      # the Online Pack chest's own claim, sent only when the server's timer says ready
    # nwEnlist(type, hero): the Name Hall confirm's OK, Recruit (0) or Upgrade (1) of a base ninja in
    # ninjagoals.GOALS; namehall.py sends it only when the bag alone covers the cost (never gold)
    "__nwEnlist": (lambda t: t in (0, 1), lambda h: h in _name_hall()),
    # Guild Vault: its listing (read-only, what the Vault tab sends) and nwVaultTake(uid0, uid1, template,
    # qty): one Vault stack to this character only (the member id is the client's own); guildvault.py
    # passes stacks the server listed, in full, while Pajeet is the guild's only member
    "__nwVaultLoad": (),
    "__nwVaultTake": (_u32, _u32, lambda t: 14000000 <= t < 15000000, lambda q: 1 <= q <= 99999),
    # Guild Camp upgrade (Assets only, buildings 1 Main / 2 Defense / 4 Conquest; type 3 has no upgrade)
    "__nwOrgUpgrade": (lambda t: t in (1, 2, 4),),
    "__nwOrgTech": (lambda t: t in (1, 2, 3, 4, 5),),
    # Perform_CS_MountEquipment(sender, hero, uid0, uid1): sender is unused (always null); swpn.py
    # only passes a formation hero and a bag S.Wpn the server listed, of quality <= the hero's
    "__nwMount": (lambda x: x is None, lambda h: 11100000 <= h < 11700000, _u32, _u32),
    # the Ninjas window's unequip-all for one ninja (every piece to the bag): before a Name Hall advance
    "__nwUnloadAll": (lambda h: 11100000 <= h < 11700000,),
    # Cumulative Check-In + Wave L Login Points + Wave M zero-UI sign-in & pack
    "__nwSignNewInfo": (),
    "__nwSignNewGet": (lambda i: isinstance(i, int) and not isinstance(i, bool) and 10000001 <= i <= 10001000,),
    "__nwSignExchange": (lambda i: isinstance(i, int) and not isinstance(i, bool) and i in (
        11101002, 11101004, 11101005, 11101006, 11101007, 11101008),),
    "__nwSignToday": (),
    "__nwSignPack": (),
    # Wave L: Eight Gates (Gentle=1 & Stop=1 hardcoded in AS3)
    "__nwEightGatesInfo": (),
    "__nwEightGatesGuide": (),
    "__nwEightGatesStop": (),
    "__nwEightGatesOpen": (lambda m: isinstance(m, int) and not isinstance(m, bool) and 20000001 <= m <= 20000008,),
    # Wave L: Accessories enhance (mode=2 gem/spar hardcoded in AS3)
    "__nwAccessoryEnhance": (_u32, _u32),
    # Wave L: 1-click free rewards & registrations
    "__nwWorldMatchReward": (),
    "__nwKingWarApply": (),
    "__nwEliteApply": (),
    # Daily Benefit free retrieve all (int32(1) hardcoded in AS3) + Wave M zero-UI boxes 1 & 2
    "__nwDailyRetrieveFree": (),
    "__nwDailyWelfareClaim": (lambda b: isinstance(b, int) and not isinstance(b, bool) and b in (1, 2),),
    # Wave M: claims, hokage, transform, ninjastars, bagclock, masterslave, ramen, friends, guildcamp, codes
    "__nwConsumeVipDaily": (),
    "__nwArenaReward": (),
    "__nwHokageLoad": (),
    "__nwHokageTasks": (lambda g: isinstance(g, int) and not isinstance(g, bool) and 1001 <= g <= 1020,),
    "__nwHokageClaim": (lambda tid: isinstance(tid, int) and not isinstance(tid, bool) and 1 <= tid <= 999999,),
    "__nwCopyList": (),
    "__nwCopyCounters": (),
    "__nwCopyHero": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 99999999,),
    "__nwNinjaStarSouls": (),
    "__nwNinjaStarList": (),
    "__nwNinjaStarUp": (lambda h: isinstance(h, int) and not isinstance(h, bool) and 11100000 <= h < 11700000,
                        lambda s: isinstance(s, int) and not isinstance(s, bool) and 82000001 <= s <= 82999999),
    "__nwBagOnlineInfo": (),
    "__nwBagOnlineExtend": (),
    "__nwSlaveInfo": (),
    "__nwSlaveCatchList": (),
    "__nwSlaveExtract": (_u32, _u32),
    "__nwSlaveInteract": (_u32, _u32),
    "__nwRamenInfo": (),
    "__nwRamenCountReq": (),
    "__nwRamenSendSelf": (),
    "__nwRamenReceive": (),
    "__nwRamenMakeFree": (),
    "__nwFriendShareInfo": (),
    "__nwFriendSendAll": (),
    "__nwFriendClaimAll": (),
    "__nwOrgInfo": (),
    "__nwOrgCampInfo": (),
    "__nwOrgDonateSilver": (lambda k: isinstance(k, int) and not isinstance(k, bool) and 1 <= k <= 50000,),
    "__nwDiscordCDK": (lambda c: isinstance(c, str) and 1 <= len(c) <= 24 and c.isascii() and c.isalnum(),),
    # Wave M+T.2: Be Quick (event 36 free CurPrice==0 boxes), Happy Scratch (event 28), Ten-Tail
    "__nwActivityBInfo": (),
    "__nwActivityBClaim": (lambda i: isinstance(i, int) and not isinstance(i, bool) and 1 <= i <= 30,),
    "__nwGuaGuaLeInfo": (),
    "__nwGuaGuaLeFreePoint": (),
    "__nwGuaGuaLeScratch0": (),
    "__nwTenTailInfo": (),
    "__nwTenTailClaim": (lambda i: isinstance(i, int) and not isinstance(i, bool) and 0 <= i <= 50,),
    # Wave T.2: Jinchuriki Battle zero-UI map/occupy/finish
    "__nwSummonField": (lambda p: isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 200,),
    "__nwSummonOccupy": (
        lambda f: isinstance(f, int) and not isinstance(f, bool) and 1 <= f <= 999,
        lambda s: isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 9,
        lambda o: isinstance(o, int) and not isinstance(o, bool) and o in (1, 2, 3),
    ),
    "__nwSummonFinish": (),
    # Wave T.2+T.3: Blood Limit (act=33, strict F2P: NEVER CallHero_Req or [0,0,0,0,0] one-key devour)
    "__nwBloodLoad": (),
    "__nwBloodRoll": (lambda i: isinstance(i, int) and not isinstance(i, bool) and 0 <= i <= 4,),
    "__nwBloodPick": (_u32, _u32),
    "__nwBloodSell": (_u32, _u32),
    "__nwBloodEquip": (_u32, lambda s: isinstance(s, int) and not isinstance(s, bool) and 0 <= s <= 7, _u32, _u32),
    "__nwBloodDevour": (_u32, _u32, _u32, _u32, _u32),
    "__nwBloodExchange": (lambda x: isinstance(x, int) and not isinstance(x, bool) and 11101001 <= x <= 11121001,),
    # Wave T.2+T.3: Epic Equip (act=34, strict F2P: NEVER ResetCampaign_Req)
    "__nwEpicInfo": (),
    "__nwEpicChallenge": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 100001 <= s <= 120015,),
    "__nwEpicAutoFight": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 10001 <= c <= 10003,),
    "__nwEpicExchange": (lambda x: isinstance(x, int) and not isinstance(x, bool) and 100001 <= x <= 100008,),
    "__nwEpicMake": (lambda t: isinstance(t, int) and not isinstance(t, bool) and 14230001 <= t <= 14230008,),
    "__nwEpicGodCast": (_u32, _u32),
    # Wave T.2+T.3: Transmigration Accessory (act=37, strict F2P: NEVER ResetCampaign_Req)
    "__nwRIAccInfo": (),
    "__nwRIAccChallenge": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 100001 <= s <= 100008,),
    "__nwRIAccAutoFight": (lambda c: isinstance(c, int) and not isinstance(c, bool) and c == 10001,),
    "__nwRIAccMake": (lambda t: isinstance(t, int) and not isinstance(t, bool) and 99000001 <= t <= 99000008,),
    "__nwRIAccLevelup": (_u32, _u32),
    "__nwRIAccUpgrade": (_u32, _u32),
    # Wave T.3: Chakra Nature / Five Elements (act=50, NEVER elementId==0 400-gold reset!)
    "__nwWuxingInfo": (),
    "__nwWuxingAddPoint": (lambda h: isinstance(h, int) and not isinstance(h, bool) and 11000000 <= h < 12000000,
                           lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 50),
    "__nwWuxingLevelup": (lambda e: isinstance(e, int) and not isinstance(e, bool) and 1 <= e <= 5,
                          lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 100),
    "__nwWuxingActive": (lambda h: isinstance(h, int) and not isinstance(h, bool) and 11000000 <= h < 12000000,
                         lambda e: isinstance(e, int) and not isinstance(e, bool) and 1 <= e <= 5),
    "__nwBattleActive": (),
    # Wave T.2: Undertown / Dungeons (act=40, strict F2P: NEVER Reset/Buy)
    "__nwDungeonInfo": (),
    "__nwDungeonFight": (),
    "__nwDungeonAutoFight": (),
    "__nwDungeonCleanEnd": (),
    "__nwDungeonClean": (),
    "__nwDungeonDrop": (),
    "__nwDungeonPracticeInfo": (),
    "__nwDungeonPracticeAward": (lambda t: isinstance(t, int) and not isinstance(t, bool) and 1 <= t <= 2147483647,),
    "__nwDungeonOccupy": (lambda p: isinstance(p, int) and not isinstance(p, bool) and 30100001 <= p <= 30100010,),
    # Wave T.2: Alien Invasion / Plane (act=46, zero gold packets)
    "__nwPlaneLoad": (),
    "__nwPlaneFight": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 99999999,),
    "__nwPlaneAllClean": (),
    "__nwPlaneExchange": (lambda s: isinstance(s, int) and not isinstance(s, bool) and s in (
        21810005, 21811005, 21812005, 21813005, 21814005, 21815005, 21816005, 21817005, 21818005, 21819005),),
    # Wave T.2: Taboo (act=35, strict F2P: NEVER Add_Tms / Use_Succe)
    "__nwTabooBagInfo": (),
    "__nwTabooLearnInfo": (),
    "__nwTabooTowerInfo": (),
    "__nwTabooFight": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 99999999,),
    "__nwTabooAuto": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 99999999,),
    "__nwTabooAward": (lambda s: isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 99999999,),
    "__nwTabooSynth": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 99999999,),
    "__nwTabooLearn": (lambda h: isinstance(h, int) and not isinstance(h, bool) and 11000000 <= h < 12000000,
                       lambda s: isinstance(s, int) and not isinstance(s, bool) and s >= 1),
    "__nwLotteryInfo": (),
    "__nwLotteryFree": (lambda k: isinstance(k, int) and not isinstance(k, bool) and k in (1, 2),),
    # Micro-Client daily online gift (100% UI-null-safe; zero gold path)
    "__nwMicroOnlineInfo": (),
    "__nwMicroOnlineClaim": (),
    # Mail receive & read-one (no window needed)
    "__nwMailReceive": (_u32, _u32),
    "__nwMailRead": (_u32, _u32),
    "__nwOpenShop": (lambda x: x is None, lambda x: x is None),   # the exchange shop; no purchase
    "__nwShopBuy": (lambda i: i in (14500041, 14300434, 14300442, 14300443, 14300450, 14300451),),   # Crimson Accessories Pack (18 shards); Super Potency Pill x10 (70 Sept/Nov/Dec Collections); 2 Sept -> 1 Nov; 2 Nov -> 1 Dec: no currency in any
    "__nwOrangeFree": (),       # Weapon Guide: the free box's Get, only while the event's free draws > 0
    "__nwOrangeFreeTimes": (),  # Weapon Guide: free draws left (-1 = no event data yet); read-only
    # Five Kages: 1 attack (free path only), 2 kill box, 3 Kage Shop item; index 0-49. Read-only info.
    "__nwKage": (lambda op: op in (1, 2, 3), lambda i: 0 <= i < 50),
    "__nwKageInfo": (),
    # nwSWpnEnhance(uid0, uid1): Enhance type 0 only; swpn.py checks the copies cover the step
    "__nwSWpnEnhance": (_u32, _u32),
    # nwSellItem(uid0, uid1, qty): one main-bag stack through the client's own sell (silver only);
    # bagspace.py picks the stacks from server data and its keep rules
    "__nwSellItem": (_u32, _u32, lambda q: 1 <= q <= 9999),
    # nwDepotToBag(uid0, uid1): one Temp Vault stack into the bag, as a click on its slot
    "__nwDepotToBag": (_u32, _u32),
    # nwRamenSend(uid0, uid1): the Ramen Shop friend panel's Send to one friend; ramen.py passes only
    # the uids the server listed in SC_Ramen_QueryInfoRet friends
    "__nwRamenSend": (_u32, _u32),
    # nwWorldMatchBuy(template, qty): the Global Arena shop for Arena Tokens; the Super Potency Pill
    # (1 token) only (docs/shops.md: the other rows are traps or Keshav's call)
    "__nwWorldMatchBuy": (lambda t: t == 14107022, lambda q: 1 <= q <= 999),
    # nwEnchant(uid hi, uid lo): one Enchant press on a fielded piece; enchant.py checks the spar first
    "__nwEnchant": (_u32, _u32),
    # Friends: the recommend list (read-only request) and adding one recommended player
    # Ninja Gacha (docs/gacha.md): read-only info; a standard-tab draw of 1 or 10 (gacha.py checks the
    # main bag holds that many Common recruit scrolls); Activate / Ascend of a card the server lists
    # as ready; a normal-track milestone gift; the shop's Common recruit scroll for shop points only
    "__nwRecruitInfo": (),
    "__nwRecruitDraw": (lambda c: c in (1, 10),),
    "__nwRecruitActivate": (lambda h: 11000000 <= h < 12000000,),
    "__nwRecruitUpStar": (lambda h: 11000000 <= h < 12000000,),
    "__nwRecruitGift": (lambda g: 20000001 <= g <= 20000010,),
    "__nwRecruitBuy": (lambda t: t == 14111471, lambda q: 1 <= q <= 99),
    # Tournament Ninja Badge shop: Jinchuriki Practice Pills only (shops-plan: the steady buy); its
    # read-only balance request. Jinchuriki Battle Mall: Colorful Spar, then Jade of Sage (Keshav 10-25)
    # (this shop's buy names its PvpMall row, not the item: 11101006 = Jinchuriki Practice Pill)
    "__nwTopTeamBuy": (lambda row: row == 11101006, lambda q: 1 <= q <= 999),
    "__nwTopTeamPoints": (),
    "__nwSummonBuy": (lambda t: t in (14107010, 14107119), lambda q: 1 <= q <= 999),
    # Jinchuriki Awakening: bag (read-only), synth (op 0, skills), or decompose (op 1, q2 Basic only; paired check below)
    "__nwAwakenBag": (),
    "__nwAwakenSynth": (lambda op: op in (0, 1), lambda i: isinstance(i, int) and not isinstance(i, bool),
                        lambda c: 1 <= c <= 99, lambda g: g == 0),
    # nwAwakenEquip(hero, skill, off): the Awaken panel's own click, equip (0) or take off (1);
    # awaken.py passes formation ninjas only, and skills the awaken bag or that ninja's slot holds
    "__nwAwakenEquip": (lambda h: 11100000 <= h < 11700000, lambda i: 20001001 <= i <= 20002612,
                        lambda f: f in (0, 1)),
    "__nwAwakenSkills": (),     # the slot table (read-only, what the login asks for)
    # Jades: nwJadeOn(hero, jade0, jade1, gear0, gear1) / nwJadeOff(hero, gear0, gear1, hole), the Jade
    # window's own clicks; jades.py passes a fielded ninja, a piece it wears and a bag jade stack /
    # the index of that jade in the piece, all from the tap
    "__nwJadeOn": (lambda h: 11100000 <= h < 11700000, _u32, _u32, _u32, _u32),
    "__nwJadeOff": (lambda h: 11100000 <= h < 11700000, _u32, _u32, lambda k: 0 <= k < 8),
    # Senjutsu: type 1 (Silver, count=1 only) or type 4 (Fairy, checked by myoboku); enforced in _pair_ok
    "__nwMagicPractice": (lambda o: o is None, lambda i: isinstance(i, int) and not isinstance(i, bool) and 0 <= i <= 2,
                          lambda t: isinstance(t, int) and not isinstance(t, bool) and t in (1, 4),
                          lambda n: isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 999),
    "__nwRankUp": (),
    "__nwReceiveSalary": (),
    "__nwClearSalaryFlag": (),
    # quest accept (0) / hand-in (1), never abandon (2); quests.py passes only a quest the server
    # lists as available (accept) or completable (hand-in), and it must be in the quest table
    "__nwQuestAction": (lambda a: a in (0, 1), lambda q: isinstance(q, int) and statehook.task(q) is not None),
    # jade Synth, one stack only: (0, uid0, uid1, count, 0); 100 (One-Key) can't pass
    "__nwJadeCombine": (lambda m: m == 0, _u32, _u32, lambda n: 1 <= n <= 500, lambda z: z == 0),
    "__nwFriendRecommend": (),
    "__nwFriendAdd": (_u32, _u32),
    # the Friend window's Add-by-name for a player on the server's own lists (Battle Points ranking,
    # arena board): friends.py adds them for Vitality gifts (Keshav 12-03 "yes, build it")
    # Christmas Match (statehook __nwXmas): activity 2, op 5 exchange / 6 accept / 7 finish, never 1
    # (a heart open the server charges gold for without free opens); a = task id or shop position
    "__nwXmas": (lambda a: a == 2, lambda op: op in (5, 6, 7), lambda x: isinstance(x, int) and 1 <= x <= 60,
                 lambda z: z == 0),
    "__nwFriendAddByName": (lambda n: isinstance(n, str) and 0 < len(n) <= 32 and n in statehook.server_players(),),
    # nwMakeEquip(template): one Make Equip craft of a normal (non-epic) recipe; makeequip.py sends it
    # only with every material in the main bag in full (a shortfall is filled with gold)
    "__nwMakeEquip": (lambda t: isinstance(t, int) and str(t) in _recipes(),),
    # nwInherit(old uid0, uid1, new uid0, uid1, jades 0/1): the free Smithy Inherit
    "__nwInherit": (_u32, _u32, _u32, _u32, lambda j: j in (0, 1)),
    # nwUseItem(uid0, uid1, qty): the bag's Use on one Item-tab stack; useitems.py picks only silver /
    # coupon cards (USE_TEMPLATES there) from the server's bag
    "__nwUseItem": (_u32, _u32, lambda q: 1 <= q <= 999),
    # Wave U.1: NewMall Tab 6 zero-UI info, free-only refresh (0 or 1), & curated currency=3 coupon snipes ONLY
    # NEVER currency=2 Gold-only rows or overpriced Tab 1 proofs (180/ea)!
    "__nwMallInfo": (),
    "__nwMallFreeRefresh": (lambda n: isinstance(n, int) and not isinstance(n, bool) and n in (0, 1),),
    "__nwMallBuy": (lambda r: isinstance(r, int) and not isinstance(r, bool) and r in (
        11101198, 11101199, 11101148, 11101149, 11101063, 11101129, 11101164),
        lambda n: isinstance(n, int) and not isinstance(n, bool) and n == 1),
    # NWW shop: Colorful Spar / Super Potency Pill (2 pts), or 1x Badge Box (Low Rank, 14111342, 60 pts)
    "__nwKingWarBuy": (lambda t: t in (14107010, 14107022, 14111342), lambda n: 1 <= n <= 500),
    # Proof Redeem, upward steps only: Primary -> Mid, Mid -> Advanced, Advanced -> Epic
    "__nwProofChange": (lambda f: f in (14107059, 14107060, 14107061),
                        lambda t: t in (14107060, 14107061, 14107062)),
    # a pick-one box with the client's own option string: exactly {"k":"k"} for one option k
    "__nwUsePick": (_u32, _u32, lambda q: 1 <= q <= 999,
                    lambda o: isinstance(o, str) and len(o) == 9 and o[2] == o[6] and o[2].isdigit()
                    and o == '{"%s":"%s"}' % (o[2], o[2])),
    # nwUseExp(template, qty, hero): ninja EXP scrolls (Large / Epic: not the main character) and the
    # main character's Rare EXP Book, as the Team window uses them
    "__nwUseExp": (lambda t: t in _EXP_ITEMS, lambda q: 1 <= q <= 99,
                   lambda h: 11100000 <= h < 11700000),
    # Wave V.2: Titles, Ninja Clash (Palace), Lost Mystery & Sacred Artifacts (MAZE), Ultimate Challenge,
    # Global Arena Streak, Awaken Auto-Decompose (Basic=1), Eight Gates Blast Award, Undertown Ranking,
    # S.Wpn Fragment Combine, and Lost Tower direct (1RI Land of Hermits)
    "__nwTitleLoad": (),
    "__nwTitleEquip": (lambda tid: isinstance(tid, int) and not isinstance(tid, bool) and 10000 <= tid <= 99999,),
    "__nwPalaceEnter": (),
    "__nwPalaceRecord": (),
    "__nwPalaceFighters": (),
    "__nwPalaceFight": (lambda rk: isinstance(rk, int) and not isinstance(rk, bool) and 1 <= rk <= 50,),
    "__nwMazeInfo": (),
    "__nwMazeStart": (),
    "__nwMazeMove": (lambda x: isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 11,
                     lambda y: isinstance(y, int) and not isinstance(y, bool) and 0 <= y <= 11),
    "__nwMazeMoved": (),
    "__nwMazeEvents": (),
    "__nwMazeDeal": (lambda op: isinstance(op, int) and not isinstance(op, bool) and op in (2, 100),),
    "__nwMazeAnswer": (lambda ch: isinstance(ch, int) and not isinstance(ch, bool) and ch in (1, 2, 3),),
    "__nwMazeOver": (),
    "__nwMazeClose": (),
    "__nwMazeForge": (_u32, _u32, _u32),
    "__nwMazeLevelUp": (_u32, _u32, _u32),
    "__nwChallengeInfo": (),
    "__nwChallengeFight": (),
    "__nwChallengeDaily": (lambda rid: isinstance(rid, int) and not isinstance(rid, bool) and 40000001 <= rid <= 40000020,),
    "__nwStreakInfo": (),
    "__nwStreakClaim": (lambda sid: isinstance(sid, int) and not isinstance(sid, bool) and 1 <= sid <= 999999,),
    "__nwAwakenAutoDecompose": (),
    "__nwEightBlastAward": (),
    "__nwDungeonRankList": (lambda st: isinstance(st, int) and not isinstance(st, bool) and 10100001 <= st <= 10100100,),
    "__nwDungeonRankAward": (lambda st: isinstance(st, int) and not isinstance(st, bool) and 10100001 <= st <= 10100100,),
    "__nwSWpnCombine": (lambda c: isinstance(c, int) and not isinstance(c, bool) and 1 <= c <= 99,),
    "__nwTowerLoad": (),
    "__nwTowerChallenge": (lambda idx: isinstance(idx, int) and not isinstance(idx, bool) and 1 <= idx <= 9,),
}


_AWAKEN_Q2_CACHE = None


def _awaken_q2_ids():
    global _AWAKEN_Q2_CACHE
    if _AWAKEN_Q2_CACHE is None:
        import json, os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "awaken_skills.json")
        d = json.load(open(p, encoding="utf-8"))
        s = {int(k) for k, v in d.get("skills", {}).items() if v.get("quality") == 2}
        pc = {int(k) for k, v in d.get("pieces", {}).items() if v.get("quality") == 2}
        _AWAKEN_Q2_CACHE = s | pc
    return _AWAKEN_Q2_CACHE


def _pair_ok(name, args):
    if name == "__nwProofChange":
        return (args[0], args[1]) in ((14107059, 14107060), (14107060, 14107061), (14107061, 14107062))
    if name == "__nwKingWarBuy":
        return (args[0] == 14111342 and args[1] == 1) or (args[0] in (14107010, 14107022) and 1 <= args[1] <= 500)
    if name == "__nwWingAct":
        return (args[0], args[1]) in ((1, 0), (2, 0), (7, 10001), (8, 10001))
    if name == "__nwAwakenSynth":
        op, item_id = args[0], args[1]
        if op == 0:
            return 20001001 <= item_id <= 20002612
        if op == 1:
            return item_id in _awaken_q2_ids()
        return False
    if name == "__nwBeastDevour":
        return (args[0], args[1]) != (args[2], args[3])
    if name == "__nwBloodDevour":
        return ((args[1], args[2]) != (0, 0) and (args[3], args[4]) != (0, 0)
                and (args[1], args[2]) != (args[3], args[4]))
    if name == "__nwMagicPractice":
        return (args[2] == 1 and args[3] == 1) or (args[2] == 4 and 1 <= args[3] <= 999)
    return True


def _name_hall():
    import ninjagoals
    return {g["hero"] for g in ninjagoals.GOALS}


# EXP scrolls (ninjas) and books (main character) from TArticle minor 90 / 91 (modules/useitems.py)
_EXP_ITEMS = {14100001, 14100002, 14100003, 14100004, 14100005, 14107124, 14111470, 14126314,
              14104001, 14101108, 14101109, 14101110, 14101111, 14101112}


def _recipes():
    import json
    import os
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "equip_recipes.json"),
              encoding="utf-8") as f:
        return json.load(f)["recipes"]

_FIND = ("var es=document.querySelectorAll('object,embed'),f=null;"
         "for(var i=0;i<es.length;i++){if(typeof es[i].%s=='function'){f=es[i];break}}")


def _js(v):
    if v is None:
        return "null"
    if isinstance(v, str):                      # only after ALLOWED's exact-form check (the pick string)
        import json
        return json.dumps(v)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"direct: only integer and checked string arguments are passed, not {v!r}")
    return str(v)


_AVAIL_CACHE = {"key": None, "names": set(), "ts": 0.0}
_AVAIL_LOCK = __import__("threading").Lock()


def _batch_available(tap):
    import json
    names_js = json.dumps(sorted(ALLOWED))
    expr = (
        "(function(){var es=document.querySelectorAll('object,embed'),ns=" + names_js + ",out=[];"
        "for(var j=0;j<ns.length;j++){var n=ns[j];"
        "for(var i=0;i<es.length;i++){if(typeof es[i][n]=='function'){out.push(n);break}}}"
        "return out})()"
    )
    res = tap.eval(expr)
    if isinstance(res, list):
        return (id(tap), tap.ctx), set(res)
    return None, None


def invalidate_cache():
    with _AVAIL_LOCK:
        _AVAIL_CACHE["key"] = None
        _AVAIL_CACHE["names"] = set()
        _AVAIL_CACHE["ts"] = 0.0


def available(name):
    import websocket
    tap = statehook._get_tap()
    if tap is None or name not in ALLOWED:
        return False
    now = time.monotonic()
    with _AVAIL_LOCK:
        key = _AVAIL_CACHE["key"]
        if key is not None and key == (id(tap), tap.ctx) and (now - _AVAIL_CACHE["ts"] < 60.0):
            if name in _AVAIL_CACHE["names"]:
                return True
            if now - _AVAIL_CACHE["ts"] < 15.0:
                return False
    try:
        new_key, found = _batch_available(tap)
        if new_key is not None:
            with _AVAIL_LOCK:
                _AVAIL_CACHE["key"] = new_key
                _AVAIL_CACHE["names"] = found
                _AVAIL_CACHE["ts"] = now
            return name in found
    except (TimeoutError, OSError, websocket.WebSocketException):
        return False
    except Exception:
        pass
    try:
        return bool(tap.eval("(function(){" + _FIND % name + "return !!f})()"))
    except (TimeoutError, OSError, websocket.WebSocketException):
        return False


def ok(rc):
    """True when direct.call() succeeded (0 for int-returning helpers, True for void senders)."""
    return rc is True or (type(rc) is int and rc == 0)


def call(name, *args):
    """Call allowed callback `name` with `args`: its return value (True for a void sender), or None
    when this game load lacks it or the tap is down (use the click flow). Raises ValueError for
    anything not allowed."""
    checks = ALLOWED.get(name)
    if checks is None:
        raise ValueError(f"direct: {name} isn't an allowed sender")
    if len(args) != len(checks) or not all(ok(a) for ok, a in zip(checks, args)) or not _pair_ok(name, args):
        raise ValueError(f"direct: {name}{args} fails its argument checks")
    tap = statehook._get_tap()
    if tap is None:
        return None
    js = "(function(){" + _FIND % name + "if(!f)return null;var r=f.%s(%s);return r===undefined||r===null?true:r})()" % (
        name, ",".join(_js(a) for a in args))
    return tap.eval(js)


def call_and_wait(name, args, reply, timeout=5.0):
    """call() then wait for `reply`; (decoded reply or None, seconds), or None when not callable."""
    t = time.time()
    if call(name, *args) is None:
        return None
    return statehook.wait_for(reply, t, timeout=timeout), time.time() - t
