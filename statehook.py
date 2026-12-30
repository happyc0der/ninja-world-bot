"""Read the game's state as data: a read-only tap on every message the server sends.

The game (TApplication.swf) talks to its server over a Flash socket, which DevTools
can't see. Every server message ends up in one loop, TApplication.Process_Network:

    while (transceiver.ReceivedPacketCount > 0) {
        packet = transceiver.PacketReceive();      // id + decrypted payload
        FProcessorGameRoot.PacketProcess(packet);  // handlers decode it into game objects
    }

patch() adds, between those two lines (Keshav allowed client-side changes, 2026-10-20):

    try { if (ExternalInterface.available) {
        pos = packet.Data.position;
        ExternalInterface.call(JS_TAP, packet.Identifier, TBase64.encodeByteArray(packet.Data));
    } } catch (e) {}
    packet.Data.position = pos;   // after the call or an error: the handler reads from the start

JS_TAP stores each message in the game frame (window.__nwq, newest 15-20k kept; and
window.__nwlast[id] = the latest of each kind). Nothing is sent, changed or blocked:
outgoing messages are untouched. fpsboost.py applies it when STATE_HOOK is on.

  uv run python statehook.py check SWF       patch offline, re-parse, verify, show the patched loop
  uv run python statehook.py ids SWF         write data/packet_ids.json (id -> name) and
                                             data/packet_handlers.json (name -> decoding methods)
  uv run python statehook.py items [URL|FILE]  write data/items.json (item id -> name, quality, price...)
                                             from the game's item database (default ITEMS_URL)
  uv run python statehook.py dailytasks [URL|FILE]  write data/daily_tasks.json (quest id -> name, need,
                                             points, counted event) from the same database
  uv run python statehook.py errors [URL|FILE]   write data/error_codes.json (server error code -> text)
  uv run python statehook.py tasks [URL|FILE]    write data/tasks.json (main/side quest id -> name, stage,
                                             clears needed, level, previous quest, rewards; TTask)
  uv run python statehook.py quests          live: accepted / completable / available quests (quests())
  uv run python statehook.py watch [SECS]    live: print messages as they arrive (needs the hooked client)
"""
import base64
import json
import os
import struct
import sys
import threading
import time

import abcfile

GAME_HOST = "narutous.plaync100.net"
IDS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "packet_ids.json")
HANDLERS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "packet_handlers.json")

# Runs in the game frame for every message: queue it, remember the latest of each id, and pass
# it to a DevTools binding named __nwPush if one is installed. No quotes, <, > or & on purpose
# (ExternalInterface puts this text into the page's JavaScript as is).
JS_TAP = ("function(i,d){try{var w=window,q=w.__nwq||(w.__nwq=[]),n=w.__nwn=(w.__nwn||0)+1,t=Date.now();"
          "q.push([n,t,i,d]);if(q.length>=8000)q.splice(0,2000);"
          "(w.__nwlast||(w.__nwlast={}))[i]=[n,t,d];if(w.__nwPush)w.__nwPush([n,t,i,d].join())}catch(e){}}")
JS_RING = "function(p,t,s){try{var r=window.__nwr||(window.__nwr={});r[p*10000+t]=s?1:0}catch(e){}}"


def patch(data):
    """TApplication.swf bytes -> the same SWF (uncompressed) with the tap in Process_Network.
    Raises ValueError if the code doesn't look as expected (e.g. after a game update)."""
    abc = abcfile.read_swf(data)
    if JS_TAP in abc.strings:
        raise ValueError("already patched")
    body = abc.body_of[abc.find_method("TApplication", "Process_Network")]
    ins = list(abcfile.decode(body["code"]))
    # callproperty PacketReceive 0; coerce TPacket; setlocal <packet>  -> insert after the setlocal
    for k, (off, op, name, args, nxt) in enumerate(ins):
        if name == "callproperty" and abc.short(args[0]) == "PacketReceive":
            coerce, store = ins[k + 1], ins[k + 2]
            if coerce[2] != "coerce" or not store[2].startswith("setlocal"):
                raise ValueError("Process_Network: unexpected code after PacketReceive")
            packet = store[3][0] if store[2] == "setlocal" else int(store[2][-1])
            at = store[4]
            break
    else:
        raise ValueError("Process_Network: PacketReceive not found")
    ei = abc.qname("flash.external", "ExternalInterface")
    data_, pos = abc.qname("", "Data"), abc.qname("", "position")
    saved = body["locals"]  # a new local for Data.position
    body["locals"] += 1
    code, lab = abcfile.assemble([
        ("pushbyte", 0), ("setlocal", saved),
        ("@try",),
        ("getlex", ei), ("getproperty", abc.qname("", "available")), ("iffalse", "@end"),
        ("getlocal", packet), ("getproperty", data_), ("getproperty", pos), ("setlocal", saved),
        ("getlex", ei), ("pushstring", abc.string(JS_TAP)),
        ("getlocal", packet), ("getproperty", abc.qname("", "Identifier")),
        ("getlex", abc.qname("Foundation.Crypto", "TBase64")),
        ("getlocal", packet), ("getproperty", data_),
        ("callproperty", abc.qname("", "encodeByteArray"), 1),
        ("callpropvoid", abc.qname("", "call"), 3),
        ("@tryend",),
        ("jump", "@restore"),
        ("@catch",),  # any error: drop it, put `this` back on the scope stack
        ("pop",), ("getlocal_0",), ("pushscope",),
        ("@restore",),
        ("getlocal", packet), ("getproperty", data_), ("getlocal", saved), ("setproperty", pos),
        ("@end",),
    ])
    abcfile.insert_code(body, at, code, exceptions=[[lab["@try"], lab["@tryend"], lab["@catch"], 0, 0]])
    body["max_stack"] = max(body["max_stack"], 5)
    errs = abcfile.check_body(abc, body)
    if errs:
        raise ValueError(f"patched Process_Network fails the check: {errs[:3]}")
    if SENDERS_ON:
        _patch_senders(abc)
    return abcfile.write_swf(data, abc)


# Direct sends (Keshav 2026-10-22/23, Manual permission mode: first "send a harmless packet like
# opening a menu ... the free chakra practice menu ... send it as a packet instead", then "optimize
# the whole bot module for speed with these new clicks"). The page can call only the client's own
# sender METHODS listed here, each registered as an ExternalInterface callback (bound to its
# processor) at the top of that processor's PacketRegisterRoutines, which TProcessorGame's
# constructor runs at login. No generic "send bytes" exists; direct.py checks every argument.
#   __nwDipInfo() = TProcessorBigDipper.PerformPacket_CS_BigDipperStartsInfoReq: the empty
#                   CS_BigDipper_StartsInfoReq the Chakra Practice window sends when it opens;
#   __nwDipOne()  = TProcessorBigDipper.UpgradeOneTime: CS_BigDipper_UpgradeStartInfoReq with the
#                   type byte UPGRADE_REQ_ONE_TIME (1), what Go sends; never the x50 (50).
# Test 10-22 23:46 (experiments/direct_send.py): info answered in 0.11-0.14 s; one practice in 0.26 s
# (opening the window by clicks took 3.9 s): result 1 "Try harder next time! You get 14000 Silver
# returned!", silver -6,000 net (paid practices escalate: the next showed 40,000), gold unchanged,
# and the client showed the result as after a Go.
SENDERS_ON = True
SENDERS = {   # processor class -> [(callback name, its method)]
    "TProcessorBigDipper": [("__nwDipInfo", "PerformPacket_CS_BigDipperStartsInfoReq"), ("__nwDipOne", "nwDipOne")],
    # Fortify (docs/speed-fortify.md): the read-only cooldown query the window sends when it opens,
    # and nwFortify (added below), the free press only.
    "TProcessorSmithy": [("__nwSmithyCD", "PerformPacket_CS_StrengthenColdTime"), ("__nwFortify", "nwFortify"),
                         ("__nwFortifyBag", "nwFortifyBag"),
                         # Make Equip (docs/makeequip.md): nwMakeEquip / nwInherit (added below)
                         ("__nwMakeEquip", "nwMakeEquip"), ("__nwInherit", "nwInherit"),
                         ("__nwPunchHole", "PerformPacket_CS_Punch"),
                         # Enchant (docs/enchant.md): nwEnchant (added below)
                         ("__nwEnchant", "nwEnchant")],
    # Story replays (docs/speed-fights.md): nwEnterStage (added below) enters a stage from town with
    # the 8 bytes a card click sends; the walk, Confirm, card and return stay vision clicks.
    # S.Ability: nwStarPoint (added below), what a click on the glowing point sends
    "TProcessorGeneralStar": [("__nwStarPoint", "nwStarPoint")],
    "TProcessorLobby": [("__nwEnterStage", "nwEnterStage"),
                        # Flash memory counters and a garbage-collection nudge (added below; read-only)
                        ("__nwMem", "nwMem"), ("__nwGC", "nwGC"), ("__nwRes", "nwRes"),
                        ("__nwDisp", "nwDisp"),
                        # the exchange shop, opened without its gold Mall window (one-off Crimson pack, 11-04)
                        ("__nwOpenShop", "ProcessorGotoOpenShop"),
                        # hidden windows stop animating (added below; client-side, no packet)
                        ("__nwHoldSet", "nwHoldSet"), ("__nwHoldInfo", "nwHoldInfo"),
                        # dynamic runtime FPS / stage quality scaling (idle throttle, no packet)
                        ("__nwSetFps", "nwSetFps"), ("__nwSetQuality", "nwSetQuality"),
                        # Wave E+F: open SpecialJade / Collections windows cleanly
                        ("__nwOpenSpecialJade", "ProcessorGotoOpenJade"),
                        ("__nwOpenIllustrated", "ProcessorsShortcutsOnActivityIllustrated"),
                        # Wave I: open Ninja Bond window (auto-fetches SC_NinjaRelation_Get_Hero_Ret once loaded)
                        ("__nwOpenNinjaBond", "ProcessorsShortcutsOnActivityNinjaRelation"),
                        # Wave K: open Ninja Talent window (auto-fetches SC_NinjaTalent_Info_Ret once loaded)
                        ("__nwOpenNinjaTalent", "ProcessorsShortcutsOnActivityNinjaTalent"),
                        # Wave N: live highlight rings + DA/TT status (read-only, client-side)
                        ("__nwRings", "nwRings"),
                        # Wave T.3: read-only battle active check (no packet)
                        ("__nwBattleActive", "BattleQueryActive")],
    # Spiritual Beast deploy/refresh/claim/raise/silver-only wash & devour (mode=0/3, selsect=0 hardcoded in AS3)
    "TPressorWindowTongLing": [("__nwBeastLoad", "PacketPerform_CS_TongLingReq"),
                               ("__nwBeastPut", "sendTongLingZhen"),
                               ("__nwBeastTake", "nwBeastTake"),
                               ("__nwBeastClaim", "nwBeastClaim"),
                               ("__nwBeastRaise", "nwBeastRaise"),
                               ("__nwBeastWash", "nwBeastWash"),
                               ("__nwBeastWashConfirm", "nwBeastWashConfirm"),
                               ("__nwBeastDevour", "nwBeastDevour")],
    # Wave I: Tavern F2P Bond recruits (hard allowlist of 0-gold soul-only warrior IDs in AS3)
    # Wave K: Tavern Mora direct silver-only start (mode=0) & free normal throw (0)
    "TProcessorTavern": [("__nwTavernRecruit", "nwTavernRecruit"),
                         ("__nwTavernMoraStart", "nwTavernMoraStart"),
                         ("__nwTavernMoraThrow", "nwTavernMoraThrow")],
    # Wave I: Ninja Bond (hard AS3 1<=soulType<=4, NEVER 5=GoldCoin; UpdateHead null-guarded)
    "TProcessorNinjaRelationship": [("__nwNinjaBondInfo", "nwNinjaBondInfo"),
                                    ("__nwNinjaBondAddExp", "nwNinjaBondAddExp"),
                                    ("__nwCloseNinjaBond", "ProcessorWindowOnClose")],
    # Wave K+L: Ninja Talent (FIsResourcesLoadCompleted guarded; op=1 checks 14111425, upgrade checks 14111424)
    "TProcessorNinjaTalent": [("__nwTalentInfo", "nwTalentInfo"),
                              ("__nwTalentUpgrade", "nwTalentUpgrade"),
                              ("__nwTalentRefresh", "nwTalentRefresh"),
                              ("__nwTalentSet", "nwTalentSet")],
    # Wave I: Reincarnation (main starters 11100001..11100024 only; never Sophistication_Req)
    # Wave K: Potency direct pill feed (hard AS3 pill allowlist 14107017..14107022; F_Last_Hero null-guarded)
    "TProcessorNinJaPractice": [("__nwReincarnate", "nwReincarnate"),
                                ("__nwPotencyAddExp", "nwPotencyAddExp")],
    # Wave I: Badge / Medal enchant & refine (FIsResourcesLoadCompleted + null-guard patched)
    "TProcessorMedal": [("__nwMedalUpgrade", "nwMedalUpgrade"),
                        ("__nwMedalRefine", "nwMedalRefine")],
    # Wave I+T.2: Clan Badge / Emblem (allowlisted 100100001..100100003 & 300100001..300100010; zero-UI)
    "TProcessorEmblem": [("__nwEmblemInfo", "nwEmblemInfo"),
                         ("__nwEmblemUnlock", "nwEmblemUnlock"),
                         ("__nwEmblemSet", "nwEmblemSet"),
                         ("__nwEmblemUpgrade", "nwEmblemUpgrade")],
    # Seek Truth / Truth-Seeker Ball (TSpecialJade)
    "TSpecialJade": [("__nwJadeLoad", "PACKETID_CS_Load_User_Req"),
                     ("__nwJadeLevelUp", "PACKETID_CS_Level_Up_Req"),
                     ("__nwJadeActive", "PACKETID_CS_Active_Req")],
    # Ninja Wings & Firewing Cave (TProcessorWing; only ops 1/2/7/8 allowed)
    "TProcessorWing": [("__nwWingLoad", "PerformPacket_CS_LoadInfoReq"),
                       ("__nwWingAct", "nwWingAct")],
    # Collections (TProcessorIllustrated; nwCollUpgrade hardcodes free type=1)
    "TProcessorIllustrated": [("__nwCollLoad", "PerformPacket_CS_LoadInfoReq"),
                              ("__nwCollUpgrade", "nwCollUpgrade"),
                              ("__nwCollExchange", "nwCollExchange")],
    # Main Ninja Level free normal rewards (GIFTS_NORMAL = 1 only in direct.ALLOWED)
    "TProcessorLeadLevelGifts": [("__nwLeadGiftClaim", "PerformPacket_CS_LeadLevelGifts_Reward"),
                                 ("__nwLeadGiftInfo", "PerformPacket_CS_LeadLevelGifts_Info")],
    # Summoned Beast Gold Soul Refine (item 14100021 pills only; channeling.py caps batch to bag pills)
    # Wave N: silver boost (type=1 hardcoded) & scroll boost (type=2, checks bag 14100017 >= times)
    "TProcessorPet": [("__nwPetTrainSoul", "nwPetTrainSoul"),
                      ("__nwPetTrainSilver", "nwPetTrainSilver"),
                      ("__nwPetTrainScroll", "nwPetTrainScroll")],
    # Daily Task: nwDailyFinish (added below), the free Finish (op 3) of a task; never op 4
    # Wave N: zero-UI info / ladder reward / free-or-card refresh
    "TProcessorDailyQuest": [("__nwDailyFinish", "nwDailyFinish"), ("__nwDailyAccept", "nwDailyAccept"),
                             ("__nwDailyAbandon", "nwDailyAbandon"),
                             ("__nwDailyInfo", "nwDailyInfo"),
                             ("__nwDailyReward", "nwDailyReward"),
                             ("__nwDailyRefresh", "nwDailyRefresh")],
    # Wave N+P: Occult Techniques / Gather Spirits zero-UI harvest, record, free reset, upgrade
    "TProcessorNijiaMystic": [("__nwMysticCollect", "nwMysticCollect"),
                              ("__nwMysticReset", "nwMysticReset"),
                              ("__nwMysticUpgrade", "nwMysticUpgrade"),
                              ("__nwMysticRecord", "nwMysticRecord")],
    # Wave N: Forbidden Jutsu Lab zero-UI info, materials, silver basic research, jade research
    "TProcessorWindowBloodSoulPurgatoryMain": [("__nwLabInfo", "nwLabInfo"),
                                               ("__nwLabMaterials", "nwLabMaterials"),
                                               ("__nwLabBasicResearch", "nwLabBasicResearch"),
                                               ("__nwLabJadeResearch", "nwLabJadeResearch")],
    # Wave N: Treasure Hunt zero-UI silver refresh (CurRefreshTimes < 5)
    "TProcessorTreasureMap": [("__nwTreasureRefresh", "nwTreasureRefresh")],
    # Online Pack: the chest button's own claim (no arguments; the button calls it only when claimable)
    "TProcessorOnLineLiBao": [("__nwOnlineClaim", "GetReward_Req")],
    # S.Wpn swaps (docs/swpn.md): the client's own hero mount, CS_Heros_Mount [u32 hero][u32 uid0]
    # [u32 uid1] (the server places the piece by its type; the old piece goes back to the bag).
    # Called with (null, hero, uid0, uid1); swpn.py checks hero/piece/quality before every call.
    # Mail read-one (no window needed; updates shortcut ring via PlayNewMailEffect)
    "TProcessorMail": [("__nwMailReceive", "nwMailReceive"),
                       ("__nwMailRead", "nwMailRead")],
    # Cumulative Check-In + Wave L Login Points + Wave M zero-UI sign-in & pack
    "TProcessorDailySign": [("__nwSignNewInfo", "PacketPerform_CS_NewInfo"),
                            ("__nwSignNewGet", "PacketPerform_CS_NewGet"),
                            ("__nwSignExchange", "nwSignExchange"),
                            ("__nwSignToday", "nwSignToday"),
                            ("__nwSignPack", "nwSignPack")],
    # Daily Benefit free retrieve all (hardcodes int32(1) = FREE in AS3; Wave M full zero-UI)
    "TProcessorDailyWelfare": [("__nwDailyRetrieveFree", "nwDailyRetrieveFree"),
                               ("__nwDailyWelfareClaim", "nwDailyWelfareClaim")],
    # Wave M: VIP Consumption Daily Benefit chest (hardcoded (1, 0) = free daily chest)
    "TProcessorConsumeVip": [("__nwConsumeVipDaily", "nwConsumeVipDaily")],
    # Wave M: Arena chest (checks BoxType==1; reply handler null-guarded on FProcessorWindowArena)
    "TProcessorArena": [("__nwArenaReward", "nwArenaReward")],
    # Wave M: Road to Hokage (hardcodes isVip=0 free reward; TaskDataRet guarded on loaded && Visible)
    "TProcessorNarutoRoad": [("__nwHokageLoad", "PacketPerform_CS_NarutoRoadTaskId"),
                             ("__nwHokageTasks", "ProcessorOnNarutoRoadInfoReq"),
                             ("__nwHokageClaim", "nwHokageClaim")],
    # Wave M: Transformation (AS3 checks FreeChangeCopyHeroCount > 0; never BuyCopyTimes)
    "TProcessorCopyClassroom": [("__nwCopyList", "PerformPacket_CS_LoadingCopyHeroReq"),
                                ("__nwCopyCounters", "PerformPacket_CS_UpdateCounterReq"),
                                ("__nwCopyHero", "nwCopyHero")],
    # Wave M: Top Kages Ninja Stars (souls only; zero gold path)
    "TProcessorNijiaStar": [("__nwNinjaStarSouls", "PacketPerform_CS_NijiaSoulUpdateReq"),
                            ("__nwNinjaStarList", "PacketPerform_C2S_StarUpdateReq"),
                            ("__nwNinjaStarUp", "nwNinjaStarUp")],
    # Wave M+T.2: Master & Slave (cmd=9 Type==1 Sweet Words, cmd=3 free Extract; never 4=Squeeze or 6=Release)
    "TProcessorMentorship": [("__nwSlaveInfo", "PacketPerform_CS_LoadBaseDataReq"),
                             ("__nwSlaveCatchList", "PacketPerform_CS_CatchListReq"),
                             ("__nwSlaveExtract", "nwSlaveExtract"),
                             ("__nwSlaveInteract", "nwSlaveInteract")],
    # Wave M: Discord CDK code redemption (eliminates forced reload hack)
    "TProcessorDiscord": [("__nwDiscordCDK", "nwDiscordCDK")],
    # Wave M+T.2: Be Quick (event 36 free boxes) & Happy Scratch (event 28 free point + Box 0)
    "TProcessorActivityManager": [("__nwActivityBInfo", "nwActivityBInfo"),
                                  ("__nwActivityBClaim", "nwActivityBClaim"),
                                  ("__nwGuaGuaLeInfo", "nwGuaGuaLeInfo"),
                                  ("__nwGuaGuaLeFreePoint", "nwGuaGuaLeFreePoint"),
                                  ("__nwGuaGuaLeScratch0", "nwGuaGuaLeScratch0")],
    # Wave T.2: Ten-Tail wallet/activity (zero-UI; RewardStatus[idx]==0 guard in AS3)
    "TProcessorTenTail": [("__nwTenTailInfo", "PerformPacket_CS_LoadInfoReq"),
                          ("__nwTenTailClaim", "nwTenTailClaim")],
    # Wave T.2+T.3: Blood Limit (act=33, strict F2P: NEVER 0x01815910 CallHero_Req or [0,0,0,0,0] one-key devour)
    "TProcessorWindowBloodFeteMainManageClass": [("__nwBloodLoad", "nwBloodLoad"),
                                                 ("__nwBloodRoll", "nwBloodRoll"),
                                                 ("__nwBloodPick", "nwBloodPick"),
                                                 ("__nwBloodSell", "nwBloodSell"),
                                                 ("__nwBloodEquip", "nwBloodEquip"),
                                                 ("__nwBloodDevour", "nwBloodDevour"),
                                                 ("__nwBloodExchange", "nwBloodExchange")],
    # Wave T.2+T.3: Epic Equip (act=34, strict F2P: NEVER 0x01815d04 ResetCampaign_Req)
    "TProcessorTransmigrationTrial": [("__nwEpicInfo", "nwEpicInfo"),
                                      ("__nwEpicChallenge", "nwEpicChallenge"),
                                      ("__nwEpicAutoFight", "nwEpicAutoFight"),
                                      ("__nwEpicExchange", "nwEpicExchange"),
                                      ("__nwEpicMake", "nwEpicMake"),
                                      ("__nwEpicGodCast", "nwEpicGodCast")],
    # Wave T.2+T.3: Transmigration Accessory (act=37, strict F2P: NEVER 0x01816102 ResetCampaign_Req)
    "TProcessorTransmigrationAccessory": [("__nwRIAccInfo", "nwRIAccInfo"),
                                          ("__nwRIAccChallenge", "nwRIAccChallenge"),
                                          ("__nwRIAccAutoFight", "nwRIAccAutoFight"),
                                          ("__nwRIAccMake", "nwRIAccMake"),
                                          ("__nwRIAccLevelup", "nwRIAccLevelup"),
                                          ("__nwRIAccUpgrade", "nwRIAccUpgrade")],
    # Wave T.3: Chakra Nature / Five Elements (act=50, strict F2P: NEVER elementId==0 400-gold reset!)
    "TProcessorWuxing": [("__nwWuxingInfo", "PerformPacket_CS_Elements_Info"),
                         ("__nwWuxingAddPoint", "nwWuxingAddPoint"),
                         ("__nwWuxingLevelup", "nwWuxingLevelup"),
                         ("__nwWuxingActive", "nwWuxingActive")],
    # Wave T.2: Undertown / Dungeons (act=40, strict F2P: NEVER Reset 0x01816407 / Buy 0x01816418)
    "TProcessorUndertown": [("__nwDungeonInfo", "nwDungeonInfo"),
                            ("__nwDungeonFight", "nwDungeonFight"),
                            ("__nwDungeonAutoFight", "nwDungeonAutoFight"),
                            ("__nwDungeonCleanEnd", "nwDungeonCleanEnd"),
                            ("__nwDungeonClean", "nwDungeonClean"),
                            ("__nwDungeonDrop", "nwDungeonDrop"),
                            ("__nwDungeonPracticeInfo", "nwDungeonPracticeInfo"),
                            ("__nwDungeonPracticeAward", "nwDungeonPracticeAward"),
                            ("__nwDungeonOccupy", "nwDungeonOccupy"),
                            ("__nwDungeonRankList", "nwDungeonRankList"),
                            ("__nwDungeonRankAward", "nwDungeonRankAward")],
    # Wave T.2: Alien Invasion / Plane (act=46, zero gold packets)
    "TProcessorAlien": [("__nwPlaneLoad", "PerformPacket_CS_Plane_Load_Req"),
                        ("__nwPlaneFight", "nwPlaneFight"),
                        ("__nwPlaneAllClean", "PerformPacket_CS_Plane_AllCleanReq"),
                        ("__nwPlaneExchange", "nwPlaneExchange")],
    # Wave T.2: Taboo (act=35, strict F2P: NEVER Add_Tms 0x01815e07 / Use_Succe 0x01815e05)
    "TPressorWindowTaboo": [("__nwTabooBagInfo", "nwTabooBagInfo"),
                            ("__nwTabooLearnInfo", "nwTabooLearnInfo"),
                            ("__nwTabooTowerInfo", "nwTabooTowerInfo"),
                            ("__nwTabooFight", "nwTabooFight"),
                            ("__nwTabooAuto", "nwTabooAuto"),
                            ("__nwTabooAward", "nwTabooAward"),
                            ("__nwTabooSynth", "nwTabooSynth"),
                            ("__nwTabooLearn", "nwTabooLearn")],
    "TProcessorLottery": [("__nwLotteryInfo", "PerformPacket_CS_LoadInfoReq"),
                          ("__nwLotteryFree", "nwLotteryFree")],
    # Micro-Client daily online gift (100% UI-null-safe; existing client methods)
    "TProcessorMicrologinLibao": [("__nwMicroOnlineInfo", "OnLine_Req"),
                                  ("__nwMicroOnlineClaim", "GetReward_Req")],
    "TProcessorWindowShop": [("__nwShopBuy", "PacketPerform_CS_NewShop_Buy")],
    # Wave U.1: NewMall Tab 6 zero-UI info + free refresh (strictly rejects expected_refreshed >= 2)
    "TPressorWindowNewMall": [("__nwMallInfo", "GetInitilization"),
                              ("__nwMallFreeRefresh", "nwMallFreeRefresh")],
    # Weapon Guide's free daily draws (added below; the free box only), registered when its window mounts
    # Five Kages: free scrolls / kill boxes / Kage Shop only (added below), registered when its window mounts
    "TProcessorWanSheng2@Mount": [("__nwKage", "nwKage"), ("__nwKageInfo", "nwKageInfo")],
    # Christmas Carnival's Christmas Match tab (12-11, Keshav: "always automate all the new menus"): the
    # window's own ProcessorOnGetBoxUp(activity, op, a, b) = CS_AllReq(activity, [op, a, b]), what its
    # Accept (6, task) / Finish (7, task) / shop Exchange (5, item) buttons send via FOnGetBox (b
    # defaults to 0). direct.ALLOWED: activity 2, ops 5-7 only: never 1 (a heart open, which the
    # server charges 50 gold without free opens) or the other tabs' paid ops
    "TProcessorChristmas2016@Mount": [("__nwXmas", "ProcessorOnGetBoxUp")],
    "TProcessorOrangeEquipment@Mount": [("__nwOrangeFree", "nwOrangeFree"), ("__nwOrangeFreeTimes", "nwOrangeFreeTimes")],
    "TProcessorHeros": [("__nwMount", "Perform_CS_MountEquipment"),
                        # the Ninjas window's "unequip all" for one ninja (added below)
                        ("__nwUnloadAll", "nwUnloadAll"),
                        # Wave V.2: Titles load & equip (zero gold, UI-null-safe)
                        ("__nwTitleLoad", "PerformPacket_CS_LoadTitleList_Req"),
                        ("__nwTitleEquip", "nwTitleEquip")],
    # S.Wpn Enhance: nwSWpnEnhance (added below), type 0 only (1 = Gold Enhance can't be sent)
    # Wave V.2: nwSWpnCombine (combine 20x 14107138 Enhance Fragments -> 1x 14100019 Talisman, 0 gold)
    "TProcessorTalisman": [("__nwSWpnEnhance", "nwSWpnEnhance"),
                           ("__nwSWpnCombine", "nwSWpnCombine")],
    # Bag space (modules/bagspace.py): nwSellItem / nwDepotToBag (added below), one stack each,
    # through the client's own sell and Temp Vault methods
    # Ramen Shop: Wave M full zero-UI daily loop (FCostGold==-777 one-shot latch for free make)
    "TProcessorRamen": [("__nwRamenSend", "nwRamenSend"),
                        ("__nwRamenInfo", "NoodleShop_C2S_InfoReq"),
                        ("__nwRamenCountReq", "MakeRamenNumReq"),
                        ("__nwRamenSendSelf", "nwRamenSendSelf"),
                        ("__nwRamenReceive", "nwRamenReceive"),
                        ("__nwRamenMakeFree", "nwRamenMakeFree")],
    # Friends (Keshav 10-25 "yes add anyone you want"): recommend list, add, + Wave M Vitality zero-UI
    "TProcessorFriend": [("__nwFriendRecommend", "ProcessorRecommendFriendListReq"), ("__nwFriendAdd", "nwFriendAdd"),
                         ("__nwFriendAddByName", "nwFriendAddByName"),
                         ("__nwFriendShareInfo", "PACKETID_CS_Friend_Get_Share_Info_"),
                         ("__nwFriendSendAll", "nwFriendSendAll"),
                         ("__nwFriendClaimAll", "OneKeyGetFun")],
    # Global Arena shop (Arena Tokens) + 1-click rank reward (zero gold)
    "TProcessorWorldMatch": [("__nwWorldMatchBuy", "nwWorldMatchBuy"),
                             ("__nwWorldMatchReward", "nwWorldMatchReward")],
    # Ninja World War shop (NWW points) + 1-click free registration
    "TProcessorKingWar": [("__nwKingWarBuy", "nwKingWarBuy"),
                          ("__nwKingWarApply", "nwKingWarApply")],
    # Wave L+V.2: Eight Gates (Gentle Guide=1, Stop=1 hardcoded in AS3; Blast Award 0B claim)
    "TProcessorWindowManEightDoor": [("__nwEightGatesInfo", "nwEightGatesInfo"),
                                     ("__nwEightGatesGuide", "nwEightGatesGuide"),
                                     ("__nwEightGatesStop", "nwEightGatesStop"),
                                     ("__nwEightGatesOpen", "nwEightGatesOpen"),
                                     ("__nwEightBlastAward", "PACKETID_C2S_Eight_Inner_Gates_Blast_Award")],
    # Wave L: Accessories enhance (mode=2 gem/spar hardcoded in AS3)
    "TProcessorWindowAccessoryMain": [("__nwAccessoryEnhance", "nwAccessoryEnhance")],
    # Wave L+P: Elite Match 1-click free registration, record refresh, & hardcoded 10K silver Plum Wine toast
    "TProcessorCrossServerWar": [("__nwEliteApply", "nwEliteApply"),
                                 ("__nwEliteRecReq", "PacketPerform_CS_EliteRecReq"),
                                 ("__nwEliteToast", "nwEliteToast")],
    # Wave P: Six Paths Arcanum non-combat (info, claim all, 1x pill practice, normal promote)
    "TProcessorWindowSixFairyMain": [("__nwSixFairyAttr", "AttributeInitiliRequest"),
                                     ("__nwSixFairyCustoms", "CustomsInitiliRequest"),
                                     ("__nwSixFairyClaim", "GetAwardFunF"),
                                     ("__nwSixFairyPractice", "nwSixFairyPractice"),
                                     ("__nwSixFairyPromote", "nwSixFairyBreakthrough")],
    # Wave P: Samsara Land non-combat (Wheel of Fate free spin, Rinne Six Paths stone upgrade)
    "TProcessorWindowRebirthRealmAllManager": [("__nwRebirthSpin", "nwRebirthSpin"),
                                               ("__nwRebirthUpgrade", "nwRebirthUpgrade")],
    # Wave P: Top Kages zero-UI info refresh & free daily Practice (count=1 hardcoded, RespectInfo[k+1]==0)
    "TProcessorSevenKing": [("__nwSevenKingInfo", "PacketPerform_CS_Enter_SevenKing"),
                            ("__nwSevenKingRespect", "nwSevenKingRespect")],
    # Tournament Ninja Badge shop and Jinchuriki Battle Mall (docs/shops-plan.md): added below
    "TProcessorTopTeam": [("__nwTopTeamBuy", "nwTopTeamBuy"), ("__nwTopTeamPoints", "nwTopTeamPoints")],
    "TProcessorSummonBattle": [("__nwSummonBuy", "nwSummonBuy"),
                               ("__nwSummonField", "nwSummonField"),
                               ("__nwSummonOccupy", "nwSummonOccupy"),
                               ("__nwSummonFinish", "nwSummonFinish")],
    # Jinchuriki Awakening (docs/awaken-skills.md): the read-only bag request (what opening sends)
    # and nwAwakenSynth (added below); Wave V.2 nwAwakenAutoDecompose hardcodes u32(1) Basic/Green only
    "TProcessorWindowManAwaken": [("__nwAwakenBag", "PACKETID_C2S_Awaken_Get_Bag_Info"),
                                  ("__nwAwakenSynth", "nwAwakenSynth"), ("__nwAwakenEquip", "nwAwakenEquip"),
                                  ("__nwAwakenExchange", "PACKETID_C2S_Awaken_Exchange_Idolum_Info"),
                                  ("__nwAwakenIdolumInfo", "nwAwakenIdolumInfo"),
                                  ("__nwAwakenExplore", "nwAwakenExplore"),
                                  ("__nwAwakenAutoDecompose", "nwAwakenAutoDecompose")],
    # Wave V.2: Ninja Clash / Palace (STRICT F2P: NEVER AddFightTimesReq or ClearCDReq)
    "TProcessorPalace": [("__nwPalaceEnter", "nwPalaceEnter"),
                         ("__nwPalaceRecord", "PacketPerform_CS_UserRecordReq"),
                         ("__nwPalaceFighters", "PacketPerform_CS_AllFightersReq"),
                         ("__nwPalaceFight", "nwPalaceFight")],
    # Wave V.2: Lost Mystery & Sacred Artifacts (STRICT F2P: NEVER Buy_Skip, Buy_Reset, or op 0/1)
    "TProcessorLostShenQiMain": [("__nwMazeInfo", "PACKETID_C2S_MAZE_Get_Info"),
                                 ("__nwMazeStart", "nwMazeStart"),
                                 ("__nwMazeMove", "nwMazeMove"),
                                 ("__nwMazeMoved", "PACKETID_C2S_MAZE_Moved_Position"),
                                 ("__nwMazeEvents", "PACKETID_C2S_MAZE_Get_Event_Info"),
                                 ("__nwMazeDeal", "nwMazeDeal"),
                                 ("__nwMazeAnswer", "nwMazeAnswer"),
                                 ("__nwMazeOver", "PACKETID_C2S_MAZE_Over_Game"),
                                 ("__nwMazeClose", "CloseThisPane"),
                                 ("__nwMazeForge", "nwMazeForge"),
                                 ("__nwMazeLevelUp", "nwMazeLevelUp")],
    # Wave V.2: Ultimate Challenge (STRICT F2P: ONLY reqType=2 Fight & reqType=4 Daily Reward; NEVER 1=Buy!)
    "TProcessorChallenge": [("__nwChallengeInfo", "PerformPacket_CS_LoadInfoReq"),
                            ("__nwChallengeFight", "nwChallengeFight"),
                            ("__nwChallengeDaily", "nwChallengeDaily")],
    # Wave V.2: Global Arena Streak (STRICT F2P: hardcodes param2=1 GIFTS_NORMAL; NEVER 2=GIFTS_TOPUP!)
    "TProcessorWorldMatchStreak": [("__nwStreakInfo", "PerformPacket_CS_WorldMatchStreak_Info"),
                                   ("__nwStreakClaim", "nwStreakClaim")],
    # Wave V.2: Lost Tower direct info & challenge (idx 1..9, unlocks 1RI Tower 7 Land of Hermits)
    "TProcessorTower": [("__nwTowerLoad", "PacketPerform_CS_LoadInfo_Req"),
                        ("__nwTowerChallenge", "nwTowerChallenge")],
    # Jades: nwJadeOn / nwJadeOff (added below), the Jade window's bag-jade and socket clicks
    # Synth (11-21): the client's own one-stack combine, PacketPerform_CS_JadeCombine(0, uid0, uid1,
    # count, 0) = CS_JadeCombine [u8 0][u32 uid0][u32 uid1][u16 count][u8 0]: count Lv.N+1 jades from
    # 2 x count of that template; no silver/gold/coupon path in TJadeCombin. Never One-Key (100, ...).
    # Senjutsu Fairy Training (11-21): ProcessorOnPracticeClick(null, index, 4, count) = CS_Magic_LevelupReq
    # [u32 index][u32 type][u32 count]; type 4 = Fairy (1 silver, 2 gold, 3 gold batch: never)
    "TProcessorMagic": [("__nwMagicPractice", "ProcessorOnPracticeClick")],
    # military rank promotion & salary (FIsResourcesLoadCompleted guarded; zero gold path)
    "TProcessorProtagonist": [("__nwRankUp", "nwRankUp"),
                              ("__nwReceiveSalary", "nwReceiveSalary"),
                              ("__nwClearSalaryFlag", "nwClearSalaryFlag")],
    # main / side quests (12-02): the client's own PerformPacket_CS_UserTaskReq(action, quest) =
    # CS_Task_QuestActionReq [i32 quest][i8 action], what the NPC dialog's Accept Quest (0) and
    # Complete (1) send; the Auto Route walk to the NPC failed for 'Hokage's Return' for 3 days
    "TProcessorQuest": [("__nwQuestAction", "PerformPacket_CS_UserTaskReq")],
    "TProcessorJade": [("__nwJadeOn", "nwJadeOn"), ("__nwJadeOff", "nwJadeOff"),
                       ("__nwJadeCombine", "PacketPerform_CS_JadeCombine")],
    # the awakening slot table the login asks for (read-only; its handler only writes THero fields)
    "TProcessorAccount": [("__nwAwakenSkills", "PACKETID_C2S_Awaken_Get_OnOff_Skill_Info")],
    # Ninja Gacha (docs/gacha.md): nwRecruit* (added below), each 4 until the Gacha has been opened
    "TProcessorRecruit": [("__nwRecruitInfo", "nwRecruitInfo"), ("__nwRecruitDraw", "nwRecruitDraw"),
                          ("__nwRecruitActivate", "nwRecruitActivate"), ("__nwRecruitUpStar", "nwRecruitUpStar"),
                          ("__nwRecruitGift", "nwRecruitGift"), ("__nwRecruitBuy", "nwRecruitBuy")],
    # Shinobi Name Hall (docs/ninjas.md): nwEnlist (added below), its Recruit / Upgrade confirm
    "TProcessorSuperHero": [("__nwEnlist", "nwEnlist")],
    # Guild Vault + Wave M zero-UI info / camp / silver-only donate (type=0 hardcoded in AS3)
    "TProcessorOrganization": [("__nwVaultLoad", "PerformPacket_CS_LoadGulidDepotReq"),
                               ("__nwVaultTake", "nwVaultTake"),
                               ("__nwOrgUpgrade", "nwOrgUpgrade"),
                               ("__nwOrgTech", "nwOrgTech"),
                               ("__nwGuildFruitPick", "nwGuildFruitPick"),
                               ("__nwOrgTreeShow", "PerformPacket_CS_Organization_ShowReq"),
                               ("__nwOrgPickFruit", "nwOrgPickFruit"),
                               ("__nwOrgInjectChakra", "nwOrgInjectChakra"),
                               ("__nwOrgInfo", "PerformPacket_CS_UpdateOrgBaseInfoReq"),
                               ("__nwOrgCampInfo", "PerformPacket_CS_GetCampReq"),
                               ("__nwOrgDonateSilver", "nwOrgDonateSilver")],
    "TProcessorCapsuleToys@Mount": [("__nwCapsuleFreeReset", "nwCapsuleFreeReset")],
    "TProcessorBackpack": [("__nwSellItem", "nwSellItem"), ("__nwDepotToBag", "nwDepotToBag"),
                           # Use (modules/useitems.py): silver/coupon cards, EXP scrolls on ninjas
                           ("__nwUseItem", "nwUseItem"), ("__nwUseExp", "nwUseExp"),
                           ("__nwUsePick", "nwUsePick"), ("__nwMallBuy", "nwMallBuy"),
                           ("__nwProofChange", "nwProofChange"),
                           # Wave M: free online-time bag slot info & claim
                           ("__nwBagOnlineInfo", "nwBagOnlineInfo"),
                           ("__nwBagOnlineExtend", "nwBagOnlineExtend")],
}


def _op_arg(abc, cls, method, opname, short):
    """The multiname index operand of the first `opname` naming `short` in cls.method."""
    for _o, _c, name, args, _n in abcfile.decode(abc.body_of[abc.find_method(cls, method)]["code"]):
        if name == opname and abc.short(args[0]) == short:
            return args[0]
    raise ValueError(f"{cls}.{method}: no {opname} {short}")


def _add_nw_fortify(abc):
    """TProcessorSmithy.nwFortify(hi:uint, lo:uint): 4 = Fortify UI not built yet this load (the
    reply handler would throw), 1 = not worn by a fielded hero (the client's own
    CheckEquipOnFieldHero), else 0 after PerformPacket_CS_Strengthen(hi, lo, new Vector.<int>()).
    The options list is ALWAYS empty: every entry is a 10-gold option (0 = Discount, 1 = 2x,
    2 = no cooldown), so the free press is the only one this can send. The 1200 s cooldown rule
    and the level cap are checked in Python before each call (modules/fortify.py)."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorSmithy"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    hi = _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_Strengthen", "initproperty", "FEquipIDHigh")
    lo = _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_Strengthen", "initproperty", "FEquipIDLow")
    vec = _op_arg(abc, "SmithyWindowStrengthen", "ActivityLocation", "getlex", "Vector")
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    code, _lab = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("setproperty", hi),
        ("getlocal_0",), ("getlocal_2",), ("setproperty", lo),
        ("getlocal_0",), ("callproperty", traits["CheckEquipOnFieldHero"], 0), ("iftrue", "@fielded"),
        ("pushbyte", 1), ("returnvalue",),
        ("@fielded",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("getlex", vec), ("getlex", abc.qname("", "int")), ("applytype", 1), ("construct", 0),
        ("callpropvoid", traits["PerformPacket_CS_Strengthen"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ])
    uint = abc.qname("", "uint")
    mi = abc.add_method("TProcessorSmithy", "nwFortify", [uint, uint], code, max_stack=6,
                        like="PerformPacket_CS_StrengthenColdTime")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwFortify fails the check: {errs[:3]}")


def _add_nw_enter_stage(abc):
    """TProcessorLobby.nwEnterStage(city:int, stage:int): 2 = a battle is running
    (BattleQueryActive), else 0 after sending CS_Enter_Hurdle [i32 city][i32 stage], the same
    writes TNodalMission.OnEnter makes for a card click (PacketAcquire, Data.writeInt x2,
    Transceiver.PacketTransmit). Vitality, town, cleared-stage and city checks are made in Python
    (fights.py, direct.py) from server data before every call."""
    def m(op, short):
        return _op_arg(abc, "TNodalMission", "OnEnter", op, short)
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorLobby"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TNodalMission", "OnEnter")]["code"]) if a and n in
           ("callproperty", "callpropvoid", "coerce")}
    code, _lab = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callproperty", traits["BattleQueryActive"], 0), ("iffalse", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Enter_Hurdle")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_1",), ("callpropvoid", ins["writeInt"][0], 1),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_2",), ("callpropvoid", ins["writeInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    i = abc.qname("", "int")
    mi = abc.add_method("TProcessorLobby", "nwEnterStage", [i, i], code, max_stack=5, like="BattleQueryActive")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwEnterStage fails the check: {errs[:3]}")


def _add_nw_daily_finish(abc):
    """TProcessorDailyQuest.nwDailyFinish(task:uint) = this.OnTaskReq(task, 3): CS_DailyTask_TaskReq
    [u32 task][u8 3], what the window's Finish button sends (TaskOnClick: FMC_FinishTaskBT -> 3).
    Op 4 is the gold "Complete Now" and can't be sent through this. 10-23: Finish was lit with the
    task at 4/4 but the click sent nothing (the button didn't take it) for 4 h."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorDailyQuest"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    code, _lab = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("pushbyte", 3), ("convert_u",),
        ("callpropvoid", traits["OnTaskReq"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorDailyQuest", "nwDailyFinish", [abc.qname("", "uint")], code, max_stack=4,
                        like="OnTaskReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwDailyFinish fails the check: {errs[:3]}")


def _add_nw_daily_accept(abc):
    """TProcessorDailyQuest.nwDailyAccept(task:uint) = OnTaskReq(task, 1) and nwDailyAbandon(task:uint)
    = OnTaskReq(task, 2): CS_DailyTask_TaskReq [u32 task][u8 op], what the window's Accept
    (FMC_AcceptTaskBT -> 1) and Give Up (FMC_GiveUpTaskBT -> 2, after its free "Give up this
    Quest?") send (TProcessorWindowTask.TaskOnClick). 10-27/28 "Accept not found" and "no card shows
    Abandon" left the ladder stuck; op 4 (gold Finish Now) can't be sent through these."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorDailyQuest"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    for name, op in (("nwDailyAccept", 1), ("nwDailyAbandon", 2)):
        code, _lab = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlocal_0",), ("getlocal_1",), ("pushbyte", op), ("convert_u",),
            ("callpropvoid", traits["OnTaskReq"], 2),
            ("pushbyte", 0), ("returnvalue",),
        ])
        mi = abc.add_method("TProcessorDailyQuest", name, [abc.qname("", "uint")], code, max_stack=4,
                            like="OnTaskReq")
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_swpn_enhance(abc):
    """TProcessorTalisman.nwSWpnEnhance(uid0:uint, uid1:uint): 4 = the S.Wpn UI isn't built in this
    game load (the reply handler calls the window's SetBtnLock unchecked), else 0 after
    PerformPacket_CS_TalismanUpgradeRequest(uid0, uid1, 0): type 0 = Enhance, never 1 (Gold
    Enhance). A shortfall of materials would be charged in gold/coupons by the server (the client's
    own dialog is skipped), so modules/swpn.py sends only when the bag's same-template +0 copies
    cover the step (docs/swpn.md section 4) and checks gold and coupons after every press."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorTalisman"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    code, _lab = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",), ("pushbyte", 0), ("convert_u",),
        ("callpropvoid", traits["PerformPacket_CS_TalismanUpgradeRequest"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorTalisman", "nwSWpnEnhance", [u, u], code, max_stack=5,
                        like="PerformPacket_CS_TalismanUpgradeRequest")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwSWpnEnhance fails the check: {errs[:3]}")


def _add_nw_bag(abc):
    """Two TProcessorBackpack methods, each 4 = the bag UI isn't built in this load (the reply
    handlers call FProcessorUserAssets unchecked), 1 = no such stack, else 0:
    - nwSellItem(uid0, uid1, qty): the stack is looked up in the character's main-bag lists
      (Treasures, Accessories, Materials, Appliances, Equipments, Gems; never the temporary bag)
      and handed to the client's own ProcessorSellOnClick(null, stack, qty), the call the bag's
      quantity dialog makes: CS_Backpack_SellItem [u16 1][u32 uid0][u32 uid1][u16 qty], silver
      only. What may be sold is decided in Python (modules/bagspace.py) from server data.
    - nwDepotToBag(uid0, uid1): the stack is looked up in TemporaryInventories and handed to the
      window's ProcessorDepotToBag(1, stack), what a click on a Temp Vault slot sends
      (CS_Backpack_DepotToBag [u16 1][u32 uid0][u32 uid1])."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorBackpack"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    char = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_LoadBagResult", "getproperty", "FCharacter")
    lists = {n: _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_LoadBagResult", "getproperty", n)
             for n in ("Treasures", "Accessories", "Materials", "Appliances", "Equipments", "Gems",
                       "TemporaryInventories")}
    find = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_ReduceThings", "callproperty",
                   "GetInventoryByIdentifier")
    inv = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_ReduceThings", "coerce", "TInventory")
    assets = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_DepotToBag", "getproperty",
                     "FProcessorUserAssets")
    depot = _op_arg(abc, "TProcessorWindowUserAssets", "SlotsOnClick", "callpropvoid", "ProcessorDepotToBag")
    u = abc.qname("", "uint")

    def lookup(names):
        out = []
        for n in names:          # first list holding the uid wins (a uid is unique)
            out += [("getlocal_0",), ("getproperty", char), ("getproperty", lists[n]),
                    ("getlocal_1",), ("getlocal_2",), ("callproperty", find, 2), ("coerce", inv),
                    ("dup",), ("setlocal", 4), ("iftrue", "@found")]
        return out + [("pushbyte", 1), ("returnvalue",), ("@found",)]

    head = [("getlocal_0",), ("pushscope",)]
    sell, _l = abcfile.assemble(head + lookup(["Treasures", "Accessories", "Materials", "Appliances",
                                               "Equipments", "Gems"]) + [
        ("getlocal_0",), ("pushnull",), ("getlocal", 4), ("getlocal_3",),
        ("callpropvoid", traits["ProcessorSellOnClick"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ])
    move, _l = abcfile.assemble(head + lookup(["TemporaryInventories"]) + [
        ("getlocal_0",), ("getproperty", assets), ("pushbyte", 1), ("convert_u",), ("getlocal", 4),
        ("callpropvoid", depot, 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    for name, code, params in (("nwSellItem", sell, [u, u, u]), ("nwDepotToBag", move, [u, u])):
        mi = abc.add_method("TProcessorBackpack", name, params, code, max_stack=6, like="ProcessorSellOnClick")
        abc.body_of[mi]["locals"] = 5                # local 4 holds the stack found
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_smithy(abc):
    """Two TProcessorSmithy methods for Make Equip (docs/makeequip.md), each 4 = the Smithy UI isn't
    built in this load (the replies go through TProcessorWindowSmithy.Update, which throws until
    then: open Fortify once), else 0:
    - nwMakeEquip(template): CS_Equip_Make [u32 template], the bytes the Smithy's own
      PerformPacket_CS_EquipMakeRequest writes for a list slot (template = recipe = the piece
      made). The packet has no gold flag: the server fills a missing material with gold, so
      modules/makeequip.py sends only with every material in the main bag in full.
    - nwInherit(old0, old1, new0, new1, jades): the client's own PerformPacket_CS_Inherited
      (CS_SmithyInheritRequest, free: no currency field); jades 1 = the "Transfer inlaid item" box."""
    def m(op, short):
        return _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_EquipMakeRequest", op, short)
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorSmithy"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    head = [("getlocal_0",), ("pushscope",)]
    make, _l = abcfile.assemble(head + [
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Equip_Make")),
        ("callproperty", m("callproperty", "PacketAcquire"), 1), ("coerce", m("coerce", "TPacket")),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_1",),
        ("callpropvoid", m("callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", m("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    inherit, _l = abcfile.assemble(head + [
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",), ("getlocal_3",), ("getlocal", 4), ("getlocal", 5),
        ("callpropvoid", traits["PerformPacket_CS_Inherited"], 5),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u, i = abc.qname("", "uint"), abc.qname("", "int")
    for name, code, params in (("nwMakeEquip", make, [u]), ("nwInherit", inherit, [u, u, u, u, i])):
        mi = abc.add_method("TProcessorSmithy", name, params, code, max_stack=7, like="PerformPacket_CS_Inherited")
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_use(abc):
    """Two TProcessorBackpack methods for Use (modules/useitems.py; Keshav 10-25 "use the exp on
    the lower level characters and always use the silver or coupons in the bag"), each 4 = the bag
    UI isn't built (the reply, SC_Backpack_UseAppliance, calls FProcessorUserAssets unchecked), else
    0 (nwUseItem: 1 = no such stack):
    - nwUseItem(uid0, uid1, qty): the stack from the character's Appliances (Item tab) handed to
      the client's own ProcessorUseInventory(null, stack, qty, ""), the bag's Use:
      CS_Backpack_UseAppliance [u16 1][u32 template][u16 qty][u32 0][utf ""].
    - nwUseExp(template, qty, hero): the bytes TProcessorWindowHeros.ProcessorUseInventory writes
      when an EXP scroll is used on a ninja in the Team window: [u16 1][u32 template][u16 qty]
      [u32 hero]. (CS_Heros_UseExpAppliance is never sent by the client.)"""
    def m(op, short):
        return _op_arg(abc, "TProcessorBackpack", "ProcessorUseInventory", op, short)
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorBackpack"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    for mname in ("SetBtnLock", "UpdateBackpackCapacity"):
        b_ua = abc.body_of[abc.find_method("TProcessorWindowUserAssets", mname)]
        g_ua, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b_ua, 2, g_ua)
        if abcfile.check_body(abc, b_ua):
            raise ValueError(f"TProcessorWindowUserAssets.{mname} guard failed: {abcfile.check_body(abc, b_ua)[:3]}")
    char = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_LoadBagResult", "getproperty", "FCharacter")
    appl = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_LoadBagResult", "getproperty", "Appliances")
    find = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_ReduceThings", "callproperty",
                   "GetInventoryByIdentifier")
    inv = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_ReduceThings", "coerce", "TInventory")
    head = [("getlocal_0",), ("pushscope",)]
    use, _l = abcfile.assemble(head + [
        ("getlocal_0",), ("getproperty", char), ("getproperty", appl), ("getlocal_1",), ("getlocal_2",),
        ("callproperty", find, 2), ("coerce", inv), ("dup",), ("setlocal", 4), ("iftrue", "@found"),
        ("pushbyte", 1), ("returnvalue",),
        ("@found",),
        ("getlocal_0",), ("pushnull",), ("getlocal", 4), ("getlocal_3",), ("pushstring", abc.string("")),
        ("callpropvoid", traits["ProcessorUseInventory"], 4),
        ("pushbyte", 0), ("returnvalue",),
    ])
    # nwUsePick(uid0, uid1, qty, opts): a pick-one box (GiftReward 9002) as its Choose Rewards window
    # sends it: TWindowGiftOption.OnConfirmClick -> FOnOK(null, stack, count, Json.encode(FOptIndexs)),
    # FOptIndexs = {"k": "k"} for the ticked option k (OnclickOption: the checkbox name's last char)
    pick, _l = abcfile.assemble(head + [
        ("getlocal_0",), ("getproperty", char), ("getproperty", appl), ("getlocal_1",), ("getlocal_2",),
        ("callproperty", find, 2), ("coerce", inv), ("dup",), ("setlocal", 5), ("iftrue", "@found"),
        ("pushbyte", 1), ("returnvalue",),
        ("@found",),
        ("getlocal_0",), ("pushnull",), ("getlocal", 5), ("getlocal_3",), ("getlocal", 4),
        ("callpropvoid", traits["ProcessorUseInventory"], 4),
        ("pushbyte", 0), ("returnvalue",),
    ])
    w16, w32 = m("callpropvoid", "writeShort"), m("callpropvoid", "writeUnsignedInt")
    exp, _l = abcfile.assemble(head + [
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Backpack_UseAppliance")),
        ("callproperty", m("callproperty", "PacketAcquire"), 1), ("coerce", m("coerce", "TPacket")),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("pushbyte", 1), ("callpropvoid", w16, 1),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_1",), ("callpropvoid", w32, 1),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_2",), ("callpropvoid", w16, 1),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_3",), ("callpropvoid", w32, 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", m("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    # nwMallBuy(row, count): the bytes TPressorWindowNewMall.C_S_BuyGoods writes for a Mall row
    # (CS_NewMall_BuyGoods [u32 NewMall id][u32 count]); sent from here so the Mall window (with its
    # Recharge button) is never opened. Keshav 11-19 "we should use coupons for something".
    def mm(op, short):
        return _op_arg(abc, "TPressorWindowNewMall", "C_S_BuyGoods", op, short)
    mall, _l = abcfile.assemble(head + [
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", mm("getproperty", "PACKETID_CS_NewMall_BuyGoods")),
        ("callproperty", m("callproperty", "PacketAcquire"), 1), ("coerce", m("coerce", "TPacket")),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_1",), ("callpropvoid", w32, 1),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_2",), ("callpropvoid", w32, 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", m("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    # nwProofChange(from, to): the bytes TProcessorNewProofChange.sendChangeMsg writes for one Proof
    # Redeem step (CS_TreasureMap_NewProof [u32 from template][u32 to template]; 5 Mid -> 1 Advanced,
    # 5 Advanced -> 1 Epic, upward only); sent from here because the class only exists while its
    # panel is open. Keshav 11-21: every resource into Battle Points (Mid proofs -> Six Paths Pain).
    proof, _l = abcfile.assemble(head + [
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", _op_arg(abc, "TProcessorNewProofChange", "sendChangeMsg", "getproperty",
                                "PACKETID_CS_TreasureMap_NewProof")),
        ("callproperty", m("callproperty", "PacketAcquire"), 1), ("coerce", m("coerce", "TPacket")),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_1",), ("callpropvoid", w32, 1),
        ("dup",), ("getproperty", m("getproperty", "Data")), ("getlocal_2",), ("callpropvoid", w32, 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", m("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    for name, code, params in (("nwUseItem", use, [u, u, u]), ("nwUseExp", exp, [u, u, u]),
                               ("nwMallBuy", mall, [u, u]), ("nwProofChange", proof, [u, u]),
                               ("nwUsePick", pick, [u, u, u, abc.qname("", "String")])):
        mi = abc.add_method("TProcessorBackpack", name, params, code, max_stack=7, like="ProcessorSellOnClick")
        abc.body_of[mi]["locals"] = 6 if name == "nwUsePick" else 5
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_ramen(abc):
    """TProcessorRamen.nwRamenSend(uid0, uid1): 4 = the Ramen Shop UI isn't built in this load, else
    0 after the client's own SendGoods(1, <uid0, uid1>), what the shop's friend panel sends for one
    selected friend (CS_Ramen_SendMaterialReq [u8 1][u16 1][u32 uid0][u32 uid1]; type 0, the
    top-left Send, has no list). Keshav 10-25: give the ramen to everyone (modules/ramen.py)."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorRamen"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    vec = _op_arg(abc, "SmithyWindowStrengthen", "ActivityLocation", "getlex", "Vector")
    push = _op_arg(abc, "TProcessorBackpack", "PerformPacket_SC_UseAppliance", "callpropvoid", "push")
    u = abc.qname("", "uint")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushbyte", 1), ("convert_u",),
        ("getlex", vec), ("getlex", u), ("applytype", 1), ("construct", 0),
        ("dup",), ("getlocal_1",), ("callpropvoid", push, 1),
        ("dup",), ("getlocal_2",), ("callpropvoid", push, 1),
        ("callpropvoid", traits["SendGoods"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorRamen", "nwRamenSend", [u, u], code, max_stack=6, like="SendGoods")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwRamenSend fails the check: {errs[:3]}")


def _add_nw_worldmatch_buy(abc):
    """TProcessorWorldMatch.nwWorldMatchBuy(template, qty): calls the client's own
    ProcessorOnMallBuy(null, qty, template): CS_WorldMatch_Buy [u32 template][u32 qty], Arena Tokens
    only (docs/shops.md). Wave L null-guards UpdateNinjaPoint so the shop window need not be open.
    modules/arenashop.py checks the tokens cover qty x price first."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWorldMatch"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("getlocal_2",), ("getlocal_1",),
        ("callpropvoid", traits["ProcessorOnMallBuy"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorWorldMatch", "nwWorldMatchBuy", [u, u], code, max_stack=5, like="ProcessorOnMallBuy")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwWorldMatchBuy fails the check: {errs[:3]}")


def _add_nw_kingwar_buy(abc):
    """TProcessorKingWar.nwKingWarBuy(template, qty): calls the client's own
    ProcessorOnMallBuy(null, qty, template) = CS_KingWar_Buy_Req [u32 template][u32 qty], paid in
    Ninja World War Points (14111337) only. Wave L null-guards UpdateNinjaPoint so the shop window
    need not be open. modules/nwwshop.py checks the points."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorKingWar"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("getlocal_2",), ("getlocal_1",),
        ("callpropvoid", traits["ProcessorOnMallBuy"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorKingWar", "nwKingWarBuy", [u, u], code, max_stack=5, like="ProcessorOnMallBuy")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwKingWarBuy fails the check: {errs[:3]}")


def _add_nw_enchant(abc):
    """TProcessorSmithy.nwEnchant(hi, lo) (docs/enchant.md): 4 = the Smithy UI isn't built in this
    load (the reply handler would throw), 1 = not worn by a fielded ninja (the client's own
    CheckEquipOnFieldHero, as nwFortify), else 0 after PerformPacket_CS_Enchant(hi, lo):
    CS_SmithyEnchant [u32][u32], no currency or option field. modules/enchant.py sends only when the
    main bag's band spar + Colorful Spar cover the next level."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorSmithy"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    hi = _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_Strengthen", "initproperty", "FEquipIDHigh")
    lo = _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_Strengthen", "initproperty", "FEquipIDLow")
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    code, _lab = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("setproperty", hi),
        ("getlocal_0",), ("getlocal_2",), ("setproperty", lo),
        ("getlocal_0",), ("callproperty", traits["CheckEquipOnFieldHero"], 0), ("iftrue", "@fielded"),
        ("pushbyte", 1), ("returnvalue",),
        ("@fielded",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", traits["PerformPacket_CS_Enchant"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    uint = abc.qname("", "uint")
    mi = abc.add_method("TProcessorSmithy", "nwEnchant", [uint, uint], code, max_stack=5,
                        like="PerformPacket_CS_StrengthenColdTime")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwEnchant fails the check: {errs[:3]}")


def _add_nw_friend_add_by_name(abc):
    """TProcessorFriend.nwFriendAddByName(name:String) = the Friend window's Add-by-name flow
    (BtnInquiryOnClick sets FTypeInquiry = TYPE_Whitelist_Add, WindowEditorStringOnOK checks the
    name isn't a friend yet and VerificationAddFriend, sends ProcessorInquiryFriendIDReq(name) =
    CS_Friend_InquiryFriendIDReq [UTF name], sets FInquiryMode = MODE_INQUIRY_Internal; the reply
    SC_Friend_InquiryFriendIDRet [u32 error][u32 id0][u32 id1] then makes the client's own
    ProcessOperatingFriends(TYPE_Whitelist_Add, that player) = the add, confirmed by
    SC_Friend_ProcessFriendRet). Returns 4 = the Friend window isn't built in this load, 3 = already
    a friend, 5 = the friend list is full (the client's check), else 0 once the lookup is sent.
    direct.ALLOWED passes only names on the server's own player lists (rank list, arena board);
    Keshav 10-25 "add anyone you want", 12-03 "yes, build it" (a friend source for Vitality gifts)."""
    def m(meth, op, short):
        return _op_arg(abc, "TProcessorFriend", meth, op, short)
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    ok_ = "WindowEditorStringOnOK"
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",), ("@loaded",),
        ("getlocal_0",), ("getproperty", m(ok_, "getproperty", "FFriends")), ("getlocal_1",),
        ("callproperty", m(ok_, "callproperty", "GetDigestByName"), 1),
        ("iffalse", "@new"), ("pushbyte", 3), ("returnvalue",), ("@new",),
        ("getlocal_0",), ("getlex", m("BtnInquiryOnClick", "getlex", "TYPE_Whitelist_Add")),
        ("callproperty", m(ok_, "callproperty", "VerificationAddFriend"), 1),
        ("iftrue", "@room"), ("pushbyte", 5), ("returnvalue",), ("@room",),
        ("getlocal_0",), ("getlex", m("BtnInquiryOnClick", "getlex", "TYPE_Whitelist_Add")),
        ("initproperty", m("BtnInquiryOnClick", "initproperty", "FTypeInquiry")),
        ("getlocal_0",), ("getlocal_1",),
        ("callpropvoid", m(ok_, "callpropvoid", "ProcessorInquiryFriendIDReq"), 1),
        ("getlocal_0",), ("getlex", m(ok_, "getlex", "MODE_INQUIRY_Internal")),
        ("initproperty", m(ok_, "initproperty", "FInquiryMode")),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorFriend", "nwFriendAddByName", [abc.qname("", "String")], code,
                        max_stack=3, like="ProcessorRecommendFriendListReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwFriendAddByName fails the check: {errs[:3]}")


def _add_nw_friend_add(abc):
    """TProcessorFriend.nwFriendAdd(id0, id1): 4 = the Friend window isn't built in this load (the
    reply, SC_Friend_ProcessFriendRet, updates its lists), else 0 after CS_Friend_ProcessFriendReq
    [u8 1 = TYPE_Whitelist_Add][u16 1][u32 id0][u32 id1], the bytes ProcessOperatingFriends writes to
    add one player (Keshav 10-25: "yes add anyone you want"). modules/friends.py passes only players
    the server's recommend list named."""
    def m(op, short):
        return _op_arg(abc, "TProcessorFriend", "ProcessOperatingFriends", op, short)
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    w8, w16, w32 = m("callpropvoid", "writeByte"), m("callpropvoid", "writeShort"), m("callpropvoid", "writeUnsignedInt")
    data = m("getproperty", "Data")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",), ("@loaded",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Friend_ProcessFriendReq")),
        ("callproperty", m("callproperty", "PacketAcquire"), 1), ("coerce", m("coerce", "TPacket")),
        ("dup",), ("getproperty", data), ("pushbyte", 1), ("callpropvoid", w8, 1),
        ("dup",), ("getproperty", data), ("pushbyte", 1), ("callpropvoid", w16, 1),
        ("dup",), ("getproperty", data), ("getlocal_1",), ("callpropvoid", w32, 1),
        ("dup",), ("getproperty", data), ("getlocal_2",), ("callpropvoid", w32, 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", m("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorFriend", "nwFriendAdd", [u, u], code, max_stack=6,
                        like="ProcessorRecommendFriendListReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwFriendAdd fails the check: {errs[:3]}")


def _add_nw_recruit(abc):
    """Ninja Gacha (docs/gacha.md), methods on TProcessorRecruit, each 4 while the Gacha windows
    aren't built in this load (the client's own test in Mount: until the first open they don't exist
    and every reply but the shop's writes into them), else 0 after the client's own sender:
    nwRecruitInfo() = CS_Recruit_Info_Req + CS_Recruit_WarOrder_Info_Req (read-only, what opening
    sends); nwRecruitDraw(count) = PerformPacket_CS_Draw_Req(1, count): the standard tab only (type
    fixed here), one Common recruit scroll a draw; nwRecruitActivate(hero) / nwRecruitUpStar(hero) =
    the Archive's Activate / Ascend (free); nwRecruitGift(id) = the Ninjutsu Rewards' normal track
    (type 1 fixed here; never the top-up track); nwRecruitBuy(template, qty) = the shop's
    ProcessorOnMallBuy(null, qty, template) for shop points. modules/gacha.py checks the bag's
    scrolls, the server's card counts and the points before each call."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorRecruit"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorRecruit", "Mount", "getlex", "FIsResourcesLoadCompleted")
    gifts = _op_arg(abc, "TProcessorRecruit", "Mount", "getproperty", "FProcessorWindowRecruitLevelGifts")
    gcls = next(i for i, it in enumerate(abc.instances)
                if abc.mn(it["name"]).endswith("::TProcessorWindowRecruitLevelGifts"))
    reward = next(t["name"] for t in abc.instances[gcls]["traits"]
                  if t["kb"] & 0x0F == 1 and abc.short(t["name"]) == "PerformPacket_CS_WarOrder_Reward")
    guard = [("getlocal_0",), ("pushscope",)]
    done = [("pushbyte", 0), ("returnvalue",)]
    i, u = abc.qname("", "int"), abc.qname("", "uint")
    bodies = {
        "nwRecruitInfo": ([], [("getlocal_0",), ("callpropvoid", traits["PerformPacket_CS_Info_Req"], 0),
                               ("getlocal_0",), ("callpropvoid", traits["PerformPacket_CS_WarOrder_Info_Req"], 0)]),
        "nwRecruitDraw": ([i], [("getlocal_0",), ("pushbyte", 1), ("getlocal_1",),
                                ("callpropvoid", traits["PerformPacket_CS_Draw_Req"], 2)]),
        "nwRecruitActivate": ([i], [("getlocal_0",), ("getlocal_1",),
                                    ("callpropvoid", traits["PerformPacket_CS_Activate_Req"], 1)]),
        "nwRecruitUpStar": ([i], [("getlocal_0",), ("getlocal_1",),
                                  ("callpropvoid", traits["PerformPacket_CS_UpStar_Req"], 1)]),
        "nwRecruitGift": ([i], [("getlocal_0",), ("getproperty", gifts), ("getlocal_1",), ("pushbyte", 1),
                                ("callpropvoid", reward, 2)]),
        "nwRecruitBuy": ([u, u], [("getlocal_0",), ("pushnull",), ("getlocal_2",), ("getlocal_1",),
                                  ("callpropvoid", traits["ProcessorOnMallBuy"], 3)]),
    }
    for name, (params, call) in bodies.items():
        code, _l = abcfile.assemble(guard + call + done)
        mi = abc.add_method("TProcessorRecruit", name, params, code, max_stack=5, like="PerformPacket_CS_Draw_Req")
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_shops(abc):
    """Two more Points shops (docs/shops-plan.md), each the client's own ProcessorOnMallBuy(null, qty,
    template) = [u32 template][u32 qty], points only:
    TProcessorTopTeam.nwTopTeamBuy(row, qty): the Tournament's Ninja Badge shop (its window passes the
    PvpMall row id, not the item: the sample's Indentifier, where the other malls pass TemplateID); 4 until that
    shop window has been shown in this load (its reply writes the badge label FTF_NinjaPoint);
    nwTopTeamPoints(): its read-only balance request (what opening the shop sends), same guard.
    TProcessorSummonBattle.nwSummonBuy(template, qty): the Jinchuriki Battle Mall; Wave L guards
    PerformPacket_SC_SummonBattle_Info @52 on FIsResourcesLoadCompleted and FCurPageIndex defaults
    to 1, so zero-UI buys work cleanly on a fresh load without opening the Jinchuriki Battle window.
    direct.py allows only the items the modules buy; the modules check the balance covers price x qty first."""
    for cls_name in ("TProcessorTopTeam", "TProcessorSummonBattle"):
        cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::" + cls_name))
        traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
        u = abc.qname("", "uint")
        # Wave L null-guards both TProcessorTopTeam.UpdateNinjaPoint and
        # TProcessorSummonBattle.PerformPacket_SC_SummonBattle_Info @52 so neither window need be open.
        guard = [("getlocal_0",), ("pushscope",)]
        if cls_name == "TProcessorTopTeam":
            bodies = {"nwTopTeamBuy": ([u, u], [("getlocal_0",), ("pushnull",), ("getlocal_2",), ("getlocal_1",),
                                                ("callpropvoid", traits["ProcessorOnMallBuy"], 3)]),
                      "nwTopTeamPoints": ([], [("getlocal_0",),
                                               ("callpropvoid", traits["PerformPacket_CS_LoadPointShopInfo_Req"], 0)])}
        else:
            bodies = {"nwSummonBuy": ([u, u], [("getlocal_0",), ("pushnull",), ("getlocal_2",), ("getlocal_1",),
                                               ("callpropvoid", traits["ProcessorOnMallBuy"], 3)])}
        for name, (params, call) in bodies.items():
            code, _l = abcfile.assemble(guard + call + [("pushbyte", 0), ("returnvalue",)])
            mi = abc.add_method(cls_name, name, params, code, max_stack=5, like="ProcessorOnMallBuy")
            errs = abcfile.check_body(abc, abc.body_of[mi])
            if errs:
                raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_awaken(abc):
    """TProcessorWindowManAwaken.nwAwakenSynth(op, id, count, general) (docs/awaken-skills.md): 4 until
    the Synthesize panel is built in this game load (its reply handler writes into it; opening the
    Awakening window builds it), else 0 after the client's own
    PACKETID_C2S_Awaken_Synthesis_Skill_Info(op, id, count, "", count, general) = [op][id][count]
    [general]: op 0 makes `count` of skill `id` from its pieces (or 3 lower copies) and silver
    (SilverSynthesis x count; no gold field). modules/awaken.py sends only recipes the bag covers."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWindowManAwaken"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    panel = _op_arg(abc, "TProcessorWindowManAwaken", "Initilization", "getproperty", "FProcessorWindowManCombiningPanel")
    view = _op_arg(abc, "TProcessorWindowManCombiningPanel", "ChangePanel", "getproperty", "FProcessorLittleHeChengView")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",), ("getlocal_3",), ("pushstring", abc.string("")),
        ("getlocal_3",), ("getlocal", 4),
        ("callpropvoid", traits["PACKETID_C2S_Awaken_Synthesis_Skill_Info"], 6),
        ("pushbyte", 0), ("returnvalue",),
    ])
    i, u = abc.qname("", "int"), abc.qname("", "uint")
    mi = abc.add_method("TProcessorWindowManAwaken", "nwAwakenSynth", [i, u, i, i], code, max_stack=8,
                        like="PACKETID_C2S_Awaken_Exchange_Idolum_Info")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwAwakenSynth fails the check: {errs[:3]}")


def _add_nw_enlist(abc):
    """TProcessorSuperHero.nwEnlist(type:int, hero:uint): 4 until the Name Hall's resources are
    loaded in this game load (its reply handler updates the window unchecked; opening Ninja Club
    loads them), else 0 after the client's own HeroSLevel_CS_Enlist(type, hero) = CS_HeroSLevel_EnlistReq
    [u8 type][u32 hero], what the confirm's OK sends (TProcessorWindowSuperHero.ConfirmEnlist): type
    0 = Recruit (CONST_SUPERHERO.TypeEnlist), 1 = Upgrade (TypeAdvance), hero = the base ninja's
    id (the card's TSuperHero in both cases). No gold in it: the Name Hall's gold buy is a separate
    button. modules/namehall.py sends only goals the bag covers (ninjagoals.py)."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorSuperHero"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorSuperHero", "Mount", "getlex", "FIsResourcesLoadCompleted")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",),
        ("@loaded",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", traits["HeroSLevel_CS_Enlist"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorSuperHero", "nwEnlist", [abc.qname("", "int"), abc.qname("", "uint")], code,
                        max_stack=4, like="HeroSLevel_CS_Enlist")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwEnlist fails the check: {errs[:3]}")


def _add_nw_vault_take(abc):
    """TProcessorOrganization.nwVaultTake(hi, lo, template, qty): 0 after sending
    CS_Organization_AssignGulidDepotReq [i16 1][u32 uid hi][u32 uid lo][u32 template][u32 qty]
    [u32 member hi][u32 member lo], the writes TCompOrgBags.OnBtnOkClick makes for one Vault stack
    given to one member, with the member always this character (SLogicsCore.Character
    Identifier0/1): it can't give anything to anyone else. The reply handler needs no window (an
    error toast, or a Vault reload and the "given" toast). modules/guildvault.py passes only stacks
    the server's own Vault listing holds, in full, and only while the guild has one member."""
    def m(op, short):
        return _op_arg(abc, "TCompOrgBags", "OnBtnOkClick", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TCompOrgBags", "OnBtnOkClick")]["code"]) if a and n in
           ("callproperty", "callpropvoid", "coerce")}
    me = [("getlex", _op_arg(abc, "TProcessorWindowSuperHero", "InitHeroState", "getlex", "SLogicsCore")),
          ("getproperty", _op_arg(abc, "TProcessorWindowSuperHero", "InitHeroState", "getproperty", "Character"))]
    u32 = ("callpropvoid", ins["writeUnsignedInt"][0], 1)
    data = [("dup",), ("getproperty", m("getproperty", "Data"))]
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Organization_AssignGulidDepotReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        *data, ("pushbyte", 1), ("callpropvoid", ins["writeShort"][0], 1),
        *data, ("getlocal_1",), u32,
        *data, ("getlocal_2",), u32,
        *data, ("getlocal_3",), u32,
        *data, ("getlocal", 4), u32,
        *data, *me, ("getproperty", m("getproperty", "Identifier0")), u32,
        *data, *me, ("getproperty", m("getproperty", "Identifier1")), u32,
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorOrganization", "nwVaultTake", [u, u, u, u], code, max_stack=6,
                        like="PerformPacket_CS_LoadGulidDepotReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwVaultTake fails the check: {errs[:3]}")


def _add_nw_org_upgrade(abc):
    """TProcessorOrganization.nwOrgUpgrade(act_type:uint): sends CS_Organization_UpGradeReq
    [u32 act_type] (same bytes as TUIOrgActivityUpgrade.OnBtnOkClick). Guards
    PerformPacket_SC_Organization_UpGradeRet UI calls on FProcessorWindowOrganizationMain so it
    works zero-UI (FOrgBaseData is initialized in iinit). Uses Guild Assets (OrgMoney) only;
    no gold/silver path. direct.ALLOWED restricts act_type to (1, 2, 4) (main guild / camp)."""
    b_ug = abc.body_of[abc.find_method("TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeRet")]
    fwin_main = _op_arg(abc, "TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeRet",
                        "getproperty", "FProcessorWindowOrganizationMain")
    ins_ug = list(abcfile.decode(b_ug["code"]))
    idx_ug = next(i for i in range(1, len(ins_ug))
                  if ins_ug[i][2] == "getproperty" and ins_ug[i][3][0] == fwin_main
                  and ins_ug[i - 1][2] == "getlocal_0")
    off_ug = ins_ug[idx_ug - 1][0]
    g_ug, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", fwin_main), ("iftrue", "@ok"), ("returnvoid",), ("@ok",),
    ])
    abcfile.insert_code(b_ug, off_ug, g_ug)
    if abcfile.check_body(abc, b_ug):
        raise ValueError(f"PerformPacket_SC_Organization_UpGradeRet guard failed: {abcfile.check_body(abc, b_ug)[:3]}")

    def m(op, short):
        return _op_arg(abc, "TUIOrgActivityUpgrade", "OnBtnOkClick", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TUIOrgActivityUpgrade", "OnBtnOkClick")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Organization_UpGradeReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorOrganization", "nwOrgUpgrade", [u], code, max_stack=6,
                        like="PerformPacket_CS_LoadGulidDepotReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwOrgUpgrade fails the check: {errs[:3]}")


def _add_nw_org_tech(abc):
    """TProcessorOrganization.nwOrgTech(skill_type:uint): sends CS_Organization_UpGradeGuildTechReq
    [u32 skill_type] (same bytes as TProcessorWindowOrganizationActivity.ProcessorOnBtnLearnClick).
    Guards PerformPacket_SC_Organization_UpGradeGuildTechRet UI calls on window refs while still
    firing FUpdateHerosPower / FOnUserTotalFightingPowerReq callbacks zero-UI. Uses Guild Feats
    (OrgExploit) only; no gold/silver path. direct.ALLOWED restricts skill_type to 1..5."""
    b_tc = abc.body_of[abc.find_method("TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeGuildTechRet")]
    fwin_act = _op_arg(abc, "TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeGuildTechRet",
                       "getproperty", "FProcessorWindowOrganizationActivity")
    fwin_main = _op_arg(abc, "TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeGuildTechRet",
                        "getproperty", "FProcessorWindowOrganizationMain")
    fupd_pwr = _op_arg(abc, "TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeGuildTechRet",
                       "getproperty", "FUpdateHerosPower")
    fon_bp = _op_arg(abc, "TProcessorOrganization", "PerformPacket_SC_Organization_UpGradeGuildTechRet",
                     "getproperty", "FOnUserTotalFightingPowerReq")
    ins_tc = list(abcfile.decode(b_tc["code"]))
    idx_tc = next(i for i in range(1, len(ins_tc))
                  if ins_tc[i][2] == "getproperty" and ins_tc[i][3][0] == fwin_act
                  and ins_tc[i - 1][2] == "getlocal_0")
    off_tc = ins_tc[idx_tc - 1][0]
    g_tc, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", fwin_act), ("iffalse", "@no_ui"),
        ("getlocal_0",), ("getproperty", fwin_main), ("iftrue", "@ok"),
        ("@no_ui",),
        ("getlocal_0",), ("getproperty", fupd_pwr), ("pushnull",), ("ifeq", "@no_hp"),
        ("getlocal_0",), ("getlocal_0",), ("callpropvoid", fupd_pwr, 1),
        ("@no_hp",),
        ("getlocal_0",), ("getproperty", fon_bp), ("pushnull",), ("ifeq", "@no_bp"),
        ("getlocal_0",), ("getlocal_0",), ("callpropvoid", fon_bp, 1),
        ("@no_bp",),
        ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_tc, off_tc, g_tc)
    if abcfile.check_body(abc, b_tc):
        raise ValueError(f"PerformPacket_SC_Organization_UpGradeGuildTechRet guard failed: {abcfile.check_body(abc, b_tc)[:3]}")

    def m(op, short):
        return _op_arg(abc, "TProcessorWindowOrganizationActivity", "ProcessorOnBtnLearnClick", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TProcessorWindowOrganizationActivity", "ProcessorOnBtnLearnClick")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Organization_UpGradeGuildTechReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorOrganization", "nwOrgTech", [u], code, max_stack=6,
                        like="PerformPacket_CS_LoadGulidDepotReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwOrgTech fails the check: {errs[:3]}")


def _add_nw_guild_fruit_pick(abc):
    """TProcessorOrganization.nwGuildFruitPick(): sends empty CS_Organization_PickGuildFruitReq
    (Guild Mystic Fruit #5; no currency, no UI widgets touched)."""
    def m(op, short):
        return _op_arg(abc, "TProcessorOrganization", "ProcessorPickFruitOnClick", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TProcessorOrganization", "ProcessorPickFruitOnClick")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Organization_PickGuildFruitReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorOrganization", "nwGuildFruitPick", [], code, max_stack=6,
                        like="PerformPacket_CS_LoadGulidDepotReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwGuildFruitPick fails the check: {errs[:3]}")


def _add_nw_pet_train_soul(abc):
    """TProcessorPet.nwPetTrainSoul(count:uint): calls TProcessorPet.ProcessorTrainSoul(count)
    (no UI widgets touched). channeling.py strictly caps count to main-bag 14100021 Soul Refining
    Pills and checks gold/coupons unchanged."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorPet"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",),
        ("callpropvoid", traits["ProcessorTrainSoul"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorPet", "nwPetTrainSoul", [u], code, max_stack=4,
                        like="ProcessorTrainSoul")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwPetTrainSoul fails the check: {errs[:3]}")


def _add_nw_fps(abc):
    """TProcessorLobby.nwSetFps(fps:int) and nwSetQuality(qual:String): client-side runtime scaling
    of stage.frameRate and stage.quality (no packet)."""
    q = lambda n: abc.qname("", n)  # noqa: E731
    code_fps, lf = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("@try",),
        ("getlocal_0",), ("getproperty", q("stage")), ("getlocal_1",), ("setproperty", q("frameRate")),
        ("getlocal_0",), ("getproperty", q("stage")), ("getproperty", q("frameRate")), ("returnvalue",),
        ("@tryend",),
        ("@catch",), ("pop",), ("pushbyte", -1), ("returnvalue",),
    ])
    mi_fps = abc.add_method("TProcessorLobby", "nwSetFps", [q("int")], code_fps, max_stack=4,
                            like="PacketRegisterRoutines",
                            exceptions=[[lf["@try"], lf["@tryend"], lf["@catch"], 0, 0]])
    errs = abcfile.check_body(abc, abc.body_of[mi_fps])
    if errs:
        raise ValueError(f"nwSetFps fails the check: {errs[:3]}")

    code_q, lq = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("@try",),
        ("getlocal_0",), ("getproperty", q("stage")), ("getlocal_1",), ("setproperty", q("quality")),
        ("getlocal_0",), ("getproperty", q("stage")), ("getproperty", q("quality")), ("returnvalue",),
        ("@tryend",),
        ("@catch",), ("pop",), ("pushstring", abc.string("")), ("returnvalue",),
    ])
    mi_q = abc.add_method("TProcessorLobby", "nwSetQuality", [q("String")], code_q, max_stack=4,
                          like="PacketRegisterRoutines",
                          exceptions=[[lq["@try"], lq["@tryend"], lq["@catch"], 0, 0]])
    errs = abcfile.check_body(abc, abc.body_of[mi_q])
    if errs:
        raise ValueError(f"nwSetQuality fails the check: {errs[:3]}")


def _add_nw_awaken_equip(abc):
    """TProcessorWindowManAwaken.nwAwakenEquip(hero:uint, skill:int, off:int) (docs/awaken-skills.md
    section 6): what a click in the Awaken panel does. 4 = the skill panel isn't built in this game
    load (its FThisPanel; the reply handler updates it unchecked), 2 = no such hero, 3 = no such
    skill; else 0 after the panel's own click path: FCurrentRole = the hero, then FBackClickB(cell)
    (a list cell: equip, flag 0) or FBackClickC(cell) (a filled slot: take off, flag 1) with
    cell = new AwakenDateCELL().SetValueById(skill), which set CurAwakenDateCELL / CurType for the
    reply's SetIdForHero and send PACKETID_C2S_Awaken_OnOff_Skill_Info [hero][skill][flag]. No
    dialog and no currency in it. modules/awaken.py passes formation ninjas and skills the awaken bag
    (equip) or the ninja's slot (take off) holds, one at a time."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWindowManSkillPanel"))
    ptraits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}

    def m(cls_, meth, op, short):
        return _op_arg(abc, cls_, meth, op, short)
    panel = m("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_OnOff_Skill_Info", "getproperty",
              "FProcessorWindowManSkillPanel")
    built = m("TProcessorWindowManSkillPanel", "HandleClick", "getproperty", "FThisPanel")
    role = m("TProcessorWindowManSkillPanel", "FBackClickB", "getproperty", "FCurrentRole")
    sh = "TProcessorWindowSuperHero", "InitHeroState"
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", panel), ("dup",), ("iffalse", "@nopanel"),
        ("dup",), ("getproperty", built), ("iffalse", "@nopanel"),
        ("setlocal", 4),
        ("getlex", m(*sh, "getlex", "SLogicsCore")), ("getproperty", m(*sh, "getproperty", "Character")),
        ("getproperty", m(*sh, "getproperty", "Heros")), ("getlocal_1",),
        ("callproperty", m(*sh, "callproperty", "GetHeroByIdentifier"), 1),
        ("dup",), ("iffalse", "@nohero"), ("setlocal", 5),
        ("findpropstrict", m("AwakenLogicDate", "CloneCell", "findpropstrict", "AwakenDateCELL")),
        ("constructprop", m("AwakenLogicDate", "CloneCell", "constructprop", "AwakenDateCELL"), 0),
        ("dup",), ("getlocal_2",), ("callpropvoid", m("AwakenLogicDate", "CloneCell", "callpropvoid", "SetValueById"), 1),
        ("dup",), ("getproperty", m("TProcessorWindowManSkillPanel", "SetIdForHero", "getproperty", "AwakenSkillDate")),
        ("iffalse", "@nocell"),
        ("dup",), ("getproperty", m("AwakenLogicDate", "CloneCell", "getproperty", "AwakenConfigDate")),
        ("iffalse", "@nocell"),
        ("setlocal", 6),
        ("getlocal", 4), ("getlocal", 5), ("setproperty", role),
        ("getlocal_3",), ("iftrue", "@off"),
        ("getlocal", 4), ("getlocal", 6), ("callpropvoid", ptraits["FBackClickB"], 1), ("jump", "@done"),
        ("@off",),
        ("getlocal", 4), ("getlocal", 6), ("callpropvoid", ptraits["FBackClickC"], 1),
        ("@done",), ("pushbyte", 0), ("returnvalue",),
        ("@nopanel",), ("pop",), ("pushbyte", 4), ("returnvalue",),
        ("@nohero",), ("pop",), ("pushbyte", 2), ("returnvalue",),
        ("@nocell",), ("pop",), ("pushbyte", 3), ("returnvalue",),
    ])
    i, u = abc.qname("", "int"), abc.qname("", "uint")
    mi = abc.add_method("TProcessorWindowManAwaken", "nwAwakenEquip", [u, i, i], code, max_stack=5,
                        like="PACKETID_C2S_Awaken_Exchange_Idolum_Info")
    abc.body_of[mi]["locals"] = 7
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwAwakenEquip fails the check: {errs[:3]}")


def _add_nw_jade(abc):
    """Two TProcessorJade methods, each 4 until the Jade window's resources are loaded in this game
    load (both replies set the window's ResultCode and Update() it unchecked; opening Jade loads
    them), else 0 after the client's own sender with the arguments the window's clicks pass
    (TJadeMosaic):
    - nwJadeOn(hero, jade0, jade1, gear0, gear1) = PacketPerform_C2S_EquipJadeMount: a click on a
      bag jade inlays it into the shown piece (hero 0 = a piece in the bag);
    - nwJadeOff(hero, gear0, gear1, hole) = PacketPerform_C2S_EquipJadeUnmount: a click on a socket
      takes out the jade at that index of the piece's jades (GiftedStoneItems); the sender then
      looks the piece up on that hero, so both must be real (modules/jades.py passes the tap's).
    Free, no dialog (docs: jades module)."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorJade"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    u, i = abc.qname("", "uint"), abc.qname("", "int")
    for name, sender, params in (("nwJadeOn", "PacketPerform_C2S_EquipJadeMount", [u, u, u, u, u]),
                                 ("nwJadeOff", "PacketPerform_C2S_EquipJadeUnmount", [u, u, u, i])):
        code, _l = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlocal_0",), *[("getlocal", k) for k in range(1, len(params) + 1)],
            ("callpropvoid", traits[sender], len(params)),
            ("pushbyte", 0), ("returnvalue",),
        ])
        mi = abc.add_method("TProcessorJade", name, params, code, max_stack=len(params) + 2, like=sender)
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_star(abc):
    """TProcessorGeneralStar.nwStarPoint() = this.OnPointClick(null): the empty CS_GeneralStar_PointReq
    a click on the scroll's glowing point sends (the server lights the next point in order; the
    packet names none). Keshav 10-28: "it has the s ability but it is not using it": the glow finder
    took the lit cyan swirls for the next point and missed the square skill node Kou 6."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorGeneralStar"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    code, _lab = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("callpropvoid", traits["OnPointClick"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorGeneralStar", "nwStarPoint", [], code, max_stack=3, like="OnPointClick")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwStarPoint fails the check: {errs[:3]}")


def _add_nw_mem(abc):
    """Two read-only TProcessorLobby methods for the Flash memory work (Keshav 10-28: "find a
    permanent fix for the flash issue, reloading disturbs the flow of the play"). Neither sends
    anything to the server or touches the game:
    - nwMem(): "total,private,free" = flash.system.System.totalMemoryNumber (the ActionScript heap in
      use), privateMemory (the whole player) and freeMemory (heap allocated but unused), bytes;
    - nwGC(): System.pauseForGCIfCollectionImminent(0) (finish the collection cycle now) and
      System.gc(), then the same three numbers."""
    sysq = abc.qname("flash.system", "System")

    def mem():
        out = []
        for i, prop in enumerate(("totalMemoryNumber", "privateMemory", "freeMemory")):
            if i:
                out += [("pushstring", abc.string(",")), ("add",)]
            out += [("getlex", sysq), ("getproperty", abc.qname("", prop)), ("convert_s",)]
            if i:
                out += [("add",)]
        return out
    for name, pre in (("nwMem", []),
                      ("nwGC", [("getlex", sysq), ("pushbyte", 0), ("convert_d",),
                                ("callpropvoid", abc.qname("", "pauseForGCIfCollectionImminent"), 1),
                                ("getlex", sysq), ("callpropvoid", abc.qname("", "gc"), 0)])):
        code, _lab = abcfile.assemble([("getlocal_0",), ("pushscope",)] + pre + mem() + [("returnvalue",)])
        mi = abc.add_method("TProcessorLobby", name, [], code, max_stack=4, like="PacketRegisterRoutines")
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


# the client's resource repositories (SResourcesCore getters): the SWF ones never release what they
# load (only TResourceRepositoryTexture sets FIsAutoRelease), the texture ones release per module
RES_REPOS = ["TexturesSwfVital", "TexturesSwfLobby", "TexturesSwfBattle", "TexturesSwfCommon",
             "TexturesSwfPlot", "TexturesSwfSkill", "TexturesModel", "TexturesLobby", "TexturesLargeIcon",
             "TexturesMiddlePic", "TexturesHeadIcon", "TexturesInventory", "TexturesSkillIcon"]


def _add_nw_res(abc):
    """TProcessorLobby.nwRes(): "n,n,..." = KnownIdentifiers.length of each RES_REPOS repository, in
    that order (read-only, no packet): which cache grows with Flash's memory (10-29: memory stays
    flat while the bot reuses windows and rises with every window or fight scene opened for the first
    time in a game load)."""
    core = _op_arg(abc, "TProcessorWindowSuperHero", "InitHeroInfor", "getlex", "SResourcesCore")
    repo_cls = next(it for it in abc.instances if abc.mn(it["name"]).endswith("::TResourceRepository"))
    # the getter is in the client's ResourcesSpace namespace, not public (10-29: a public name threw)
    known = next(t["name"] for t in repo_cls["traits"] if abc.short(t["name"]) == "KnownIdentifiers")
    out = []
    for i, repo in enumerate(RES_REPOS):
        out += [("getlex", core), ("getproperty", abc.qname("", repo)),
                ("getproperty", known), ("getproperty", abc.qname("", "length")),
                ("convert_s",)]
        if i:
            out += [("add",)]
        if i < len(RES_REPOS) - 1:
            out += [("pushstring", abc.string(",")), ("add",)]
    code, _lab = abcfile.assemble([("getlocal_0",), ("pushscope",)] + out + [("returnvalue",)])
    mi = abc.add_method("TProcessorLobby", "nwRes", [], code, max_stack=4, like="PacketRegisterRoutines")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwRes fails the check: {errs[:3]}")


def _add_nw_disp(abc):
    """TProcessorLobby.nwDisp(): "objects,hidden,clips,playing,playing_hidden,enterframe,
    enterframe_hidden,ms" over the whole display tree from the stage (read-only, no packet; Keshav
    10-29: "the game gets slower, in fact more menus you open worse the lag"). Every lobby window
    the game ever opened stays in TProcessorLobby.FProcessorsWindows, only set visible=false by
    ProcessorWindowsSwitch; this counts what is left under hidden ones: MovieClips whose timeline
    still plays (isPlaying, more than one frame) and objects with an enterFrame listener
    (hasEventListener), both still run every frame while hidden. ms = the walk's own time.
    Any error returns its text."""
    q, s = (lambda n: abc.qname("", n)), abc.string
    gt = abc.qname("flash.utils", "getTimer")
    items = [("getlocal_0",), ("pushscope",),
             ("findpropstrict", gt), ("callproperty", gt, 0), ("setlocal", 14),
             ("@try",),
             ("newarray", 0), ("setlocal_1",), ("newarray", 0), ("setlocal_2",),
             ("getlocal_1",), ("getlocal_0",), ("getproperty", q("stage")), ("callpropvoid", q("push"), 1),
             ("getlocal_2",), ("pushfalse",), ("callpropvoid", q("push"), 1)]
    for k in range(7, 14):
        items += [("pushbyte", 0), ("setlocal", k)]
    items += [
        ("@loop",), ("label",),
        ("getlocal_1",), ("getproperty", q("length")), ("pushbyte", 0), ("ifngt", "@done"),
        ("getlocal_1",), ("callproperty", q("pop"), 0), ("setlocal_3",),
        ("getlocal_2",), ("callproperty", q("pop"), 0), ("convert_b",), ("setlocal", 4),
        ("getlocal", 4), ("iftrue", "@h"),              # hidden = an ancestor or itself not visible
        ("getlocal_3",), ("getproperty", q("visible")), ("not",), ("setlocal", 4),
        ("@h",),
        ("inclocal_i", 7),
        ("getlocal", 4), ("iffalse", "@v"), ("inclocal_i", 8), ("@v",),
        ("getlocal_3",), ("pushstring", s("enterFrame")), ("callproperty", q("hasEventListener"), 1),
        ("iffalse", "@noef"),
        ("inclocal_i", 12), ("getlocal", 4), ("iffalse", "@noef"), ("inclocal_i", 13),
        ("@noef",),
        ("getlocal_3",), ("getlex", abc.qname("flash.display", "MovieClip")), ("istypelate",),
        ("iffalse", "@notmc"),
        ("inclocal_i", 9),
        ("getlocal_3",), ("getproperty", q("totalFrames")), ("pushbyte", 1), ("ifngt", "@notmc"),
        ("getlocal_3",), ("getproperty", q("isPlaying")), ("iffalse", "@notmc"),
        ("inclocal_i", 10), ("getlocal", 4), ("iffalse", "@notmc"), ("inclocal_i", 11),
        ("@notmc",),
        ("getlocal_3",), ("getlex", abc.qname("flash.display", "DisplayObjectContainer")), ("istypelate",),
        ("iffalse", "@loop"),
        ("getlocal_3",), ("getproperty", q("numChildren")), ("setlocal", 6),
        ("pushbyte", 0), ("setlocal", 5),
        ("@cl",), ("label",),
        ("getlocal", 5), ("getlocal", 6), ("ifnlt", "@loop"),
        ("getlocal_1",), ("getlocal_3",), ("getlocal", 5), ("callproperty", q("getChildAt"), 1),
        ("callpropvoid", q("push"), 1),
        ("getlocal_2",), ("getlocal", 4), ("callpropvoid", q("push"), 1),
        ("inclocal_i", 5), ("jump", "@cl"),
        ("@done",)]
    for k in range(7, 14):
        items += [("getlocal", k), ("convert_s",)] + ([("add",)] if k > 7 else []) + [("pushstring", s(",")), ("add",)]
    items += [("findpropstrict", gt), ("callproperty", gt, 0), ("getlocal", 14), ("subtract",), ("convert_s",),
              ("add",), ("returnvalue",),
              ("@tryend",),
              ("@catch",), ("convert_s",), ("returnvalue",)]
    code, lab = abcfile.assemble(items)
    mi = abc.add_method("TProcessorLobby", "nwDisp", [], code, max_stack=5, like="PacketRegisterRoutines",
                        exceptions=[[lab["@try"], lab["@tryend"], lab["@catch"], 0, 0]])
    abc.body_of[mi]["locals"] = 15
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwDisp fails the check: {errs[:3]}")


def _add_nw_orange(abc):
    """Weapon Guide ("Redeem Rare Orange Set", 10-30 to 11-08: "Players are given 3 free chances to
    draw prizes every day" in its Treasure House). Two TProcessorOrangeEquipment methods:
    - nwOrangeFreeTimes(): the event's free draws left (TOrangeEquipment.FreeTimes, from the
      server's info reply), -1 before the event window has its data;
    - nwOrangeFree(): what the Treasure House's free box "Get" button does
      (TProcessorWindowOrangeEquipmentBuy.ProcessorOnGetBox: BTN_Get -> FOnGetBox(-1, -1) =
      ProcessorOnBuyUp(-1, -1) -> CS_BaseActivity_BuyBoxReq [activity][the free box's template]),
      only while FreeTimes > 0, the same test that gives the button its buttonMode
      (UpdateFreeBox), and no draw is waiting for its reply (FBeClicked). 4 = the event window isn't
      loaded, 2 = no event data, 3 = no free draw left, 5 = a draw is in flight, else 0 after the
      send. The paid boxes (gold, behind FORMAT_ConfirmGold) are never reached from here."""
    m = lambda cls, meth, op, short: _op_arg(abc, cls, meth, op, short)  # noqa: E731
    pr = "TProcessorOrangeEquipment", "ProcessorOnBuyUp"
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorOrangeEquipment"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    data = m(*pr, "getproperty", "FOrangeEquipment")
    free = m("TProcessorWindowOrangeEquipmentBuy", "UpdateFreeBox", "getproperty", "FreeTimes")
    busy = m(*pr, "getproperty", "FBeClicked")
    for name, items in (
            ("nwOrangeFreeTimes", [
                ("getlocal_0",), ("getproperty", data), ("dup",), ("iffalse", "@none"),
                ("getproperty", free), ("returnvalue",),
                ("@none",), ("pop",), ("pushbyte", 255), ("returnvalue",)]),   # pushbyte sign-extends: -1
            ("nwOrangeFree", [
                ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",),
                ("@loaded",),
                ("getlocal_0",), ("getproperty", data), ("dup",), ("iffalse", "@none"),
                ("getproperty", free), ("pushbyte", 0), ("ifngt", "@nofree"),
                ("getlocal_0",), ("getproperty", busy), ("iftrue", "@busy"),
                # pushbyte sign-extends: the client's "255" is -1 (10-30..11-04 pushshort 255 threw: no draws)
                ("getlocal_0",), ("pushbyte", 255), ("pushbyte", 255), ("callpropvoid", traits["ProcessorOnBuyUp"], 2),
                ("pushbyte", 0), ("returnvalue",),
                ("@none",), ("pop",), ("pushbyte", 2), ("returnvalue",),
                ("@nofree",), ("pushbyte", 3), ("returnvalue",),
                ("@busy",), ("pushbyte", 5), ("returnvalue",)])):
        code, _l = abcfile.assemble([("getlocal_0",), ("pushscope",)] + items)
        mi = abc.add_method("TProcessorOrangeEquipment", name, [], code, max_stack=4, like="ProcessorOnBuyUp")
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")


def _add_nw_kage(abc):
    """Five Kages (10/30-11/3, TProcessorWanSheng2), Keshav 10-30: a watcher that uses Energy Scrolls
    if any ever come for free, never gold. Every action of the event sends the same
    CS_AllActivity_Req(type, [index]) through ProcessorOnGetBoxUp, and the server charges gold for an
    attack when the scrolls are short (the client's gold path only adds a confirmation), so this
    takes each one only under the client's own free-path test, read from its state (FWanSheng2):
    - nwKage(1, i): attack with Sweet i (ProcessorOnSweetUp's free path): Status STATUS_CANGET and
      Score > Price (strictly: the client's test) -> GetBoxUp(ACTIVITY_1_GET_SWEET, i + 1);
    - nwKage(2, i): Kage i's kill box (ProcessorOnIconUp): BossList[i].Count > 0 ->
      GetBoxUp(ACTIVITY_1_GET_KILL_BOX, i + 1);
    - nwKage(3, i): Kage Shop item i (ProcessorOnExchangeUp): LimitCount > 0 and
      ShopExchangePoint >= Price -> GetBoxUp(ACTIVITY_1_EXCHANGE_ITEM, i + 1).
    4 = the window isn't loaded, 2 = no data / no such entry / unknown op, 3 = its test says no,
    5 = a reply or an animation is pending (FBeClicked / FIsPlaying), else 0 after the send.
    nwKageInfo(): "Score,ShopExchangePoint" (Energy Scrolls, Kage Spirit), "" without data.
    Never reached from here: eggs (200 gold), 10 Attacks, refreshes, the hero exchange, top-up boxes."""
    m = lambda meth, op, short: _op_arg(abc, "TProcessorWanSheng2", meth, op, short)  # noqa: E731
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWanSheng2"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    data = m("ProcessorOnSweetUp", "getproperty", "FWanSheng2")
    clicked = m("ProcessorOnGetBoxUp", "getproperty", "FBeClicked")
    playing = m("ProcessorOnSweetUp", "getproperty", "FIsPlaying")
    sweets, status = m("ProcessorOnSweetUp", "getproperty", "SweetList"), m("ProcessorOnSweetUp", "getproperty", "Status")
    score, price = m("ProcessorOnSweetUp", "getproperty", "Score"), m("ProcessorOnSweetUp", "getproperty", "Price")
    bosses, count = m("ProcessorOnIconUp", "getproperty", "BossList"), m("ProcessorOnIconUp", "getproperty", "Count")
    shop, limit = m("ProcessorOnExchangeUp", "getproperty", "ShopExchangeItems"), m("ProcessorOnExchangeUp", "getproperty", "LimitCount")
    spirit, sprice = m("ProcessorOnExchangeUp", "getproperty", "ShopExchangePoint"), m("ProcessorOnExchangeUp", "getproperty", "Price")
    idx = m("ProcessorOnSweetUp", "getproperty", "[]")
    length = abc.qname("", "length")
    getbox = traits["ProcessorOnGetBoxUp"]
    # locals: 1 op, 2 index, 3 data, 4 entry
    items = [("getlocal_0",), ("pushscope",),
             ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",),
             ("@loaded",),
             ("getlocal_0",), ("getproperty", data), ("dup",), ("iffalse", "@none"), ("setlocal_3",),
             ("getlocal_0",), ("getproperty", clicked), ("iftrue", "@busy"),
             ("getlocal_0",), ("getproperty", playing), ("iftrue", "@busy"),
             ("getlocal_2",), ("pushbyte", 0), ("iflt", "@bad"),
             # op 1: attack with Sweet i
             ("getlocal_1",), ("pushbyte", 1), ("ifne", "@op2"),
             ("getlocal_2",), ("getlocal_3",), ("getproperty", sweets), ("getproperty", length), ("ifnlt", "@bad"),
             ("getlocal_3",), ("getproperty", sweets), ("getlocal_2",), ("getproperty", idx), ("setlocal", 4),
             ("getlocal", 4), ("getproperty", status), ("pushbyte", 1), ("ifne", "@no"),
             ("getlocal_3",), ("getproperty", score), ("getlocal", 4), ("getproperty", price), ("ifngt", "@no"),
             ("getlocal_0",), ("pushbyte", 6), ("getlocal_2",), ("increment_i",), ("callpropvoid", getbox, 2),
             ("pushbyte", 0), ("returnvalue",),
             # op 2: a Kage's kill box
             ("@op2",),
             ("getlocal_1",), ("pushbyte", 2), ("ifne", "@op3"),
             ("getlocal_2",), ("getlocal_3",), ("getproperty", bosses), ("getproperty", length), ("ifnlt", "@bad"),
             ("getlocal_3",), ("getproperty", bosses), ("getlocal_2",), ("getproperty", idx), ("getproperty", count),
             ("pushbyte", 0), ("ifngt", "@no"),
             ("getlocal_0",), ("pushbyte", 8), ("getlocal_2",), ("increment_i",), ("callpropvoid", getbox, 2),
             ("pushbyte", 0), ("returnvalue",),
             # op 3: a Kage Shop item for Kage Spirit
             ("@op3",),
             ("getlocal_1",), ("pushbyte", 3), ("ifne", "@bad"),
             ("getlocal_2",), ("getlocal_3",), ("getproperty", shop), ("getproperty", length), ("ifnlt", "@bad"),
             ("getlocal_3",), ("getproperty", shop), ("getlocal_2",), ("getproperty", idx), ("setlocal", 4),
             ("getlocal", 4), ("getproperty", limit), ("pushbyte", 0), ("ifngt", "@no"),
             ("getlocal_3",), ("getproperty", spirit), ("getlocal", 4), ("getproperty", sprice), ("ifnge", "@no"),
             ("getlocal_0",), ("pushbyte", 9), ("getlocal_2",), ("increment_i",), ("callpropvoid", getbox, 2),
             ("pushbyte", 0), ("returnvalue",),
             ("@none",), ("pop",), ("pushbyte", 2), ("returnvalue",),
             ("@bad",), ("pushbyte", 2), ("returnvalue",),
             ("@no",), ("pushbyte", 3), ("returnvalue",),
             ("@busy",), ("pushbyte", 5), ("returnvalue",)]
    code, _l = abcfile.assemble(items)
    i = abc.qname("", "int")
    mi = abc.add_method("TProcessorWanSheng2", "nwKage", [i, i], code, max_stack=5, like="ProcessorOnGetBoxUp")
    abc.body_of[mi]["locals"] = 5
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwKage fails the check: {errs[:3]}")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", data), ("dup",), ("iffalse", "@none"), ("setlocal_1",),
        ("getlocal_1",), ("getproperty", score), ("convert_s",), ("pushstring", abc.string(",")), ("add",),
        ("getlocal_1",), ("getproperty", spirit), ("convert_s",), ("add",), ("returnvalue",),
        ("@none",), ("pop",), ("pushstring", abc.string("")), ("returnvalue",)])
    mi = abc.add_method("TProcessorWanSheng2", "nwKageInfo", [], code, max_stack=4, like="ProcessorOnGetBoxUp")
    abc.body_of[mi]["locals"] = 2
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwKageInfo fails the check: {errs[:3]}")


def _add_nw_mail_receive(abc):
    """TProcessorMail.nwMailReceive(high:uint, low:uint): zero-UI replicate of
    TProcessorMail.ProcessorOnReceiveAccessory @32..177 (sets FIndexList, sends
    CS_Mail_GetAttachmentReq [i16 1][u32 high][u32 low]), bypassing WindowsReset() which pops the
    Mail window open. Guards TProcessorWindowMail.{SetBtnLock, Update} @2 on FIsResourcesLoadCompleted."""
    m = lambda cls, meth, op, short: _op_arg(abc, cls, meth, op, short)  # noqa: E731
    bu = "TProcessorWindowMail", "ButtonReceiveAccessoryOnClick"
    rx = "TProcessorMail", "ProcessorOnReceiveAccessory"
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    for mname in ("SetBtnLock", "Update"):
        b_m = abc.body_of[abc.find_method("TProcessorWindowMail", mname)]
        g_m, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b_m, 2, g_m)
        if abcfile.check_body(abc, b_m):
            raise ValueError(f"TProcessorWindowMail.{mname} guard failed: {abcfile.check_body(abc, b_m)[:3]}")
    b_m = abc.body_of[abc.find_method("TProcessorMail", "PerformPacket_SC_Mail_GetAttachmentRep")]
    pne_mn = next(t["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TProcessorMail")
                  for t in it["traits"] if (t["kb"] & 0x0F) == 1 and abc.short(t["name"]) == "PlayNewMailEffect")
    c_pne, _lp = abcfile.assemble([("getlocal_0",), ("callpropvoid", pne_mn, 0)])
    abcfile.insert_code(b_m, 339, c_pne)
    if abcfile.check_body(abc, b_m):
        raise ValueError(f"PerformPacket_SC_Mail_GetAttachmentRep ring refresh failed: {abcfile.check_body(abc, b_m)[:3]}")
    u = abc.qname("", "uint")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m(*bu, "getlex", "Vector")), ("getlex", m(*bu, "getlex", "UInt64")), ("applytype", 1),
        ("construct", 0), ("setlocal_3",),
        ("findpropstrict", m(*rx, "findpropstrict", "UInt64")), ("constructprop", m(*rx, "constructprop", "UInt64"), 0),
        ("dup",), ("getlocal_1",), ("setproperty", m(*rx, "setproperty", "High")),
        ("dup",), ("getlocal_2",), ("setproperty", m(*rx, "setproperty", "Low")),
        ("setlocal", 4),
        ("getlocal_3",), ("getlocal", 4), ("callpropvoid", m(*bu, "callpropvoid", "push"), 1),
        ("getlocal_0",), ("getlocal_3",), ("setproperty", m(*rx, "initproperty", "FIndexList")),
        ("getlex", m(*rx, "getlex", "SNetworkCore")), ("getlex", m(*rx, "getlex", "CONST_NETWORK")),
        ("getproperty", m(*rx, "getproperty", "PACKETID_CS_Mail_GetAttachmentReq")),
        ("callproperty", m(*rx, "callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal", 5),
        ("getproperty", m(*rx, "getproperty", "Data")), ("dup",),
        ("pushbyte", 1), ("callpropvoid", m(*rx, "callpropvoid", "writeShort"), 1), ("dup",),
        ("getlocal_1",), ("callpropvoid", m(*rx, "callpropvoid", "writeUnsignedInt"), 1),
        ("getlocal_2",), ("callpropvoid", m(*rx, "callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", m(*rx, "getlex", "SNetworkCore")), ("getproperty", m(*rx, "getproperty", "Transceiver")),
        ("getlocal", 5), ("callpropvoid", m(*rx, "callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorMail", "nwMailReceive", [u, u], code, max_stack=5, like="ProcessorOnReceiveAccessory")
    abc.body_of[mi]["locals"] = 6
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwMailReceive fails the check: {errs[:3]}")


def _add_nw_unload_all(abc):
    """TProcessorHeros.nwUnloadAll(hero:uint): what the Ninjas window's unequip-all button
    (TProcessorWindowHeros.BtnAllUnloadOnClick) sends, for the ninja with that id (the button takes
    the shown one). Per collection the ninja wears (AccessoryMounted, EquipmentsMounted,
    TalismansMounted), when it holds anything: Perform_CS_DismountEquipment(sender, hero, count, 0,
    collection, 1), which writes CS_Heros_Dismount [hero][1][count] + each piece's slot; then, if
    any was sent, the closing Perform_CS_DismountEquipment(null, hero, 0, 0, null, 1), as the
    button does. The sender is only tested for null (the button passes its window; this passes
    itself). 2 = no such ninja, else the number of collections sent (0 = nothing worn). Every
    piece goes to the bag. Needed before a Name Hall advance (10-29 11:23 the server refused one:
    "Please remove equipment from the ninja first"); modules/namehall.py mounts them back after."""
    def m(cls_, meth, op, short):
        return _op_arg(abc, cls_, meth, op, short)
    sh = "TProcessorWindowSuperHero", "InitHeroState"
    bu = "TProcessorWindowHeros", "BtnAllUnloadOnClick"
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorHeros"))
    dism = next(t["name"] for t in abc.instances[cls]["traits"] if abc.short(t["name"]) == "Perform_CS_DismountEquipment")
    # locals: 1 hero, 2 THero, 3 collection, 4 i, 5 count, 6 sent
    items = [("getlocal_0",), ("pushscope",),
             ("pushbyte", 0), ("setlocal", 6),
             ("getlex", m(*sh, "getlex", "SLogicsCore")), ("getproperty", m(*sh, "getproperty", "Character")),
             ("getproperty", m(*sh, "getproperty", "Heros")), ("getlocal_1",),
             ("callproperty", m(*sh, "callproperty", "GetHeroByIdentifier"), 1),
             ("dup",), ("iffalse", "@nohero"), ("setlocal_2",)]
    for k, coll in enumerate(("AccessoryMounted", "EquipmentsMounted", "TalismansMounted")):
        items += [
            ("getlocal_2",), ("getproperty", m(*bu, "getproperty", coll)), ("setlocal_3",),
            ("pushbyte", 0), ("setlocal", 5), ("pushbyte", 0), ("setlocal", 4),
            (f"@c{k}",), ("label",),
            ("getlocal", 4), ("getlocal_3",), ("getproperty", m(*bu, "getproperty", "Capacity")),
            ("ifnlt", f"@d{k}"),
            ("getlocal_3",), ("getlocal", 4), ("callproperty", m(*bu, "callproperty", "GetInventoryByIndex"), 1),
            ("iffalse", f"@n{k}"), ("inclocal_i", 5),
            (f"@n{k}",), ("inclocal_i", 4), ("jump", f"@c{k}"),
            (f"@d{k}",),
            ("getlocal", 5), ("pushbyte", 0), ("ifngt", f"@s{k}"),
            ("getlocal_0",), ("getlocal_0",), ("getlocal_1",), ("getlocal", 5), ("pushbyte", 0), ("getlocal_3",),
            ("pushbyte", 1), ("callpropvoid", dism, 6),
            ("inclocal_i", 6),
            (f"@s{k}",)]
    items += [("getlocal", 6), ("pushbyte", 0), ("ifngt", "@done"),
              ("getlocal_0",), ("pushnull",), ("getlocal_1",), ("pushbyte", 0), ("pushbyte", 0), ("pushnull",),
              ("pushbyte", 1), ("callpropvoid", dism, 6),
              ("@done",), ("getlocal", 6), ("returnvalue",),
              ("@nohero",), ("pop",), ("pushbyte", 2), ("returnvalue",)]
    code, _l = abcfile.assemble(items)
    mi = abc.add_method("TProcessorHeros", "nwUnloadAll", [abc.qname("", "uint")], code, max_stack=8,
                        like="Perform_CS_MountEquipment")
    abc.body_of[mi]["locals"] = 7
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwUnloadAll fails the check: {errs[:3]}")


HOLD_EVERY = 30   # frames between the hold safety-net checks (TProcessorLobby.LogicsPerform runs every frame)


def _add_nw_hold(abc):
    """Hidden windows stop animating (Keshav 10-29: "the game gets slower, in fact more menus you open
    worse the lag ... fix the problem permanently"; the official Discord's only answer is "refresh").
    The lobby keeps every window and plate it ever opened, only set visible=false
    (ProcessorWindowsSwitch / ProcessorPlateSwitch), and a hidden MovieClip's timeline still plays
    every frame. Client-side only, no packet. On TProcessorLobby:
    - nwHold(root, freeze): freeze = every MovieClip under root that plays (isPlaying, more than one
      frame) is stop()ped and remembered with its frame in nwHeld, a Dictionary with weak keys (a
      clip the game drops is collected as before); else the held clips inside root (root null = all)
      are resumed by nwThaw. Only while nwHoldOn. Returns the count, -1 on any error (never throws:
      it runs inside the window switch);
    - nwThaw(keys): each clip is forgotten, and play()ed only if it is still stopped on the frame it
      was held at (the game moved or restarted it otherwise: left as the game set it);
    - nwHoldTick(), called from LogicsPerform: every HOLD_EVERY frames, held clips whose every
      ancestor is visible again (shown by some other path than the two switches) are resumed;
    - nwHoldSet(on): 1 turns it on; 0 resumes every held clip, then turns it off (the bot's switch,
      direct __nwHoldSet); nwHoldInfo(): "on,held,frames,ms" (frames = LogicsPerform calls this
      load, ms = getTimer(): the game's own frame rate between two calls).
    The two switches call nwHold(window, true) for a window or plate they hide that was visible, and
    nwHold(window, false) right after showing one."""
    q, s = (lambda n: abc.qname("", n)), abc.string
    on = abc.add_slot("TProcessorLobby", "nwHoldOn")
    held = abc.add_slot("TProcessorLobby", "nwHeld")
    tick = abc.add_slot("TProcessorLobby", "nwHoldTicks")
    frames = abc.add_slot("TProcessorLobby", "nwFrames")
    idx = _op_arg(abc, "TProcessorLobby", "ProcessorWindowsSwitch", "getproperty", "[]")
    mc, doc = abc.qname("flash.display", "MovieClip"), abc.qname("flash.display", "DisplayObjectContainer")
    dic = abc.qname("flash.utils", "Dictionary")
    gt = abc.qname("flash.utils", "getTimer")
    arr = abc.qname("", "Array")

    def add(name, params, items, locals_, max_stack, catch_value=None):
        if catch_value is not None:
            items = items[:2] + [("@try",)] + items[2:] + [("@tryend",), ("@catch",), ("pop",)] + catch_value
        code, lab = abcfile.assemble(items)
        exc = [[lab["@try"], lab["@tryend"], lab["@catch"], 0, 0]] if catch_value is not None else []
        mi = abc.add_method("TProcessorLobby", name, params, code, max_stack=max_stack,
                            like="PacketRegisterRoutines", exceptions=exc)
        abc.body_of[mi]["locals"] = locals_
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")

    # nwThaw(keys): locals 1 keys, 2 i, 3 clip, 4 frame, 5 held, 6 count
    add("nwThaw", [arr], [
        ("getlocal_0",), ("pushscope",),
        ("pushbyte", 0), ("setlocal", 6),
        ("getlocal_0",), ("getproperty", held), ("setlocal", 5),
        ("getlocal", 5), ("iffalse", "@done"),
        ("pushbyte", 0), ("setlocal_2",),
        ("@tk",), ("label",),
        ("getlocal_2",), ("getlocal_1",), ("getproperty", q("length")), ("ifnlt", "@done"),
        ("getlocal_1",), ("getlocal_2",), ("getproperty", idx), ("setlocal_3",),
        ("getlocal", 5), ("getlocal_3",), ("getproperty", idx), ("setlocal", 4),
        ("getlocal", 5), ("getlocal_3",), ("deleteproperty", idx), ("pop",),
        ("getlocal_3",), ("getproperty", q("isPlaying")), ("iftrue", "@tn"),
        ("getlocal_3",), ("getproperty", q("currentFrame")), ("getlocal", 4), ("ifne", "@tn"),
        ("getlocal_3",), ("callpropvoid", q("play"), 0),
        ("inclocal_i", 6),
        ("@tn",),
        ("inclocal_i", 2), ("jump", "@tk"),
        ("@done",), ("getlocal", 6), ("returnvalue",),
    ], 7, 4, [("pushbyte", -1), ("returnvalue",)])

    # nwHold(root, freeze): locals 1 root, 2 freeze, 3 stack/keys, 4 obj, 5 i, 6 n, 7 held, 8 iter obj,
    # 9 iter index, 10 count
    add("nwHold", [0, abc.qname("", "Boolean")], [
        ("getlocal_0",), ("pushscope",),
        ("pushbyte", 0), ("setlocal", 10),
        ("getlocal_0",), ("getproperty", on), ("iffalse", "@done"),
        ("getlocal_0",), ("getproperty", held), ("dup",), ("iftrue", "@have"),
        ("pop",), ("findpropstrict", dic), ("pushtrue",), ("constructprop", dic, 1),
        ("dup",), ("getlocal_0",), ("swap",), ("setproperty", held),
        ("@have",), ("setlocal", 7),
        ("getlocal_2",), ("iffalse", "@thaw"),
        ("newarray", 0), ("setlocal_3",),
        ("getlocal_3",), ("getlocal_1",), ("callpropvoid", q("push"), 1),
        ("@loop",), ("label",),
        ("getlocal_3",), ("getproperty", q("length")), ("pushbyte", 0), ("ifngt", "@done"),
        ("getlocal_3",), ("callproperty", q("pop"), 0), ("setlocal", 4),
        ("getlocal", 4), ("getlex", mc), ("istypelate",), ("iffalse", "@notmc"),
        ("getlocal", 4), ("getproperty", q("totalFrames")), ("pushbyte", 1), ("ifngt", "@notmc"),
        ("getlocal", 4), ("getproperty", q("isPlaying")), ("iffalse", "@notmc"),
        ("getlocal", 4), ("callpropvoid", q("stop"), 0),
        ("getlocal", 7), ("getlocal", 4), ("getlocal", 4), ("getproperty", q("currentFrame")),
        ("setproperty", idx),
        ("inclocal_i", 10),
        ("@notmc",),
        ("getlocal", 4), ("getlex", doc), ("istypelate",), ("iffalse", "@loop"),
        ("getlocal", 4), ("getproperty", q("numChildren")), ("setlocal", 6),
        ("pushbyte", 0), ("setlocal", 5),
        ("@cl",), ("label",),
        ("getlocal", 5), ("getlocal", 6), ("ifnlt", "@loop"),
        ("getlocal_3",), ("getlocal", 4), ("getlocal", 5), ("callproperty", q("getChildAt"), 1),
        ("callpropvoid", q("push"), 1),
        ("inclocal_i", 5), ("jump", "@cl"),
        ("@thaw",),
        ("newarray", 0), ("setlocal_3",),
        ("getlocal", 7), ("setlocal", 8), ("pushbyte", 0), ("setlocal", 9),
        ("jump", "@next"),
        ("@it",), ("label",),
        ("getlocal", 8), ("getlocal", 9), ("nextname",), ("setlocal", 4),
        ("getlocal_1",), ("iffalse", "@take"),
        ("getlocal_1",), ("getlocal", 4), ("callproperty", q("contains"), 1), ("iffalse", "@next"),
        ("@take",),
        ("getlocal_3",), ("getlocal", 4), ("callpropvoid", q("push"), 1),
        ("@next",),
        ("hasnext2", 8, 9), ("iftrue", "@it"),
        ("getlocal_0",), ("getlocal_3",), ("callproperty", q("nwThaw"), 1), ("setlocal", 10),
        ("@done",), ("getlocal", 10), ("returnvalue",),
    ], 11, 5, [("pushbyte", -1), ("returnvalue",)])

    # nwHoldTick(): locals 1 clip, 2 p, 3 iter obj, 4 iter index, 5 keys, 6 ticks
    add("nwHoldTick", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_0",), ("getproperty", frames), ("convert_i",), ("increment_i",),
        ("setproperty", frames),
        ("getlocal_0",), ("getproperty", on), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", tick), ("convert_i",), ("increment_i",), ("setlocal", 6),
        ("getlocal_0",), ("getlocal", 6), ("setproperty", tick),
        ("getlocal", 6), ("pushbyte", HOLD_EVERY), ("modulo",), ("pushbyte", 0), ("ifne", "@ret"),
        ("getlocal_0",), ("getproperty", held), ("setlocal_3",),
        ("getlocal_3",), ("iffalse", "@ret"),
        ("newarray", 0), ("setlocal", 5),
        ("pushbyte", 0), ("setlocal", 4),
        ("jump", "@n"),
        ("@it",), ("label",),
        ("getlocal_3",), ("getlocal", 4), ("nextname",), ("setlocal_1",),
        ("getlocal_1",), ("getproperty", q("stage")), ("iffalse", "@n"),     # off the stage: stays held
        ("getlocal_1",), ("setlocal_2",),
        ("@up",), ("label",),
        ("getlocal_2",), ("iffalse", "@shown"),
        ("getlocal_2",), ("getproperty", q("visible")), ("iffalse", "@n"),
        ("getlocal_2",), ("getproperty", q("parent")), ("setlocal_2",),
        ("jump", "@up"),
        ("@shown",),
        ("getlocal", 5), ("getlocal_1",), ("callpropvoid", q("push"), 1),
        ("@n",),
        ("hasnext2", 3, 4), ("iftrue", "@it"),
        ("getlocal", 5), ("getproperty", q("length")), ("pushbyte", 0), ("ifngt", "@ret"),
        ("getlocal_0",), ("getlocal", 5), ("callpropvoid", q("nwThaw"), 1),
        ("@ret",), ("returnvoid",),
    ], 7, 3, [("returnvoid",)])

    # nwHoldSet(on): 0 = resume every held clip, then off; 1 = on. Returns the clips resumed.
    add("nwHoldSet", [abc.qname("", "int")], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("iftrue", "@on"),
        ("getlocal_0",), ("pushnull",), ("pushfalse",), ("callproperty", q("nwHold"), 2),
        ("getlocal_0",), ("pushfalse",), ("setproperty", on),
        ("returnvalue",),
        ("@on",),
        ("getlocal_0",), ("pushtrue",), ("setproperty", on),
        ("pushbyte", 0), ("returnvalue",),
    ], 2, 3)

    # nwHoldInfo(): "on,held"
    add("nwHoldInfo", [], [
        ("getlocal_0",), ("pushscope",),
        ("pushbyte", 0), ("setlocal_3",),
        ("getlocal_0",), ("getproperty", held), ("setlocal_1",),
        ("getlocal_1",), ("iffalse", "@end"),
        ("pushbyte", 0), ("setlocal_2",),
        ("jump", "@n"),
        ("@b",), ("label",), ("inclocal_i", 3),
        ("@n",), ("hasnext2", 1, 2), ("iftrue", "@b"),
        ("@end",),
        ("getlocal_0",), ("getproperty", on), ("iffalse", "@off"),
        ("pushstring", s("1")), ("jump", "@s"),
        ("@off",), ("pushstring", s("0")),
        ("@s",), ("pushstring", s(",")), ("add",), ("getlocal_3",), ("convert_s",), ("add",),
        ("pushstring", s(",")), ("add",), ("getlocal_0",), ("getproperty", frames), ("convert_i",), ("convert_s",),
        ("add",), ("pushstring", s(",")), ("add",),
        ("findpropstrict", gt), ("callproperty", gt, 0), ("convert_s",), ("add",), ("returnvalue",),
    ], 4, 3)

    def guarded(items):
        """`items` in a try whose catch drops the error and puts `this` back on the scope stack, so
        the game's own code goes on as before (a VerifyError of a new method included)."""
        code, lab = abcfile.assemble([("@try",)] + items + [
            ("@tryend",), ("jump", "@end"),
            ("@catch",), ("pop",), ("getlocal_0",), ("pushscope",),
            ("@end",)])
        return code, [[lab["@try"], lab["@tryend"], lab["@catch"], 0, 0]]

    # the two switches: hold a window/plate they hide that was visible, resume one right after showing it
    for method in ("ProcessorWindowsSwitch", "ProcessorPlateSwitch"):
        body = abc.body_of[abc.find_method("TProcessorLobby", method)]
        ins = list(abcfile.decode(body["code"]))
        sets = [(k, ins[k - 2][3][0], ins[k - 1][2]) for k, (_o, _op, name, args, _n) in enumerate(ins)
                if name == "setproperty" and abc.short(args[0]) == "visible" and k >= 2
                and ins[k - 2][2] == "getlocal" and ins[k - 1][2] in ("pushtrue", "pushfalse")]
        show = next(x for x in sets if x[2] == "pushtrue")
        hide = next(x for x in sets if x[2] == "pushfalse")
        if show[1] != hide[1] or not 0 < hide[0] - show[0] <= 6:
            raise ValueError(f"{method}: the window loop isn't the expected shape")
        reg, vis = show[1], ins[show[0]][3][0]
        snippet_hide, lh = guarded([
            ("getlocal", reg), ("getproperty", vis), ("iffalse", "@end"),
            ("getlocal_0",), ("getlocal", reg), ("pushtrue",), ("callpropvoid", q("nwHold"), 2)])
        snippet_show, ls = guarded([
            ("getlocal_0",), ("getlocal", reg), ("pushfalse",), ("callpropvoid", q("nwHold"), 2)])
        abcfile.insert_code(body, ins[hide[0] - 2][0], snippet_hide, exceptions=lh)   # later offset first
        abcfile.insert_code(body, ins[show[0]][4], snippet_show, exceptions=ls)       # right after visible = true
        body["max_stack"] = max(body["max_stack"], 3)
        errs = abcfile.check_body(abc, body)
        if errs:
            raise ValueError(f"patched {method} fails the check: {errs[:3]}")

    body = abc.body_of[abc.find_method("TProcessorLobby", "LogicsPerform")]
    ins = list(abcfile.decode(body["code"]))
    if [ins[0][2], ins[1][2]] != ["getlocal_0", "pushscope"]:
        raise ValueError("TProcessorLobby.LogicsPerform: unexpected prologue")
    tick_call, lt = guarded([("getlocal_0",), ("callpropvoid", q("nwHoldTick"), 0)])
    abcfile.insert_code(body, ins[2][0], tick_call, exceptions=lt)
    body["max_stack"] = max(body["max_stack"], 1)
    errs = abcfile.check_body(abc, body)
    if errs:
        raise ValueError(f"patched LogicsPerform fails the check: {errs[:3]}")



def _add_nw_beast_take(abc):
    """TPressorWindowTongLing.nwBeastTake(uid0:uint, uid1:uint): sends
    PACKETID_CS_TongLingZhenXingTake_Rep [u32 uid0][u32 uid1] (same bytes as sendTwoBao)."""
    def m(op, short):
        return _op_arg(abc, "TPressorWindowTongLing", "sendTwoBao", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TPressorWindowTongLing", "sendTwoBao")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_TongLingZhenXingTake_Rep")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlocal_2",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TPressorWindowTongLing", "nwBeastTake", [u, u], code, max_stack=6,
                        like="PacketPerform_CS_TongLingReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwBeastTake fails the check: {errs[:3]}")


def _add_nw_wing(abc):
    """TProcessorWing.nwWingAct(op:uint, arg:uint): sends CS_Wing_CommonReq [u32 op][i16 n][u32 arg?].
    Defense-in-depth: bytecode rejects anything except (1,0), (2,0), (7,10001), (8,10001) (returns 2),
    and for op=2 (GOLD_STRENGTHEN) additionally requires FWing != null && FWing.ColorfulFeather > 0
    (returns 3 with NO packet sent if 0 plumes, making gold/coupon spend structurally impossible).
    (op=3 AUTO_STRENGTHEN 1000g and op=9 RESET 200g are structurally impossible.)"""
    fwing = _op_arg(abc, "TProcessorWing", "ProcessorOnCommonRet", "getproperty", "FWing")
    feather = _op_arg(abc, "TProcessorWing", "ProcessorOnCommonRet", "setproperty", "ColorfulFeather")
    def m(op, short):
        return _op_arg(abc, "TProcessorWing", "PerformPacket_CS_AllReq", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TProcessorWing", "PerformPacket_CS_AllReq")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        # Check allowed pairs: (1,0), (2,0 with ColorfulFeather > 0), (7,10001), (8,10001)
        ("getlocal_1",), ("pushbyte", 1), ("ifeq", "@noarg"),
        ("getlocal_1",), ("pushbyte", 2), ("ifeq", "@plume"),
        ("getlocal_1",), ("pushbyte", 7), ("ifeq", "@camp"),
        ("getlocal_1",), ("pushbyte", 8), ("ifeq", "@camp"),
        ("pushbyte", 2), ("returnvalue",),
        ("@plume",),
        ("getlocal_2",), ("pushbyte", 0), ("ifeq", "@plumechk"),
        ("pushbyte", 2), ("returnvalue",),
        ("@plumechk",),
        ("getlocal_0",), ("getproperty", fwing), ("dup",), ("iffalse", "@noplume"),
        ("getproperty", feather), ("pushbyte", 0), ("ifgt", "@send0"),
        ("pushbyte", 3), ("returnvalue",),
        ("@noplume",), ("pop",), ("pushbyte", 3), ("returnvalue",),
        ("@noarg",),
        ("getlocal_2",), ("pushbyte", 0), ("ifeq", "@send0"),
        ("pushbyte", 2), ("returnvalue",),
        ("@camp",),
        ("getlocal_2",), ("pushshort", 10001), ("ifeq", "@send1"),
        ("pushbyte", 2), ("returnvalue",),
        ("@send0",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Wing_CommonReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("pushbyte", 0), ("callpropvoid", ins["writeShort"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@send1",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_Wing_CommonReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("dup",), ("pushbyte", 1), ("callpropvoid", ins["writeShort"][0], 1),
        ("getlocal_2",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorWing", "nwWingAct", [u, u], code, max_stack=6,
                        like="PerformPacket_CS_LoadInfoReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwWingAct fails the check: {errs[:3]}")


def _add_nw_illustrated(abc):
    """TProcessorIllustrated.nwCollUpgrade(count:uint) and nwCollExchange(uid0:uint, uid1:uint).
    nwCollUpgrade hardcodes type=1 (free Collections Fragments); gold type=2 is impossible."""
    def mu(op, short):
        return _op_arg(abc, "TUIIllustratedUpgradePrompt", "OnConfirmClick", op, short)
    insu = {abc.short(a[0]): a for _o, _c, n, a, _n in
            abcfile.decode(abc.body_of[abc.find_method("TUIIllustratedUpgradePrompt", "OnConfirmClick")]["code"])
            if a and n in ("callproperty", "callpropvoid", "coerce")}
    code_up, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 0), ("ifgt", "@ok"), ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", mu("getlex", "SNetworkCore")), ("getlex", mu("getlex", "CONST_NETWORK")),
        ("getproperty", mu("getproperty", "PACKETID_CS_Illustrated_UpgradeReq")),
        ("callproperty", insu["PacketAcquire"][0], 1), ("coerce", insu["TPacket"][0]),
        ("dup",), ("getproperty", mu("getproperty", "Data")),
        ("dup",), ("pushbyte", 1), ("callpropvoid", insu["writeUnsignedInt"][0], 1),
        ("getlocal_1",), ("callpropvoid", insu["writeUnsignedInt"][0], 1),
        ("getlex", mu("getlex", "SNetworkCore")), ("getproperty", mu("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", insu["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorIllustrated", "nwCollUpgrade", [u], code_up, max_stack=6,
                        like="PerformPacket_CS_LoadInfoReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwCollUpgrade fails the check: {errs[:3]}")

    def me(op, short):
        return _op_arg(abc, "TUIIllustratedChapterExchange", "OnConfirmExchangeClick", op, short)
    inse = {abc.short(a[0]): a for _o, _c, n, a, _n in
            abcfile.decode(abc.body_of[abc.find_method("TUIIllustratedChapterExchange", "OnConfirmExchangeClick")]["code"])
            if a and n in ("callproperty", "callpropvoid", "coerce")}
    code_ex, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", me("getlex", "SNetworkCore")), ("getlex", me("getlex", "CONST_NETWORK")),
        ("getproperty", me("getproperty", "PACKETID_CS_Illustrated_ExchangeReq")),
        ("callproperty", inse["PacketAcquire"][0], 1), ("coerce", inse["TPacket"][0]),
        ("dup",), ("getproperty", me("getproperty", "Data")),
        ("dup",), ("pushbyte", 2), ("callpropvoid", inse["writeShort"][0], 1),
        ("dup",), ("getlocal_1",), ("callpropvoid", inse["writeUnsignedInt"][0], 1),
        ("getlocal_2",), ("callpropvoid", inse["writeUnsignedInt"][0], 1),
        ("getlex", me("getlex", "SNetworkCore")), ("getproperty", me("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", inse["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorIllustrated", "nwCollExchange", [u, u], code_ex, max_stack=6,
                        like="PerformPacket_CS_LoadInfoReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwCollExchange fails the check: {errs[:3]}")


def _add_nw_daily_retrieve(abc):
    """TProcessorDailyWelfare.nwDailyRetrieveFree(): sends CS_DailyWelfare_DailyGetBackGroupRewardReq
    with HARDCODED int32(1) = FREE retrieve (NEVER 0 = Gold). Returns 4 until the Daily Benefit
    window has loaded in this game load (reply handlers touch FWindowDailyResourceFound/SupremeFound)."""
    def m(op, short):
        return _op_arg(abc, "TProcessorWindowDailyResourceFound", "OnOneKeyFreeClick", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TProcessorWindowDailyResourceFound", "OnOneKeyFreeClick")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_DailyWelfare_DailyGetBackGroupRewardReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("pushbyte", 1), ("callpropvoid", ins["writeInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorDailyWelfare", "nwDailyRetrieveFree", [], code, max_stack=6,
                        like="PerformPacket_SC_DailyGetBackGroupRewardRet")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwDailyRetrieveFree fails the check: {errs[:3]}")


def _add_nw_protagonist(abc):
    """TProcessorProtagonist.nwRankUp(), nwReceiveSalary(), nwClearSalaryFlag().
    nwRankUp and nwReceiveSalary guard FIsResourcesLoadCompleted (return 4 if unloaded, because
    SC_UpgradeRet / SC_ReceiveSalaryRet unconditionally call FProcessorWindowProtagonist.Update()).
    nwClearSalaryFlag clears FMilitaryData.SalaryState = false and runs CheckIfCanUpgrade() (no packet)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorProtagonist"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    fmil = _op_arg(abc, "TProcessorProtagonist", "PerformPacket_SC_UpgradeRet", "getproperty", "FMilitaryData")
    sal_state = _op_arg(abc, "TProcessorProtagonist", "PerformPacket_SC_UpgradeRet", "setproperty", "SalaryState")
    check_up = _op_arg(abc, "TProcessorProtagonist", "PerformPacket_SC_MilitaryRankInfoRet", "callpropvoid",
                       "CheckIfCanUpgrade")
    for name, target in (("nwRankUp", "PerformPacket_CS_UpgradeReq"),
                         ("nwReceiveSalary", "PerformPacket_CS_ReceiveSalaryReq")):
        code, _l = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlocal_0",), ("callpropvoid", traits[target], 0),
            ("pushbyte", 0), ("returnvalue",),
        ])
        mi = abc.add_method("TProcessorProtagonist", name, [], code, max_stack=3, like=target)
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{name} fails the check: {errs[:3]}")
    code_clr, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fmil), ("pushnull",), ("ifne", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("getproperty", fmil), ("pushfalse",), ("setproperty", sal_state),
        ("getlocal_0",), ("callpropvoid", check_up, 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorProtagonist", "nwClearSalaryFlag", [], code_clr, max_stack=3,
                        like="PerformPacket_CS_ReceiveSalaryReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwClearSalaryFlag fails the check: {errs[:3]}")


def _add_nw_beast_wash(abc):
    """TPressorWindowTongLing.nwBeastWash(uid0:uint, uid1:uint) and
    nwBeastWashConfirm(uid0:uint, uid1:uint, save:uint).
    nwBeastWash HARDCODES mode = 0 (SILVER ONLY; gold modes 1..4 are structurally impossible).
    Both guard FIsResourcesLoadCompleted (return 4 if unloaded, because replies call
    TongLingPractice.Updata()). nwBeastWashConfirm additionally rejects save > 1 (return 2)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    u = abc.qname("", "uint")

    def mw(op, short):
        return _op_arg(abc, "TPressorTongLingPractice", "OnWash", op, short)
    insw = {abc.short(a[0]): a for _o, _c, n, a, _n in
            abcfile.decode(abc.body_of[abc.find_method("TPressorTongLingPractice", "OnWash")]["code"])
            if a and n in ("callproperty", "callpropvoid", "coerce")}
    code_w, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", mw("getlex", "SNetworkCore")), ("getlex", mw("getlex", "CONST_NETWORK")),
        ("getproperty", mw("getproperty", "PACKETID_CS_WashBeast_Rep")),
        ("callproperty", insw["PacketAcquire"][0], 1), ("coerce", insw["TPacket"][0]),
        ("dup",), ("getproperty", mw("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", insw["writeUnsignedInt"][0], 1),
        ("dup",), ("getlocal_2",), ("callpropvoid", insw["writeUnsignedInt"][0], 1),
        ("pushbyte", 0), ("callpropvoid", insw["writeUnsignedInt"][0], 1),   # HARDCODED mode=0 SILVER ONLY
        ("getlex", mw("getlex", "SNetworkCore")), ("getproperty", mw("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", insw["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TPressorWindowTongLing", "nwBeastWash", [u, u], code_w, max_stack=6,
                        like="PacketPerform_CS_TongLingReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwBeastWash fails the check: {errs[:3]}")

    def mc(op, short):
        return _op_arg(abc, "TPressorTongLingPractice", "SureSaveWash", op, short)
    insc = {abc.short(a[0]): a for _o, _c, n, a, _n in
            abcfile.decode(abc.body_of[abc.find_method("TPressorTongLingPractice", "SureSaveWash")]["code"])
            if a and n in ("callproperty", "callpropvoid", "coerce")}
    code_c, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_3",), ("pushbyte", 1), ("ifle", "@ok"), ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", mc("getlex", "SNetworkCore")), ("getlex", mc("getlex", "CONST_NETWORK")),
        ("getproperty", mc("getproperty", "PACKETID_CS_WashBeastConfirm_Rep")),
        ("callproperty", insc["PacketAcquire"][0], 1), ("coerce", insc["TPacket"][0]),
        ("dup",), ("getproperty", mc("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", insc["writeUnsignedInt"][0], 1),
        ("dup",), ("getlocal_2",), ("callpropvoid", insc["writeUnsignedInt"][0], 1),
        ("getlocal_3",), ("callpropvoid", insc["writeUnsignedInt"][0], 1),
        ("getlex", mc("getlex", "SNetworkCore")), ("getproperty", mc("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", insc["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TPressorWindowTongLing", "nwBeastWashConfirm", [u, u, u], code_c, max_stack=6,
                        like="PacketPerform_CS_TongLingReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwBeastWashConfirm fails the check: {errs[:3]}")


def _add_nw_mail_read(abc):
    """TProcessorMail.nwMailRead(high:uint, low:uint): marks one inbox mail read via
    PACKETID_CS_Mail_FirstReadMailReq [u8 TYPE_Inbox][u32 high][u32 low], sets mail.HasRead = 1,
    and refreshes the bottom-bar Mail glow via PlayNewMailEffect() (100% UI-null-safe).
    Returns: 0 = marked read, 1 = already read, 2 = mail not found."""
    od = "TProcessorMail", "ProcessorOnOpenMailDetail"
    rx = "TProcessorMail", "ProcessorOnReceiveAccessory"
    m = lambda cls_, meth, op, short: _op_arg(abc, cls_, meth, op, short)  # noqa: E731
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method(*od)]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    u = abc.qname("", "uint")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("findpropstrict", m(*rx, "findpropstrict", "UInt64")),
        ("constructprop", m(*rx, "constructprop", "UInt64"), 0),
        ("dup",), ("getlocal_1",), ("setproperty", m(*rx, "setproperty", "High")),
        ("dup",), ("getlocal_2",), ("setproperty", m(*rx, "setproperty", "Low")),
        ("setlocal_3",),
        ("getlocal_0",), ("getproperty", m(*od, "getproperty", "FMails")),
        ("getlex", m(*od, "getlex", "TMail")), ("getproperty", m(*od, "getproperty", "TYPE_Inbox")),
        ("getlocal_3",),
        ("callproperty", ins["GetMailByTypeBySortIndex"][0], 2),
        ("coerce", ins["TMail"][0]),
        ("setlocal", 4),
        ("getlocal", 4), ("pushnull",), ("ifne", "@found"),
        ("pushbyte", 2), ("returnvalue",),
        ("@found",),
        ("getlocal", 4), ("getproperty", m("TMails", "GetMailByTypeBySortIndex", "getproperty", "Type")),
        ("getlex", m(*od, "getlex", "TMail")), ("getproperty", m(*od, "getproperty", "TYPE_Inbox")),
        ("ifeq", "@chk_hi"), ("pushbyte", 2), ("returnvalue",),
        ("@chk_hi",),
        ("getlocal", 4), ("getproperty", m("TMails", "GetMailByTypeBySortIndex", "getproperty", "SortIndex")),
        ("getproperty", m("TMails", "GetMailByTypeBySortIndex", "getproperty", "High")),
        ("getlocal_1",), ("ifeq", "@chk_lo"), ("pushbyte", 2), ("returnvalue",),
        ("@chk_lo",),
        ("getlocal", 4), ("getproperty", m("TMails", "GetMailByTypeBySortIndex", "getproperty", "SortIndex")),
        ("getproperty", m("TMails", "GetMailByTypeBySortIndex", "getproperty", "Low")),
        ("getlocal_2",), ("ifeq", "@exact"), ("pushbyte", 2), ("returnvalue",),
        ("@exact",),
        ("getlocal", 4), ("getproperty", m(*od, "getproperty", "HasRead")),
        ("pushbyte", 0), ("ifeq", "@unread"),
        ("getlocal_0",), ("callpropvoid", m(*od, "callpropvoid", "PlayNewMailEffect"), 0),
        ("pushbyte", 1), ("returnvalue",),
        ("@unread",),
        ("getlex", m(*od, "getlex", "SNetworkCore")), ("getlex", m(*od, "getlex", "CONST_NETWORK")),
        ("getproperty", m(*od, "getproperty", "PACKETID_CS_Mail_FirstReadMailReq")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m(*od, "getproperty", "Data")),
        ("dup",), ("getlex", m(*od, "getlex", "TMail")), ("getproperty", m(*od, "getproperty", "TYPE_Inbox")),
        ("callpropvoid", ins["writeByte"][0], 1),
        ("dup",), ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlocal_2",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlex", m(*od, "getlex", "SNetworkCore")), ("getproperty", m(*od, "getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("getlocal", 4), ("pushbyte", 1), ("setproperty", m(*od, "setproperty", "HasRead")),
        ("getlocal_0",), ("callpropvoid", m(*od, "callpropvoid", "PlayNewMailEffect"), 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorMail", "nwMailRead", [u, u], code, max_stack=6, like="ProcessorOnReceiveAccessory")
    abc.body_of[mi]["locals"] = 5
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwMailRead fails the check: {errs[:3]}")


def _add_nw_beast_claim(abc):
    """TPressorWindowTongLing.nwBeastClaim(uid0:uint, uid1:uint): sends HARDCODED
    PACKETID_CS_TongLingGet_Rep [u32 uid0][u32 uid1] (NEVER PACKETID_CS_TongLingUseProp_Rep).
    Guards FIsResourcesLoadCompleted (return 4 if unloaded, because Pei_Yang_Get touches
    TongLingCulTivate.GetFourCellByIndex)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    def m(op, short):
        return _op_arg(abc, "TPressorWindowTongLing", "speed", op, short)
    ins = {abc.short(a[0]): a for _o, _c, n, a, _n in
           abcfile.decode(abc.body_of[abc.find_method("TPressorWindowTongLing", "speed")]["code"])
           if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", m("getlex", "SNetworkCore")), ("getlex", m("getlex", "CONST_NETWORK")),
        ("getproperty", m("getproperty", "PACKETID_CS_TongLingGet_Rep")),
        ("callproperty", ins["PacketAcquire"][0], 1), ("coerce", ins["TPacket"][0]),
        ("dup",), ("getproperty", m("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlocal_2",), ("callpropvoid", ins["writeUnsignedInt"][0], 1),
        ("getlex", m("getlex", "SNetworkCore")), ("getproperty", m("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", ins["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TPressorWindowTongLing", "nwBeastClaim", [u, u], code, max_stack=6,
                        like="PacketPerform_CS_TongLingReq")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwBeastClaim fails the check: {errs[:3]}")


def _add_nw_tavern_recruit(abc):
    """TProcessorTavern.nwTavernRecruit(warriorId:uint): HARD AS3 allowlist of verified 0-gold
    soul-only Bond warriors (Shino, Kisame, Konan, Tenten, Rock Lee, Chouji, Ino, Shikamaru).
    Calls ProcessorOnRecruitClick(null, warriorId); 100% UI-null-safe."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorTavern"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    allowed_ids = (30150006, 30150028, 30150046, 30150004, 30150007, 30150002, 30150005, 30150010)
    int_ops = [("getlocal_0",), ("pushscope",)]
    for wid in allowed_ids:
        int_ops += [("getlocal_1",), ("pushint", abc.int_const(wid)), ("ifeq", "@ok")]
    int_ops += [
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("pushnull",), ("getlocal_1",),
        ("callpropvoid", traits["ProcessorOnRecruitClick"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ]
    code, _l = abcfile.assemble(int_ops)
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorTavern", "nwTavernRecruit", [u], code, max_stack=4, like="ProcessorOnRecruitClick")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwTavernRecruit fails the check: {errs[:3]}")


def _add_nw_ninja_bond(abc):
    """Patches TProcessorWindowNinjaRelationDetail.UpdateHead (client null-deref bug when Detail
    popup wasn't clicked) and adds TProcessorNinjaRelationship.nwNinjaBondInfo() and
    nwNinjaBondAddExp(teamId:uint, soulType:uint, batches:uint).
    HARD AS3 F2P guard: 1 <= soulType <= 4 (rejects TYPE_GOLDCOIN=5) and 1 <= batches <= 9999."""
    # 1. Patch UpdateHead null check on FContext
    uh_body = abc.body_of[abc.find_method("TProcessorWindowNinjaRelationDetail", "UpdateHead")]
    uh_ins = list(abcfile.decode(uh_body["code"]))
    fctx = _op_arg(abc, "TProcessorWindowNinjaRelationDetail", "UpdateHead", "getproperty", "FContext")
    guard_code, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", fctx), ("pushnull",), ("ifne", "@ok"),
        ("returnvoid",), ("@ok",),
    ])
    abcfile.insert_code(uh_body, uh_ins[2][0], guard_code)
    uh_body["max_stack"] = max(uh_body["max_stack"], 3)
    errs = abcfile.check_body(abc, uh_body)
    if errs:
        raise ValueError(f"UpdateHead patch fails the check: {errs[:3]}")

    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorNinjaRelationship"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    u = abc.qname("", "uint")

    # 2. nwNinjaBondInfo()
    code_info, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",),
        ("@loaded",),
        ("getlocal_0",), ("callpropvoid", traits["PacketPerform_CS_Get_Hero_Req"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorNinjaRelationship", "nwNinjaBondInfo", [], code_info, max_stack=3,
                        like="PacketPerform_CS_Get_Hero_Req")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwNinjaBondInfo fails the check: {errs[:3]}")

    # 3. nwNinjaBondAddExp(teamId, soulType, batches)
    def ma(op, short):
        return _op_arg(abc, "TProcessorNinjaRelationship", "ProcessorAddExpOnClick", op, short)
    insa = {abc.short(a[0]): a for _o, _c, n, a, _n in
            abcfile.decode(abc.body_of[abc.find_method("TProcessorNinjaRelationship", "ProcessorAddExpOnClick")]["code"])
            if a and n in ("callproperty", "callpropvoid", "coerce")}
    frel = _op_arg(abc, "TProcessorNinjaRelationship", "PacketPerform_SC_Add_Exp_Ret", "getproperty", "FNinjaRelationData")
    nbuffs = _op_arg(abc, "TProcessorNinjaRelationship", "PacketPerform_SC_Add_Exp_Ret", "getproperty", "NinjaGroupBuffs")
    get_buf = _op_arg(abc, "TUnstreamizerNinjaRelation", "SetGroupData", "callproperty", "GetNinjaGroupBuffByIdentifier")
    fadd_cnt = _op_arg(abc, "TProcessorNinjaRelationship", "ProcessorAddExpOnClick", "initproperty", "FAddExpCount")
    code_exp, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",),
        ("@loaded",),
        ("getlocal_2",), ("pushbyte", 1), ("ifge", "@st_lo"), ("pushbyte", 2), ("returnvalue",),
        ("@st_lo",),
        ("getlocal_2",), ("pushbyte", 4), ("ifle", "@st_hi"), ("pushbyte", 2), ("returnvalue",),
        ("@st_hi",),
        ("getlocal_3",), ("pushbyte", 1), ("ifge", "@bt_lo"), ("pushbyte", 2), ("returnvalue",),
        ("@bt_lo",),
        ("getlocal_3",), ("pushshort", 9999), ("ifle", "@bt_hi"), ("pushbyte", 2), ("returnvalue",),
        ("@bt_hi",),
        ("getlocal_0",), ("getproperty", frel), ("getproperty", nbuffs), ("getlocal_1",),
        ("callproperty", get_buf, 1), ("pushnull",), ("ifne", "@has_grp"),
        ("pushbyte", 3), ("returnvalue",),
        ("@has_grp",),
        ("getlex", ma("getlex", "SNetworkCore")), ("getlex", ma("getlex", "CONST_NETWORK")),
        ("getproperty", ma("getproperty", "PACKETID_CS_NinjaRelation_Add_Exp_Req")),
        ("callproperty", insa["PacketAcquire"][0], 1), ("coerce", insa["TPacket"][0]),
        ("dup",), ("getproperty", ma("getproperty", "Data")),
        ("dup",), ("getlocal_1",), ("callpropvoid", insa["writeUnsignedInt"][0], 1),
        ("dup",), ("getlocal_2",), ("callpropvoid", insa["writeUnsignedInt"][0], 1),
        ("getlocal_3",), ("callpropvoid", insa["writeUnsignedInt"][0], 1),
        ("getlocal_0",), ("pushbyte", 0), ("setproperty", fadd_cnt),
        ("getlex", ma("getlex", "SNetworkCore")), ("getproperty", ma("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", insa["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorNinjaRelationship", "nwNinjaBondAddExp", [u, u, u], code_exp, max_stack=6,
                        like="PacketPerform_CS_Get_Hero_Req")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwNinjaBondAddExp fails the check: {errs[:3]}")


def _add_nw_reincarnate(abc):
    """TProcessorNinJaPractice.nwReincarnate(heroId:uint): sends HARDCODED
    PACKETID_CS_NinjaReincarnation_Emergence_Req [u32 heroId] (NEVER Sophistication_Req).
    Guards FIsResourcesLoadCompleted (return 4) and hero range 11100001..11499999 (return 2)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    def mr(op, short):
        return _op_arg(abc, "TProcessorNinJaPractice", "TReincarnation_Btn_Func", op, short)
    insr = {abc.short(a[0]): a for _o, _c, n, a, _n in
            abcfile.decode(abc.body_of[abc.find_method("TProcessorNinJaPractice", "TReincarnation_Btn_Func")]["code"])
            if a and n in ("callproperty", "callpropvoid", "coerce")}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", loaded), ("iftrue", "@loaded"), ("pushbyte", 4), ("returnvalue",),
        ("@loaded",),
        ("getlocal_1",), ("pushint", abc.int_const(11100001)), ("ifge", "@lo"), ("pushbyte", 2), ("returnvalue",),
        ("@lo",),
        ("getlocal_1",), ("pushint", abc.int_const(11499999)), ("ifle", "@ok"), ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", mr("getlex", "SNetworkCore")), ("getlex", mr("getlex", "CONST_NETWORK")),
        ("getproperty", mr("getproperty", "PACKETID_CS_NinjaReincarnation_Emergence_Req")),
        ("callproperty", insr["PacketAcquire"][0], 1), ("coerce", insr["TPacket"][0]),
        ("dup",), ("getproperty", mr("getproperty", "Data")),
        ("getlocal_1",), ("callpropvoid", insr["writeUnsignedInt"][0], 1),
        ("getlex", mr("getlex", "SNetworkCore")), ("getproperty", mr("getproperty", "Transceiver")), ("swap",),
        ("callpropvoid", insr["PacketTransmit"][0], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorNinJaPractice", "nwReincarnate", [u], code, max_stack=5, like="C_S_Emergence_Req")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwReincarnate fails the check: {errs[:3]}")


def _add_nw_medal(abc):
    """Patches TMedalRefinedPakcetUnstreamizerData.UpdataRefinedAttributeDataByIndex (null check on
    arg1 when FReciveEquipment is null) and adds TProcessorMedal.nwMedalUpgrade(uid0, uid1) and
    nwMedalRefine(uid0, uid1, op, slotIndex). Guards FIsResourcesLoadCompleted (return 4),
    op in (1, 2), and 1 <= slotIndex <= 4."""
    rf_body = abc.body_of[abc.find_method("TMedalRefinedPakcetUnstreamizerData", "UpdataRefinedAttributeDataByIndex")]
    rf_ins = list(abcfile.decode(rf_body["code"]))
    guard, _l = abcfile.assemble([("getlocal_1",), ("pushnull",), ("ifne", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(rf_body, rf_ins[2][0], guard)
    errs = abcfile.check_body(abc, rf_body)
    if errs:
        raise ValueError(f"UpdataRefinedAttributeDataByIndex patch fails the check: {errs[:3]}")

    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet", "getlex",
                     "FIsResourcesLoadCompleted")
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorMedal"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    u = abc.qname("", "uint")
    code_up, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", traits["PerformPacket_CS_MedalUpgradeRequest"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorMedal", "nwMedalUpgrade", [u, u], code_up, max_stack=4,
                        like="PerformPacket_CS_MedalUpgradeRequest")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwMedalUpgrade fails the check: {errs[:3]}")

    code_rf, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_3",), ("pushbyte", 1), ("ifeq", "@op_ok"),
        ("getlocal_3",), ("pushbyte", 2), ("ifeq", "@op_ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@op_ok",),
        ("getlocal", 4), ("pushbyte", 1), ("ifge", "@sl_lo"), ("pushbyte", 2), ("returnvalue",),
        ("@sl_lo",),
        ("getlocal", 4), ("pushbyte", 4), ("ifle", "@sl_ok"), ("pushbyte", 2), ("returnvalue",),
        ("@sl_ok",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",), ("getlocal_3",), ("getlocal", 4),
        ("callpropvoid", traits["PerformPacket_CS_Refined"], 4),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorMedal", "nwMedalRefine", [u, u, u, u], code_rf, max_stack=6,
                        like="PerformPacket_CS_Refined")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwMedalRefine fails the check: {errs[:3]}")


def _add_nw_emblem(abc):
    """TProcessorEmblem.nwEmblemInfo(), nwEmblemUnlock(emblemId), nwEmblemSet(emblemId),
    and nwEmblemUpgrade(count). Zero-UI (reply handlers guarded in _add_nw_wave_t).
    Allowlists 100100001..100100003 & 300100001..300100010. nwEmblemUpgrade checks
    bag count of 14111404 directly (FCostItemId is 0 before UI dispatch!)."""
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorEmblem"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    u = abc.qname("", "uint")
    code_i, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", traits["PacketPerform_CS_Emblem_Info"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorEmblem", "nwEmblemInfo", [], code_i, max_stack=3,
                        like="PacketPerform_CS_Emblem_Info")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwEmblemInfo fails the check: {errs[:3]}")
    for nm, target in (("nwEmblemUnlock", "PacketPerform_CS_Emblem_Unlock"),
                       ("nwEmblemSet", "PacketPerform_CS_Emblem_Set")):
        code, _l = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlocal_1",), ("pushint", abc.int_const(100100001)), ("iflt", "@chk_ring"),
            ("getlocal_1",), ("pushint", abc.int_const(100100003)), ("ifle", "@ok"),
            ("@chk_ring",),
            ("getlocal_1",), ("pushint", abc.int_const(300100001)), ("iflt", "@bad"),
            ("getlocal_1",), ("pushint", abc.int_const(300100010)), ("ifle", "@ok"),
            ("@bad",), ("pushbyte", 2), ("returnvalue",),
            ("@ok",),
            ("getlocal_0",), ("getlocal_1",), ("callpropvoid", traits[target], 1),
            ("pushbyte", 0), ("returnvalue",),
        ])
        mi = abc.add_method("TProcessorEmblem", nm, [u], code, max_stack=4, like=target)
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{nm} fails the check: {errs[:3]}")
    slog = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getlex", "SLogicsCore")
    char_mn = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getproperty", "Character")
    appl_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "getproperty", "Appliances")
    cnt_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "callproperty", "GetAllCountByTempletID")
    code_up, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushshort", 999), ("ifgt", "@bad"),
        ("getlex", slog), ("getproperty", char_mn), ("getproperty", appl_mn),
        ("pushint", abc.int_const(14111404)), ("callproperty", cnt_mn, 1),
        ("getlocal_1",), ("ifge", "@ok"),
        ("pushbyte", 3), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", traits["PacketPerform_CS_Emblem_Upgrade"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorEmblem", "nwEmblemUpgrade", [u], code_up, max_stack=4,
                        like="PacketPerform_CS_Emblem_Upgrade")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwEmblemUpgrade fails the check: {errs[:3]}")


def _add_nw_org_tree(abc):
    """TProcessorOrganization.nwOrgPickFruit(idx:uint) (0..3 user fruits only, never 4=Guild Fruit)
    and nwOrgInjectChakra(). Both reply handlers already guard FIsResourcesLoadCompleted."""
    def m(op, short):
        return _op_arg(abc, "TProcessorOrganization", "ProcessorPickFruitOnClick", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")
    pkt_pick = m("getproperty", "PACKETID_CS_Organization_PickUserFruitReq")
    pkt_add = _op_arg(abc, "TProcessorOrganization", "ProcessorPushChakraOnClick", "getproperty",
                      "PACKETID_CS_Organization_AddExpReq")
    u = abc.qname("", "uint")

    code_pick, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 0), ("iflt", "@bad"),
        ("getlocal_1",), ("pushbyte", 3), ("ifgt", "@bad"),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_pick),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorOrganization", "nwOrgPickFruit", [u], code_pick, max_stack=4,
                        like="PerformPacket_CS_Organization_ShowReq")
    abc.body_of[mi]["locals"] = 3
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwOrgPickFruit fails the check: {errs[:3]}")

    code_add, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_add),
        ("callproperty", acq, 1), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi2 = abc.add_method("TProcessorOrganization", "nwOrgInjectChakra", [], code_add, max_stack=4,
                         like="PerformPacket_CS_Organization_ShowReq")
    abc.body_of[mi2]["locals"] = 2
    errs = abcfile.check_body(abc, abc.body_of[mi2])
    if errs:
        raise ValueError(f"nwOrgInjectChakra fails the check: {errs[:3]}")


def _add_nw_awaken_direct(abc):
    """TProcessorWindowManAwaken.nwAwakenIdolumInfo() and nwAwakenExplore(tempId:uint).
    Returns 4 if FProcessorWindowManAwakenPanel is null (open Awakening UI once).
    HARD AS3 allowlist of the 16 zero-gold TAwakenExploration IDs (CostType 0 free/card, 1 silver)."""
    def m(meth, op, short):
        return _op_arg(abc, "TProcessorWindowManAwaken", meth, op, short)
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWindowManAwaken"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    panel = m("PACKETID_S2C_Awaken_Get_Idolum_Info", "getproperty", "FProcessorWindowManAwakenPanel")
    snet = m("olnySendPacket", "getlex", "SNetworkCore")
    cn = m("olnySendPacket", "getlex", "CONST_NETWORK")
    pkt_search = m("olnySendPacket", "getproperty", "PACKETID_C2S_Awaken_Search_Idolum_Info")
    acq = m("olnySendPacket", "callproperty", "PacketAcquire")
    dat = m("olnySendPacket", "getproperty", "Data")
    wu = m("olnySendPacket", "callpropvoid", "writeUnsignedInt")
    tx = m("olnySendPacket", "getproperty", "Transceiver")
    send = m("olnySendPacket", "callpropvoid", "PacketTransmit")

    code_i, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", traits["PACKETID_C2S_Awaken_Get_Idolum_Info"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorWindowManAwaken", "nwAwakenIdolumInfo", [], code_i, max_stack=3,
                        like="PACKETID_C2S_Awaken_Get_Bag_Info")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwAwakenIdolumInfo fails the check: {errs[:3]}")

    allowed_ids = (
        11100001, 11100002, 11100003, 11100004, 11100005,
        11100006, 11100007, 11100008, 11100009, 11100010,
        11300000, 11400000, 12300000, 12400000, 13300000, 13400000,
    )
    ops = [
        ("getlocal_0",), ("pushscope",),
    ]
    for tid in allowed_ids:
        ops += [("getlocal_1",), ("pushint", abc.int_const(tid)), ("ifeq", "@ok")]
    ops += [
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_search),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ]
    code_e, _l = abcfile.assemble(ops)
    u = abc.qname("", "uint")
    mi2 = abc.add_method("TProcessorWindowManAwaken", "nwAwakenExplore", [u], code_e, max_stack=4,
                         like="PACKETID_C2S_Awaken_Exchange_Idolum_Info")
    abc.body_of[mi2]["locals"] = 3
    errs = abcfile.check_body(abc, abc.body_of[mi2])
    if errs:
        raise ValueError(f"nwAwakenExplore fails the check: {errs[:3]}")


def _add_nw_potency(abc):
    """Patches TProcessorNinJaPractice.PerformPacket_SC_JinJaPractice_GetRewardOk to null-guard
    F_Last_Hero (offsets 82..125) and adds nwPotencyAddExp(hero, uid0, uid1, qty, tpl).
    HARD AS3 pill allowlist: 14107017..14107022 only; 1 <= qty <= 999."""
    body = abc.body_of[abc.find_method("TProcessorNinJaPractice", "PerformPacket_SC_JinJaPractice_GetRewardOk")]
    f_last = _op_arg(abc, "TProcessorNinJaPractice", "PerformPacket_SC_JinJaPractice_GetRewardOk",
                     "getproperty", "F_Last_Hero")
    guard, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", f_last), ("iftrue", "@has"),
        ("jump", "@has"),
        ("@has",),
    ])
    # Patch jump's s24 operand (last 3 bytes of guard) to skip offsets 82..125 to FUpdateHeroPower.
    guard = bytearray(guard)
    guard[-3:] = (43).to_bytes(3, "little", signed=True)
    abcfile.insert_code(body, 82, bytes(guard))
    body["max_stack"] = max(body["max_stack"], 3)
    errs = abcfile.check_body(abc, body)
    if errs:
        raise ValueError(f"GetRewardOk F_Last_Hero patch fails the check: {errs[:3]}")

    def m(op, short):
        return _op_arg(abc, "TProcessorNinJaPractice", "GetReward", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    pkt = m("getproperty", "PACKETID_CS_NinJaPractice_AddExp_Rep")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    ws = m("callpropvoid", "writeShort")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")

    ops = [("getlocal_0",), ("pushscope",)]
    for tpl in (14107017, 14107018, 14107019, 14107020, 14107021, 14107022):
        ops += [("getlocal", 5), ("pushint", abc.int_const(tpl)), ("ifeq", "@tplok")]
    ops += [
        ("pushbyte", 2), ("returnvalue",),
        ("@tplok",),
        ("getlocal", 4), ("pushbyte", 1), ("iflt", "@badqty"),
        ("getlocal", 4), ("pushshort", 999), ("ifgt", "@badqty"),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 6),
        ("getproperty", dat), ("setlocal", 7),
        ("getlocal", 7), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal", 7), ("pushbyte", 1), ("callpropvoid", ws, 1),
        ("getlocal", 7), ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlocal", 7), ("getlocal_3",), ("callpropvoid", wu, 1),
        ("getlocal", 7), ("getlocal", 4), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal", 6), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@badqty",), ("pushbyte", 3), ("returnvalue",),
    ]
    code, _l = abcfile.assemble(ops)
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorNinJaPractice", "nwPotencyAddExp", [u, u, u, u, u], code,
                        max_stack=4, like="C_S_Emergence_Req")
    abc.body_of[mi]["locals"] = 8
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwPotencyAddExp fails the check: {errs[:3]}")


def _add_nw_ninja_talent(abc):
    """TProcessorNinjaTalent.nwTalentInfo(), nwTalentUpgrade(count), nwTalentRefresh(refreshId, pos, op),
    nwTalentSet(id, pos). Guards FIsResourcesLoadCompleted (return 4).
    - nwTalentUpgrade(count): checks 1<=count<=999 and bag 14111424 (Talent Enchant Stone) >= count in AS3.
    - nwTalentRefresh(refreshId, pos, op): pos 1..6; when op == 1 (Roll), reads FWindowTalent.ConfigValue[pos - 1][2]
      and checks getInventoryById(14111425) (Talent Refine Stone) >= need in AS3, returning 5 if insufficient.
    - nwTalentSet(id, pos): pos 0..6.
    Also guards PerformPacket_SC_RefreshTalent_Force (UI call) and UpdateNinjaTalentInfo on FIsResourcesLoadCompleted."""
    loaded = _op_arg(abc, "TProcessorNinjaTalent", "Mount", "getlex", "FIsResourcesLoadCompleted")
    cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorNinjaTalent"))
    traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
    fwin = _op_arg(abc, "TProcessorNinjaTalent", "PerformPacket_SC_NinjaTalent_Info_Ret", "getproperty",
                   "FWindowTalent")
    fcfg = _op_arg(abc, "TProcessorWindowNinjaTalent", "refreshCostnumText", "getproperty", "ConfigValue")
    idx_mn = _op_arg(abc, "TProcessorWindowNinjaTalent", "refreshCostnumText", "getproperty", "[]")
    plen = _op_arg(abc, "TProcessorNinJaPractice", "GetReward", "getproperty", "length")
    i_t = abc.qname("", "int")

    # Guard async UI updates when Talent window isn't loaded
    b_force = abc.body_of[abc.find_method("TProcessorNinjaTalent", "PerformPacket_SC_RefreshTalent_Force")]
    g_force, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_force, 122, g_force)
    if abcfile.check_body(abc, b_force):
        raise ValueError(f"PerformPacket_SC_RefreshTalent_Force guard failed: {abcfile.check_body(abc, b_force)[:3]}")
    b_upd = abc.body_of[abc.find_method("TProcessorNinjaTalent", "UpdateNinjaTalentInfo")]
    g_upd, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_upd, 34, g_upd)
    if abcfile.check_body(abc, b_upd):
        raise ValueError(f"UpdateNinjaTalentInfo guard failed: {abcfile.check_body(abc, b_upd)[:3]}")

    code_i, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", traits["PerformPacket_CS_NinjaTalent_Info_Req"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorNinjaTalent", "nwTalentInfo", [], code_i, max_stack=3,
                        like="PerformPacket_CS_NinjaTalent_Info_Req")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwTalentInfo fails the check: {errs[:3]}")

    code_u, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushshort", 999), ("ifgt", "@bad"),
        ("getlocal_0",), ("pushint", abc.int_const(14111424)),
        ("callproperty", traits["getInventoryById"], 1),
        ("getlocal_1",), ("ifnlt", "@go"),
        ("pushbyte", 5), ("returnvalue",),
        ("@go",),
        ("getlocal_0",), ("getlocal_1",),
        ("callpropvoid", traits["PerformPacket_CS_NinjaTalent_Upgrade_Req"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    miu = abc.add_method("TProcessorNinjaTalent", "nwTalentUpgrade", [i_t], code_u, max_stack=4,
                         like="PerformPacket_CS_NinjaTalent_Upgrade_Req")
    errs = abcfile.check_body(abc, abc.body_of[miu])
    if errs:
        raise ValueError(f"nwTalentUpgrade fails the check: {errs[:3]}")

    code_r, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 6), ("ifgt", "@bad"),
        ("getlocal_3",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_3",), ("pushbyte", 3), ("ifgt", "@bad"),
        ("getlocal_3",), ("pushbyte", 1), ("ifne", "@go"),
        ("getlex", loaded), ("iftrue", "@loaded_cfg"), ("pushbyte", 4), ("returnvalue",),
        ("@loaded_cfg",),
        # Read dynamic per-slot stone cost FWindowTalent.ConfigValue[pos - 1][2]
        ("getlocal_0",), ("getproperty", fwin), ("dup",), ("iffalse", "@nostone_pop"),
        ("getproperty", fcfg), ("dup",), ("iffalse", "@nostone_pop"),
        ("dup",), ("getproperty", plen), ("getlocal_2",), ("iflt", "@nostone_pop"),
        ("getlocal_2",), ("decrement",), ("getproperty", idx_mn), ("dup",), ("iffalse", "@nostone_pop"),
        ("pushbyte", 2), ("getproperty", idx_mn),
        ("convert_i",), ("dup",), ("pushbyte", 1), ("iflt", "@nostone_pop"),
        ("setlocal", 4),
        ("getlocal_0",), ("pushint", abc.int_const(14111425)),
        ("callproperty", traits["getInventoryById"], 1),
        ("getlocal", 4), ("ifnlt", "@go"),
        ("pushbyte", 5), ("returnvalue",),
        ("@nostone_pop",), ("pop",), ("pushbyte", 5), ("returnvalue",),
        ("@go",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",), ("getlocal_3",),
        ("callpropvoid", traits["PerformPacket_CS_NinjaTalent_Refresh_Req"], 3),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi2 = abc.add_method("TProcessorNinjaTalent", "nwTalentRefresh", [i_t, i_t, i_t], code_r, max_stack=6,
                         like="PerformPacket_CS_NinjaTalent_Refresh_Req")
    abc.body_of[mi2]["locals"] = 5
    errs = abcfile.check_body(abc, abc.body_of[mi2])
    if errs:
        raise ValueError(f"nwTalentRefresh fails the check: {errs[:3]}")

    code_s, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_2",), ("pushbyte", 0), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 6), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", traits["PerformPacket_CS_NinjaTalent_Set_Req"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi3 = abc.add_method("TProcessorNinjaTalent", "nwTalentSet", [i_t, i_t], code_s, max_stack=4,
                         like="PerformPacket_CS_NinjaTalent_Set_Req")
    errs = abcfile.check_body(abc, abc.body_of[mi3])
    if errs:
        raise ValueError(f"nwTalentSet fails the check: {errs[:3]}")


def _add_nw_beast_devour(abc):
    """TPressorWindowTongLing.nwBeastDevour(dst0, dst1, src0, src1): sends CS_DevourBeast_Rep
    with HARDCODED mode=0 (silver ONLY, never gold mode 1). Rejects dst==src (return 2)."""
    def m(op, short):
        return _op_arg(abc, "TPressorTongLingDevour", "OnSureDevour", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    pkt = m("getproperty", "PACKETID_CS_DevourBeast_Rep")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")

    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("getlocal_3",), ("ifne", "@ok"),
        ("getlocal_2",), ("getlocal", 4), ("ifne", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 5),
        ("getproperty", dat), ("setlocal", 6),
        ("getlocal", 6), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal", 6), ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlocal", 6), ("getlocal_3",), ("callpropvoid", wu, 1),
        ("getlocal", 6), ("getlocal", 4), ("callpropvoid", wu, 1),
        ("getlocal", 6), ("pushbyte", 0), ("callpropvoid", wu, 1),  # HARDCODED SILVER MODE=0
        ("getlex", snet), ("getproperty", tx), ("getlocal", 5), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TPressorWindowTongLing", "nwBeastDevour", [u, u, u, u], code, max_stack=4,
                        like="sendTongLingZhen")
    abc.body_of[mi]["locals"] = 7
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwBeastDevour fails the check: {errs[:3]}")


def _add_nw_tavern_mora(abc):
    """TProcessorTavern.nwTavernMoraStart(gradeId:int) and nwTavernMoraThrow().
    Guards FIsResourcesLoadCompleted (return 4). Hardcodes MoraBtnType_Noraml=0 (silver) and
    CS_TavernNormalMoraReq byte=0 (free normal throw, never 1=paid WIN).
    Allowlists ONLY verified normal-wine TTavernGrade IDs: 30130002 (Lv50), 30130003 (Lv70), 30130004 (Lv80)."""
    loaded = _op_arg(abc, "TProcessorTavern", "Mount", "getlex", "FIsResourcesLoadCompleted")
    def mh(op, short):
        return _op_arg(abc, "TProcessorWindowTavernHeroList", "OnMoraBtnClick", op, short)
    snet = mh("getlex", "SNetworkCore")
    cn = mh("getlex", "CONST_NETWORK")
    pkt_start = mh("getproperty", "PACKETID_CS_TavernMoraReq")
    pkt_throw = _op_arg(abc, "TProcessorWindowTavernMora", "OnMoraClick", "getproperty",
                        "PACKETID_CS_TavernNormalMoraReq")
    acq = mh("callproperty", "PacketAcquire")
    dat = mh("getproperty", "Data")
    wb = mh("callpropvoid", "writeByte")
    wi = mh("callpropvoid", "writeInt")
    tx = mh("getproperty", "Transceiver")
    send = mh("callpropvoid", "PacketTransmit")

    ops = [
        ("getlocal_0",), ("pushscope",),
    ]
    for gid in (30130002, 30130003, 30130004):
        ops += [("getlocal_1",), ("pushint", abc.int_const(gid)), ("ifeq", "@ok")]
    ops += [
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_start),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("dup",),
        ("pushbyte", 0), ("callpropvoid", wb, 1),    # HARDCODED MoraBtnType_Noraml=0
        ("getlocal_1",), ("callpropvoid", wi, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ]
    code_s, _l = abcfile.assemble(ops)
    i_t = abc.qname("", "int")
    mi = abc.add_method("TProcessorTavern", "nwTavernMoraStart", [i_t], code_s, max_stack=5,
                        like="ProcessorOnRecruitClick")
    abc.body_of[mi]["locals"] = 3
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwTavernMoraStart fails the check: {errs[:3]}")

    code_t, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_throw),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getproperty", dat), ("pushbyte", 0), ("callpropvoid", wb, 1),  # HARDCODED normal throw=0
        ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi2 = abc.add_method("TProcessorTavern", "nwTavernMoraThrow", [], code_t, max_stack=4,
                         like="ProcessorOnRecruitClick")
    abc.body_of[mi2]["locals"] = 2
    errs = abcfile.check_body(abc, abc.body_of[mi2])
    if errs:
        raise ValueError(f"nwTavernMoraThrow fails the check: {errs[:3]}")


def _add_nw_beast_raise(abc):
    """TPressorWindowTongLing.nwBeastRaise(uid0, uid1, slot): sends CS_TongLingPeiYang_Rep with
    HARDCODED mode=3 (Epic 16h silver) and selsect=0 (N/A extra EXP). Rejects slot outside 1..3
    (return 2; slot 4 costs 200g). Also null-guards Pei_Yang_Back offset 54 on PeiYang_Obj &
    TongLingCulTivate so zero-UI raises never throw."""
    py_obj = _op_arg(abc, "TPressorWindowTongLing", "Pei_Yang_Back", "getproperty", "PeiYang_Obj")
    tl_cult = _op_arg(abc, "TPressorWindowTongLing", "Pei_Yang_Back", "getproperty", "TongLingCulTivate")
    mode_py = _op_arg(abc, "TPressorWindowTongLing", "Pei_Yang_Back", "getproperty", "ModePeiYang")
    b_back = abc.body_of[abc.find_method("TPressorWindowTongLing", "Pei_Yang_Back")]
    guard_m, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", mode_py), ("iftrue", "@ok"), ("returnvoid",), ("@ok",),
    ])
    abcfile.insert_code(b_back, 186, guard_m)
    guard_b, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", py_obj), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", tl_cult), ("iftrue", "@ok"),
        ("@ret",), ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_back, 54, guard_b)
    if abcfile.check_body(abc, b_back):
        raise ValueError(f"Pei_Yang_Back guard failed: {abcfile.check_body(abc, b_back)[:3]}")

    def m(op, short):
        return _op_arg(abc, "TPressorWindowTongLing", "back_PeiYang", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    pkt = m("getproperty", "PACKETID_CS_TongLingPeiYang_Rep")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")

    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_3",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_3",), ("pushbyte", 3), ("ifgt", "@bad"),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 4),
        ("getproperty", dat), ("setlocal", 5),
        ("getlocal", 5), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal", 5), ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlocal", 5), ("pushbyte", 3), ("callpropvoid", wu, 1),   # HARDCODED Epic=3
        ("getlocal", 5), ("pushbyte", 0), ("callpropvoid", wu, 1),   # HARDCODED selsect=0 (N/A)
        ("getlocal", 5), ("getlocal_3",), ("callpropvoid", wu, 1),   # slot 1..3
        ("getlex", snet), ("getproperty", tx), ("getlocal", 4), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TPressorWindowTongLing", "nwBeastRaise", [u, u, u], code, max_stack=4,
                        like="sendTongLingZhen")
    abc.body_of[mi]["locals"] = 6
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwBeastRaise fails the check: {errs[:3]}")


def _add_nw_eight_gates(abc):
    """TProcessorWindowManEightDoor: nwEightGatesInfo(), nwEightGatesGuide() (hardcoded u32 1 Gentle),
    nwEightGatesStop() (hardcoded u32 1 Stop/free direct claim), nwEightGatesOpen(majorType 20000001..20000008).
    Guards OnePanel.{UpdateByPage,UpdateMainPoint,UpdateEightCell} & TwoPanel.{PlayerEffect,UpdateView}
    on FIsInitilization so zero-UI calls never touch unbuilt display objects."""
    for cls_n, meths in (
        ("TProcessorWindowOnePanel", ("UpdateByPage", "UpdateMainPoint", "UpdateEightCell")),
        ("TProcessorWindowTwoPanel", ("PlayerEffect", "UpdateView")),
    ):
        init_mn = _op_arg(abc, cls_n, meths[0], "getproperty", "FIsInitilization") if False else None
        ci = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::" + cls_n))
        init_mn = next(t["name"] for t in abc.instances[ci]["traits"] if abc.short(t["name"]) == "FIsInitilization")
        for mname in meths:
            b = abc.body_of[abc.find_method(cls_n, mname)]
            g, _l = abcfile.assemble([
                ("getlocal_0",), ("getproperty", init_mn), ("iftrue", "@ok"), ("returnvoid",), ("@ok",),
            ])
            abcfile.insert_code(b, 2, g)
            errs = abcfile.check_body(abc, b)
            if errs:
                raise ValueError(f"{cls_n}.{mname} guard failed: {errs[:3]}")

    def m(op, short):
        return _op_arg(abc, "TProcessorWindowManEightDoor", "C_TO_S_2", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    pkt_info = _op_arg(abc, "TProcessorWindowManEightDoor", "PACKETID_C2S_Eight_Inner_Gates_Mission",
                       "getproperty", "PACKETID_C2S_Eight_Inner_Gates_Mission")
    pkt_guide = m("getproperty", "PACKETID_C2S_Eight_Inner_Gates_Blast_Cliffs")
    pkt_stop = _op_arg(abc, "TProcessorWindowManEightDoor", "C_TO_S_3",
                       "getproperty", "PACKETID_C2S_Eight_Inner_Gates_Blast_Double")
    pkt_open = _op_arg(abc, "TProcessorWindowManEightDoor", "PACKETID_C2S_Eight_Inner_Gates_Open_Gates",
                       "getproperty", "PACKETID_C2S_Eight_Inner_Gates_Open_Gates")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")
    u = abc.qname("", "uint")

    # Info (empty)
    code_i, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_info),
        ("callproperty", acq, 1), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorWindowManEightDoor", "nwEightGatesInfo", [], code_i, max_stack=4,
                        like="PACKETID_C2S_Eight_Inner_Gates_Mission")
    abc.body_of[mi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwEightGatesInfo fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    # Guide (hardcoded u32 1 = Gentle silver)
    for mname, pkt_mn in (("nwEightGatesGuide", pkt_guide), ("nwEightGatesStop", pkt_stop)):
        code_g, _l = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlex", snet), ("getlex", cn), ("getproperty", pkt_mn),
            ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
            ("getproperty", dat), ("pushbyte", 1), ("callpropvoid", wu, 1),  # HARDCODED 1 (Gentle / Stop)
            ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
            ("pushbyte", 0), ("returnvalue",),
        ])
        mg = abc.add_method("TProcessorWindowManEightDoor", mname, [], code_g, max_stack=4,
                            like="PACKETID_C2S_Eight_Inner_Gates_Mission")
        abc.body_of[mg]["locals"] = 2
        if abcfile.check_body(abc, abc.body_of[mg]):
            raise ValueError(f"{mname} fails: {abcfile.check_body(abc, abc.body_of[mg])[:3]}")

    # Open (majorType 20000001..20000008)
    code_o, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(20000001)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(20000008)), ("ifgt", "@bad"),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_open),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mo = abc.add_method("TProcessorWindowManEightDoor", "nwEightGatesOpen", [u], code_o, max_stack=4,
                        like="PACKETID_C2S_Eight_Inner_Gates_Open_Gates")
    abc.body_of[mo]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mo]):
        raise ValueError(f"nwEightGatesOpen fails: {abcfile.check_body(abc, abc.body_of[mo])[:3]}")


def _add_nw_sign_exchange(abc):
    """TProcessorDailySign.nwSignExchange(mallId:uint): sends CS_Mall_Buy [u32 mallId][i16 0].
    Hard AS3 allowlist of ONLY zero-gold TMall Model==1 rows: 11101002 (Feather Crystal 5 pts),
    11101004..11101008 (General/Primary/Mid/Adv/Epic Proofs 1 pt). Guards DailySign UI callbacks
    on FIsResourcesLoadCompleted so zero-UI calls never touch unbuilt display objects."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n, mname in (
        ("TProcessorDailySign", "UpdateIntegralInfo"),
        ("TProcessorWindowDailySign", "UpdateUI"),
        ("TProcessorWindowDailySign", "UpdateReward"),
    ):
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    def m(op, short):
        return _op_arg(abc, "TProcessorDailySign", "PacketPerform_CS_Exchange", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    pkt = m("getproperty", "PACKETID_CS_Mall_Buy")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    ws = m("callpropvoid", "writeShort")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")

    ops = [("getlocal_0",), ("pushscope",)]
    for mid in (11101002, 11101004, 11101005, 11101006, 11101007, 11101008):
        ops += [("getlocal_1",), ("pushint", abc.int_const(mid)), ("ifeq", "@ok")]
    ops += [
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("setlocal_3",),
        ("getlocal_3",), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal_3",), ("pushbyte", 0), ("callpropvoid", ws, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ]
    code, _l = abcfile.assemble(ops)
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorDailySign", "nwSignExchange", [u], code, max_stack=4,
                        like="PacketPerform_CS_NewGet")
    abc.body_of[mi]["locals"] = 4
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwSignExchange fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_accessory(abc):
    """TProcessorWindowAccessoryMain.nwAccessoryEnhance(uid0, uid1): sends CS_Accessory_Intensity_Req
    with HARDCODED mode=2 (gem/spar, 0 gold). Guards Accessory_Intensity_Back offset 40 on
    FIsResourcesLoadCompleted && FProcessorWindowAccessory."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    fwin = _op_arg(abc, "TProcessorWindowAccessoryMain", "Accessory_Intensity_Back",
                   "getproperty", "FProcessorWindowAccessory")
    b_back = abc.body_of[abc.find_method("TProcessorWindowAccessoryMain", "Accessory_Intensity_Back")]
    g, _l = abcfile.assemble([
        ("getlex", loaded), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", fwin), ("iftrue", "@ok"),
        ("@ret",), ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_back, 40, g)
    if abcfile.check_body(abc, b_back):
        raise ValueError(f"Accessory_Intensity_Back guard failed: {abcfile.check_body(abc, b_back)[:3]}")

    def m(op, short):
        return _op_arg(abc, "TProcessorWindowAccessoryMain", "IntensityAreaClick", op, short)
    snet = m("getlex", "SNetworkCore")
    cn = m("getlex", "CONST_NETWORK")
    pkt = m("getproperty", "PACKETID_CS_Accessory_Intensity_Req")
    acq = m("callproperty", "PacketAcquire")
    dat = m("getproperty", "Data")
    wu = m("callpropvoid", "writeUnsignedInt")
    wb = m("callpropvoid", "writeByte")
    tx = m("getproperty", "Transceiver")
    send = m("callpropvoid", "PacketTransmit")

    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
        ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
        ("getproperty", dat), ("setlocal", 4),
        ("getlocal", 4), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal", 4), ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlocal", 4), ("pushbyte", 2), ("callpropvoid", wb, 1),  # HARDCODED mode=2 (gem/spar)
        ("getlex", snet), ("getproperty", tx), ("getlocal_3",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorWindowAccessoryMain", "nwAccessoryEnhance", [u, u], code, max_stack=4,
                        like="Accessory_Intensity_Back")
    abc.body_of[mi]["locals"] = 5
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwAccessoryEnhance fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_shop_null_guards(abc):
    """Wave L zero-UI null guards + 1-click reward/registration senders:
    - UpdateNinjaPoint guarded on FTF_NinjaPoint in WorldMatchMall, KingwarMall, NinjaPointMall,
      and mall field null-guarded before UpdateNinjaPointUI in all 4 S2C handlers.
    - TProcessorWing.UpdateUI guarded on FIsResourcesLoadCompleted && visible.
    - TProcessorKingWar.PerformPacket_SC_KingWar_ApplyRet guarded on FProcessorWindowKingWarResult.
    - TProcessorCrossServerWar.PacketPerform_SC_EliteApplyRet guarded on FProcessorWindowCrossServerWar.
    - Adds nwWorldMatchReward(), nwKingWarApply(), nwEliteApply()."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n in ("TProcessorWorldMatchMall", "TProcessorKingwarMall", "TProcessorWindowNinjaPointMall"):
        lbl = _op_arg(abc, cls_n, "UpdateNinjaPoint", "getproperty", "FTF_NinjaPoint")
        b = abc.body_of[abc.find_method(cls_n, "UpdateNinjaPoint")]
        g, _l = abcfile.assemble([("getlocal_0",), ("getproperty", lbl), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.UpdateNinjaPoint guard failed: {abcfile.check_body(abc, b)[:3]}")

    # Guard null mall pointers in S2C shop handlers
    for cls_n, mname, fld, off in (
        ("TProcessorWorldMatch", "PerformPacket_SC_Buy", "FProcessorWorldMatchMall", 40),
        ("TProcessorKingWar", "PerformPacket_SC_KingWar_Buy_Ret", "FProcessorWindowKingWarMall", 40),
        ("TProcessorTopTeam", "PerformPacket_SC_TopTeam_Charge_Ret", "FProcessorWindowNinjaPointMall", 84),
        ("TProcessorTopTeam", "PerformPacket_SC_TopTeam_LoadPointShopInfo_Ret", "FProcessorWindowNinjaPointMall", 27),
        ("TProcessorKingWar", "PerformPacket_SC_KingWar_ApplyRet", "FProcessorWindowKingWarResult", 92),
    ):
        fm = _op_arg(abc, cls_n, mname, "getproperty", fld)
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlocal_0",), ("getproperty", fm), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, off, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    # Guard TProcessorCrossServerWar.PacketPerform_SC_EliteApplyRet on FProcessorWindowCrossServerWar
    f_csw = _op_arg(abc, "TProcessorCrossServerWar", "PacketPerform_SC_EliteApplyRet",
                    "getproperty", "FProcessorWindowCrossServerWar")
    b_csw = abc.body_of[abc.find_method("TProcessorCrossServerWar", "PacketPerform_SC_EliteApplyRet")]
    g_csw, _l = abcfile.assemble([("getlocal_0",), ("getproperty", f_csw), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_csw, 73, g_csw)
    if abcfile.check_body(abc, b_csw):
        raise ValueError(f"PacketPerform_SC_EliteApplyRet guard failed: {abcfile.check_body(abc, b_csw)[:3]}")

    # Guard TProcessorWing.UpdateUI on FIsResourcesLoadCompleted && visible
    vis = _op_arg(abc, "TProcessorWing", "ProcessorOnLoadInfoRet", "getproperty", "visible")
    b_w = abc.body_of[abc.find_method("TProcessorWing", "UpdateUI")]
    g_w, _l = abcfile.assemble([
        ("getlex", loaded), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", vis), ("iftrue", "@ok"),
        ("@ret",), ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_w, 2, g_w)
    if abcfile.check_body(abc, b_w):
        raise ValueError(f"TProcessorWing.UpdateUI guard failed: {abcfile.check_body(abc, b_w)[:3]}")

    # Guard TProcessorWing.PACKETID_SC_AutoFight offset 298 on FUIWindowInformationSure
    # (created only in ResourcesPerform_UIDispatch; zero-UI Cave auto-fight would throw #1009)
    info_sure = _op_arg(abc, "TProcessorWing", "PACKETID_SC_AutoFight", "getproperty", "FUIWindowInformationSure")
    b_af = abc.body_of[abc.find_method("TProcessorWing", "PACKETID_SC_AutoFight")]
    g_af, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", info_sure), ("iftrue", "@ok"),
        ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_af, 298, g_af)
    if abcfile.check_body(abc, b_af):
        raise ValueError(f"TProcessorWing.PACKETID_SC_AutoFight guard failed: {abcfile.check_body(abc, b_af)[:3]}")

    # 1-click: nwWorldMatchReward, nwEliteApply, nwKingWarApply
    for cls_n, new_n, target_n, like_n in (
        ("TProcessorWorldMatch", "nwWorldMatchReward", "OnGetReward", "OnGetReward"),
        ("TProcessorCrossServerWar", "nwEliteApply", "EliteApply", "EliteApply"),
    ):
        ci = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::" + cls_n))
        traits = {abc.short(t["name"]): t["name"] for t in abc.instances[ci]["traits"] if t["kb"] & 0x0F == 1}
        code_1, _l = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlocal_0",), ("callpropvoid", traits[target_n], 0),
            ("pushbyte", 0), ("returnvalue",),
        ])
        m1 = abc.add_method(cls_n, new_n, [], code_1, max_stack=2, like=like_n)
        if abcfile.check_body(abc, abc.body_of[m1]):
            raise ValueError(f"{new_n} fails: {abcfile.check_body(abc, abc.body_of[m1])[:3]}")

    def mk(op, short):
        return _op_arg(abc, "TProcessorKingWar", "ConfirmationOnOk", op, short)
    code_k, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", mk("getlex", "SNetworkCore")),
        ("getlex", mk("getlex", "CONST_NETWORK")),
        ("getproperty", mk("getproperty", "PACKETID_CS_KingWar_Apply_Req")),
        ("callproperty", mk("callproperty", "PacketAcquire"), 1), ("setlocal_1",),
        ("getlex", mk("getlex", "SNetworkCore")), ("getproperty", mk("getproperty", "Transceiver")),
        ("getlocal_1",), ("callpropvoid", mk("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    m_k = abc.add_method("TProcessorKingWar", "nwKingWarApply", [], code_k, max_stack=3,
                         like="PerformPacket_CS_KingWar_Buy_Req" if any(
                             abc.short(t["name"]) == "PerformPacket_CS_KingWar_Buy_Req"
                             for it in abc.instances if abc.mn(it["name"]).endswith("::TProcessorKingWar")
                             for t in it["traits"]) else "onSignUpHandle")
    abc.body_of[m_k]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[m_k]):
        raise ValueError(f"nwKingWarApply fails: {abcfile.check_body(abc, abc.body_of[m_k])[:3]}")


def _add_nw_daily_m(abc):
    """Wave M: TProcessorDailySign.{nwSignToday(), nwSignPack()} and
    TProcessorDailyWelfare.nwDailyWelfareClaim(boxId).
    - nwSignToday(): 0 args; computes today from STimingCore.GetServerTime() in AS3 (past-day
      gold Compensate is structurally impossible); returns 2 if already signed.
    - nwSignPack(): delegates to ProcessorOnGetReward(null) (empty pack/circle claim).
    - nwDailyWelfareClaim(boxId): allowlists boxId in (1, 2) (VIP0 F2P boxes) and HARDCODES
      GET_TYPE_Free = 0 (NEVER 1 = Gold)."""
    def ms(meth, op, short):
        return _op_arg(abc, "TProcessorDailySign", meth, op, short)
    snet = ms("ProcessorOnGetReward", "getlex", "SNetworkCore")
    cn = ms("ProcessorOnGetReward", "getlex", "CONST_NETWORK")
    pkt_commit = ms("ProcessorOnCompensate", "getproperty", "PACKETID_CS_Sign_Commit")
    acq = ms("ProcessorOnGetReward", "callproperty", "PacketAcquire")
    tx = ms("ProcessorOnGetReward", "getproperty", "Transceiver")
    send = ms("ProcessorOnGetReward", "callpropvoid", "PacketTransmit")
    dat = _op_arg(abc, "TProcessorDailySign", "PacketPerform_SC_SignCommit", "getproperty", "Data")
    wu = _op_arg(abc, "TProcessorDailySign", "PacketPerform_CS_Exchange", "callpropvoid", "writeUnsignedInt")
    date_mn = ms("PacketPerform_SC_SignCommit", "findpropstrict", "Date")
    timing = ms("PacketPerform_SC_SignCommit", "getlex", "STimingCore")
    get_srv = ms("PacketPerform_SC_SignCommit", "callproperty", "GetServerTime")
    date_p = ms("PacketPerform_SC_SignCommit", "getproperty", "date")
    fds = ms("PacketPerform_SC_SignCommit", "getproperty", "FDailySign")
    dlist = ms("PacketPerform_SC_SignCommit", "getproperty", "DayList")
    dlen = ms("PacketPerform_SC_SignLoad", "getproperty", "length")
    didx = ms("PacketPerform_SC_SignLoad", "getproperty", "[]")
    cls_ds = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorDailySign"))
    tr_ds = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_ds]["traits"] if t["kb"] & 0x0F == 1}

    code_st, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("findpropstrict", date_mn),
        ("getlex", timing), ("callproperty", get_srv, 0),
        ("pushshort", 1000), ("multiply",),
        ("constructprop", date_mn, 1),
        ("getproperty", date_p), ("convert_u",), ("setlocal_1",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushbyte", 31), ("ifgt", "@bad"),
        ("getlocal_0",), ("getproperty", fds), ("dup",), ("iffalse", "@chk_pop"),
        ("getproperty", dlist), ("dup",), ("iffalse", "@chk_pop"),
        ("dup",), ("getproperty", dlen), ("getlocal_1",), ("iflt", "@chk_pop"),
        ("getlocal_1",), ("decrement",), ("getproperty", didx),
        ("pushstring", abc.string("1")), ("ifne", "@send"),
        ("pushbyte", 2), ("returnvalue",),
        ("@chk_pop",), ("pop",),
        ("@send",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_commit),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorDailySign", "nwSignToday", [], code_st, max_stack=5, like="ProcessorOnGetReward")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwSignToday fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    code_sp, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("callpropvoid", tr_ds["ProcessorOnGetReward"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_sp = abc.add_method("TProcessorDailySign", "nwSignPack", [], code_sp, max_stack=3, like="ProcessorOnGetReward")
    if abcfile.check_body(abc, abc.body_of[mi_sp]):
        raise ValueError(f"nwSignPack fails: {abcfile.check_body(abc, abc.body_of[mi_sp])[:3]}")

    def mdw(op, short):
        return _op_arg(abc, "TProcessorWindowDailyWelfare", "GetReward", op, short)
    code_dw, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("ifeq", "@ok"),
        ("getlocal_1",), ("pushbyte", 2), ("ifeq", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", mdw("getlex", "SNetworkCore")), ("getlex", mdw("getlex", "CONST_NETWORK")),
        ("getproperty", mdw("getproperty", "PACKETID_CS_DailyWelfare_GetReward_Req")),
        ("callproperty", mdw("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_2",),
        ("getproperty", mdw("getproperty", "Data")), ("dup",),
        ("getlocal_1",), ("callpropvoid", mdw("callpropvoid", "writeInt"), 1),
        ("pushbyte", 0), ("callpropvoid", mdw("callpropvoid", "writeInt"), 1),  # HARDCODED GET_TYPE_Free=0
        ("getlex", mdw("getlex", "SNetworkCore")), ("getproperty", mdw("getproperty", "Transceiver")),
        ("getlocal_2",), ("callpropvoid", mdw("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_dw = abc.add_method("TProcessorDailyWelfare", "nwDailyWelfareClaim", [abc.qname("", "uint")], code_dw,
                           max_stack=5, like="PerformPacket_SC_DailyGetBackGroupRewardRet")
    abc.body_of[mi_dw]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi_dw]):
        raise ValueError(f"nwDailyWelfareClaim fails: {abcfile.check_body(abc, abc.body_of[mi_dw])[:3]}")


def _add_nw_claims_m(abc):
    """Wave M: TProcessorConsumeVip.nwConsumeVipDaily(), TProcessorArena.nwArenaReward(),
    plus null-guard TProcessorArena.PacketPerform_SC_GetReward_Ret @41 (sets BoxType=2 if closed)
    and TProcessorWindowProtagonist.Update @2 (FIsResourcesLoadCompleted)."""
    cls_cv = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorConsumeVip"))
    tr_cv = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_cv]["traits"] if t["kb"] & 0x0F == 1}
    code_cv, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushbyte", 1), ("pushbyte", 0),
        ("callpropvoid", tr_cv["PacketPerform_CS_ConsumeVip_Award"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_cv = abc.add_method("TProcessorConsumeVip", "nwConsumeVipDaily", [], code_cv, max_stack=4,
                           like="PacketPerform_CS_ConsumeVip_Info")
    if abcfile.check_body(abc, abc.body_of[mi_cv]):
        raise ValueError(f"nwConsumeVipDaily fails: {abcfile.check_body(abc, abc.body_of[mi_cv])[:3]}")

    fa_win = _op_arg(abc, "TProcessorArena", "PacketPerform_SC_GetReward_Ret", "getproperty", "FProcessorWindowArena")
    fa_dat = _op_arg(abc, "TProcessorArena", "PacketPerform_SC_Update", "getproperty", "FArenaData")
    box_mn = next(t["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TArenaData")
                  for t in it["traits"] if (t["kb"] & 0x0F) == 2 and abc.short(t["name"]) == "BoxType")
    b_ar = abc.body_of[abc.find_method("TProcessorArena", "PacketPerform_SC_GetReward_Ret")]
    g_ar, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", fa_win), ("iftrue", "@ok"),
        ("getlocal_0",), ("getproperty", fa_dat), ("pushbyte", 2), ("setproperty", box_mn),
        ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_ar, 41, g_ar)
    if abcfile.check_body(abc, b_ar):
        raise ValueError(f"TProcessorArena.PacketPerform_SC_GetReward_Ret guard failed: {abcfile.check_body(abc, b_ar)[:3]}")

    def ma(op, short):
        return _op_arg(abc, "TProcessorWindowArena", "OnGetReward", op, short)
    code_ar, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", ma("getlex", "SNetworkCore")), ("getlex", ma("getlex", "CONST_NETWORK")),
        ("getproperty", ma("getproperty", "PACKETID_CS_Arena_GetReward_Req")),
        ("callproperty", ma("callproperty", "PacketAcquire"), 1), ("setlocal_1",),
        ("getlex", ma("getlex", "SNetworkCore")), ("getproperty", ma("getproperty", "Transceiver")),
        ("getlocal_1",), ("callpropvoid", ma("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_ar = abc.add_method("TProcessorArena", "nwArenaReward", [], code_ar, max_stack=4, like="PacketPerform_SC_GetReward_Ret")
    abc.body_of[mi_ar]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi_ar]):
        raise ValueError(f"nwArenaReward fails: {abcfile.check_body(abc, abc.body_of[mi_ar])[:3]}")

    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    b_pr = abc.body_of[abc.find_method("TProcessorWindowProtagonist", "Update")]
    g_pr, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_pr, 2, g_pr)
    if abcfile.check_body(abc, b_pr):
        raise ValueError(f"TProcessorWindowProtagonist.Update guard failed: {abcfile.check_body(abc, b_pr)[:3]}")


def _add_nw_friends_m(abc):
    """Wave M: TProcessorFriend.nwFriendSendAll() + FIsResourcesLoadCompleted guards @2 on
    TProcessorFriend.{UpdateOverTiLiCount,CheckGiveTiLiBtn} and
    TGiveAndGetTiLi.{UpdateGetBtnState,UpdateYiYongCount}."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n, mname in (
        ("TProcessorFriend", "UpdateOverTiLiCount"),
        ("TProcessorFriend", "CheckGiveTiLiBtn"),
        ("TGiveAndGetTiLi", "UpdateGetBtnState"),
        ("TGiveAndGetTiLi", "UpdateYiYongCount"),
    ):
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")
    cls_f = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorFriend"))
    tr_f = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_f]["traits"] if t["kb"] & 0x0F == 1}
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("callpropvoid", tr_f["OneKeyGiveTiLiOnClick"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorFriend", "nwFriendSendAll", [], code, max_stack=3, like="OneKeyGetFun")
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwFriendSendAll fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_org_donate_m(abc):
    """Wave M: TProcessorOrganization.nwOrgDonateSilver(k:uint). HARDCODES type=0 (silver in K units;
    type=1 gold structurally impossible). Checks 1 <= k <= 50000 and k*1000 <= CreditSilverCoin."""
    def md(op, short):
        return _op_arg(abc, "TProcessorWindowOrgDonate", "OnBtnDonateMoneyClick", op, short)
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(50000)), ("ifgt", "@bad"),
        ("getlocal_1",), ("pushshort", 1000), ("multiply",),
        ("getlex", md("getlex", "SLogicsCore")), ("getproperty", md("getproperty", "Character")),
        ("getproperty", md("getproperty", "CreditSilverCoin")),
        ("callproperty", md("callproperty", "ToNumber"), 0),
        ("ifngt", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlex", md("getlex", "SNetworkCore")), ("getlex", md("getlex", "CONST_NETWORK")),
        ("getproperty", md("getproperty", "PACKETID_CS_Organization_DonateReq")),
        ("callproperty", md("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_2",),
        ("getproperty", md("getproperty", "Data")), ("dup",),
        ("pushbyte", 0), ("callpropvoid", md("callpropvoid", "writeUnsignedInt"), 1),  # HARDCODED SILVER=0
        ("getlocal_1",), ("callpropvoid", md("callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", md("getlex", "SNetworkCore")), ("getproperty", md("getproperty", "Transceiver")),
        ("getlocal_2",), ("callpropvoid", md("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorOrganization", "nwOrgDonateSilver", [abc.qname("", "uint")], code,
                        max_stack=5, like="PerformPacket_CS_GetCampReq")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwOrgDonateSilver fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_hokage_m(abc):
    """Wave M: TProcessorNarutoRoad.nwHokageClaim(taskId:uint). HARDCODES writeByte(0) (FREE normal
    reward; NEVER 1=VIP4). Guards PerformPacket_SC_TaskDataRet @63 on FIsResourcesLoadCompleted &&
    this.Visible (prevents popup!) and TProcessorWindowNarutoRoad.GetAwardUpdata @2."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    vis_mn = _op_arg(abc, "TProcessorNarutoRoad", "PerformPacket_SC_TaskDataRet", "setproperty", "Visible")
    b_td = abc.body_of[abc.find_method("TProcessorNarutoRoad", "PerformPacket_SC_TaskDataRet")]
    g_td, _l = abcfile.assemble([
        ("getlex", loaded), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", vis_mn), ("iftrue", "@ok"),
        ("@ret",), ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_td, 63, g_td)
    if abcfile.check_body(abc, b_td):
        raise ValueError(f"TProcessorNarutoRoad.PerformPacket_SC_TaskDataRet guard failed: {abcfile.check_body(abc, b_td)[:3]}")

    b_aw = abc.body_of[abc.find_method("TProcessorWindowNarutoRoad", "GetAwardUpdata")]
    g_aw, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_aw, 2, g_aw)
    if abcfile.check_body(abc, b_aw):
        raise ValueError(f"TProcessorWindowNarutoRoad.GetAwardUpdata guard failed: {abcfile.check_body(abc, b_aw)[:3]}")

    def mn(op, short):
        return _op_arg(abc, "TProcessorNarutoRoad", "ProcessorOnNarutoRoadInfoReq", op, short)
    pkt_rw = next(
        a[0] for cls_n in ("TProcessorNarutoRoad", "TProcessorWindowNarutoRoad")
        for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls_n)
        for t in it["traits"] if (t["kb"] & 0x0F) == 1
        for _o, _c, n, a, _n in abcfile.decode(abc.body_of[t["data"][1]]["code"])
        if n == "getproperty" and abc.short(a[0]) == "PACKETID_CS_NarutoRoad_GetRewardReq"
    )
    wb = next(
        a[0] for cls_n in ("TProcessorNarutoRoad", "TProcessorWindowNarutoRoad")
        for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls_n)
        for t in it["traits"] if (t["kb"] & 0x0F) == 1
        for _o, _c, n, a, _n in abcfile.decode(abc.body_of[t["data"][1]]["code"])
        if n == "callpropvoid" and abc.short(a[0]) == "writeByte"
    )
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(999999)), ("ifgt", "@bad"),
        ("getlex", mn("getlex", "SNetworkCore")), ("getlex", mn("getlex", "CONST_NETWORK")),
        ("getproperty", pkt_rw),
        ("callproperty", mn("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_2",),
        ("getproperty", mn("getproperty", "Data")), ("dup",),
        ("getlocal_1",), ("callpropvoid", mn("callpropvoid", "writeUnsignedInt"), 1),
        ("pushbyte", 0), ("callpropvoid", wb, 1),  # HARDCODED isVip=0 (FREE)
        ("getlex", mn("getlex", "SNetworkCore")), ("getproperty", mn("getproperty", "Transceiver")),
        ("getlocal_2",), ("callpropvoid", mn("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorNarutoRoad", "nwHokageClaim", [abc.qname("", "uint")], code,
                        max_stack=5, like="PacketPerform_CS_NarutoRoadTaskId")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwHokageClaim fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_transform_m(abc):
    """Wave M: TProcessorCopyClassroom.nwCopyHero(cardId:uint). AS3 fail-closed guard checks
    FProcessorWindowCopyClassroom.FreeChangeCopyHeroCount > 0. Guards UpdateBox @8, UpdateTF @2,
    UpDateBoxsFromRet @27 (preserves FChangeCopyHero town avatar transform)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for mname, off in (("UpdateBox", 8), ("UpdateTF", 2), ("UpDateBoxsFromRet", 27)):
        b = abc.body_of[abc.find_method("TProcessorWindowCopyClassroom", mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, off, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"TProcessorWindowCopyClassroom.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    fwin = _op_arg(abc, "TProcessorCopyClassroom", "PerformPacket_SC_Copy_LoadingHeroListRet",
                   "getproperty", "FProcessorWindowCopyClassroom")
    fcnt = next(t["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TProcessorWindowCopyClassroom")
                for t in it["traits"] if (t["kb"] & 0x0F) == 2 and abc.short(t["name"]) == "FreeChangeCopyHeroCount")
    def mc(op, short):
        return _op_arg(abc, "TProcessorWindowCopyClassroom", "CopyingHeroChangeBodyReq", op, short)
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_0",), ("getproperty", fwin), ("dup",), ("iffalse", "@bad_pop"),
        ("getproperty", fcnt), ("pushbyte", 0), ("ifgt", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@bad_pop",), ("pop",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlex", mc("getlex", "SNetworkCore")), ("getlex", mc("getlex", "CONST_NETWORK")),
        ("getproperty", mc("getproperty", "PACKETID_CS_CopyHero_CopyingHeroReq")),
        ("callproperty", mc("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_2",),
        ("getproperty", mc("getproperty", "Data")),
        ("getlocal_1",), ("callpropvoid", mc("callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", mc("getlex", "SNetworkCore")), ("getproperty", mc("getproperty", "Transceiver")),
        ("getlocal_2",), ("callpropvoid", mc("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorCopyClassroom", "nwCopyHero", [abc.qname("", "uint")], code,
                        max_stack=5, like="PerformPacket_CS_LoadingCopyHeroReq")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwCopyHero fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_ninjastars_m(abc):
    """Wave M: TProcessorNijiaStar.nwNinjaStarUp(heroId, starId) + guards @2 on
    TProcessorWindowMainPoint.UpdateUI and TProcessorWindowNijiaStar.UpdateUIMainPoint."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n, mname in (("TProcessorWindowMainPoint", "UpdateUI"), ("TProcessorWindowNijiaStar", "UpdateUIMainPoint")):
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    def mn(op, short):
        return _op_arg(abc, "TProcessorNijiaStar", "ProcessorSubPointOnClick", op, short)
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(11100000)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(11700000)), ("ifge", "@bad"),
        ("getlocal_2",), ("pushint", abc.int_const(82000001)), ("iflt", "@bad"),
        ("getlocal_2",), ("pushint", abc.int_const(82999999)), ("ifgt", "@bad"),
        ("getlex", mn("getlex", "SNetworkCore")), ("getlex", mn("getlex", "CONST_NETWORK")),
        ("getproperty", mn("getproperty", "PACKETID_CS_NijiaStar_LevelUpReq")),
        ("callproperty", mn("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_3",),
        ("getproperty", mn("getproperty", "Data")), ("dup",),
        ("getlocal_1",), ("callpropvoid", mn("callpropvoid", "writeUnsignedInt"), 1),
        ("getlocal_2",), ("callpropvoid", mn("callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", mn("getlex", "SNetworkCore")), ("getproperty", mn("getproperty", "Transceiver")),
        ("getlocal_3",), ("callpropvoid", mn("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi = abc.add_method("TProcessorNijiaStar", "nwNinjaStarUp", [u, u], code,
                        max_stack=5, like="PacketPerform_CS_NijiaSoulUpdateReq")
    abc.body_of[mi]["locals"] = 4
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwNinjaStarUp fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_bagclock_m(abc):
    """Wave M: TProcessorBackpack.{nwBagOnlineInfo(), nwBagOnlineExtend()} (free online-time slots)."""
    cls_bp = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorBackpack"))
    fua = next(t["name"] for t in abc.instances[cls_bp]["traits"] if abc.short(t["name"]) == "FProcessorUserAssets")
    cls_ua = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWindowUserAssets"))
    tr_ua = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_ua]["traits"] if t["kb"] & 0x0F == 1}
    for new_n, target in (("nwBagOnlineInfo", "RequestOnlineExtendInFormation"),
                          ("nwBagOnlineExtend", "RequestOnlineExtend")):
        code, _l = abcfile.assemble([
            ("getlocal_0",), ("pushscope",),
            ("getlocal_0",), ("getproperty", fua), ("dup",), ("iffalse", "@no"),
            ("callpropvoid", tr_ua[target], 0),
            ("pushbyte", 0), ("returnvalue",),
            ("@no",), ("pop",), ("pushbyte", 4), ("returnvalue",),
        ])
        mi = abc.add_method("TProcessorBackpack", new_n, [], code, max_stack=3, like="ProcessorUserAssetsOnClose")
        if abcfile.check_body(abc, abc.body_of[mi]):
            raise ValueError(f"{new_n} fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_masterslave_m(abc):
    """Wave M: TProcessorMentorship.{nwSlaveExtract(uid0, uid1), nwSlaveInteract(uid0, uid1)}.
    - nwSlaveExtract: hardcodes COMMAND_Draw=3, arg=0 (free Extract; NEVER 4=Squeeze or 6=Release).
    - nwSlaveInteract: looks up first TSlaveMessage with Type==1 (Sweet Words) in RESOURCEID_SlaveMessage,
      hardcodes COMMAND_Interaction=9.
    - Guards TProcessorWindowMentorship.UpdateUI @2 on FIsResourcesLoadCompleted."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    b_u = abc.body_of[abc.find_method("TProcessorWindowMentorship", "UpdateUI")]
    g_u, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_u, 2, g_u)
    if abcfile.check_body(abc, b_u):
        raise ValueError(f"TProcessorWindowMentorship.UpdateUI guard failed: {abcfile.check_body(abc, b_u)[:3]}")

    cls_m = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorMentorship"))
    tr_m = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_m]["traits"] if t["kb"] & 0x0F == 1}
    u = abc.qname("", "uint")

    code_ex, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("pushbyte", 3), ("pushbyte", 0),
        ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", tr_m["ProcessorOnCMDReq"], 5),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_ex = abc.add_method("TProcessorMentorship", "nwSlaveExtract", [u, u], code_ex, max_stack=6, like="PacketPerform_CS_LoadBaseDataReq")
    if abcfile.check_body(abc, abc.body_of[mi_ex]):
        raise ValueError(f"nwSlaveExtract fails: {abcfile.check_body(abc, abc.body_of[mi_ex])[:3]}")

    def miu(op, short):
        return _op_arg(abc, "TProcessorWindowInteraction", "UpdateInteractionUI", op, short)
    id_mn = next(t["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TDatebaseVO")
                 for t in it["traits"] if (t["kb"] & 0x0F) == 2 and abc.short(t["name"]) == "Identifier")
    code_in, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", miu("getlex", "SResourcesCore")),
        ("getproperty", miu("getproperty", "ResourceBin")),
        ("getlex", miu("getlex", "CONST_DATEBASEVO")),
        ("getproperty", miu("getproperty", "RESOURCEID_SlaveMessage")),
        ("callproperty", miu("callproperty", "GetBinsByResourceID"), 1),
        ("getlex", miu("getlex", "TBins")), ("astypelate",), ("coerce", miu("coerce", "TBins")),
        ("dup",), ("iffalse", "@nobin"),
        ("setlocal_3",),
        ("getlocal_3",), ("getproperty", miu("getproperty", "Count")), ("convert_u",), ("setlocal", 5),
        ("pushbyte", 0), ("setlocal", 4),
        ("@loop",), ("label",),
        ("getlocal", 4), ("getlocal", 5), ("ifnlt", "@done"),
        ("getlocal_3",), ("getlocal", 4), ("callproperty", miu("callproperty", "GetDatebaseByIndex"), 1),
        ("getlex", miu("getlex", "TSlaveMessage")), ("astypelate",), ("coerce", miu("coerce", "TSlaveMessage")),
        ("dup",), ("iffalse", "@next"),
        ("dup",), ("setlocal", 6),
        ("getproperty", miu("getproperty", "Type")), ("pushbyte", 1), ("ifne", "@next_plain"),
        ("getlocal_0",), ("pushnull",), ("pushbyte", 9),
        ("getlocal", 6), ("getproperty", id_mn),
        ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", tr_m["ProcessorOnCMDReq"], 5),
        ("pushbyte", 0), ("returnvalue",),
        ("@next",), ("pop",),
        ("@next_plain",),
        ("inclocal_i", 4), ("jump", "@loop"),
        ("@nobin",), ("pop",),
        ("@done",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi_in = abc.add_method("TProcessorMentorship", "nwSlaveInteract", [u, u], code_in, max_stack=6, like="PacketPerform_CS_LoadBaseDataReq")
    abc.body_of[mi_in]["locals"] = 7
    if abcfile.check_body(abc, abc.body_of[mi_in]):
        raise ValueError(f"nwSlaveInteract fails: {abcfile.check_body(abc, abc.body_of[mi_in])[:3]}")


def _add_nw_ramen_m(abc):
    """Wave M: TProcessorRamen.{nwRamenSendSelf(), nwRamenReceive(), nwRamenMakeFree()}.
    Guards @2 on FIsResourcesLoadCompleted: TProcessorWindowRamen.{UpdateUI,CheckBtn},
    TProcessorWindowGainRamen.UpdateFriends, TProcessorRamen.OnOpenFriend.
    CRITICAL F2P ONE-SHOT LATCH: inserts at TProcessorWindowRamen.LogicsPerform @218 inside
    KEY_MAKE_RAMEN setting FCostGold = (local_3 == 0) ? -777 : 999; nwRamenMakeFree requires
    FCostGold == -777 and immediately clears it to 0 before calling MakeRamen(null, 0)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n, mname in (
        ("TProcessorWindowRamen", "UpdateUI"),
        ("TProcessorWindowRamen", "CheckBtn"),
        ("TProcessorWindowGainRamen", "UpdateFriends"),
        ("TProcessorRamen", "OnOpenFriend"),
    ):
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    fcost = _op_arg(abc, "TProcessorWindowRamen", "OnMakeRamen", "initproperty", "FCostGold")
    b_lp = abc.body_of[abc.find_method("TProcessorWindowRamen", "LogicsPerform")]
    latch, _l = abcfile.assemble([
        ("getlocal_3",), ("pushbyte", 0), ("ifne", "@paid"),
        ("getlocal_0",), ("pushint", abc.int_const(-777)), ("setproperty", fcost),
        ("jump", "@after"),
        ("@paid",),
        ("getlocal_0",), ("pushint", abc.int_const(999)), ("setproperty", fcost),
        ("@after",),
    ])
    abcfile.insert_code(b_lp, 218, latch)
    b_lp["max_stack"] = max(b_lp["max_stack"], 3)
    if abcfile.check_body(abc, b_lp):
        raise ValueError(f"TProcessorWindowRamen.LogicsPerform latch failed: {abcfile.check_body(abc, b_lp)[:3]}")

    cls_r = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorRamen"))
    tr_r = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_r]["traits"] if t["kb"] & 0x0F == 1}
    fwin = _op_arg(abc, "TProcessorRamen", "PerformPacket_SC_Ramen_SendGoods", "getproperty", "FProcessorWindowRamen")

    code_ss, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushbyte", 0), ("convert_u",), ("pushnull",),
        ("callpropvoid", tr_r["SendGoods"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_ss = abc.add_method("TProcessorRamen", "nwRamenSendSelf", [], code_ss, max_stack=3, like="NoodleShop_C2S_InfoReq")
    if abcfile.check_body(abc, abc.body_of[mi_ss]):
        raise ValueError(f"nwRamenSendSelf fails: {abcfile.check_body(abc, abc.body_of[mi_ss])[:3]}")

    code_rv, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushnull",), ("callpropvoid", tr_r["ReceiveAwards"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_rv = abc.add_method("TProcessorRamen", "nwRamenReceive", [], code_rv, max_stack=3, like="NoodleShop_C2S_InfoReq")
    if abcfile.check_body(abc, abc.body_of[mi_rv]):
        raise ValueError(f"nwRamenReceive fails: {abcfile.check_body(abc, abc.body_of[mi_rv])[:3]}")

    code_mf, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fwin), ("dup",), ("iffalse", "@no_pop"),
        ("dup",), ("getproperty", fcost), ("pushint", abc.int_const(-777)), ("ifeq", "@go"),
        ("pop",), ("pushbyte", 2), ("returnvalue",),
        ("@no_pop",), ("pop",), ("pushbyte", 2), ("returnvalue",),
        ("@go",),
        ("pushbyte", 0), ("setproperty", fcost),  # ONE-SHOT: clear latch before sending
        ("getlocal_0",), ("pushnull",), ("pushbyte", 0), ("convert_u",),
        ("callpropvoid", tr_r["MakeRamen"], 2),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_mf = abc.add_method("TProcessorRamen", "nwRamenMakeFree", [], code_mf, max_stack=4, like="NoodleShop_C2S_InfoReq")
    if abcfile.check_body(abc, abc.body_of[mi_mf]):
        raise ValueError(f"nwRamenMakeFree fails: {abcfile.check_body(abc, abc.body_of[mi_mf])[:3]}")


def _add_nw_discord_cdk_m(abc):
    """Wave M: TProcessorDiscord.nwDiscordCDK(code:String) + guard @40 on PerformPacket_SC_CDKAwardRet."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    b_r = abc.body_of[abc.find_method("TProcessorDiscord", "PerformPacket_SC_CDKAwardRet")]
    g_r, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_r, 40, g_r)
    if abcfile.check_body(abc, b_r):
        raise ValueError(f"TProcessorDiscord.PerformPacket_SC_CDKAwardRet guard failed: {abcfile.check_body(abc, b_r)[:3]}")

    def md(op, short):
        return _op_arg(abc, "TProcessorDiscord", "PerformPacket_CS_CDKAwardReq", op, short)
    plen = _op_arg(abc, "TProcessorDailySign", "PacketPerform_SC_SignLoad", "getproperty", "length")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushnull",), ("ifeq", "@bad"),
        ("getlocal_1",), ("getproperty", plen), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("getproperty", plen), ("pushbyte", 24), ("ifgt", "@bad"),
        ("getlex", md("getlex", "SNetworkCore")), ("getlex", md("getlex", "CONST_NETWORK")),
        ("getproperty", md("getproperty", "PACKETID_CS_Discord_CDKAwardReq")),
        ("callproperty", md("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_2",),
        ("getproperty", md("getproperty", "Data")),
        ("getlex", md("getlex", "TUtilityString")), ("swap",), ("getlocal_1",),
        ("callpropvoid", md("callpropvoid", "FlushUTF"), 2),
        ("getlex", md("getlex", "SNetworkCore")), ("getproperty", md("getproperty", "Transceiver")),
        ("getlocal_2",), ("callpropvoid", md("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorDiscord", "nwDiscordCDK", [abc.qname("", "String")], code,
                        max_stack=5, like="PerformPacket_CS_CDKAwardReq")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwDiscordCDK fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_activity_b_m(abc):
    """Wave M: Be Quick (event 36, ActivityB) zero-UI hooks.
    - Guards TProcessorActivityB.UpdateUI @2 on FIsResourcesLoadCompleted (keeps ProcessorCheckEffect!).
    - Adds public TProcessorActivityB.nwActivityBClaimBox(idx:uint): HARD AS3 F2P GUARD requires
      1<=idx<=BoxList.length, box!=null, CurPrice==0, Status==1 (STATUS_CANGET), BuyCount>0.
      Calls PerformPacket_CS_AllReq(1, Vector.<int>([idx])) (TYPE_BUY_BOX=1).
    - Adds TProcessorActivityManager.{nwActivityBInfo(), nwActivityBClaim(idx:uint)}."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    b_ui = abc.body_of[abc.find_method("TProcessorActivityB", "UpdateUI")]
    g_ui, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_ui, 2, g_ui)
    if abcfile.check_body(abc, b_ui):
        raise ValueError(f"TProcessorActivityB.UpdateUI guard failed: {abcfile.check_body(abc, b_ui)[:3]}")

    fab = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getproperty", "FActivityB")
    boxlist = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getproperty", "BoxList")
    idx_mn = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getproperty", "[]")
    cur_price = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getproperty", "CurPrice")
    status_mn = _op_arg(abc, "TActivityB", "CheckStatus", "getproperty", "Status")
    buy_cnt = _op_arg(abc, "TActivityB", "CheckStatus", "getproperty", "BuyCount")
    blen = _op_arg(abc, "TActivityB", "CheckStatus", "getproperty", "length")
    vec_mn = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getlex", "Vector")
    int_mn = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getlex", "int")
    push_mn = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "callpropvoid", "push")
    all_req = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "callpropvoid", "PerformPacket_CS_AllReq")
    # locals: 1=idx, 2=box, 3=vec
    code_cb, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_0",), ("getproperty", fab), ("dup",), ("iffalse", "@bad_pop"),
        ("getproperty", boxlist), ("dup",), ("iffalse", "@bad_pop"),
        ("dup",), ("getproperty", blen), ("getlocal_1",), ("iflt", "@bad_pop"),
        ("getlocal_1",), ("decrement",), ("getproperty", idx_mn),
        ("dup",), ("iffalse", "@bad_pop"),
        ("dup",), ("setlocal_2",),
        ("getproperty", cur_price), ("pushbyte", 0), ("ifne", "@bad"),
        ("getlocal_2",), ("getproperty", status_mn), ("pushbyte", 1), ("ifne", "@bad"),
        ("getlocal_2",), ("getproperty", buy_cnt), ("pushbyte", 0), ("ifngt", "@bad"),
        ("getlex", vec_mn), ("getlex", int_mn), ("applytype", 1), ("construct", 0),
        ("dup",), ("setlocal_3",),
        ("getlocal_1",), ("convert_i",), ("callpropvoid", push_mn, 1),
        ("getlocal_0",), ("pushbyte", 1), ("convert_u",), ("getlocal_3",),
        ("callpropvoid", all_req, 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad_pop",), ("pop",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    u = abc.qname("", "uint")
    mi_cb = abc.add_method("TProcessorActivityB", "nwActivityBClaimBox", [u], code_cb,
                           max_stack=5, like="Mount")
    abc.body_of[mi_cb]["locals"] = 4
    if abcfile.check_body(abc, abc.body_of[mi_cb]):
        raise ValueError(f"nwActivityBClaimBox fails: {abcfile.check_body(abc, abc.body_of[mi_cb])[:3]}")

    def mli(op, short):
        return _op_arg(abc, "TProcessorBaseActivity", "PerformPacket_CS_LoadInfoReq", op, short)
    code_bi, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", mli("getlex", "SNetworkCore")),
        ("getlex", mli("getlex", "CONST_NETWORK")),
        ("getproperty", mli("getproperty", "PACKETID_CS_HappyTreasure_LoadInfoReq")),
        ("callproperty", mli("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_1",),
        ("getproperty", mli("getproperty", "Data")), ("dup",),
        ("pushbyte", 36), ("callpropvoid", mli("callpropvoid", "writeUnsignedInt"), 1),  # ActivityB = 36
        ("pushbyte", 1), ("callpropvoid", mli("callpropvoid", "writeUnsignedInt"), 1),   # NEED_CONFIG = 1
        ("getlex", mli("getlex", "SNetworkCore")), ("getproperty", mli("getproperty", "Transceiver")),
        ("getlocal_1",), ("callpropvoid", mli("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_bi = abc.add_method("TProcessorActivityManager", "nwActivityBInfo", [], code_bi,
                           max_stack=5, like="Mount")
    abc.body_of[mi_bi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi_bi]):
        raise ValueError(f"nwActivityBInfo fails: {abcfile.check_body(abc, abc.body_of[mi_bi])[:3]}")

    cls_am = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorActivityManager"))
    tr_am = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_am]["traits"] if t["kb"] & 0x0F == 1}
    ab_type = next(it["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TProcessorActivityB"))
    code_bc, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushbyte", 36), ("callproperty", tr_am["GetWindowByIdentify"], 1),
        ("getlex", ab_type), ("astypelate",),
        ("dup",), ("iffalse", "@null_pop"),
        ("getlocal_1",), ("callproperty", abc.qname("", "nwActivityBClaimBox"), 1),
        ("returnvalue",),
        ("@null_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi_bc = abc.add_method("TProcessorActivityManager", "nwActivityBClaim", [u], code_bc,
                           max_stack=4, like="Mount")
    if abcfile.check_body(abc, abc.body_of[mi_bc]):
        raise ValueError(f"nwActivityBClaim fails: {abcfile.check_body(abc, abc.body_of[mi_bc])[:3]}")


def _add_nw_lottery_m(abc):
    """Wave M: Ninja Treasure (Lottery, event 0) zero-UI free-draw hook.
    - Guards TProcessorLottery.PerformPacket_SC_FreeLotteryRet @94 then @51 (descending!) on
      FIsResourcesLoadCompleted (prevents NPE on unloaded window & DelayReport item list).
    - Adds TProcessorLottery.nwLotteryFree(kind:uint): 1=TYPE_OUTSIDE (checks NextTime <= GetServerTick()),
      2=TYPE_INSIDE (checks CostProgress > 0 && FreeExp >= CostProgress). Uses separate
      PACKETID_CS_Lottery_FreeLotteryReq (NEVER CS_Lottery_GoldLotteryReq)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    b_fr = abc.body_of[abc.find_method("TProcessorLottery", "PerformPacket_SC_FreeLotteryRet")]
    for off in (94, 51):
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b_fr, off, g)
        if abcfile.check_body(abc, b_fr):
            raise ValueError(f"TProcessorLottery.PerformPacket_SC_FreeLotteryRet @{off} guard failed: {abcfile.check_body(abc, b_fr)[:3]}")

    fl = _op_arg(abc, "TProcessorLottery", "PerformPacket_SC_LoadInfoRet", "getproperty", "FLottery")
    nxt_t = _op_arg(abc, "TUILotteryOutside", "LogicsPerform", "getproperty", "NextTime")
    timing = _op_arg(abc, "TUILotteryOutside", "LogicsPerform", "getlex", "STimingCore")
    gtick = _op_arg(abc, "TUILotteryOutside", "LogicsPerform", "callproperty", "GetServerTick")
    fexp = _op_arg(abc, "TUILotteryOutside", "UpdateBar", "getproperty", "FreeExp")
    cprog = _op_arg(abc, "TUILotteryOutside", "UpdateBar", "getproperty", "CostProgress")
    def ml(op, short):
        return _op_arg(abc, "TProcessorLottery", "PerformPacket_CS_FreeLotteryReq", op, short)
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("ifeq", "@k_ok"),
        ("getlocal_1",), ("pushbyte", 2), ("ifeq", "@k_ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@k_ok",),
        ("getlocal_0",), ("getproperty", fl), ("dup",), ("iffalse", "@no_pop"),
        ("setlocal_2",),
        ("getlocal_1",), ("pushbyte", 1), ("ifne", "@inside"),
        ("getlocal_2",), ("getproperty", nxt_t),
        ("getlex", timing), ("callproperty", gtick, 0),
        ("ifle", "@send"),
        ("pushbyte", 3), ("returnvalue",),
        ("@inside",),
        ("getlocal_2",), ("getproperty", cprog), ("pushbyte", 0), ("ifngt", "@notready"),
        ("getlocal_2",), ("getproperty", fexp),
        ("getlocal_2",), ("getproperty", cprog),
        ("ifnlt", "@send"),
        ("@notready",), ("pushbyte", 3), ("returnvalue",),
        ("@no_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
        ("@send",),
        ("getlex", ml("getlex", "SNetworkCore")),
        ("getlex", ml("getlex", "CONST_NETWORK")),
        ("getproperty", ml("getproperty", "PACKETID_CS_Lottery_FreeLotteryReq")),
        ("callproperty", ml("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal_3",),
        ("getproperty", ml("getproperty", "Data")),
        ("getlocal_1",), ("callpropvoid", ml("callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", ml("getlex", "SNetworkCore")), ("getproperty", ml("getproperty", "Transceiver")),
        ("getlocal_3",), ("callpropvoid", ml("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorLottery", "nwLotteryFree", [abc.qname("", "uint")], code,
                        max_stack=5, like="Mount")
    abc.body_of[mi]["locals"] = 4
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwLotteryFree fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_rings_n(abc):
    """Wave N: tap TProcessorShortcuts.ShowEffectNotification @2 -> JS_RING(pos, type, show) and
    add TProcessorLobby.nwRings() returning compact snapshot:
    'da=0:0,1:0,...;tt=open,rest,pts;act=01...;fn=01...;ev=id:vis:lit,...' (read-only, try/catch)."""
    ei = abc.qname("flash.external", "ExternalInterface")
    b_se = abc.body_of[abc.find_method("TProcessorShortcuts", "ShowEffectNotification")]
    c_se, lab_se = abcfile.assemble([
        ("@try",),
        ("getlex", ei), ("getproperty", abc.qname("", "available")), ("iffalse", "@end"),
        ("getlex", ei), ("pushstring", abc.string(JS_RING)),
        ("getlocal_1",), ("getlocal_2",), ("getlocal_3",),
        ("callpropvoid", abc.qname("", "call"), 4),
        ("@tryend",),
        ("jump", "@end"),
        ("@catch",), ("pop",), ("getlocal_0",), ("pushscope",),
        ("@end",),
    ])
    abcfile.insert_code(b_se, 2, c_se, exceptions=[[lab_se["@try"], lab_se["@tryend"], lab_se["@catch"], 0, 0]])
    b_se["max_stack"] = max(b_se["max_stack"], 6)
    if abcfile.check_body(abc, b_se):
        raise ValueError(f"ShowEffectNotification tap failed: {abcfile.check_body(abc, b_se)[:3]}")

    def slot(cls_n, sname):
        i = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::" + cls_n))
        return next(t["name"] for t in abc.instances[i]["traits"] if abc.short(t["name"]) == sname)

    def q(s):
        return abc.qname("", s)

    cs_mn = _op_arg(abc, "TWindowActivity", "ShowEffectNotification", "getlex", "CONST_SHORTCUTS")
    # locals: 1=out, 2=tmp/obj, 3=vec/sc, 4=i, 5=n, 6=btn/types, 7=ev_id, 8=vis, 9=lit
    items = [
        ("getlocal_0",), ("pushscope",),
        ("pushstring", abc.string("")), ("setlocal_1",),
        ("@try",),
        # da=i:v,... from FProcessorDailyActivity.FActivityStatusVect
        ("getlocal_0",), ("getproperty", slot("TProcessorLobby", "FProcessorDailyActivity")),
        ("dup",), ("iffalse", "@no_da_pop"),
        ("getproperty", slot("TProcessorDailyActivity", "FActivityStatusVect")),
        ("dup",), ("iffalse", "@no_da_pop"),
        ("setlocal_3",),
        ("pushstring", abc.string("da=")), ("setlocal_1",),
        ("getlocal_3",), ("getproperty", q("length")), ("convert_i",), ("setlocal", 5),
        ("pushbyte", 0), ("setlocal", 4),
        ("@da_lp",), ("label",),
        ("getlocal", 4), ("getlocal", 5), ("ifnlt", "@da_end"),
        ("getlocal", 4), ("pushbyte", 0), ("ifeq", "@da_nocom"),
        ("getlocal_1",), ("pushstring", abc.string(",")), ("add",), ("setlocal_1",),
        ("@da_nocom",),
        ("getlocal_1",), ("getlocal", 4), ("convert_s",), ("add",),
        ("pushstring", abc.string(":")), ("add",),
        ("getlocal_3",), ("getlocal", 4), ("getproperty", _op_arg(abc, "TProcessorDailyActivity", "GetDailyActivity", "getproperty", "[]")),
        ("convert_s",), ("add",), ("setlocal_1",),
        ("inclocal_i", 4), ("jump", "@da_lp"),
        ("@no_da_pop",), ("pop",),
        ("@da_end",),
        # ;tt=open,rest,pts from FProcessorTopTeam.FTopTeamData
        ("getlocal_0",), ("getproperty", slot("TProcessorLobby", "FProcessorTopTeam")),
        ("dup",), ("iffalse", "@no_tt_pop"),
        ("getproperty", slot("TProcessorTopTeam", "FTopTeamData")),
        ("dup",), ("iffalse", "@no_tt_pop"),
        ("setlocal_2",),
        ("getlocal_1",), ("pushstring", abc.string(";tt=")), ("add",),
        ("getlocal_2",), ("getproperty", q("FunctionIsOpen")), ("convert_s",), ("add",),
        ("pushstring", abc.string(",")), ("add",),
        ("getlocal_2",), ("getproperty", q("RestPlayCount")), ("convert_s",), ("add",),
        ("pushstring", abc.string(",")), ("add",),
        ("getlocal_2",), ("getproperty", q("NinjaPoint")), ("convert_s",), ("add",),
        ("setlocal_1",),
        ("jump", "@tt_end"),
        ("@no_tt_pop",), ("pop",),
        ("@tt_end",),
        # ;act=01... from FProcessorShortcuts.FWindowActivity.FIsEffects
        ("getlocal_0",), ("getproperty", slot("TProcessorLobby", "FProcessorShortcuts")),
        ("dup",), ("iffalse", "@no_sc_pop"),
        ("setlocal_2",),
        ("getlocal_2",), ("getproperty", slot("TProcessorShortcuts", "FWindowActivity")),
        ("dup",), ("iffalse", "@no_act_pop"),
        ("getproperty", slot("TWindowActivity", "FIsEffects")),
        ("dup",), ("iffalse", "@no_act_pop"),
        ("setlocal_3",),
        ("getlocal_1",), ("pushstring", abc.string(";act=")), ("add",), ("setlocal_1",),
        ("getlocal_3",), ("getproperty", q("length")), ("convert_i",), ("setlocal", 5),
        ("pushbyte", 0), ("setlocal", 4),
        ("@act_lp",), ("label",),
        ("getlocal", 4), ("getlocal", 5), ("ifnlt", "@act_end"),
        ("getlocal_3",), ("getlocal", 4), ("getproperty", _op_arg(abc, "TProcessorDailyActivity", "GetDailyActivity", "getproperty", "[]")),
        ("iffalse", "@act_0"),
        ("getlocal_1",), ("pushstring", abc.string("1")), ("add",), ("setlocal_1",),
        ("jump", "@act_nxt"),
        ("@act_0",),
        ("getlocal_1",), ("pushstring", abc.string("0")), ("add",), ("setlocal_1",),
        ("@act_nxt",),
        ("inclocal_i", 4), ("jump", "@act_lp"),
        ("@no_act_pop",), ("pop",),
        ("@act_end",),
        # ;fn=01... from FProcessorShortcuts.FWindowFunction.FUIShortcut.GetIsEffectByIndex(i)
        ("getlocal_2",), ("getproperty", slot("TProcessorShortcuts", "FWindowFunction")),
        ("dup",), ("iffalse", "@no_fn_pop"),
        ("getproperty", slot("TWindowFunction", "FUIShortcut")),
        ("dup",), ("iffalse", "@no_fn_pop"),
        ("setlocal_3",),
        ("getlocal_1",), ("pushstring", abc.string(";fn=")), ("add",), ("setlocal_1",),
        ("getlocal_3",), ("getproperty", q("IsEffectLength")), ("convert_i",), ("setlocal", 5),
        ("pushbyte", 0), ("setlocal", 4),
        ("@fn_lp",), ("label",),
        ("getlocal", 4), ("getlocal", 5), ("ifnlt", "@fn_end"),
        ("getlocal_3",), ("getlocal", 4), ("callproperty", q("GetIsEffectByIndex"), 1),
        ("iffalse", "@fn_0"),
        ("getlocal_1",), ("pushstring", abc.string("1")), ("add",), ("setlocal_1",),
        ("jump", "@fn_nxt"),
        ("@fn_0",),
        ("getlocal_1",), ("pushstring", abc.string("0")), ("add",), ("setlocal_1",),
        ("@fn_nxt",),
        ("inclocal_i", 4), ("jump", "@fn_lp"),
        ("@no_fn_pop",), ("pop",),
        ("@fn_end",),
        # ;ev=id:vis:lit,... from NewActiveList / NewActivitySecondary / ActiveListThird
        ("getlocal_1",), ("pushstring", abc.string(";ev=")), ("add",), ("setlocal_1",),
    ]
    idx_mn = _op_arg(abc, "TProcessorDailyActivity", "GetDailyActivity", "getproperty", "[]")
    # append 3 event lists safely
    for tag, getter_ops, const_name in (
        ("n1", [
            ("getlocal_2",), ("getproperty", slot("TProcessorShortcuts", "FWindowNewActiveList")),
            ("dup",), ("iffalse", "@n1_skip_pop"),
            ("getproperty", slot("TWindowNewActiveList", "FUIShortcut")),
        ], "NEW_ACTIVELIST_TYPE"),
        ("n2", [
            ("getlocal_2",), ("getproperty", slot("TProcessorShortcuts", "FWindowNewActiveList")),
            ("dup",), ("iffalse", "@n2_skip_pop"),
            ("getproperty", slot("TWindowNewActiveList", "FWindowNewActivitySecondary")),
            ("dup",), ("iffalse", "@n2_skip_pop"),
            ("getproperty", slot("TWindowNewActivitySecondary", "FUIShortcut")),
        ], "NEW_ACTIVELIST_SECONDARY_TYPE"),
        ("n3", [
            ("getlocal_2",), ("getproperty", slot("TProcessorShortcuts", "FWindowActiveListThird")),
            ("dup",), ("iffalse", "@n3_skip_pop"),
            ("getproperty", slot("TWindowActiveListThird", "FUIShortcut")),
        ], "ACTIVELIST_THIRD_TYPE"),
    ):
        items += getter_ops + [
            ("dup",), ("iffalse", f"@{tag}_skip_pop"),
            ("setlocal_3",),
            ("getlex", cs_mn), ("getproperty", q(const_name)),
            ("dup",), ("iffalse", f"@{tag}_skip_pop"),
            ("setlocal", 6),
            ("getlocal", 6), ("getproperty", q("length")), ("convert_i",), ("setlocal", 5),
            ("pushbyte", 0), ("setlocal", 4),
            (f"@{tag}_lp",), ("label",),
            ("getlocal", 4), ("getlocal", 5), ("ifnlt", f"@{tag}_end"),
            ("getlocal", 6), ("getlocal", 4), ("getproperty", idx_mn), ("convert_i",), ("setlocal", 7),
            ("getlocal", 7), ("pushshort", 999), ("ifeq", f"@{tag}_nxt"),
            ("pushbyte", 0), ("setlocal", 8),
            ("pushbyte", 0), ("setlocal", 9),
            ("getlocal_3",), ("getlocal", 4), ("callproperty", q("GetButtonByIndex"), 1),
            ("dup",), ("iffalse", f"@{tag}_nob_pop"),
            ("getproperty", q("visible")), ("iffalse", f"@{tag}_nov"),
            ("pushbyte", 1), ("setlocal", 8),
            (f"@{tag}_nov",),
            ("jump", f"@{tag}_lit"),
            (f"@{tag}_nob_pop",), ("pop",),
            (f"@{tag}_lit",),
            ("getlocal", 4), ("getlocal_3",), ("getproperty", q("IsEffectLength")), ("ifnlt", f"@{tag}_emit"),
            ("getlocal_3",), ("getlocal", 4), ("callproperty", q("GetIsEffectByIndex"), 1),
            ("iffalse", f"@{tag}_emit"),
            ("pushbyte", 1), ("setlocal", 9),
            (f"@{tag}_emit",),
            ("getlocal_1",), ("getlocal", 7), ("convert_s",), ("add",),
            ("pushstring", abc.string(":")), ("add",),
            ("getlocal", 8), ("convert_s",), ("add",),
            ("pushstring", abc.string(":")), ("add",),
            ("getlocal", 9), ("convert_s",), ("add",),
            ("pushstring", abc.string(",")), ("add",),
            ("setlocal_1",),
            (f"@{tag}_nxt",),
            ("inclocal_i", 4), ("jump", f"@{tag}_lp"),
            (f"@{tag}_skip_pop",), ("pop",),
            (f"@{tag}_end",),
        ]
    items += [
        ("jump", "@ret"),
        ("@no_sc_pop",), ("pop",),
        ("@ret",),
        ("getlocal_1",), ("returnvalue",),
        ("@tryend",),
        ("@catch",), ("setlocal", 2), ("getlocal_0",), ("pushscope",),
        ("pushstring", abc.string("ERR:")), ("getlocal_2",), ("convert_s",), ("add",), ("returnvalue",),
    ]
    code, lab = abcfile.assemble(items)
    exc = [[lab["@try"], lab["@tryend"], lab["@catch"], 0, 0]]
    mi = abc.add_method("TProcessorLobby", "nwRings", [], code, max_stack=6, like="nwMem", exceptions=exc)
    abc.body_of[mi]["locals"] = 10
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"nwRings fails: {errs[:3]}")

    # Wave Q.3: guard TProcessorTopTeam.PerformPacket_SC_Sys_Open_Ret against null
    # FProcessorWindowTopTeamRoonList zero-UI so FTopTeamData.FunctionIsOpen still updates.
    b_so = abc.body_of[abc.find_method("TProcessorTopTeam", "PerformPacket_SC_Sys_Open_Ret")]
    ins_so = list(abcfile.decode(b_so["code"]))
    idx_pc = next(i for i in range(1, len(ins_so))
                  if ins_so[i][2] == "callpropvoid" and abc.short(ins_so[i][3][0]) == "ProcessorClose"
                  and ins_so[i - 1][2] == "findpropstrict")
    off_so = ins_so[idx_pc - 1][0]
    froom = _op_arg(abc, "TProcessorTopTeam", "PerformPacket_SC_Sys_Open_Ret",
                    "getproperty", "FProcessorWindowTopTeamRoonList")
    fttd = _op_arg(abc, "TProcessorTopTeam", "PerformPacket_SC_Sys_Open_Ret",
                   "getproperty", "FTopTeamData")
    ffopen = _op_arg(abc, "TProcessorTopTeam", "PerformPacket_SC_Sys_Open_Ret",
                     "setproperty", "FunctionIsOpen")
    g_so, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", froom), ("iftrue", "@ok"),
        ("getlocal_0",), ("getproperty", fttd), ("getlocal_3",), ("setproperty", ffopen),
        ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_so, off_so, g_so)
    if abcfile.check_body(abc, b_so):
        raise ValueError(f"PerformPacket_SC_Sys_Open_Ret guard failed: {abcfile.check_body(abc, b_so)[:3]}")


def _add_nw_daily_n(abc):
    """Wave N: TProcessorDailyQuest.{nwDailyInfo(), nwDailyReward(), nwDailyRefresh()}.
    Guards TProcessorWindowTask.{update, updateRefresh, UpdateExtraText} @2 and
    TProcessorDailyQuest.PerformPacket_SC_DailyTask_RewardRetResponse @85 on FIsResourcesLoadCompleted."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n, mname, off in (
        ("TProcessorWindowTask", "update", 2),
        ("TProcessorWindowTask", "updateRefresh", 2),
        ("TProcessorWindowTask", "UpdateExtraText", 2),
        ("TProcessorDailyQuest", "PerformPacket_SC_DailyTask_RewardRetResponse", 85),
    ):
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, off, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} @{off} guard failed: {abcfile.check_body(abc, b)[:3]}")

    def md(meth, op, short):
        return _op_arg(abc, "TProcessorDailyQuest", meth, op, short)
    def mp(op, short):
        return _op_arg(abc, "TProcessorWindowPoint", "TanKuangSiMiDa", op, short)
    b_ir = abc.body_of[abc.find_method("TProcessorDailyQuest", "PerformPacket_SC_DailyTask_InfoResponse")]
    g_ir, _l = abcfile.assemble([
        ("dup",), ("iffalse", "@skip_vis"), ("pop",),
        ("getlocal_0",), ("getproperty", md("PerformPacket_SC_DailyTask_InfoResponse", "getproperty", "FProcessorWindowTask")),
        ("getproperty", abc.qname("", "Visible")), ("@skip_vis",),
    ])
    abcfile.insert_code(b_ir, 68, g_ir)
    if abcfile.check_body(abc, b_ir):
        raise ValueError(f"PerformPacket_SC_DailyTask_InfoResponse @68 guard failed: {abcfile.check_body(abc, b_ir)[:3]}")
    cls_dq = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorDailyQuest"))
    tr_dq = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_dq]["traits"] if t["kb"] & 0x0F == 1}
    snet = md("DailyQusetInfoReq", "getlex", "SNetworkCore")
    cn = md("DailyQusetInfoReq", "getlex", "CONST_NETWORK")
    acq = md("DailyQusetInfoReq", "callproperty", "PacketAcquire")
    tx = md("DailyQusetInfoReq", "getproperty", "Transceiver")
    send = md("DailyQusetInfoReq", "callpropvoid", "PacketTransmit")

    code_info, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn),
        ("getproperty", md("DailyQusetInfoReq", "getproperty", "PACKETID_CS_DailyTask_InfoReq")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_i = abc.add_method("TProcessorDailyQuest", "nwDailyInfo", [], code_info, max_stack=4, like="OnTaskReq")
    abc.body_of[mi_i]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi_i]):
        raise ValueError(f"nwDailyInfo fails: {abcfile.check_body(abc, abc.body_of[mi_i])[:3]}")

    # nwDailyReward(): mirrors TProcessorWindowPoint.TanKuangSiMiDa, checking Point >= award.Mark
    # locals: 1=dt, 2=bin, 3=idx/base, 4=cnt, 5=lv, 6=award, 7=k, 8=bit, 9=pkt
    fdt = md("PerformPacket_SC_DailyTask_RewardRetResponse", "getproperty", "FDailytask")
    fbin = md("PerformPacket_SC_DailyTask_RewardRetResponse", "getproperty", "FDailyAwardBin")
    fchar = md("DailyQusetInfoReq", "getproperty", "FCharacter")
    sres = md("ResourcesPerform_UIDispatch", "getlex", "SResourcesCore")
    rbin = md("ResourcesPerform_UIDispatch", "getproperty", "ResourceBin")
    cdbv = md("ResourcesPerform_UIDispatch", "getlex", "CONST_DATEBASEVO")
    rda = md("ResourcesPerform_UIDispatch", "getproperty", "RESOURCEID_DailyAward")
    gbin = md("ResourcesPerform_UIDispatch", "callproperty", "GetBinsByResourceID")
    tda = mp("getlex", "TDailyAward")
    code_rew, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fdt), ("dup",), ("iffalse", "@ret4_pop"), ("setlocal_1",),
        ("getlocal_0",), ("getproperty", fbin), ("dup",), ("iftrue", "@have_bin"),
        ("pop",),
        ("getlex", sres), ("getproperty", rbin),
        ("getlex", cdbv), ("getproperty", rda),
        ("callproperty", gbin, 1), ("dup",), ("iffalse", "@ret4_pop"),
        ("@have_bin",), ("setlocal_2",),
        ("getlocal_0",), ("getproperty", fchar), ("getproperty", mp("getproperty", "MainHero")),
        ("getproperty", mp("getproperty", "Level")), ("convert_u",), ("setlocal", 5),
        ("getlocal_2",), ("getproperty", mp("getproperty", "Count")), ("convert_u",), ("setlocal", 4),
        ("pushbyte", 0), ("convert_u",), ("setlocal_3",),
        ("@lv_lp",), ("label",),
        ("getlocal_3",), ("getlocal", 4), ("ifnlt", "@lv_done"),
        ("getlocal_2",), ("getlocal_3",), ("callproperty", mp("callproperty", "GetDatebaseByIndex"), 1),
        ("getlex", tda), ("astypelate",), ("dup",), ("iffalse", "@lv_nxt_pop"),
        ("getproperty", mp("getproperty", "Level1")), ("getlocal", 5), ("ifgt", "@lv_done"),
        ("jump", "@lv_nxt"),
        ("@lv_nxt_pop",), ("pop",),
        ("@lv_nxt",),
        ("inclocal_i", 3), ("jump", "@lv_lp"),
        ("@lv_done",),
        ("getlocal_3",), ("pushbyte", 10), ("iflt", "@ret4"),
        ("getlocal_3",), ("pushbyte", 10), ("subtract",), ("convert_i",), ("setlocal_3",),
        ("pushbyte", 0), ("setlocal", 7),
        ("@k_lp",), ("label",),
        ("getlocal", 7), ("pushbyte", 10), ("ifnlt", "@ret3"),
        ("getlocal_1",), ("getproperty", mp("getproperty", "IsAward")),
        ("pushbyte", 1), ("getlocal", 7), ("lshift",), ("bitand",),
        ("iftrue", "@k_nxt"),
        ("getlocal_2",), ("getlocal_3",), ("getlocal", 7), ("add",),
        ("callproperty", mp("callproperty", "GetDatebaseByIndex"), 1),
        ("getlex", tda), ("astypelate",), ("dup",), ("iffalse", "@ret4_pop"),
        ("setlocal", 6),
        ("getlocal_1",), ("getproperty", abc.qname("", "Point")),
        ("getlocal", 6), ("getproperty", abc.qname("", "Mark")),
        ("iflt", "@ret3"),
        ("getlex", snet), ("getlex", cn),
        ("getproperty", mp("getproperty", "PACKETID_CS_DailyTask_RewardReq")),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 9),
        ("getproperty", mp("getproperty", "Data")),
        ("getlocal_3",), ("getlocal", 7), ("add",), ("pushbyte", 1), ("add",), ("convert_i",),
        ("callpropvoid", mp("callpropvoid", "writeInt"), 1),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal", 9), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@k_nxt",),
        ("inclocal_i", 7), ("jump", "@k_lp"),
        ("@ret3",), ("pushbyte", 3), ("returnvalue",),
        ("@ret4_pop",), ("pop",),
        ("@ret4",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi_r = abc.add_method("TProcessorDailyQuest", "nwDailyReward", [], code_rew, max_stack=5, like="OnTaskReq")
    abc.body_of[mi_r]["locals"] = 10
    if abcfile.check_body(abc, abc.body_of[mi_r]):
        raise ValueError(f"nwDailyReward fails: {abcfile.check_body(abc, abc.body_of[mi_r])[:3]}")

    # nwDailyRefresh(): FreshCount == 0 OR bag holds Quest Refresh Card 14107071 >= 1
    code_ref, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fdt), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", abc.qname("", "FreshCount")), ("pushbyte", 0), ("ifeq", "@do_ref"),
        ("getlocal_0",), ("getproperty", fchar), ("getproperty", abc.qname("", "Appliances")),
        ("pushint", abc.int_const(14107071)),
        ("callproperty", abc.qname("", "GetAllCountByTempletID"), 1),
        ("pushbyte", 1), ("ifnlt", "@do_ref"),
        ("pushbyte", 5), ("returnvalue",),
        ("@do_ref",),
        ("getlocal_0",), ("callpropvoid", tr_dq["TaskRefresh"], 0),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi_f = abc.add_method("TProcessorDailyQuest", "nwDailyRefresh", [], code_ref, max_stack=4, like="OnTaskReq")
    if abcfile.check_body(abc, abc.body_of[mi_f]):
        raise ValueError(f"nwDailyRefresh fails: {abcfile.check_body(abc, abc.body_of[mi_f])[:3]}")


def _add_nw_pet_n(abc):
    """Wave N: TProcessorPet.{nwPetTrainSilver(times), nwPetTrainScroll(times)}.
    Guards TProcessorWindowPetLevel.{SetBtDisable, Update} @2 and TProcessorWindowTrainPetSoul.UpdateSoul @2."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for cls_n, mname in (
        ("TProcessorWindowPetLevel", "SetBtDisable"),
        ("TProcessorWindowPetLevel", "Update"),
        ("TProcessorWindowTrainPetSoul", "UpdateSoul"),
    ):
        b = abc.body_of[abc.find_method(cls_n, mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"{cls_n}.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    cls_p = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorPet"))
    tr_p = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_p]["traits"] if t["kb"] & 0x0F == 1}
    slog = _op_arg(abc, "TProcessorPet", "TrainPet", "getlex", "SLogicsCore")
    char_p = _op_arg(abc, "TProcessorPet", "TrainPet", "getproperty", "Character")
    mtv = _op_arg(abc, "TProcessorPet", "TrainPet", "setproperty", "MaxTempValue")
    u = abc.qname("", "uint")

    code_s, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("ifne", "@bad"),
        ("getlex", slog), ("getproperty", char_p), ("getproperty", mtv), ("iffalse", "@ok"),
        ("pushbyte", 5), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("pushbyte", 1), ("convert_u",), ("getlocal_1",),
        ("callpropvoid", tr_p["TrainPet"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi_s = abc.add_method("TProcessorPet", "nwPetTrainSilver", [u], code_s, max_stack=4, like="TrainPet")
    if abcfile.check_body(abc, abc.body_of[mi_s]):
        raise ValueError(f"nwPetTrainSilver fails: {abcfile.check_body(abc, abc.body_of[mi_s])[:3]}")

    code_c, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("ifne", "@bad"),
        ("getlex", slog), ("getproperty", char_p), ("getproperty", mtv), ("iftrue", "@busy"),
        ("getlex", slog), ("getproperty", char_p), ("getproperty", abc.qname("", "Appliances")),
        ("pushint", abc.int_const(14100017)),
        ("callproperty", abc.qname("", "GetAllCountByTempletID"), 1),
        ("getlocal_1",), ("ifnlt", "@ok"),
        ("@busy",), ("pushbyte", 5), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("pushbyte", 2), ("convert_u",), ("getlocal_1",),
        ("callpropvoid", tr_p["TrainPet"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi_c = abc.add_method("TProcessorPet", "nwPetTrainScroll", [u], code_c, max_stack=4, like="TrainPet")
    if abcfile.check_body(abc, abc.body_of[mi_c]):
        raise ValueError(f"nwPetTrainScroll fails: {abcfile.check_body(abc, abc.body_of[mi_c])[:3]}")


def _add_nw_mystic_n(abc):
    """Wave N: TProcessorNijiaMystic.{nwMysticCollect(), nwMysticReset(), nwMysticUpgrade(mysticId)}.
    Guards TProcessorNijiaMystic.UpdataUI @2 on FIsResourcesLoadCompleted."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    b_ui = abc.body_of[abc.find_method("TProcessorNijiaMystic", "UpdataUI")]
    g_ui, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_ui, 2, g_ui)
    if abcfile.check_body(abc, b_ui):
        raise ValueError(f"TProcessorNijiaMystic.UpdataUI guard failed: {abcfile.check_body(abc, b_ui)[:3]}")

    fdat = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_CollectResetRet", "getproperty", "FNijiaMysticData")
    rmat = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_CollectResetRet", "getproperty", "RefreshMaterialVect")
    idx_mn = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_CollectResetRet", "setproperty", "[]")
    ft = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_CollectResetRet", "getproperty", "FlushTimes")
    snet = _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "OnCollectClick", "getlex", "SNetworkCore")
    cn = _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "OnCollectClick", "getlex", "CONST_NETWORK")
    acq = _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "OnCollectClick", "callproperty", "PacketAcquire")
    tx = _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "OnCollectClick", "getproperty", "Transceiver")
    send = _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "OnCollectClick", "callpropvoid", "PacketTransmit")

    # nwMysticCollect(): requires any RefreshMaterialVect[i] != 0
    code_col, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fdat), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", rmat), ("dup",), ("iffalse", "@ret4_pop"),
        ("setlocal_1",),
        ("getlocal_1",), ("getproperty", abc.qname("", "length")), ("convert_i",), ("setlocal_2",),
        ("pushbyte", 0), ("setlocal_3",),
        ("@lp",), ("label",),
        ("getlocal_3",), ("getlocal_2",), ("ifnlt", "@ret3"),
        ("getlocal_1",), ("getlocal_3",), ("getproperty", idx_mn), ("iftrue", "@go"),
        ("inclocal_i", 3), ("jump", "@lp"),
        ("@go",),
        ("getlex", snet), ("getlex", cn),
        ("getproperty", _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "OnCollectClick", "getproperty", "PACKETID_CS_NijiaMystic_CollectReq")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_3",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret3",), ("pushbyte", 3), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi_col = abc.add_method("TProcessorNijiaMystic", "nwMysticCollect", [], code_col, max_stack=4, like="UpdataUI")
    abc.body_of[mi_col]["locals"] = 4
    if abcfile.check_body(abc, abc.body_of[mi_col]):
        raise ValueError(f"nwMysticCollect fails: {abcfile.check_body(abc, abc.body_of[mi_col])[:3]}")

    # nwMysticReset(): HARD AS3 F2P GUARD: FlushTimes < 3 AND all RefreshMaterialVect[i] == 0
    code_rst, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fdat), ("dup",), ("iffalse", "@ret4_pop"),
        ("dup",), ("setlocal_1",),
        ("getproperty", ft), ("pushbyte", 3), ("ifnlt", "@ret5"),
        ("getlocal_1",), ("getproperty", rmat), ("dup",), ("iffalse", "@ret4_pop"),
        ("setlocal_2",),
        ("getlocal_2",), ("getproperty", abc.qname("", "length")), ("convert_i",), ("setlocal_3",),
        ("pushbyte", 0), ("setlocal", 4),
        ("@lp",), ("label",),
        ("getlocal", 4), ("getlocal_3",), ("ifnlt", "@go"),
        ("getlocal_2",), ("getlocal", 4), ("getproperty", idx_mn), ("iftrue", "@ret3"),
        ("inclocal_i", 4), ("jump", "@lp"),
        ("@go",),
        ("getlex", snet), ("getlex", cn),
        ("getproperty", _op_arg(abc, "TProcessorWindowNijiaMysticCollect", "SureResetOk", "getproperty", "PACKETID_CS_NijiaMystic_CollectResetReq")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_3",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret3",), ("pushbyte", 3), ("returnvalue",),
        ("@ret5",), ("pushbyte", 5), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi_rst = abc.add_method("TProcessorNijiaMystic", "nwMysticReset", [], code_rst, max_stack=4, like="UpdataUI")
    abc.body_of[mi_rst]["locals"] = 5
    if abcfile.check_body(abc, abc.body_of[mi_rst]):
        raise ValueError(f"nwMysticReset fails: {abcfile.check_body(abc, abc.body_of[mi_rst])[:3]}")

    # nwMysticUpgrade(mysticId:uint): 1000000..8999999 (1000000 = activate Fire Lv.0->1)
    code_up, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(1000000)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(8999999)), ("ifgt", "@bad"),
        ("getlex", snet), ("getlex", cn),
        ("getproperty", _op_arg(abc, "TProcessorWindowNijiaMystic", "OnUpgradeMystic", "getproperty", "PACKETID_CS_NijiaMystic_UpgradeReq")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", _op_arg(abc, "TProcessorWindowNijiaMystic", "OnUpgradeMystic", "getproperty", "Data")),
        ("getlocal_1",), ("callpropvoid", _op_arg(abc, "TProcessorWindowNijiaMystic", "OnUpgradeMystic", "callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi_up = abc.add_method("TProcessorNijiaMystic", "nwMysticUpgrade", [abc.qname("", "uint")], code_up, max_stack=4, like="UpdataUI")
    abc.body_of[mi_up]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi_up]):
        raise ValueError(f"nwMysticUpgrade fails: {abcfile.check_body(abc, abc.body_of[mi_up])[:3]}")


def _add_nw_lab_n(abc):
    """Wave N: TProcessorWindowBloodSoulPurgatoryMain.{nwLabInfo(), nwLabMaterials(),
    nwLabBasicResearch(slot), nwLabJadeResearch(slot, count)}.
    Guards TProcessorWindowBloodSoulPurgatory.{SetGetStuffBtn, BloodSoulPurgatory_Initili_Ret,
    BloodSoulPurgatory_Practice_Ret, CustomBack} @2 on FIsResourcesLoadCompleted."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    for mname in ("SetGetStuffBtn", "BloodSoulPurgatory_Initili_Ret", "BloodSoulPurgatory_Practice_Ret", "CustomBack"):
        b = abc.body_of[abc.find_method("TProcessorWindowBloodSoulPurgatory", mname)]
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, 2, g)
        if abcfile.check_body(abc, b):
            raise ValueError(f"TProcessorWindowBloodSoulPurgatory.{mname} guard failed: {abcfile.check_body(abc, b)[:3]}")

    cls_l = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorWindowBloodSoulPurgatoryMain"))
    tr_l = {abc.short(t["name"]): t["name"] for t in abc.instances[cls_l]["traits"] if t["kb"] & 0x0F == 1}
    def ml(op, short):
        return _op_arg(abc, "TProcessorWindowBloodSoulPurgatoryMain", "AlonePopFrameFunF", op, short)
    bs_cls = next(it["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TProcessorBloodSoul"))
    idx_mn = _op_arg(abc, "TProcessorDailyActivity", "GetDailyActivity", "getproperty", "[]")
    u = abc.qname("", "uint")

    code_info, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", tr_l["CustomsInitiRet"], 0),
        ("getlocal_0",), ("callpropvoid", tr_l["BloodSoulPurgatoryRet"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_i = abc.add_method("TProcessorWindowBloodSoulPurgatoryMain", "nwLabInfo", [], code_info, max_stack=2, like="CustomsInitiRet")
    if abcfile.check_body(abc, abc.body_of[mi_i]):
        raise ValueError(f"nwLabInfo fails: {abcfile.check_body(abc, abc.body_of[mi_i])[:3]}")

    code_mat, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", tr_l["ShortcutGetStuffBtnFunF"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi_m = abc.add_method("TProcessorWindowBloodSoulPurgatoryMain", "nwLabMaterials", [], code_mat, max_stack=2, like="CustomsInitiRet")
    if abcfile.check_body(abc, abc.body_of[mi_m]):
        raise ValueError(f"nwLabMaterials fails: {abcfile.check_body(abc, abc.body_of[mi_m])[:3]}")

    code_br, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 3), ("ifgt", "@bad"),
        ("getlex", ml("getlex", "SLogicsCore")), ("getproperty", ml("getproperty", "Character")),
        ("getproperty", ml("setproperty", "MaxTempValue")), ("iffalse", "@ok"),
        ("pushbyte", 5), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("getlocal_1",), ("pushbyte", 1), ("convert_u",),
        ("callpropvoid", tr_l["AlonePopFrameFunF"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi_br = abc.add_method("TProcessorWindowBloodSoulPurgatoryMain", "nwLabBasicResearch", [u], code_br, max_stack=4, like="CustomsInitiRet")
    if abcfile.check_body(abc, abc.body_of[mi_br]):
        raise ValueError(f"nwLabBasicResearch fails: {abcfile.check_body(abc, abc.body_of[mi_br])[:3]}")

    # nwLabJadeResearch(slot:uint, count:uint): HARD AS3 F2P GUARD: bag[slot_jade] + bag[14107119] >= count
    # locals: 1=slot, 2=count, 3=appl, 4=have, 5=pkt, 6=data
    code_jr, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 3), ("ifgt", "@bad"),
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 100), ("ifgt", "@bad"),
        ("getlex", ml("getlex", "SLogicsCore")), ("getproperty", ml("getproperty", "Character")),
        ("getproperty", ml("setproperty", "MaxTempValue")), ("iftrue", "@busy"),
        ("getlex", ml("getlex", "SLogicsCore")), ("getproperty", ml("getproperty", "Character")),
        ("getproperty", abc.qname("", "Appliances")), ("dup",), ("setlocal_3",),
        ("getlex", bs_cls), ("getproperty", abc.qname("", "InventoryItemId")),
        ("getlocal_1",), ("getproperty", idx_mn),
        ("callproperty", abc.qname("", "GetAllCountByTempletID"), 1), ("setlocal", 4),
        ("getlocal_3",), ("pushint", abc.int_const(14107119)),
        ("callproperty", abc.qname("", "GetAllCountByTempletID"), 1),
        ("getlocal", 4), ("add",), ("getlocal_2",), ("ifnlt", "@ok"),
        ("@busy",), ("pushbyte", 5), ("returnvalue",),
        ("@ok",),
        ("getlex", ml("getlex", "SLogicsCore")), ("getproperty", ml("getproperty", "Character")),
        ("pushbyte", 1), ("setproperty", ml("setproperty", "MaxTempValue")),
        ("getlex", ml("getlex", "SNetworkCore")), ("getlex", ml("getlex", "CONST_NETWORK")),
        ("getproperty", ml("getproperty", "PACKETID_CS_BloodSoulPurgatory_Practice_Req")),
        ("callproperty", ml("callproperty", "PacketAcquire"), 1), ("dup",), ("setlocal", 5),
        ("getproperty", ml("getproperty", "Data")), ("dup",), ("setlocal", 6),
        ("getlocal_1",), ("callpropvoid", ml("callpropvoid", "writeUnsignedInt"), 1),
        ("getlocal", 6),
        ("getlocal_2",), ("pushbyte", 1), ("ifeq", "@one"),
        ("pushbyte", 3), ("jump", "@mode"),
        ("@one",), ("pushbyte", 2),
        ("@mode",), ("convert_u",), ("callpropvoid", ml("callpropvoid", "writeUnsignedInt"), 1),
        ("getlocal", 6), ("getlocal_2",), ("callpropvoid", ml("callpropvoid", "writeUnsignedInt"), 1),
        ("getlex", ml("getlex", "SNetworkCore")), ("getproperty", ml("getproperty", "Transceiver")),
        ("getlocal", 5), ("callpropvoid", ml("callpropvoid", "PacketTransmit"), 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ])
    mi_jr = abc.add_method("TProcessorWindowBloodSoulPurgatoryMain", "nwLabJadeResearch", [u, u], code_jr, max_stack=5, like="CustomsInitiRet")
    abc.body_of[mi_jr]["locals"] = 7
    if abcfile.check_body(abc, abc.body_of[mi_jr]):
        raise ValueError(f"nwLabJadeResearch fails: {abcfile.check_body(abc, abc.body_of[mi_jr])[:3]}")


def _add_nw_treasure_n(abc):
    """Wave N: TProcessorTreasureMap.nwTreasureRefresh() (checks FIsInit && CurRefreshTimes < 5).
    Guards TProcessorWindowMapSelect.SetBtnEnable @2 and PacketPerform_SC_TreasureMap_RefreshRet @203."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    fscene = _op_arg(abc, "TProcessorWindowMapSelect", "SetBtnEnable", "getproperty", "FScene")
    b_sbe = abc.body_of[abc.find_method("TProcessorWindowMapSelect", "SetBtnEnable")]
    g_sbe, _l = abcfile.assemble([("getlocal_0",), ("getproperty", fscene), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_sbe, 2, g_sbe)
    if abcfile.check_body(abc, b_sbe):
        raise ValueError(f"TProcessorWindowMapSelect.SetBtnEnable guard failed: {abcfile.check_body(abc, b_sbe)[:3]}")
    b_rf = abc.body_of[abc.find_method("TProcessorTreasureMap", "PacketPerform_SC_TreasureMap_RefreshRet")]
    g_rf, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
    abcfile.insert_code(b_rf, 203, g_rf)
    if abcfile.check_body(abc, b_rf):
        raise ValueError(f"TProcessorTreasureMap.PacketPerform_SC_TreasureMap_RefreshRet @203 guard failed: {abcfile.check_body(abc, b_rf)[:3]}")

    cls_tm = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::TProcessorTreasureMap"))
    finit = next(t["name"] for t in abc.instances[cls_tm]["traits"] if abc.short(t["name"]) == "FIsInit")
    ftmd = _op_arg(abc, "TProcessorTreasureMap", "PacketPerform_SC_TreasureMap_RefreshRet", "getproperty", "FTreasureMapData")
    crt = _op_arg(abc, "TProcessorTreasureMap", "PacketPerform_SC_TreasureMap_RefreshRet", "getproperty", "CurRefreshTimes")
    snet = _op_arg(abc, "TProcessorWindowMapSelect", "OnRefreshMapSure", "getlex", "SNetworkCore")
    cn = _op_arg(abc, "TProcessorWindowMapSelect", "OnRefreshMapSure", "getlex", "CONST_NETWORK")
    pkt_r = _op_arg(abc, "TProcessorWindowMapSelect", "OnRefreshMapSure", "getproperty", "PACKETID_CS_TreasureMap_RefreshReq")
    acq = _op_arg(abc, "TProcessorWindowMapSelect", "OnRefreshMapSure", "callproperty", "PacketAcquire")
    tx = _op_arg(abc, "TProcessorWindowMapSelect", "OnRefreshMapSure", "getproperty", "Transceiver")
    send = _op_arg(abc, "TProcessorWindowMapSelect", "OnRefreshMapSure", "callpropvoid", "PacketTransmit")

    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", finit), ("iffalse", "@ret4"),
        ("getlocal_0",), ("getproperty", ftmd), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", crt), ("pushbyte", 5), ("ifnlt", "@ret5"),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_r),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret5",), ("pushbyte", 5), ("returnvalue",),
        ("@ret4_pop",), ("pop",),
        ("@ret4",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorTreasureMap", "nwTreasureRefresh", [], code, max_stack=4, like="Send_C_S_Initilization")
    abc.body_of[mi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwTreasureRefresh fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_wave_p(abc):
    """Wave P: FIsResourcesLoadCompleted / parent UI null-guards across 12 classes +
    new zero-UI hooks for gatherspirits (__nwMysticRecord), Smithy Xmas Task 6 (__nwFortifyBag),
    elite (__nwEliteToast hardcoded 10001 Plum Wine 10K silver), sixpaths non-combat
    (__nwSixFairyPractice, __nwSixFairyBreakthrough + reply guards), samsara non-combat
    (__nwRebirthSpin, __nwRebirthUpgrade + reply guards), and topkages (__nwSevenKingRespect)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")

    def find_body(cls, mname, kind=1):
        c = next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls))
        tr = next(t for t in c["traits"] if (t["kb"] & 0x0F) == kind and abc.short(t["name"]) == mname)
        return abc.body_of[tr["data"][1]]

    def guard_ret(cls, mname, at, cond_ops=None, kind=1):
        b = find_body(cls, mname, kind=kind)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        g, _l = abcfile.assemble(cond_ops + [("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, at, g)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{at} guard failed: {errs[:3]}")

    def guard_skip(cls, mname, start, end, cond_ops=None, kind=1):
        b = find_body(cls, mname, kind=kind)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        cond_b, _l = abcfile.assemble(cond_ops)
        new_b = cond_b + abcfile.encode(abcfile.OPCODE["iftrue"], [4]) + abcfile.encode(abcfile.OPCODE["jump"], [end - start])
        abcfile.insert_code(b, start, new_b)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{start}..{end} skip-guard failed: {errs[:3]}")

    def guard_skip_all_nonnull(cls, mname, start, end, props):
        b = find_body(cls, mname)
        if end is None:
            r_ops = []
            for p in props:
                r_ops += [("getlocal_0",), ("getproperty", p), ("iffalse", "@ret")]
            r_ops += [("jump", "@ok"), ("@ret",), ("returnvoid",), ("@ok",)]
            new_b, _l = abcfile.assemble(r_ops)
        else:
            tail_b = abcfile.encode(abcfile.OPCODE["jump"], [end - start])
            check_chunks = [abcfile.assemble([("getlocal_0",), ("getproperty", p)])[0] for p in props]
            total_checks = sum(len(c) + 4 for c in check_chunks)
            out = bytearray()
            pos = 0
            for c in check_chunks:
                out += c
                pos += len(c)
                out += abcfile.encode(abcfile.OPCODE["iffalse"], [(total_checks + 4) - (pos + 4)])
                pos += 4
            out += abcfile.encode(abcfile.OPCODE["jump"], [len(tail_b)])
            out += tail_b
            new_b = bytes(out)
        abcfile.insert_code(b, start, new_b)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{start} nonnull-guard failed: {errs[:3]}")

    def guard_skip_all_conds(cls, mname, start, end, cond_list):
        b = find_body(cls, mname)
        tail_b = abcfile.encode(abcfile.OPCODE["jump"], [end - start])
        check_chunks = [abcfile.assemble(ops)[0] for ops in cond_list]
        total_checks = sum(len(c) + 4 for c in check_chunks)
        out = bytearray()
        pos = 0
        for c in check_chunks:
            out += c
            pos += len(c)
            out += abcfile.encode(abcfile.OPCODE["iffalse"], [(total_checks + 4) - (pos + 4)])
            pos += 4
        out += abcfile.encode(abcfile.OPCODE["jump"], [len(tail_b)])
        out += tail_b
        abcfile.insert_code(b, start, bytes(out))
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{start}..{end} cond-skip failed: {errs[:3]}")

    # ---- A. Batch 1: 12-class UI null-guards (higher offset FIRST for multi-patch methods!)
    guard_ret("TSpecialJade", "updateViewInfo", 2)
    guard_ret("TProcessorIllustrated", "UpdateUI", 2)
    guard_skip("TProcessorIllustrated", "ProcessorOnExchangeRet", 41, 63)
    guard_ret("TProcessorWindowShop", "PacketPerform_SC_NewShop_Info", 2)
    guard_ret("TPressorWindowTongLing", "OnWashBeastRet", 184)
    guard_skip("TPressorWindowTongLing", "OnWashBeastRet", 67, 76)
    guard_ret("TPressorWindowTongLing", "OnWashBeastConfirmRet", 148)
    guard_ret("TPressorWindowTongLing", "Pei_Yang_Get", 68)
    guard_ret("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Get_Idolum_Info", 28)
    guard_skip("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info", 77, 94)
    guard_ret("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Synthesis_Skill_Info", 83)
    guard_ret("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_OnOff_Skill_Info", 36)
    guard_ret("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Exchange_Idolum_Info", 94)
    for mname in ("Update", "UpdateFreeCount", "VipLevelUpCheckBtnStatus"):
        guard_ret("TProcessorWindowSmithy", mname, 2)
    guard_ret("TProcessorWindowJade", "ResultCode", 2, kind=3)
    for mname in ("Update", "ShenJiS_C", "JicHuaS_C"):
        guard_ret("TProcessorWindowJade", mname, 2)
    guard_ret("TProcessorNinjaTalent", "PerformPacket_SC_NinjaTalent_Info_Ret", 47)
    guard_ret("TProcessorNinjaTalent", "PerformPacket_SC_NinjaTalent_Refresh_Ret", 57)
    guard_ret("TProcessorNinjaTalent", "PerformPacket_SC_NinjaTalent_Set_Ret", 54)
    guard_ret("TProcessorWindowUserAssets", "Reset", 2)
    guard_ret("TProcessorWindowSell", "Reset", 2)
    guard_ret("TProcessorWindowSell", "SetSaleBtnStatus", 2)
    guard_ret("TProcessorWindowTalisman", "SetBtnLock", 2)
    guard_ret("TProcessorWindowTalisman", "Update", 2)
    guard_ret("TProcessorRecruit", "PerformPacket_SC_Info_Ret", 84)
    guard_ret("TProcessorRecruit", "PerformPacket_SC_Draw_Ret", 108)
    guard_ret("TProcessorRecruit", "PerformPacket_SC_Activate_Ret", 56)
    guard_ret("TProcessorRecruit", "PerformPacket_SC_UpStar_Ret", 56)
    guard_ret("TProcessorRecruit", "PerformPacket_SC_WarOrder_Info_Ret", 30)
    guard_ret("TProcessorWindowRecruitLevelGifts", "ProcessorUpReward", 98)
    guard_ret("TProcessorLeadLevelGifts", "PerformPacket_SC_LeadLevelGifts_Info", 29)
    guard_ret("TProcessorLeadLevelGifts", "PerformPacket_SC_LeadLevelGifts_Reward", 217)
    guard_skip("TProcessorLeadLevelGifts", "PerformPacket_SC_LeadLevelGifts_Reward", 127, 202)

    def _traits(cls):
        c = next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls))
        return {abc.short(t["name"]): t["name"] for t in c["traits"] if (t["kb"] & 0x0F) == 1}

    snet = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "SNetworkCore")
    cn = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "CONST_NETWORK")
    acq = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callproperty", "PacketAcquire")
    tx = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getproperty", "Transceiver")
    send = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callpropvoid", "PacketTransmit")
    dat = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "getproperty", "Data")
    wu = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "callpropvoid", "writeUnsignedInt")
    slog = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getlex", "SLogicsCore")
    char_mn = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getproperty", "Character")
    appl_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "getproperty", "Appliances")
    cnt_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "callproperty", "GetAllCountByTempletID")
    uint_t = abc.qname("", "uint")

    # ---- B1. TProcessorNijiaMystic.nwMysticRecord() (read-only CollectRecordReq)
    pkt_rec = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getproperty", "PACKETID_CS_NijiaMystic_CollectRecordReq")
    code_mr, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_rec),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorNijiaMystic", "nwMysticRecord", [], code_mr, max_stack=4, like="UpdataUI")
    abc.body_of[mi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwMysticRecord fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    # ---- B2. TProcessorSmithy.nwFortifyBag(hi:uint, lo:uint) for Xmas Task 6 (bag-only, lv < 20, 0 gold)
    sm_traits = _traits("TProcessorSmithy")
    sm_hi = _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_Strengthen", "initproperty", "FEquipIDHigh")
    sm_lo = _op_arg(abc, "TProcessorSmithy", "PerformPacket_CS_Strengthen", "initproperty", "FEquipIDLow")
    sm_vec = _op_arg(abc, "SmithyWindowStrengthen", "ActivityLocation", "getlex", "Vector")
    equips_mn = _op_arg(abc, "SmithyWindowStrengthen", "GetEquipmentByID", "getproperty", "Equipments")
    getinv_mn = _op_arg(abc, "SmithyWindowStrengthen", "GetEquipmentByID", "callproperty", "GetInventoryByIdentifier")
    uplv_mn = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "UpgradingLevel")
    code_fb, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getlocal_1",), ("setproperty", sm_hi),
        ("getlocal_0",), ("getlocal_2",), ("setproperty", sm_lo),
        ("getlocal_0",), ("callproperty", sm_traits["CheckEquipOnFieldHero"], 0), ("iffalse", "@not_worn"),
        ("pushbyte", 1), ("returnvalue",),
        ("@not_worn",),
        ("getlex", slog), ("getproperty", char_mn), ("getproperty", equips_mn),
        ("getlocal_1",), ("getlocal_2",), ("callproperty", getinv_mn, 2),
        ("dup",), ("setlocal_3",), ("iftrue", "@in_bag"),
        ("pushbyte", 2), ("returnvalue",),
        ("@in_bag",),
        ("getlocal_3",), ("getproperty", uplv_mn), ("pushbyte", 20), ("iflt", "@lv_ok"),
        ("pushbyte", 3), ("returnvalue",),
        ("@lv_ok",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("getlex", sm_vec), ("getlex", abc.qname("", "int")), ("applytype", 1), ("construct", 0),
        ("callpropvoid", sm_traits["PerformPacket_CS_Strengthen"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorSmithy", "nwFortifyBag", [uint_t, uint_t], code_fb, max_stack=6,
                        like="PerformPacket_CS_StrengthenColdTime")
    abc.body_of[mi]["locals"] = 4
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwFortifyBag fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    # ---- B3. TProcessorCrossServerWar.nwEliteToast() (hardcoded 10001 Plum Wine, CostType==1, Cost<=10000)
    # Prevent FOnOpenToast from hijacking Yggdrasil / popping Cheers UI when !loaded or !this.Visible
    cs_vis = _op_arg(abc, "TProcessorCrossServerWar", "PacketPerform_SC_EliteApplyRet", "getproperty", "Visible")
    guard_skip_all_conds("TProcessorCrossServerWar", "PacketPerform_SC_EliteToastRet", 76, 101,
                         [[("getlex", loaded)], [("getlocal_0",), ("getproperty", cs_vis)]])
    frec = _op_arg(abc, "TProcessorCrossServerWar", "PacketPerform_SC_EliteToastRet", "getproperty", "FEliteRecord")
    ttimes = _op_arg(abc, "TProcessorCrossServerWar", "PacketPerform_SC_EliteToastRet", "setproperty", "ToastTimes")
    sres = _op_arg(abc, "TProcessorWindowCheers", "UpdateRecord", "getlex", "SResourcesCore")
    rbin = _op_arg(abc, "TProcessorWindowCheers", "UpdateRecord", "getproperty", "ResourceBin")
    cdb = _op_arg(abc, "TProcessorWindowCheers", "UpdateRecord", "getlex", "CONST_DATEBASEVO")
    res_da = _op_arg(abc, "TProcessorWindowCheers", "UpdateRecord", "getproperty", "RESOURCEID_GSPVP_DailyAward")
    getdb = _op_arg(abc, "TProcessorWindowCheers", "UpdateRecord", "callproperty", "GetDatebase")
    vo_da = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "Logics.DatebaseVO.VO::TGSPVP_DailyAward")
    ctype_mn = _op_arg(abc, "TProcessorCrossServerWarWindows", "ProcessorOnToastClick", "getproperty", "CostType")
    cost_mn = _op_arg(abc, "TProcessorCrossServerWarWindows", "ProcessorOnToastClick", "getproperty", "Cost")
    pkt_toast = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "getproperty", "PACKETID_CS_CrossServerWar_EliteToastReq")
    code_et, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", frec), ("dup",), ("iffalse", "@ret3_pop"),
        ("getproperty", ttimes), ("pushbyte", 0), ("ifeq", "@not_yet"),
        ("pushbyte", 3), ("returnvalue",),
        ("@not_yet",),
        ("getlex", sres), ("getproperty", rbin),
        ("getlex", cdb), ("getproperty", res_da),
        ("pushint", abc.int_const(10001)),
        ("callproperty", getdb, 2),
        ("getlex", vo_da), ("astypelate",), ("coerce", vo_da),
        ("dup",), ("setlocal_1",), ("iffalse", "@ret2"),
        ("getlocal_1",), ("getproperty", ctype_mn), ("pushbyte", 1), ("ifne", "@ret2"),
        ("getlocal_1",), ("getproperty", cost_mn), ("pushint", abc.int_const(10000)), ("ifgt", "@ret2"),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_toast),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("pushint", abc.int_const(10001)), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret2",), ("pushbyte", 2), ("returnvalue",),
        ("@ret3_pop",), ("pop",), ("pushbyte", 3), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorCrossServerWar", "nwEliteToast", [], code_et, max_stack=5, like="EliteRecordReq")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwEliteToast fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    # ---- B4. TProcessorWindowSixFairyMain guards + nwSixFairyPractice() + nwSixFairyBreakthrough()
    guard_ret("TProcessorWindowSixFairyMain", "SixFairyMan_CustomsInitili_Ret", 235)
    guard_ret("TProcessorWindowSixFairyMain", "SixFairyMan_GetReward_Ret", 360)
    guard_skip("TProcessorWindowSixFairyMain", "SixFairyMan_Practice_Ret", 319, 331)
    guard_ret("TProcessorWindowSixFairyMain", "SixFairyMan_Breakthrough_Ret", 112)
    sf_data = _op_arg(abc, "TProcessorWindowSixFairyMain", "SixFairyMan_AttributeInitili_Ret", "getproperty", "FSixFaryAllDataBase")
    cur_pet = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "CurPetId")
    max_tv = _op_arg(abc, "TProcessorWindowSixFairyMain", "WindowConfirmationSellOnOK", "setproperty", "MaxTempValue")
    pkt_sfp = _op_arg(abc, "TProcessorWindowSixFairyMain", "WindowConfirmationSellOnOK", "getproperty", "PACKETID_CS_SixFairyMan_Practice_Req")
    pkt_sfb = _op_arg(abc, "TProcessorWindowSixFairyMain", "WindowConfirmationSellOnOK", "getproperty", "PACKETID_CS_SixFairyMan_Breakthrough_Req")
    code_sfp, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", slog), ("getproperty", char_mn), ("getproperty", appl_mn),
        ("pushint", abc.int_const(14107080)), ("callproperty", cnt_mn, 1),
        ("pushbyte", 1), ("ifnlt", "@has_pill"),
        ("pushbyte", 3), ("returnvalue",),
        ("@has_pill",),
        ("getlocal_0",), ("getproperty", sf_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", cur_pet), ("dup",), ("setlocal_1",), ("pushbyte", 0), ("ifgt", "@has_pet"),
        ("pushbyte", 4), ("returnvalue",),
        ("@has_pet",),
        ("getlocal_1",), ("pushint", abc.int_const(1000000)), ("subtract",),
        ("pushbyte", 10), ("modulo",), ("pushbyte", 9), ("ifne", "@lv_ok"),
        ("pushbyte", 5), ("returnvalue",),
        ("@lv_ok",),
        ("getlex", slog), ("getproperty", char_mn), ("pushbyte", 1), ("setproperty", max_tv),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_sfp),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("dup",),
        ("pushbyte", 1), ("callpropvoid", wu, 1),
        ("pushbyte", 1), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorWindowSixFairyMain", "nwSixFairyPractice", [], code_sfp, max_stack=5,
                        like="AttributeInitiliRequest")
    abc.body_of[mi]["locals"] = 3
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwSixFairyPractice fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    code_sfb, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlex", slog), ("getproperty", char_mn), ("getproperty", appl_mn),
        ("pushint", abc.int_const(14107081)), ("callproperty", cnt_mn, 1),
        ("pushbyte", 15), ("ifnlt", "@has_pill"),
        ("pushbyte", 3), ("returnvalue",),
        ("@has_pill",),
        ("getlocal_0",), ("getproperty", sf_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", cur_pet), ("pushbyte", 0), ("ifgt", "@has_pet"),
        ("pushbyte", 4), ("returnvalue",),
        ("@has_pet",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_sfb),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getproperty", dat), ("pushbyte", 0), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorWindowSixFairyMain", "nwSixFairyBreakthrough", [], code_sfb, max_stack=4,
                        like="AttributeInitiliRequest")
    abc.body_of[mi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwSixFairyBreakthrough fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    # ---- B5. TProcessorWindowRebirthRealmAllManager guards + nwRebirthSpin() + nwRebirthUpgrade()
    rb_init = _op_arg(abc, "TProcessorWindowRebirthRealmAllManager", "RebirthRealm_AttributeInitili_Ret", "getproperty", "initilization")
    guard_ret("TProcessorWindowRebirthRealmAllManager", "RebirthRealm_turntable_Ret", 88,
              cond_ops=[("getlocal_0",), ("getproperty", rb_init)])
    guard_ret("TProcessorWindowRebirthRealmAllManager", "RebirthRealm_Upgrade_Ret", 54,
              cond_ops=[("getlocal_0",), ("getproperty", rb_init)])
    rb_data = _op_arg(abc, "TProcessorWindowRebirthRealmAllManager", "C_S_turntable_Message", "getproperty", "FRebirthRealmBaseData")
    rb_turns = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "TurntableTurnTimes")
    rb_six = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "SixSamsaraId")
    pkt_spin = _op_arg(abc, "TProcessorWindowRebirthRealmAllManager", "C_S_turntable_Message", "getproperty", "PACKETID_CS_RebirthRealm_turntable_Req")
    pkt_upg = _op_arg(abc, "TProcessorWindowRebirthRealmAllManager", "UpgradeBtnF", "getproperty", "PACKETID_CS_RebirthRealm_Upgrade_Req")
    code_rbs, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", rb_data), ("dup",), ("iffalse", "@ret3_pop"),
        ("getproperty", rb_turns), ("pushbyte", 0), ("ifgt", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_spin),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret3_pop",), ("pop",), ("pushbyte", 3), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorWindowRebirthRealmAllManager", "nwRebirthSpin", [], code_rbs, max_stack=4,
                        like="C_S_turntable_Message")
    abc.body_of[mi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwRebirthSpin fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    code_rbu, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", rb_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", rb_six), ("pushbyte", 0), ("ifgt", "@has_six"),
        ("pushbyte", 4), ("returnvalue",),
        ("@has_six",),
        ("getlex", slog), ("getproperty", char_mn), ("getproperty", appl_mn),
        ("pushint", abc.int_const(14107082)), ("callproperty", cnt_mn, 1),
        ("pushbyte", 100), ("ifnlt", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_upg),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorWindowRebirthRealmAllManager", "nwRebirthUpgrade", [], code_rbu, max_stack=4,
                        like="UpgradeBtnF")
    abc.body_of[mi]["locals"] = 2
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwRebirthUpgrade fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")

    # ---- B6. TProcessorSevenKing guards + nwSevenKingRespect(kageIdx:uint)
    sk_w1 = _op_arg(abc, "TProcessorSevenKing", "EnterSevenKing", "getproperty", "FProcessorWindowSevenKing")
    sk_w2 = _op_arg(abc, "TProcessorSevenKing", "EnterSevenKing", "getproperty", "FProcessorWindowSevenHeros")
    sk_w3 = _op_arg(abc, "TProcessorSevenKing", "EnterSevenKing", "getproperty", "FProcessorWindowHeroSelect")
    guard_skip_all_nonnull("TProcessorSevenKing", "EnterSevenKing", 2, None, (sk_w1, sk_w2, sk_w3))
    guard_skip_all_nonnull("TProcessorSevenKing", "PacketPerform_SC_RespectRet", 260, 277, (sk_w2,))
    guard_skip_all_nonnull("TProcessorSevenKing", "PacketPerform_SC_RespectRet", 150, 235, (sk_w2, sk_w1))
    sk_data = _op_arg(abc, "TProcessorSevenKing", "PacketPerform_SC_RespectRet", "getproperty", "FSevenKingData")
    sk_ri = _op_arg(abc, "TProcessorSevenKing", "PacketPerform_SC_RespectRet", "getproperty", "RespectInfo")
    sk_idx_mn = _op_arg(abc, "TProcessorSevenKing", "PacketPerform_SC_RespectRet", "getproperty", "[]")
    sk_len = _op_arg(abc, "TProcessorNinJaPractice", "GetReward", "getproperty", "length")
    sk_prog = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "CurProgressFlag")
    pkt_sk = _op_arg(abc, "TProcessorWindowSevenHeros", "WindowConfirmationOnOK", "getproperty", "PACKETID_CS_SevenKing_RespectReq")
    code_sk, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 9), ("ifgt", "@bad"),
        ("getlocal_0",), ("getproperty", sk_data), ("dup",), ("setlocal_2",), ("iffalse", "@ret4"),
        ("getlocal_2",), ("getproperty", sk_ri), ("dup",), ("setlocal_3",), ("iffalse", "@ret4"),
        ("getlocal_1",), ("pushbyte", 1), ("add",), ("convert_i",), ("setlocal", 4),
        ("getlocal_3",), ("getproperty", sk_len), ("getlocal", 4), ("ifngt", "@ret4"),
        ("getlocal_3",), ("getlocal", 4), ("getproperty", sk_idx_mn), ("pushbyte", 0), ("ifeq", "@is_free"),
        ("pushbyte", 3), ("returnvalue",),
        ("@is_free",),
        ("getlocal_2",), ("getproperty", sk_prog),
        ("pushint", abc.int_const(82000000)),
        ("getlocal", 4), ("pushbyte", 3), ("multiply_i",), ("add",),
        ("ifgt", "@unlocked"),
        ("pushbyte", 5), ("returnvalue",),
        ("@unlocked",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_sk),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 5),
        ("getproperty", dat), ("dup",),
        ("pushint", abc.int_const(82100001)), ("getlocal_1",), ("add",), ("convert_u",), ("callpropvoid", wu, 1),
        ("pushbyte", 1), ("convert_u",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx),
        ("getlocal", 5), ("callpropvoid", send, 1),
        ("getlocal_3",), ("getlocal", 4), ("pushbyte", 1), ("setproperty", sk_idx_mn),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
        ("@ret4",), ("pushbyte", 4), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorSevenKing", "nwSevenKingRespect", [uint_t], code_sk, max_stack=6,
                        like="PacketPerform_CS_Enter_SevenKing")
    abc.body_of[mi]["locals"] = 6
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwSevenKingRespect fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_capsule_reset_q(abc):
    """Wave Q.2: TProcessorCapsuleToys.nwCapsuleFreeReset() registered on @Mount.
    Returns 4 if FCapsuleToys null, 5 if FIsPlaying or FBeClicked, 3 if FreshTime > GetServerTick(),
    else 0 after calling ProcessorOnGetBoxUp(REQ_RESET) (REQ_RESET=1 hardcoded, NEVER REQ_GOLD_RESET=2)."""
    fcap = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "getproperty", "FCapsuleToys")
    fplay = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "getproperty", "FIsPlaying")
    fclick = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnGetBoxUp", "getproperty", "FBeClicked")
    ftime = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "getproperty", "FreshTime")
    stime = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "getlex", "STimingCore")
    gtick = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "callproperty", "GetServerTick")
    req_reset = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "getlex", "REQ_RESET")
    on_get_box = _op_arg(abc, "TProcessorCapsuleToys", "ProcessorOnResetUp", "callpropvoid", "ProcessorOnGetBoxUp")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", fcap), ("iftrue", "@has_cap"), ("pushbyte", 4), ("returnvalue",),
        ("@has_cap",),
        ("getlocal_0",), ("getproperty", fplay), ("iffalse", "@not_play"), ("pushbyte", 5), ("returnvalue",),
        ("@not_play",),
        ("getlocal_0",), ("getproperty", fclick), ("iffalse", "@not_click"), ("pushbyte", 5), ("returnvalue",),
        ("@not_click",),
        ("getlocal_0",), ("getproperty", fcap), ("getproperty", ftime),
        ("getlex", stime), ("callproperty", gtick, 0),
        ("ifnle", "@not_free"),
        ("getlocal_0",), ("getlex", req_reset),
        ("callpropvoid", on_get_box, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@not_free",), ("pushbyte", 3), ("returnvalue",),
    ])
    mi = abc.add_method("TProcessorCapsuleToys", "nwCapsuleFreeReset", [], code, max_stack=4, like="ProcessorOnResetUp")
    if abcfile.check_body(abc, abc.body_of[mi]):
        raise ValueError(f"nwCapsuleFreeReset fails: {abcfile.check_body(abc, abc.body_of[mi])[:3]}")


def _add_nw_wave_t(abc):
    """Wave T.2: zero-UI guards + direct F2P hooks for 8 existing modules + 6 new 1RI endgame systems.
    ZERO gold/reset/buy-attempt packets exposed anywhere."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    snet = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "SNetworkCore")
    cn = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "CONST_NETWORK")
    acq = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callproperty", "PacketAcquire")
    tx = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getproperty", "Transceiver")
    send = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callpropvoid", "PacketTransmit")
    dat = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "getproperty", "Data")
    wu = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "callpropvoid", "writeUnsignedInt")
    wb = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_CS_BigDipperUpgradeReq", "callpropvoid", "writeByte")
    ws = _op_arg(abc, "TProcessorWindowBloodFeteMainManageClass", "Sell_BloodFete", "callpropvoid", "writeShort")
    u_t = abc.qname("", "uint")
    i_t = abc.qname("", "int")

    def find_cls(cls):
        return next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls))

    def traits_of(cls, kind=1):
        c = find_cls(cls)
        return {abc.short(t["name"]): t["name"] for t in c["traits"] if (t["kb"] & 0x0F) == kind}

    def find_body(cls, mname, kind=1):
        c = find_cls(cls)
        tr = next(t for t in c["traits"] if (t["kb"] & 0x0F) == kind and abc.short(t["name"]) == mname)
        return abc.body_of[tr["data"][1]]

    def guard_ret(cls, mname, at, cond_ops=None, kind=1):
        b = find_body(cls, mname, kind=kind)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        g, _l = abcfile.assemble(cond_ops + [("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, at, g)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{at} guard failed: {errs[:3]}")

    def guard_skip(cls, mname, start, end, cond_ops=None, kind=1):
        b = find_body(cls, mname, kind=kind)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        cond_b, _l = abcfile.assemble(cond_ops)
        new_b = cond_b + abcfile.encode(abcfile.OPCODE["iftrue"], [4]) + abcfile.encode(abcfile.OPCODE["jump"], [end - start])
        abcfile.insert_code(b, start, new_b)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{start}..{end} skip-guard failed: {errs[:3]}")

    def add_chk(cls, name, params, ops, like, max_stack=5, locals_n=None):
        code, _l = abcfile.assemble(ops)
        mi = abc.add_method(cls, name, params, code, max_stack=max_stack, like=like)
        if locals_n is not None:
            abc.body_of[mi]["locals"] = locals_n
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{cls}.{name} fails: {errs[:3]}")
        return mi

    def pkt_mn(short):
        return _op_arg(abc, "TProcessorWindowBloodFeteMainManageClass", "SendPackage", "getproperty", short) if "FBB_" in short else abc.qname("", short)

    def find_pkt(short):
        # look up existing multiname on CONST_NETWORK references in bytecode
        return next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == short)

    def empty_sender(cls, name, pkt_name, like):
        pkt = find_pkt(pkt_name)
        add_chk(cls, name, [], [
            ("getlocal_0",), ("pushscope",),
            ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
            ("callproperty", acq, 1), ("setlocal_1",),
            ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
            ("pushbyte", 0), ("returnvalue",),
        ], like=like, max_stack=4, locals_n=2)

    def u32_sender(cls, name, pkt_name, lo, hi, like):
        pkt = find_pkt(pkt_name)
        add_chk(cls, name, [u_t], [
            ("getlocal_0",), ("pushscope",),
            ("getlocal_1",), ("pushint", abc.int_const(lo)), ("iflt", "@bad"),
            ("getlocal_1",), ("pushint", abc.int_const(hi)), ("ifgt", "@bad"),
            ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
            ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
            ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
            ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
            ("pushbyte", 0), ("returnvalue",),
            ("@bad",), ("pushbyte", 2), ("returnvalue",),
        ], like=like, max_stack=4, locals_n=3)

    # =========================================================================
    # PART A: 8 EXISTING-MODULE ZERO-UI GUARDS & HOOKS
    # =========================================================================
    # 1. TProcessorEmblem zero-UI reply guards
    guard_ret("TProcessorEmblem", "PerformPacket_SC_Emblem_Info", 24)
    guard_ret("TProcessorEmblem", "PerformPacket_SC_Emblem_Upgrade", 58)
    guard_ret("TProcessorEmblem", "PerformPacket_SC_Emblem_Unlock", 52)
    guard_ret("TProcessorEmblem", "PerformPacket_SC_Emblem_Set", 148)
    guard_ret("TProcessorEmblem", "PerformPacket_SC_Emblem_Update", 30)

    # 2. TProcessorWindowSmithy.ResultCode setter guard
    guard_ret("TProcessorWindowSmithy", "ResultCode", 2, kind=3)

    # 3. TProcessorBigDipper zero-UI guard + nwDipOne bypassing empty FStarsInfor.IsFull() == true
    guard_skip("TProcessorBigDipper", "PerformPacket_SC_BigDipperUpgradeInfoRet", 90, 119)
    pkt_dip1 = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_CS_BigDipperUpgradeReq",
                       "getproperty", "PACKETID_CS_BigDipper_UpgradeStartInfoReq")
    add_chk("TProcessorBigDipper", "nwDipOne", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", pkt_dip1),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getproperty", dat), ("pushbyte", 1), ("callpropvoid", wb, 1),  # HARDCODED 1 (NEVER 50!)
        ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ], like="UpgradeOneTime", max_stack=4, locals_n=2)

    # 4. TProcessorTavern zero-UI guards (higher offset FIRST!)
    guard_skip("TProcessorTavern", "PacketPerform_SC_TavernMora", 129, 144)
    guard_skip("TProcessorTavern", "PacketPerform_SC_TavernMora", 44, 51)
    guard_skip("TProcessorTavern", "PacketPerform_SC_TavernNormalMora", 92, 106)

    # 5. TProcessorMedal zero-UI guards
    guard_skip("TProcessorMedal", "PacketPerform_SC_MedalUpgradeResponse", 86, 106)
    guard_ret("TProcessorMedal", "PerformPacket_SC_Refined", 53)

    # 6. TProcessorMentorship CatchList zero-UI guard
    guard_ret("TProcessorMentorship", "PacketPerform_SC_CatchListRet", 55)

    # 7. TProcessorSummonBattle zero-UI guards + nwSummonField/Occupy/Finish
    guard_ret("TProcessorSummonBattle", "PerformPacket_SC_SummonBattle_Info", 52)
    guard_skip("TProcessorSummonBattle", "PerformPacket_SC_SummonBattle_Occupy", 90, 101)
    sb_tr = traits_of("TProcessorSummonBattle")
    add_chk("TProcessorSummonBattle", "nwSummonField", [i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushshort", 200), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", sb_tr["PerformPacket_CS_SummonBattle_Info"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_SummonBattle_Info", max_stack=3)
    add_chk("TProcessorSummonBattle", "nwSummonOccupy", [i_t, i_t, i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushshort", 999), ("ifgt", "@bad"),
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 9), ("ifgt", "@bad"),
        ("getlocal_3",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_3",), ("pushbyte", 3), ("ifgt", "@bad"),
        # AS3 method takes (fieldId, index, selectOpt) and reverses internally on the wire
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",), ("getlocal_3",),
        ("callpropvoid", sb_tr["PerformPacket_CS_SummonBattle_Occupy"], 3),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_SummonBattle_Occupy", max_stack=5)
    add_chk("TProcessorSummonBattle", "nwSummonFinish", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", sb_tr["PerformPacket_CS_SummonBattle_Finish"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ], like="PerformPacket_CS_SummonBattle_Finish", max_stack=3)

    # 8a. TProcessorGuaGuaLe (event 28) guards + F2P helpers + TProcessorActivityManager wrappers
    guard_ret("TProcessorGuaGuaLe", "UpdateText", 2)
    guard_ret("TProcessorGuaGuaLe", "PlayMovie", 2)
    ggl_data = traits_of("TProcessorGuaGuaLe", kind=0)["FGuaGuaLe"]
    ggl_cs_all = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnGetFreePoint",
                         "callpropvoid", "PerformPacket_CS_AllReq")
    ggl_fps = find_pkt("FreePointStatus")
    ggl_pt = find_pkt("Point")
    ggl_bv = find_pkt("BoxVect")
    ggl_pr = find_pkt("Price")
    ggl_len = abc.qname("", "length")
    ggl_idx = _op_arg(abc, "TProcessorActivityB", "ProcessorOnBoxUp", "getproperty", "[]")
    ggl_vec = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnChooseCard", "getlex", "Vector")
    ggl_int = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnChooseCard", "getlex", "int")
    ggl_push = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnChooseCard", "callpropvoid", "push")
    ggl_load_base = next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == "Processors.Game.Lobby.Exercise.BaseActivity:TProcessorBaseActivity::PerformPacket_CS_LoadInfoReq")
    # Resolve real multiname for TProcessorGuaGuaLe instance type
    ggl_qname = next(it["name"] for it in abc.instances if abc.mn(it["name"]).endswith("::TProcessorGuaGuaLe"))
    add_chk("TProcessorGuaGuaLe", "nwGuaGuaLeInfo", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("callpropvoid", ggl_load_base, 0),
        ("pushbyte", 0), ("returnvalue",),
    ], like="UpdateText", max_stack=3)
    add_chk("TProcessorGuaGuaLe", "nwGuaGuaLeFreePoint", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", ggl_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", ggl_fps), ("pushbyte", 1), ("ifeq", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlocal_0",), ("pushbyte", 1), ("callpropvoid", ggl_cs_all, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ], like="UpdateText", max_stack=4)
    add_chk("TProcessorGuaGuaLe", "nwGuaGuaLeScratch0", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", ggl_data), ("dup",), ("setlocal_1",), ("iffalse", "@ret4"),
        ("getlocal_1",), ("getproperty", ggl_bv), ("dup",), ("setlocal_2",), ("iffalse", "@ret4"),
        ("getlocal_2",), ("getproperty", ggl_len), ("pushbyte", 1), ("iflt", "@ret3"),
        ("getlocal_2",), ("pushbyte", 0), ("getproperty", ggl_idx), ("dup",), ("setlocal_3",), ("iffalse", "@ret4"),
        ("getlocal_3",), ("getproperty", ggl_pr), ("dup",), ("setlocal", 4),
        ("pushbyte", 0), ("ifle", "@ret3"),
        ("getlocal", 4), ("pushbyte", 100), ("ifgt", "@ret3"),
        ("getlocal_1",), ("getproperty", ggl_pt), ("getlocal", 4), ("iflt", "@ret3"),
        ("getlex", ggl_vec), ("getlex", ggl_int), ("applytype", 1), ("construct", 0),
        ("dup",), ("setlocal", 5),
        ("pushbyte", 1), ("callpropvoid", ggl_push, 1),
        ("getlocal_0",), ("pushbyte", 3), ("getlocal", 5), ("callpropvoid", ggl_cs_all, 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret3",), ("pushbyte", 3), ("returnvalue",),
        ("@ret4",), ("pushbyte", 4), ("returnvalue",),
    ], like="UpdateText", max_stack=5, locals_n=6)

    am_get = traits_of("TProcessorActivityManager")["GetWindowByIdentify"]
    for nm in ("nwGuaGuaLeInfo", "nwGuaGuaLeFreePoint", "nwGuaGuaLeScratch0"):
        add_chk("TProcessorActivityManager", nm, [], [
            ("getlocal_0",), ("pushscope",),
            ("getlocal_0",), ("pushbyte", 28), ("callproperty", am_get, 1),
            ("getlex", ggl_qname), ("astypelate",), ("dup",), ("setlocal_1",), ("iftrue", "@ok"),
            ("pushbyte", 4), ("returnvalue",),
            ("@ok",),
            ("getlocal_1",), ("callproperty", abc.qname("", nm), 0), ("returnvalue",),
        ], like="GetWindowByIdentify", max_stack=4, locals_n=2)

    # 8b. TProcessorTenTail zero-UI guards (higher offset FIRST!) + nwTenTailClaim(idx)
    guard_skip("TProcessorTenTail", "PerformPacket_SC_GetRewardRet", 208, 217)
    guard_skip("TProcessorTenTail", "PerformPacket_SC_GetRewardRet", 74, 84)
    guard_skip("TProcessorTenTail", "PerformPacket_SC_GetRewardRet", 60, 70)
    tt_data = traits_of("TProcessorTenTail", kind=0)["FTenTail"]
    tt_rs = find_pkt("RewardStatus")
    tt_claim = traits_of("TProcessorTenTail")["PerformPacket_CS_GetRewardReq"]
    add_chk("TProcessorTenTail", "nwTenTailClaim", [u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", tt_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", tt_rs), ("dup",), ("setlocal_2",), ("iffalse", "@ret4"),
        ("getlocal_1",), ("getlocal_2",), ("getproperty", ggl_len), ("ifnlt", "@ret2"),
        ("getlocal_2",), ("getlocal_1",), ("getproperty", ggl_idx), ("pushbyte", 0), ("ifeq", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", tt_claim, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret2",), ("pushbyte", 2), ("returnvalue",),
        ("@ret4_pop",), ("pop",),
        ("@ret4",), ("pushbyte", 4), ("returnvalue",),
    ], like="PerformPacket_CS_GetRewardReq", max_stack=4, locals_n=3)

    # =========================================================================
    # PART B: 6 NEW 1RI ENDGAME SYSTEMS (STRICT F2P — ZERO GOLD PACKETS!)
    # =========================================================================
    # 1. Blood Limit (act=33, TProcessorWindowBloodFeteMainManageClass)
    bf_init = traits_of("TProcessorWindowBloodFeteMainPanel", kind=0)["FIsInitilization"]
    for m in ("updateFiveIsCanClick", "MoveTextField", "UpdateOnline", "MoveEffect"):
        guard_ret("TProcessorWindowBloodFeteMainPanel", m, 2, cond_ops=[("getlocal_0",), ("getproperty", bf_init)])
    bf_data = traits_of("TProcessorWindowBloodFeteMainManageClass", kind=0)["FBloodFeteDatas"]
    bf_numen = find_pkt("NumenBagBloodFete")
    bf_real = find_pkt("RealBagBloodFete")
    bf_lock = find_pkt("BagFieldLocked")
    empty_sender("TProcessorWindowBloodFeteMainManageClass", "nwBloodLoad", "PACKETID_FBB_C2S_LoadDB_Req", "ResourcesPerform_UIRequest")
    add_chk("TProcessorWindowBloodFeteMainManageClass", "nwBloodRoll", [i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 0), ("iflt", "@bad"),
        ("getlocal_1",), ("pushbyte", 4), ("ifgt", "@bad"),
        ("getlocal_0",), ("getproperty", bf_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", bf_numen), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", ggl_len), ("pushbyte", 20), ("iflt", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_FBB_C2S_OneKeyLight_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("dup",), ("dup",), ("dup",),
        ("pushbyte", 0), ("callpropvoid", wu, 1),        # single=0
        ("getlocal_1",), ("callpropvoid", wu, 1),        # masterIdx 0..4
        ("pushbyte", 0), ("callpropvoid", wu, 1),        # auto_sell=0
        ("pushbyte", 0), ("callpropvoid", wu, 1),        # auto_comp=0
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=6, locals_n=3)
    add_chk("TProcessorWindowBloodFeteMainManageClass", "nwBloodPick", [u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", bf_data), ("dup",), ("setlocal_3",), ("iffalse", "@ret4"),
        ("getlocal_3",), ("getproperty", bf_real), ("dup",), ("iffalse", "@ret4_pop"),
        ("getproperty", ggl_len), ("getlocal_3",), ("getproperty", bf_lock), ("iflt", "@go"),
        ("pushbyte", 3), ("returnvalue",),
        ("@go",),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_FBB_C2S_PickUp_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
        ("getproperty", dat), ("dup",), ("dup",), ("dup",),
        ("pushbyte", 0), ("callpropvoid", wu, 1),        # auto_comp=0
        ("pushbyte", 1), ("callpropvoid", ws, 1),        # count=1
        ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_3",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret4_pop",), ("pop",),
        ("@ret4",), ("pushbyte", 4), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=6, locals_n=4)
    add_chk("TProcessorWindowBloodFeteMainManageClass", "nwBloodSell", [u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_FBB_C2S_SaleOut_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
        ("getproperty", dat), ("dup",), ("dup",),
        ("pushbyte", 1), ("callpropvoid", ws, 1),        # count=1 (no auto_comp prefix!)
        ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_3",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=6, locals_n=4)
    add_chk("TProcessorWindowBloodFeteMainManageClass", "nwBloodEquip", [u_t, u_t, u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_FBB_C2S_EquipOn_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 5),
        ("getproperty", dat), ("dup",), ("dup",), ("dup",),
        ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlocal_3",), ("callpropvoid", wu, 1),
        ("getlocal", 4), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal", 5), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=6, locals_n=6)

    # 2. Epic Equip (act=34, TProcessorTransmigrationTrial)
    vis_mn = abc.qname("", "Visible")
    guard_skip("TProcessorTransmigrationTrial", "PACKETID_SC_TransmigrationTrial_ChangeFragment", 112, 129)
    guard_skip("TProcessorTransmigrationTrial", "PACKETID_SC_TransmigrationTrial_AutoFight", 552, 578,
               cond_ops=[("getlex", vis_mn)])
    guard_skip("TProcessorTransmigrationTrial", "PACKETID_SC_TransmigrationTrial_MakeEquip", 56, 65,
               cond_ops=[("getlex", vis_mn)])
    empty_sender("TProcessorTransmigrationTrial", "nwEpicInfo", "PACKETID_CS_TransmigrationTrial_BaseInfo_Req", "ResourcesPerform_UIRequest")
    u32_sender("TProcessorTransmigrationTrial", "nwEpicChallenge", "PACKETID_CS_TransmigrationTrial_Challenge_Req", 100001, 120015, "ResourcesPerform_UIRequest")
    u32_sender("TProcessorTransmigrationTrial", "nwEpicAutoFight", "PACKETID_CS_TransmigrationTrial_AutoFight_Req", 10001, 10003, "ResourcesPerform_UIRequest")
    u32_sender("TProcessorTransmigrationTrial", "nwEpicMake", "PACKETID_CS_TransmigrationTrial_MakeEquip_Req", 14230001, 14230008, "ResourcesPerform_UIRequest")
    add_chk("TProcessorTransmigrationTrial", "nwEpicExchange", [u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(100001)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(100008)), ("ifgt", "@bad"),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_CS_TransmigrationTrial_ChangeFragment_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("dup",),
        ("getlocal_1",), ("callpropvoid", wu, 1),
        ("pushbyte", 1), ("callpropvoid", wu, 1),        # qty=1
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=5, locals_n=3)

    # 3. Transmigration Accessory (act=37, TProcessorTransmigrationAccessory)
    ta_mk = traits_of("TProcessorTransmigrationAccessory", kind=0)["FWindowTransmigrationAccessoryMake"]
    ta_up = traits_of("TProcessorTransmigrationAccessory", kind=0)["FWindowTransmigrationAccessoryUpgrade"]
    guard_skip("TProcessorTransmigrationAccessory", "PACKETID_SC_TransmigrationAccessory_AutoFight", 468, 498,
               cond_ops=[("getlex", vis_mn)])
    guard_skip("TProcessorTransmigrationAccessory", "PACKETID_SC_TransmigrationAccessory_MakeAccessory", 51, 60,
               cond_ops=[("getlocal_0",), ("getproperty", ta_mk)])
    guard_skip("TProcessorTransmigrationAccessory", "PACKETID_SC_TransmigrationAccessory_MakeAccessory", 32, 42,
               cond_ops=[("getlocal_0",), ("getproperty", ta_mk)])
    guard_skip("TProcessorTransmigrationAccessory", "PACKETID_SC_TransmigrationAccessory_AccessoryLevelup", 41, 51,
               cond_ops=[("getlocal_0",), ("getproperty", ta_up)])
    empty_sender("TProcessorTransmigrationAccessory", "nwRIAccInfo", "PACKETID_CS_TransmigrationAccessory_BaseInfo_Req", "ResourcesPerform_UIRequest")
    u32_sender("TProcessorTransmigrationAccessory", "nwRIAccChallenge", "PACKETID_CS_TransmigrationAccessory_Challenge_Req", 100001, 100008, "ResourcesPerform_UIRequest")
    u32_sender("TProcessorTransmigrationAccessory", "nwRIAccAutoFight", "PACKETID_CS_TransmigrationAccessory_AutoFight_Req", 10001, 10001, "ResourcesPerform_UIRequest")
    u32_sender("TProcessorTransmigrationAccessory", "nwRIAccMake", "PACKETID_CS_TransmigrationAccessory_MakeAccessory_Req", 99000001, 99000008, "ResourcesPerform_UIRequest")

    # 4. Undertown / Dungeons (act=40, TProcessorUndertown)
    ut_p2 = traits_of("TProcessorUndertownPractice", kind=0)["FUIPage2"]
    guard_skip("TProcessorUndertown", "PACKETID_S2C_Dungeons_Occupation_Tower", 123, 133)
    guard_ret("TProcessorUndertownPractice", "GetRewardBack", 18, cond_ops=[("getlocal_0",), ("getproperty", ut_p2)])
    guard_ret("TProcessorUndertownFighting", "SaoDangLog", 2)
    guard_ret("TProcessorUndertownFighting", "SaoDangBack", 2)
    empty_sender("TProcessorUndertown", "nwDungeonInfo", "PACKETID_C2S_Dungeons_Get_BaseInfo", "ResourcesPerform_UIRequest")
    empty_sender("TProcessorUndertown", "nwDungeonFight", "PACKETID_C2S_Dungeons_FightBoss", "ResourcesPerform_UIRequest")
    empty_sender("TProcessorUndertown", "nwDungeonAutoFight", "PACKETID_C2S_Dungeons_Auto_FightBoss", "ResourcesPerform_UIRequest")
    empty_sender("TProcessorUndertown", "nwDungeonCleanEnd", "PACKETID_C2S_Dungeons_Clean_End", "ResourcesPerform_UIRequest")
    empty_sender("TProcessorUndertown", "nwDungeonClean", "PACKETID_C2S_Dungeons_Get_Clean", "ResourcesPerform_UIRequest")
    empty_sender("TProcessorUndertown", "nwDungeonDrop", "PACKETID_C2S_Dungeons_Get_Drop", "ResourcesPerform_UIRequest")
    empty_sender("TProcessorUndertown", "nwDungeonPracticeInfo", "PACKETID_C2S_Dungeons_Get_Practise_Info", "ResourcesPerform_UIRequest")
    u32_sender("TProcessorUndertown", "nwDungeonPracticeAward", "PACKETID_C2S_Dungeons_Get_Practise_Award", 1, 2147483647, "ResourcesPerform_UIRequest")
    u32_sender("TProcessorUndertown", "nwDungeonOccupy", "PACKETID_C2S_Dungeons_Occupation_Tower", 30100001, 30100010, "ResourcesPerform_UIRequest")

    # 5. Alien Invasion (act=46, TProcessorAlien)
    # Guard LoadRet at @2 (BEFORE Unstreamize at 31, avoiding #1009 when FAlienData not loaded)
    guard_ret("TProcessorAlien", "PerformPacket_SC_Plane_LoadRet", 2)
    guard_skip("TProcessorAlien", "PerformPacket_SC_Plane_AllCleanRet", 50, 69)
    guard_skip("TProcessorAlien", "PerformPacket_SC_Plane_CleanRet", 121, 131)
    al_tr = traits_of("TProcessorAlien")
    add_chk("TProcessorAlien", "nwPlaneFight", [i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(1)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(99999999)), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", al_tr["PerformPacket_CS_Plane_Fight_Req"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_Plane_Fight_Req", max_stack=3)
    # OnClickBtnJihuo passes chapter Stage-5 ID (note Ch.10 official DB typo: 21810005)
    ex_ops = [("getlocal_0",), ("pushscope",)]
    for s5 in (21810005, 21811005, 21812005, 21813005, 21814005, 21815005, 21816005, 21817005, 21818005, 21819005):
        ex_ops += [("getlocal_1",), ("pushint", abc.int_const(s5)), ("ifeq", "@ok")]
    ex_ops += [
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", al_tr["PerformPacket_CS_plane_Exchange_Req"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ]
    add_chk("TProcessorAlien", "nwPlaneExchange", [i_t], ex_ops, like="PerformPacket_CS_plane_Exchange_Req", max_stack=3)

    # 6. Taboo (act=35, TPressorWindowTaboo — single 'o'!)
    guard_ret("TPressorWindowTaboo", "PACKETID_S2C_Taboo_Skill_Get_Learn", 16)
    guard_ret("TPressorWindowTaboo", "PACKETID_S2C_Taboo_Skill_Use_Learn", 63)
    guard_skip("TPressorWindowTaboo", "PACKETID_S2C_Taboo_Tower_Auto_Fight", 80, 110)
    guard_ret("TPressorWindowTaboo", "PACKETID_S2C_Taboo_Tower_Get_Award", 71)
    empty_sender("TPressorWindowTaboo", "nwTabooBagInfo", "PACKETID_C2S_Taboo_Skill_Get_Bag", "ResourcesPerform_UIRequest")
    empty_sender("TPressorWindowTaboo", "nwTabooLearnInfo", "PACKETID_C2S_Taboo_Skill_Get_Learn", "ResourcesPerform_UIRequest")
    empty_sender("TPressorWindowTaboo", "nwTabooTowerInfo", "PACKETID_C2S_Taboo_Tower_Get_Info", "ResourcesPerform_UIRequest")
    u32_sender("TPressorWindowTaboo", "nwTabooFight", "PACKETID_C2S_Taboo_Tower_Tower_Fight", 1, 99999999, "ResourcesPerform_UIRequest")
    u32_sender("TPressorWindowTaboo", "nwTabooAuto", "PACKETID_C2S_Taboo_Tower_Auto_Fight", 1, 99999999, "ResourcesPerform_UIRequest")
    u32_sender("TPressorWindowTaboo", "nwTabooAward", "PACKETID_C2S_Taboo_Tower_Get_Award", 1, 99999999, "ResourcesPerform_UIRequest")
    u32_sender("TPressorWindowTaboo", "nwTabooSynth", "PACKETID_C2S_Taboo_Skill_Use_Synth", 1, 99999999, "ResourcesPerform_UIRequest")
    add_chk("TPressorWindowTaboo", "nwTabooLearn", [u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(11000000)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(12000000)), ("ifgt", "@bad"),
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_C2S_Taboo_Skill_Use_Learn")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
        ("getproperty", dat), ("dup",),
        ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_3",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=5, locals_n=4)


def _add_nw_wave_t3(abc):
    """Wave T.3: Blood Limit Devour & Exchange, Epic GodCast, RI Accessory Levelup & Adv. Forge,
    and Chakra Nature (TProcessorWuxing, hard-blocking elementId==0 400-gold reset!)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    snet = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "SNetworkCore")
    cn = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "CONST_NETWORK")
    acq = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callproperty", "PacketAcquire")
    tx = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getproperty", "Transceiver")
    send = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callpropvoid", "PacketTransmit")
    dat = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "getproperty", "Data")
    wu = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "callpropvoid", "writeUnsignedInt")
    slog = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getlex", "SLogicsCore")
    char_mn = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getproperty", "Character")
    appl_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "getproperty", "Appliances")
    cnt_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "callproperty", "GetAllCountByTempletID")
    u_t = abc.qname("", "uint")

    def find_cls(cls):
        return next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls))

    def traits_of(cls, kind=1):
        c = find_cls(cls)
        return {abc.short(t["name"]): t["name"] for t in c["traits"] if (t["kb"] & 0x0F) == kind}

    def find_body(cls, mname, kind=1):
        c = find_cls(cls)
        tr = next(t for t in c["traits"] if (t["kb"] & 0x0F) == kind and abc.short(t["name"]) == mname)
        return abc.body_of[tr["data"][1]]

    def guard_ret(cls, mname, at, cond_ops=None):
        b = find_body(cls, mname)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        g, _l = abcfile.assemble(cond_ops + [("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, at, g)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{at} guard failed: {errs[:3]}")

    def guard_skip(cls, mname, start, end, cond_ops):
        b = find_body(cls, mname)
        cond_b, _l = abcfile.assemble(cond_ops)
        new_b = cond_b + abcfile.encode(abcfile.OPCODE["iftrue"], [4]) + abcfile.encode(abcfile.OPCODE["jump"], [end - start])
        abcfile.insert_code(b, start, new_b)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{start}..{end} skip-guard failed: {errs[:3]}")

    def find_pkt(short):
        return next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == short)

    def add_chk(cls, name, params, ops, like, max_stack=6, locals_n=None):
        code, _l = abcfile.assemble(ops)
        mi = abc.add_method(cls, name, params, code, max_stack=max_stack, like=like)
        if locals_n is not None:
            abc.body_of[mi]["locals"] = locals_n
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{cls}.{name} fails: {errs[:3]}")

    def u64_sender(cls, name, pkt_name, like):
        pkt = find_pkt(pkt_name)
        add_chk(cls, name, [u_t, u_t], [
            ("getlocal_0",), ("pushscope",),
            ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
            ("callproperty", acq, 1), ("dup",), ("setlocal_3",),
            ("getproperty", dat), ("dup",),
            ("getlocal_1",), ("callpropvoid", wu, 1),
            ("getlocal_2",), ("callpropvoid", wu, 1),
            ("getlex", snet), ("getproperty", tx), ("getlocal_3",), ("callpropvoid", send, 1),
            ("pushbyte", 0), ("returnvalue",),
        ], like=like, max_stack=5, locals_n=4)

    # 1. Blood Limit: guard Exchange_Ret's unguarded UpdateCellCount + nwBloodDevour + nwBloodExchange
    guard_ret("TProcessorWindowBloodFeteBag", "UpdateCellCount", 2)
    add_chk("TProcessorWindowBloodFeteMainManageClass", "nwBloodDevour", [u_t, u_t, u_t, u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        # Reject zero eater UID (NEVER send [0,0,0,0,0] one-key!)
        ("getlocal_2",), ("pushbyte", 0), ("ifne", "@eater_ok"),
        ("getlocal_3",), ("pushbyte", 0), ("ifne", "@eater_ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@eater_ok",),
        # Reject zero food UID
        ("getlocal", 4), ("pushbyte", 0), ("ifne", "@food_ok"),
        ("getlocal", 5), ("pushbyte", 0), ("ifne", "@food_ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@food_ok",),
        # Reject identical UIDs
        ("getlocal_2",), ("getlocal", 4), ("ifne", "@diff_ok"),
        ("getlocal_3",), ("getlocal", 5), ("ifne", "@diff_ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@diff_ok",),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_FBB_C2S_Devour_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal", 6),
        ("getproperty", dat), ("dup",), ("dup",), ("dup",), ("dup",),
        ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlocal_2",), ("callpropvoid", wu, 1),
        ("getlocal_3",), ("callpropvoid", wu, 1),
        ("getlocal", 4), ("callpropvoid", wu, 1),
        ("getlocal", 5), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal", 6), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=7, locals_n=7)
    add_chk("TProcessorWindowBloodFeteMainManageClass", "nwBloodExchange", [u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(11101001)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(11121001)), ("ifgt", "@bad"),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_FBB_C2S_Exchange_Req")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
        ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
        ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="ResourcesPerform_UIRequest", max_stack=5, locals_n=3)

    # 2. Epic Equip GodCast (0 gold, 0 silver)
    u64_sender("TProcessorTransmigrationTrial", "nwEpicGodCast", "PACKETID_CS_TransmigrationTrial_EquipGodCast_Req", "ResourcesPerform_UIRequest")

    # 3. RI Accessory Levelup & Adv. Forge (0 gold, 0 silver) + Upgrade null-guard
    ta_adv = traits_of("TProcessorTransmigrationAccessory", kind=0)["FWindowTransmigrationAccessoryMakeAdvanced"]
    guard_skip("TProcessorTransmigrationAccessory", "PACKETID_SC_TransmigrationAccessory_AccessoryUpgrade", 41, 50,
               cond_ops=[("getlocal_0",), ("getproperty", ta_adv)])
    u64_sender("TProcessorTransmigrationAccessory", "nwRIAccLevelup", "PACKETID_CS_TransmigrationAccessory_AccessoryLevelup_Req", "ResourcesPerform_UIRequest")
    u64_sender("TProcessorTransmigrationAccessory", "nwRIAccUpgrade", "PACKETID_CS_TransmigrationAccessory_AccessoryUpgrade_Req", "ResourcesPerform_UIRequest")

    # 4. Chakra Nature / Five Elements (TProcessorWuxing) — HARD BLOCK elementId==0 (400g reset!)
    guard_ret("TProcessorWuxing", "PerformPacket_SC_Elements_Info", 20)
    guard_ret("TProcessorWuxing", "PerformPacket_SC_Elements_Levelup", 52)
    guard_ret("TProcessorWuxing", "PerformPacket_SC_Elements_AddPoint", 52)
    guard_ret("TProcessorWuxing", "PerformPacket_SC_Elements_Active", 52)
    wx_tr = traits_of("TProcessorWuxing")
    add_chk("TProcessorWuxing", "nwWuxingAddPoint", [u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(11000000)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(12000000)), ("ifge", "@bad"),
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 50), ("ifgt", "@bad"),
        ("getlex", slog), ("getproperty", char_mn), ("getproperty", appl_mn),
        ("pushint", abc.int_const(14111354)), ("callproperty", cnt_mn, 1),
        ("getlocal_2",), ("ifge", "@ok"),
        ("pushbyte", 3), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", wx_tr["PerformPacket_CS_Elements_AddPoint"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_Elements_AddPoint", max_stack=5)
    add_chk("TProcessorWuxing", "nwWuxingLevelup", [u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushbyte", 5), ("ifgt", "@bad"),
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 100), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", wx_tr["PerformPacket_CS_Elements_Levelup"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_Elements_Levelup", max_stack=4)
    add_chk("TProcessorWuxing", "nwWuxingActive", [u_t, u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(11000000)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(12000000)), ("ifge", "@bad"),
        # CRITICAL F2P GUARD: elementId == 0 IS THE 400-GOLD RESET! Allow ONLY 1..5!
        ("getlocal_2",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 5), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", wx_tr["PerformPacket_CS_Elements_Active"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_Elements_Active", max_stack=4)


def _add_nw_wave_u1(abc):
    """Wave U.1: Zero-UI NewMall Tab 6 info + free-only refresh (TPressorWindowNewMall).
    Null-guards SC_NewMall_Get_Info & SC_NewMall_GoodsCount before FLogicData.vc6 / UI touch,
    and hard-blocks paid refresh (expected_refreshed >= 2 -> returns 2)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    u_t = abc.qname("", "uint")

    def find_cls(cls):
        return next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls))

    def traits_of(cls, kind=1):
        c = find_cls(cls)
        return {abc.short(t["name"]): t["name"] for t in c["traits"] if (t["kb"] & 0x0F) == kind}

    def find_body(cls, mname, kind=1):
        c = find_cls(cls)
        tr = next(t for t in c["traits"] if (t["kb"] & 0x0F) == kind and abc.short(t["name"]) == mname)
        return abc.body_of[tr["data"][1]]

    def guard_ret(cls, mname, at):
        b = find_body(cls, mname)
        g, _l = abcfile.assemble([("getlex", loaded), ("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, at, g)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{at} guard failed: {errs[:3]}")

    # Guard SC_NewMall_Get_Info & SC_NewMall_GoodsCount at @2 before touching FLogicData.vc6 / UI
    guard_ret("TPressorWindowNewMall", "PACKETID_SC_NewMall_Get_Info", 2)
    guard_ret("TPressorWindowNewMall", "PACKETID_SC_NewMall_GoodsCount", 2)

    nm_tr = traits_of("TPressorWindowNewMall")
    code, _l = abcfile.assemble([
        ("getlocal_0",), ("pushscope",),
        # Hard guard: ONLY allow expected_refreshed in (0, 1) (2 free refreshes/day)
        ("getlocal_1",), ("pushbyte", 2), ("iflt", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("pushnull",),
        ("callpropvoid", nm_tr["WindowInformationOnOK"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ])
    mi = abc.add_method("TPressorWindowNewMall", "nwMallFreeRefresh", [u_t], code,
                        max_stack=3, like="GetInitilization")
    errs = abcfile.check_body(abc, abc.body_of[mi])
    if errs:
        raise ValueError(f"TPressorWindowNewMall.nwMallFreeRefresh fails: {errs[:3]}")


def _add_nw_wave_v2(abc):
    """Wave V.2: Zero-UI null-guards & strict-F2P senders for Titles, Ninja Clash (Palace),
    Lost Mystery & Sacred Artifacts (LostShenQi/MAZE), Ultimate Challenge, Global Arena Streak,
    Awaken Auto-Decompose (Basic/Green=1 ONLY), Undertown First-Kill Ranking Award,
    S.Wpn Enhance Fragment Combine, and Lost Tower direct challenge (1RI Land of Hermits)."""
    loaded = _op_arg(abc, "TProcessorBigDipper", "PerformPacket_SC_BigDipperStartsInfoRet",
                     "getlex", "FIsResourcesLoadCompleted")
    snet = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "SNetworkCore")
    cn = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getlex", "CONST_NETWORK")
    acq = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callproperty", "PacketAcquire")
    tx = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "getproperty", "Transceiver")
    send = _op_arg(abc, "TProcessorNijiaMystic", "PerformPacket_SC_FlushNotify", "callpropvoid", "PacketTransmit")
    dat = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "getproperty", "Data")
    wu = _op_arg(abc, "TProcessorCrossServerWar", "ProcessorOnToast", "callpropvoid", "writeUnsignedInt")
    u_t = abc.qname("", "uint")
    i_t = abc.qname("", "int")

    def find_cls(cls):
        return next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls))

    def traits_of(cls, kind=1):
        c = find_cls(cls)
        return {abc.short(t["name"]): t["name"] for t in c["traits"] if (t["kb"] & 0x0F) == kind}

    def find_body(cls, mname, kind=1):
        c = find_cls(cls)
        tr = next(t for t in c["traits"] if (t["kb"] & 0x0F) == kind and abc.short(t["name"]) == mname)
        return abc.body_of[tr["data"][1]]

    def guard_ret(cls, mname, at, cond_ops=None):
        b = find_body(cls, mname)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        g, _l = abcfile.assemble(cond_ops + [("iftrue", "@ok"), ("returnvoid",), ("@ok",)])
        abcfile.insert_code(b, at, g)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{at} guard failed: {errs[:3]}")

    def guard_skip(cls, mname, start, end, cond_ops=None):
        b = find_body(cls, mname)
        if cond_ops is None:
            cond_ops = [("getlex", loaded)]
        cond_b, _l = abcfile.assemble(cond_ops)
        new_b = cond_b + abcfile.encode(abcfile.OPCODE["iftrue"], [4]) + abcfile.encode(abcfile.OPCODE["jump"], [end - start])
        abcfile.insert_code(b, start, new_b)
        b["max_stack"] = max(b["max_stack"], 3)
        errs = abcfile.check_body(abc, b)
        if errs:
            raise ValueError(f"{cls}.{mname}@{start}..{end} skip-guard failed: {errs[:3]}")

    def find_pkt(short):
        return next(i for i in range(1, len(abc.multinames)) if abc.mn(i) == short)

    def add_chk(cls, name, params, ops, like, max_stack=6, locals_n=None):
        code, _l = abcfile.assemble(ops)
        mi = abc.add_method(cls, name, params, code, max_stack=max_stack, like=like)
        if locals_n is not None:
            abc.body_of[mi]["locals"] = locals_n
        errs = abcfile.check_body(abc, abc.body_of[mi])
        if errs:
            raise ValueError(f"{cls}.{name} fails: {errs[:3]}")

    def u32_sender(cls, name, pkt_name, lo, hi, like):
        pkt = find_pkt(pkt_name)
        add_chk(cls, name, [u_t], [
            ("getlocal_0",), ("pushscope",),
            ("getlocal_1",), ("pushint", abc.int_const(lo)), ("iflt", "@bad"),
            ("getlocal_1",), ("pushint", abc.int_const(hi)), ("ifgt", "@bad"),
            ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
            ("callproperty", acq, 1), ("dup",), ("setlocal_2",),
            ("getproperty", dat), ("getlocal_1",), ("callpropvoid", wu, 1),
            ("getlex", snet), ("getproperty", tx), ("getlocal_2",), ("callpropvoid", send, 1),
            ("pushbyte", 0), ("returnvalue",),
            ("@bad",), ("pushbyte", 2), ("returnvalue",),
        ], like=like, max_stack=5, locals_n=3)

    # 1. Titles (TProcessorHeros): nwTitleEquip(titleId:uint)
    heros_tr = traits_of("TProcessorHeros")
    add_chk("TProcessorHeros", "nwTitleEquip", [u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(10000)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(99999)), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",),
        ("callpropvoid", heros_tr["PerformPacket_CS_EquipTitle_Req"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_EquipTitle_Req", max_stack=4)

    # 2. Ninja Clash / Palace (TProcessorPalace): one-shot Tag=-777 latch on EnterRet (no plate hijack, manual click still works!) + FightRet @80..88 + nwPalaceFight(rank 1..50)
    vis_cap = abc.qname("", "Visible")
    tag_mn = abc.qname("", "Tag")
    pal_tr = traits_of("TProcessorPalace")
    b_pent = find_body("TProcessorPalace", "PacketPerform_SC_EnterRet")
    # Insert higher offset FIRST (@69), then error-branch reset (@50)!
    g_pent69, _l = abcfile.assemble([
        ("getlocal_0",), ("getproperty", tag_mn), ("pushshort", 777), ("ifne", "@ok"),
        ("getlocal_0",), ("pushbyte", 0), ("setproperty", tag_mn),
        ("returnvoid",),
        ("@ok",),
    ])
    abcfile.insert_code(b_pent, 69, g_pent69)
    g_pent50, _l = abcfile.assemble([
        ("getlocal_0",), ("pushbyte", 0), ("setproperty", tag_mn),
    ])
    abcfile.insert_code(b_pent, 50, g_pent50)
    b_pent["max_stack"] = max(b_pent["max_stack"], 3)
    if abcfile.check_body(abc, b_pent):
        raise ValueError(f"TProcessorPalace.PacketPerform_SC_EnterRet latch failed: {abcfile.check_body(abc, b_pent)[:3]}")
    add_chk("TProcessorPalace", "nwPalaceEnter", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("pushshort", 777), ("setproperty", tag_mn),
        ("getlocal_0",), ("callpropvoid", pal_tr["PacketPerform_CS_EnterReq"], 0),
        ("pushbyte", 0), ("returnvalue",),
    ], like="PacketPerform_CS_EnterReq", max_stack=3)
    guard_skip("TProcessorPalace", "PacketPerform_SC_FightRet", 80, 88)
    u32_sender("TProcessorPalace", "nwPalaceFight", "PACKETID_CS_DragonHall_FightReq", 1, 50, "PacketPerform_CS_EnterReq")

    # 3. Lost Mystery & Sacred Artifacts (TProcessorLostShenQiMain)
    # 10 surgical UI null-guards
    guard_ret("TProcessorLostShenQiMain", "PanelVisiByIndex", 2)
    b_sp = find_body("TProcessorLostShenQiMain", "ShowPanelByEventId")
    g_sp, _l = abcfile.assemble([
        ("getlex", loaded), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", vis_cap), ("iftrue", "@ok"),
        ("@ret",), ("returnvoid",), ("@ok",),
    ])
    abcfile.insert_code(b_sp, 2, g_sp)
    b_sp["max_stack"] = max(b_sp["max_stack"], 3)
    if abcfile.check_body(abc, b_sp):
        raise ValueError(f"TProcessorLostShenQiMain.ShowPanelByEventId@2 failed: {abcfile.check_body(abc, b_sp)[:3]}")
    guard_ret("TProcessorLostShenQiMain", "PACKETID_C2S_MAZE_Move_Position", 87)
    guard_skip("TProcessorLostShenQiMain", "PACKETID_S2C_MAZE_Answer_Question", 70, 91)
    guard_ret("TProcessorLostShenQiMain", "PACKETID_S2C_MAZE_Get_Info", 242)
    # Deal_Event @97: when !(FIsResourcesLoadCompleted && Visible), ONLY jump ->236 (FSetStatusType+FOnInitBattle -> 318 MeiYiSi)
    # when local_6==2 && local_4==0 && CurShiJianId in {24200001, 24200019, 24200020} (NPC Fight); else jump ->318 (MeiYiSi)!
    mz_data = traits_of("TProcessorLostShenQiMain", kind=0)["FLostShenQiLogicData"]
    mz_cur_ev = find_pkt("CurShiJianId")
    b_deal = find_body("TProcessorLostShenQiMain", "PACKETID_S2C_MAZE_Deal_Event")
    deal_pre, _l = abcfile.assemble([
        ("getlex", loaded), ("iffalse", "@direct"),
        ("getlocal_0",), ("getproperty", vis_cap), ("iftrue", "@orig"),
        ("@direct",),
        ("getlocal", 6), ("pushbyte", 2), ("ifne", "@to318"),
        ("getlocal", 4), ("pushbyte", 0), ("ifne", "@to318"),
        ("getlocal_0",), ("getproperty", mz_data), ("dup",), ("iffalse", "@to318_pop"),
        ("getproperty", mz_cur_ev), ("dup",),
        ("pushint", abc.int_const(24200001)), ("ifeq", "@npc_pop"),
        ("dup",), ("pushint", abc.int_const(24200019)), ("ifeq", "@npc_pop"),
        ("pushint", abc.int_const(24200020)), ("ifeq", "@npc"),
        ("jump", "@to318"),
        ("@to318_pop",), ("pop",), ("jump", "@to318"),
        ("@npc_pop",), ("pop",),
        ("@npc",),
        ("jump", "@j236"),
        ("@j236",),
        ("@to318",),
        ("jump", "@orig"),
        ("@orig",),
    ])
    # Patch the two placeholder jumps (last 8 bytes): jump@(-8) -> orig 236 (delta = 236-97+4 = 143), jump@(-4) -> orig 318 (delta = 318-97 = 221)
    deal_b = bytearray(deal_pre)
    assert deal_b[-8] == abcfile.OPCODE["jump"] and deal_b[-4] == abcfile.OPCODE["jump"]
    deal_b[-7:-4] = (236 - 97 + 4).to_bytes(3, "little", signed=True)
    deal_b[-3:] = (318 - 97).to_bytes(3, "little", signed=True)
    abcfile.insert_code(b_deal, 97, bytes(deal_b))
    b_deal["max_stack"] = max(b_deal["max_stack"], 5)
    errs_d = abcfile.check_body(abc, b_deal)
    if errs_d:
        raise ValueError(f"PACKETID_S2C_MAZE_Deal_Event@97 bridge failed: {errs_d[:3]}")

    init_map = traits_of("TProcessoriShenQiMiGongDiTu", kind=0)["FIsInilization"]
    guard_ret("TProcessoriShenQiMiGongDiTu", "PACKETID_S2C_MAZE_Get_Event_Info", 2,
              cond_ops=[("getlocal_0",), ("getproperty", init_map)])
    guard_ret("TProcessoriShenQiMiGongDiTu", "PACKETID_S2C_MAZE_Moved_Position", 2,
              cond_ops=[("getlocal_0",), ("getproperty", init_map)])
    init_sq = traits_of("TProcessorLostShenQi", kind=0)["FIsInilization"]
    guard_ret("TProcessorLostShenQi", "ShenQiMakeBackFunction", 2,
              cond_ops=[("getlocal_0",), ("getproperty", init_sq)])
    guard_ret("TProcessorLostShenQi", "ShenQiShenJiBackFunction", 2,
              cond_ops=[("getlocal_0",), ("getproperty", init_sq)])

    # Maze senders (strict F2P: NEVER Buy_Skip, Buy_Reset, or op 0/1)
    mz_tr = traits_of("TProcessorLostShenQiMain")
    mz_begin = find_pkt("BeginMiGongCishu")
    mz_state = find_pkt("CurGameState")
    add_chk("TProcessorLostShenQiMain", "nwMazeStart", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_0",), ("getproperty", mz_data), ("dup",), ("iffalse", "@ret4_pop"),
        ("dup",), ("getproperty", mz_begin), ("pushbyte", 1), ("ifge", "@ret3_pop"),
        ("getproperty", mz_state), ("pushbyte", 0), ("ifne", "@ret3"),
        ("getlocal_0",), ("callpropvoid", mz_tr["PACKETID_C2S_MAZE_Start_Game"], 0),
        ("pushbyte", 0), ("returnvalue",),
        ("@ret3_pop",), ("pop",),
        ("@ret3",), ("pushbyte", 3), ("returnvalue",),
        ("@ret4_pop",), ("pop",), ("pushbyte", 4), ("returnvalue",),
    ], like="PACKETID_C2S_MAZE_Start_Game", max_stack=4)
    add_chk("TProcessorLostShenQiMain", "nwMazeMove", [i_t, i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 0), ("iflt", "@bad"),
        ("getlocal_1",), ("pushbyte", 11), ("ifgt", "@bad"),
        ("getlocal_2",), ("pushbyte", 0), ("iflt", "@bad"),
        ("getlocal_2",), ("pushbyte", 11), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("getlocal_2",),
        ("callpropvoid", mz_tr["PACKETID_C2S_MAZE_Move_Position"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PACKETID_C2S_MAZE_Move_Position", max_stack=4)
    add_chk("TProcessorLostShenQiMain", "nwMazeDeal", [u_t], [
        ("getlocal_0",), ("pushscope",),
        # HARD F2P GUARD: ONLY op==2 (Play/Accept) or op==100 (Lose confirm); NEVER 0 (Skip) or 1 (Change)!
        ("getlocal_1",), ("pushbyte", 2), ("ifeq", "@ok"),
        ("getlocal_1",), ("pushbyte", 100), ("ifeq", "@ok"),
        ("pushbyte", 2), ("returnvalue",),
        ("@ok",),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", mz_tr["BackFunction"], 1),
        ("pushbyte", 0), ("returnvalue",),
    ], like="BackFunction", max_stack=3)
    add_chk("TProcessorLostShenQiMain", "nwMazeAnswer", [u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushbyte", 3), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", mz_tr["BackFunctionNiMei"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="BackFunctionNiMei", max_stack=3)
    for nm, pkt_n in (("nwMazeForge", "PACKETID_C2S_MAZE_Forge_Sacre"),
                      ("nwMazeLevelUp", "PACKETID_C2S_MAZE_Sacre_Level_Up")):
        pkt = find_pkt(pkt_n)
        add_chk("TProcessorLostShenQiMain", nm, [u_t, u_t, u_t], [
            ("getlocal_0",), ("pushscope",),
            ("getlex", snet), ("getlex", cn), ("getproperty", pkt),
            ("callproperty", acq, 1), ("dup",), ("setlocal", 4),
            ("getproperty", dat), ("dup",), ("dup",),
            ("getlocal_1",), ("callpropvoid", wu, 1),
            ("getlocal_2",), ("callpropvoid", wu, 1),
            ("getlocal_3",), ("callpropvoid", wu, 1),
            ("getlex", snet), ("getproperty", tx), ("getlocal", 4), ("callpropvoid", send, 1),
            ("pushbyte", 0), ("returnvalue",),
        ], like="PACKETID_C2S_MAZE_Get_Info", max_stack=6, locals_n=5)

    # 4. Ultimate Challenge (TProcessorChallenge): guard LoadInfoRet @43..49 (no Yggdrasil ejection!) & UpdateUI @2 + nwChallengeFight(2) + nwChallengeDaily(4)
    vis_ch = _op_arg(abc, "TProcessorChallenge", "ProcessorOnLoadInfoRet", "getproperty", "visible")
    guard_skip("TProcessorChallenge", "ProcessorOnLoadInfoRet", 43, 49,
               cond_ops=[("getlocal_0",), ("getproperty", vis_ch)])
    b_ch = find_body("TProcessorChallenge", "UpdateUI")
    g_ch, _l = abcfile.assemble([
        ("getlex", loaded), ("iffalse", "@ret"),
        ("getlocal_0",), ("getproperty", vis_ch), ("iftrue", "@ok"),
        ("@ret",), ("returnvoid",), ("@ok",),
    ])
    abcfile.insert_code(b_ch, 2, g_ch)
    b_ch["max_stack"] = max(b_ch["max_stack"], 3)
    if abcfile.check_body(abc, b_ch):
        raise ValueError(f"TProcessorChallenge.UpdateUI@2 failed: {abcfile.check_body(abc, b_ch)[:3]}")
    ch_tr = traits_of("TProcessorChallenge")
    vec_mn = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnChooseCard", "getlex", "Vector")
    int_mn = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnChooseCard", "getlex", "int")
    push_mn = _op_arg(abc, "TProcessorGuaGuaLe", "ProcessorOnChooseCard", "callpropvoid", "push")
    add_chk("TProcessorChallenge", "nwChallengeFight", [], [
        ("getlocal_0",), ("pushscope",),
        # HARDCODED reqType=2 (REQ_TYPE_FIGHT); NEVER 1 (BUY_FIGHT_COUNT)!
        ("getlocal_0",), ("pushbyte", 2), ("pushnull",), ("pushstring", abc.string("")),
        ("callpropvoid", ch_tr["PerformPacket_CS_AllReq"], 3),
        ("pushbyte", 0), ("returnvalue",),
    ], like="PerformPacket_CS_LoadInfoReq", max_stack=5)
    add_chk("TProcessorChallenge", "nwChallengeDaily", [i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(40000001)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(40000020)), ("ifgt", "@bad"),
        ("getlex", vec_mn), ("getlex", int_mn), ("applytype", 1), ("construct", 0),
        ("dup",), ("setlocal_2",),
        ("getlocal_1",), ("callpropvoid", push_mn, 1),
        # HARDCODED reqType=4 (REQ_TYPE_GER_DAILY_REWARD)!
        ("getlocal_0",), ("pushbyte", 4), ("getlocal_2",), ("pushstring", abc.string("")),
        ("callpropvoid", ch_tr["PerformPacket_CS_AllReq"], 3),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_LoadInfoReq", max_stack=5, locals_n=3)

    # 5. Global Arena Streak (TProcessorWorldMatchStreak): guard @137..212 + nwStreakClaim(id) hardcoding param2=1 (NORMAL)
    wms_list = traits_of("TProcessorWorldMatchStreak", kind=0)["FUIListGifts"]
    guard_skip("TProcessorWorldMatchStreak", "PerformPacket_SC_WorldMatchStreak_Reward", 137, 212,
               cond_ops=[("getlocal_0",), ("getproperty", wms_list)])
    wms_tr = traits_of("TProcessorWorldMatchStreak")
    add_chk("TProcessorWorldMatchStreak", "nwStreakClaim", [i_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushbyte", 1), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(999999)), ("ifgt", "@bad"),
        # HARDCODED param2=1 (GIFTS_NORMAL); NEVER 2 (GIFTS_TOPUP)!
        ("getlocal_0",), ("getlocal_1",), ("pushbyte", 1),
        ("callpropvoid", wms_tr["PerformPacket_CS_WorldMatchStreak_Reward"], 2),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="PerformPacket_CS_WorldMatchStreak_Info", max_stack=4)

    # 6. Awaken Auto-Decompose (TProcessorWindowManAwaken): guard @115 + nwAwakenAutoDecompose() hardcoding u32(1) Basic/Green
    guard_ret("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Auto_Fenjie", 115)
    add_chk("TProcessorWindowManAwaken", "nwAwakenAutoDecompose", [], [
        ("getlocal_0",), ("pushscope",),
        ("getlex", snet), ("getlex", cn), ("getproperty", find_pkt("PACKETID_C2S_Awaken_Auto_Fenjie")),
        ("callproperty", acq, 1), ("dup",), ("setlocal_1",),
        ("getproperty", dat), ("pushbyte", 1), ("callpropvoid", wu, 1),  # HARDCODED 1 (Green/Basic or below ONLY!)
        ("getlex", snet), ("getproperty", tx), ("getlocal_1",), ("callpropvoid", send, 1),
        ("pushbyte", 0), ("returnvalue",),
    ], like="PACKETID_C2S_Awaken_Get_Bag_Info", max_stack=4, locals_n=2)

    # 7. Undertown First-Kill Ranking Award (TProcessorUndertown): guard @2 + nwDungeonRankList + nwDungeonRankAward
    guard_ret("TProcessorUndertown", "PACKETID_S2C_Dungeons_Get_RankingList", 2)
    u32_sender("TProcessorUndertown", "nwDungeonRankList", "PACKETID_C2S_Dungeons_Get_RankingList", 10100001, 10100100, "ResourcesPerform_UIRequest")
    ut_tr = traits_of("TProcessorUndertown")
    add_chk("TProcessorUndertown", "nwDungeonRankAward", [u_t], [
        ("getlocal_0",), ("pushscope",),
        ("getlocal_1",), ("pushint", abc.int_const(10100001)), ("iflt", "@bad"),
        ("getlocal_1",), ("pushint", abc.int_const(10100100)), ("ifgt", "@bad"),
        ("getlocal_0",), ("getlocal_1",), ("callpropvoid", ut_tr["GetRewardFunction"], 1),
        ("pushbyte", 0), ("returnvalue",),
        ("@bad",), ("pushbyte", 2), ("returnvalue",),
    ], like="GetRewardFunction", max_stack=4)

    # 8. S.Wpn Enhance Fragment Combine (TProcessorTalisman): guard @70 + nwSWpnCombine(count 1..99)
    guard_ret("TProcessorTalisman", "PacketPerform_SC_TalismanCombinResponse", 70)
    u32_sender("TProcessorTalisman", "nwSWpnCombine", "PACKETID_CS_TalismanCombinRequest", 1, 99, "PacketPerform_SC_TalismanCombinResponse")

    # 9. Lost Tower direct challenge (TProcessorTower): guard PlayTextEffect @2 + nwTowerChallenge(idx 1..9, unlocks 1RI Land of Hermits)
    guard_ret("TProcessorTower", "PlayTextEffect", 2)
    u32_sender("TProcessorTower", "nwTowerChallenge", "PACKETID_CS_Tower_Challenge_Req", 1, 9, "PacketPerform_CS_LoadInfo_Req")


def _add_nw_wave_x_rings(abc):
    """Wave X.2: fix three verified SWF client false-ring bugs (never hides real F2P rewards):
    1. Dungeon (act=40): TUndertownLogicData.CheckLimitTimes() ignores Floor 10 (10100010) unlock
       for Practice Platforms, keeping Dungeon + Functions lit forever while best_floor < 10.
    2. Jinchuriki (act=36): TProcessorWindowManAwaken.PACKETID_S2C_Awaken_Search_Idolum_Info calls
       ProcessorOnCheckIconStatus(2, 36, AwakenDate.CheckStatus()) BEFORE C2S_Awaken_Get_Idolum_Info
       refreshes FNextTimesVec, and S2C_Awaken_Get_Idolum_Info never re-checks the ring. Re-check
       right after Unstreamize in S2C_Awaken_Get_Idolum_Info (before the UI guard_ret).
    3. Five Kages (ev=77): TProcessorActivityManager.PerformPacket_SC_ChangeStatusRet forces
       ProcessorCheckEffect(77, true) unconditionally at login and TProcessorWanSheng2 never clears
       it (TWanSheng2.CheckStatus() always returns false). For id==77, light ONLY when Energy Scrolls
       (14126444) > 0 in bag (fivekages.py independently watches bag + LoadInfoRet)."""

    def _slot(cls_n, sname):
        c = next(it for it in abc.instances if abc.mn(it["name"]).endswith("::" + cls_n))
        return next(t["name"] for t in c["traits"] if abc.short(t["name"]) == sname)

    # 1. TUndertownLogicData.CheckLimitTimes: require FHistoricHighsCustomsData.Identifier >= 10100010
    b_ut = abc.body_of[abc.find_method("TUndertownLogicData", "CheckLimitTimes")]
    hist_mn = _slot("TUndertownLogicData", "FHistoricHighsCustomsData")
    ident_mn = abc.qname("", "Identifier")
    c_ut, _ = abcfile.assemble([
        ("getlocal_0",), ("getproperty", hist_mn), ("dup",), ("iffalse", "@no_hist"),
        ("getproperty", ident_mn), ("pushint", abc.int_const(10100010)), ("ifge", "@ok"),
        ("pushfalse",), ("returnvalue",),
        ("@no_hist",), ("pop",), ("pushfalse",), ("returnvalue",),
        ("@ok",),
    ])
    abcfile.insert_code(b_ut, 2, c_ut)
    b_ut["max_stack"] = max(b_ut["max_stack"], 2)
    errs = abcfile.check_body(abc, b_ut)
    if errs:
        raise ValueError(f"TUndertownLogicData.CheckLimitTimes ring fix failed: {errs[:3]}")

    # 2. TProcessorWindowManAwaken.PACKETID_S2C_Awaken_Get_Idolum_Info: refresh act=36 ring after Unstreamize
    b_aw = abc.body_of[abc.find_method("TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Get_Idolum_Info")]
    aw_ins = list(abcfile.decode(b_aw["code"]))
    unstr_nxt = next(
        nxt for _off, _op, name, args, nxt in aw_ins
        if name == "callpropvoid" and abc.short(args[0]) == "Unstreamize"
    )
    chk_icon = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                       "findpropstrict", "ProcessorOnCheckIconStatus")
    cs_mn = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                    "getlex", "CONST_SHORTCUTS")
    pos_act = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                      "getproperty", "POSITION_Activity")
    typ_aw = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                     "getproperty", "TYPE_Activity_Awaken")
    slog_mn = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                      "getlex", "SLogicsCore")
    awd_mn = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                     "getproperty", "AwakenDate")
    chks_mn = _op_arg(abc, "TProcessorWindowManAwaken", "PACKETID_S2C_Awaken_Search_Idolum_Info",
                      "callproperty", "CheckStatus")
    c_aw, lab_aw = abcfile.assemble([
        ("@try",),
        ("findpropstrict", chk_icon),
        ("getlex", cs_mn), ("getproperty", pos_act),
        ("getlex", cs_mn), ("getproperty", typ_aw),
        ("getlex", slog_mn), ("getproperty", awd_mn), ("callproperty", chks_mn, 0),
        ("callpropvoid", chk_icon, 3),
        ("@tryend",),
        ("jump", "@end"),
        ("@catch",), ("pop",), ("getlocal_0",), ("pushscope",),
        ("@end",),
    ])
    abcfile.insert_code(b_aw, unstr_nxt, c_aw,
                        exceptions=[[lab_aw["@try"], lab_aw["@tryend"], lab_aw["@catch"], 0, 0]])
    b_aw["max_stack"] = max(b_aw["max_stack"], 5)
    errs = abcfile.check_body(abc, b_aw)
    if errs:
        raise ValueError(f"TProcessorWindowManAwaken.Get_Idolum_Info ring fix failed: {errs[:3]}")

    # 3. TProcessorActivityManager.PerformPacket_SC_ChangeStatusRet: gate id==77 (Five Kages) on Energy Scroll (14126444) > 0
    b_am = abc.body_of[abc.find_method("TProcessorActivityManager", "PerformPacket_SC_ChangeStatusRet")]
    am_ins = list(abcfile.decode(b_am["code"]))
    pce_idx = next(
        i for i, (_off, _op, name, args, _nxt) in enumerate(am_ins)
        if name == "callpropvoid" and abc.short(args[0]) == "ProcessorCheckEffect"
    )
    if not (am_ins[pce_idx - 3][2] == "getlocal_0" and am_ins[pce_idx - 1][2] == "pushtrue"):
        raise ValueError(f"unexpected PerformPacket_SC_ChangeStatusRet layout around {pce_idx}")
    start_am = am_ins[pce_idx - 3][0]
    end_am = am_ins[pce_idx][4]
    pce_mn = am_ins[pce_idx][3][0]
    slog2 = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getlex", "SLogicsCore")
    char_mn = _op_arg(abc, "TProcessorSmithy", "CheckEquipOnFieldHero", "getproperty", "Character")
    appl_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "getproperty", "Appliances")
    cnt_mn = _op_arg(abc, "TProcessorEmblem", "getInventoryById", "callproperty", "GetAllCountByTempletID")
    body_77, lab_am = abcfile.assemble([
        ("@try",),
        ("getlocal_0",), ("getlocal", 4),
        ("getlex", slog2), ("getproperty", char_mn), ("dup",), ("iffalse", "@no_ch"),
        ("getproperty", appl_mn), ("dup",), ("iffalse", "@no_ch"),
        ("pushint", abc.int_const(14126444)), ("callproperty", cnt_mn, 1),
        ("pushbyte", 0), ("greaterthan",), ("jump", "@do_call"),
        ("@no_ch",), ("pop",), ("pushfalse",),
        ("@do_call",),
        ("callpropvoid", pce_mn, 2),
        ("@tryend",),
        ("jump", "@skip_orig"),
        ("@catch",), ("pop",), ("getlocal_0",), ("pushscope",),
        ("@skip_orig",),
    ])
    skip_jmp = abcfile.encode(abcfile.OPCODE["jump"], [end_am - start_am])
    chk_77 = (abcfile.encode(abcfile.OPCODE["getlocal"], [4])
              + abcfile.encode(abcfile.OPCODE["pushbyte"], [77])
              + abcfile.encode(abcfile.OPCODE["ifne"], [len(body_77) + len(skip_jmp)]))
    c_am = chk_77 + body_77 + skip_jmp
    off0 = len(chk_77)
    abcfile.insert_code(
        b_am, start_am, c_am,
        exceptions=[[off0 + lab_am["@try"], off0 + lab_am["@tryend"], off0 + lab_am["@catch"], 0, 0]],
    )
    b_am["max_stack"] = max(b_am["max_stack"], 6)
    errs = abcfile.check_body(abc, b_am)
    if errs:
        raise ValueError(f"TProcessorActivityManager.ChangeStatusRet ring fix failed: {errs[:3]}")


NEW_METHODS = [_add_nw_disp, _add_nw_fps, _add_nw_hold, _add_nw_unload_all, _add_nw_mail_receive, _add_nw_mail_read, _add_nw_orange, _add_nw_kage, _add_nw_res, _add_nw_mem, _add_nw_star, _add_nw_fortify, _add_nw_enter_stage, _add_nw_daily_finish, _add_nw_daily_accept, _add_nw_swpn_enhance, _add_nw_bag,
               _add_nw_smithy, _add_nw_use, _add_nw_ramen, _add_nw_worldmatch_buy, _add_nw_kingwar_buy, _add_nw_enchant,
               _add_nw_friend_add, _add_nw_friend_add_by_name, _add_nw_recruit, _add_nw_shops, _add_nw_awaken, _add_nw_enlist, _add_nw_vault_take, _add_nw_org_upgrade, _add_nw_org_tech, _add_nw_guild_fruit_pick, _add_nw_pet_train_soul, _add_nw_awaken_equip, _add_nw_jade,
               _add_nw_beast_take, _add_nw_beast_claim, _add_nw_beast_wash, _add_nw_tavern_recruit, _add_nw_ninja_bond, _add_nw_reincarnate, _add_nw_medal, _add_nw_emblem, _add_nw_daily_retrieve, _add_nw_protagonist, _add_nw_wing, _add_nw_illustrated,
               _add_nw_org_tree, _add_nw_awaken_direct, _add_nw_potency, _add_nw_ninja_talent, _add_nw_beast_devour, _add_nw_tavern_mora,
               _add_nw_beast_raise, _add_nw_eight_gates, _add_nw_sign_exchange, _add_nw_accessory, _add_nw_shop_null_guards,
               _add_nw_daily_m, _add_nw_claims_m, _add_nw_friends_m, _add_nw_org_donate_m, _add_nw_hokage_m,
               _add_nw_transform_m, _add_nw_ninjastars_m, _add_nw_bagclock_m, _add_nw_masterslave_m, _add_nw_ramen_m, _add_nw_discord_cdk_m,
               _add_nw_activity_b_m, _add_nw_lottery_m,
               _add_nw_rings_n, _add_nw_daily_n, _add_nw_pet_n, _add_nw_mystic_n, _add_nw_lab_n, _add_nw_treasure_n,
               _add_nw_wave_p, _add_nw_capsule_reset_q, _add_nw_wave_t, _add_nw_wave_t3, _add_nw_wave_u1, _add_nw_wave_v2,
               _add_nw_wave_x_rings]
# No generic sender, ever: 10-23 a forge (nwSend, any packet id and payload) was added by another
# agent, probed the server with edited packets and spent 50 gold + 5 coupons. Removed 10-25.


def _patch_senders(abc):
    ei = abc.qname("flash.external", "ExternalInterface")
    for add in NEW_METHODS:
        add(abc)
    for key, callbacks in SENDERS.items():
        # "Class" registers in its PacketRegisterRoutines (run once per game load); "Class@Method" in
        # that method instead, for a processor created on demand (an event window: its Mount)
        cls_name, _, hook = key.partition("@")
        hook = hook or "PacketRegisterRoutines"
        cls = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::" + cls_name))
        traits = {abc.short(t["name"]): t["name"] for t in abc.instances[cls]["traits"] if t["kb"] & 0x0F == 1}
        body = abc.body_of[abc.find_method(cls_name, hook)]
        ins = list(abcfile.decode(body["code"]))
        if [ins[0][2], ins[1][2]] != ["getlocal_0", "pushscope"]:
            raise ValueError(f"{cls_name}.{hook}: unexpected prologue")
        items = [("@try",), ("getlex", ei), ("getproperty", abc.qname("", "available")), ("iffalse", "@end")]
        for js, method in callbacks:
            items += [("getlex", ei), ("pushstring", abc.string(js)), ("getlocal_0",), ("getproperty", traits[method]),
                      ("callpropvoid", abc.qname("", "addCallback"), 2)]
        items += [("@tryend",), ("jump", "@end"),
                  ("@catch",), ("pop",), ("getlocal_0",), ("pushscope",),   # drop the error, put `this` back
                  ("@end",)]
        code, lab = abcfile.assemble(items)
        abcfile.insert_code(body, ins[2][0], code, exceptions=[[lab["@try"], lab["@tryend"], lab["@catch"], 0, 0]])
        body["max_stack"] = max(body["max_stack"], 4)
        errs = abcfile.check_body(abc, body)
        if errs:
            raise ValueError(f"patched {cls_name}.{hook} fails the check: {errs[:3]}")


EXTRA_PACKET_NAMES = {
    18381569: "Jade_SC_Load_User_Ret",
    18381570: "Jade_SC_Level_Up_Ret",
    18381571: "Jade_SC_Active_Ret",
}


def packet_names(data):
    """{packet id: name} from the game's CONST_NETWORK class (names without 'PACKETID_')."""
    abc = abcfile.read_swf(data)
    i = next(i for i, it in enumerate(abc.instances) if abc.mn(it["name"]).endswith("::CONST_NETWORK"))
    pool = {0x03: abc.ints, 0x04: abc.uints, 0x06: abc.doubles}
    names = {}
    for t in abc.classes[i]["traits"]:
        name = abc.short(t["name"])
        _, _, vi, vk = t["data"] if t["kb"] & 0x0F in (0, 6) else (0, 0, 0, None)
        if name.startswith("PACKETID_") and vi and vk in pool:
            # several names can share an id (X_Base = its first message); keep the specific one
            pid, name = int(pool[vk][vi]), name[len("PACKETID_"):]
            if pid not in names or names[pid].endswith(("_Base", "_End")):
                names[pid] = name
    names.update(EXTRA_PACKET_NAMES)
    return names


def packet_handlers(data):
    """{packet name: ['Class.Handler', ...]}: which game methods decode each message, read from
    every PacketRegisterRoutines (FPacketRoutines.Register(CONST_NETWORK.PACKETID_X, Handler))."""
    abc = abcfile.read_swf(data)
    owners, out = abc.owners(), {}
    for bd in abc.bodies:
        if not owners.get(bd["method"], "").endswith(".PacketRegisterRoutines"):
            continue
        cls, pid, handler = owners[bd["method"]].rsplit(".", 1)[0].split("::")[-1], None, None
        for off, op, name, args, nxt in abcfile.decode(bd["code"]):
            word = abc.short(args[0]) if args and abcfile.OPS[op][1][:1] == ("mn",) else None
            if name == "getproperty" and word.startswith("PACKETID_"):
                pid, handler = word[len("PACKETID_"):], None
            elif name == "getproperty" and pid:
                handler = word
            elif name == "callpropvoid" and word == "Register" and pid and handler:
                out.setdefault(pid, []).append(f"{cls}.{handler}")
                pid = handler = None
    return out


# ---- payload decoders, ported from the game's handlers (data/packet_handlers.json says which;
# `abcfile.py SWF dis CLASS METHOD` shows the reads). Payloads are big-endian: packet.Data is a
# fresh ByteArray whose endian the game never changes. They are padded to 4-byte words with
# bytes no handler reads, so read from the front and ignore the rest. Times are Unix seconds.
# The decoders below were checked against the live capture of 2026-10-21.
class Buf:
    def __init__(self, b):
        self.b, self.p = b, 0

    def _get(self, fmt):
        v = struct.unpack_from(">" + fmt, self.b, self.p)[0]
        self.p += struct.calcsize(fmt)
        return v

    def i8(self): return self._get("b")
    def u8(self): return self._get("B")
    def i16(self): return self._get("h")
    def u16(self): return self._get("H")
    def i32(self): return self._get("i")
    def u32(self): return self._get("I")
    def f32(self): return self._get("f")


def _task_ids(r):
    """TUnstreamizerDailyTasks.UnstreamizationTask: u16 count, a u32 task template id each."""
    return [r.u32() for _ in range(r.u16())]


def _targets(r):
    """TUnstreamizerDailyTasks.UnstreamizationTargetTask: the day's target goals."""
    return [dict(event_type=r.i8(), finished=r.i8()) for _ in range(r.u16())]


def _daily_task_info(r):
    """TProcessorDailyQuest.PerformPacket_SC_DailyTask_InfoResponse -> TUnstreamizerDailyTasks.
    current_progress is the server's count for the accepted quest (current_id); only that quest
    counts. Sent at login; later changes come as SC_DailyTask_FinishCountRet.
    Don't trust the window's "Condition x/N": TProcessorWindowTask.UpdateText clamps the shared
    CurrentProgress down to the KillTime of whichever card it draws, so after showing a 1-count
    card every card reads 1/N (10-22 13:39: "1/3" while the server had 3/3). The same clamp hides
    the free Complete button (FMC_FinishTaskBT, shown when CurrentProgress >= KillTime) behind
    Finish Now (gold) + Give Up."""
    err = r.i32()
    if err:
        return {"error": err}
    out = dict(fresh_count=r.i16(), is_double=r.i8(), point=r.i16(), is_award=r.i16(),
               current_id=r.u32(), current_progress=r.i8(), finish_count=r.i8())
    out["tasks"] = _task_ids(r)  # task template ids: daily_task(id) has name, need and points
    out["targets"] = _targets(r)
    out["icon_lit"] = bool(r.i8())
    if out["current_id"]:
        out["current"] = daily_task_text(out["current_id"], out["current_progress"])
    return out


# CS_DailyTask_TaskReq [u32 task][u8 op] -> SC_DailyTask_TaskRet echoes the op
TASK_OPS = {1: "accepted", 2: "replaced or given up", 3: "finished (the free Finish)",
            4: "finished instantly (Finish Now, gold)", 5: "one-key"}
# (TProcessorWindowTask.TaskOnClick: FMC_FinishTaskBT -> 3, FMC_FinishNowBT -> 4 after the
# CONSUME_STRING_010 gold dialog; live 10-22 14:13 the free Finish came back as op 3, gold 353 kept)


def _daily_task_ret(r):
    """TProcessorDailyQuest.PerformPacket_SC_DailyTask_TaskResponse: the accepted (or finished)
    quest and what happened to it (the request's op, TASK_OPS); op 1 shows "Daily Quest
    Accepted", 3 and 4 "Complete Daily Quest" + its reward and points; op 5 carries one more u32."""
    err = r.i32()
    if err:
        return {"error": err}
    out = dict(current_id=r.u32(), op=r.i8())
    out["what"] = TASK_OPS.get(out["op"], out["op"])
    if out["op"] == 5:
        out["value"] = r.u32()
    if out["current_id"]:
        out["task"] = daily_task_text(out["current_id"])
    return out


def _daily_task_fresh(r):
    """PerformPacket_SC_DailyTask_FreshRetResponse: a refreshed task list."""
    err = r.i32()
    if err:
        return {"error": err}
    return dict(fresh_count=r.u16(), tasks=_task_ids(r))


def _daily_task_reward(r):
    """PerformPacket_SC_DailyTask_RewardRetResponse: a points chest claimed."""
    err = r.i32()
    if err:
        return {"error": err}
    return dict(is_award=r.u16())


ERRORS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "error_codes.json")
_errors = None


def error_text(code):
    """The game's message for a server error code (TErrorCode, what EffectGenerateTextByErrorCode
    shows), e.g. 282 -> "Challenge Cooldown"; "" when unknown."""
    global _errors
    if _errors is None:
        try:
            with open(ERRORS_PATH, encoding="utf-8") as f:
                _errors = {int(k): v for k, v in json.load(f).items()}
        except OSError:
            _errors = {}
    return _errors.get(int(code), "")


def error_table(raw):
    """{code: text} for TErrorCode from the database file: records of u32 id, text, u32 type,
    starting at 0 "Success" after the u32 count."""
    import zlib
    d = zlib.decompress(raw) if raw[:1] == b"x" else raw
    i = d.find(struct.pack("<II", 0, 7) + b"Success")
    while i != -1:
        n = struct.unpack_from("<I", d, i - 4)[0]
        if 0 < n < 20000:
            p, out = i, {}
            try:
                for _ in range(n):
                    code, k = struct.unpack_from("<II", d, p)
                    out[code] = d[p + 8:p + 8 + k].decode("utf-8")
                    p += 12 + k
                return out
            except (struct.error, UnicodeDecodeError):
                pass
        i = d.find(struct.pack("<II", 0, 7) + b"Success", i + 1)
    raise ValueError("TErrorCode table not found")


DAILY_TASKS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "daily_tasks.json")
_daily_tasks = None


def daily_task(tid):
    """Game data for a daily quest template id (TDailyTask): name, need (the "/N"), points,
    event (what the server counts), reward/instant (JSON). None if unknown."""
    global _daily_tasks
    if _daily_tasks is None:
        try:
            with open(DAILY_TASKS_PATH, encoding="utf-8") as f:
                _daily_tasks = {int(k): v for k, v in json.load(f).items()}
        except OSError:
            _daily_tasks = {}
    return _daily_tasks.get(int(tid))


def daily_task_text(tid, progress=None):
    """"Boost Summoned Beast 1/3, 4 Points" (or "#id" when the table doesn't know it)."""
    t = daily_task(tid)
    if not t:
        return f"#{tid}"
    have = "" if progress is None else f"{min(progress, t['need'])}/"
    return f"{t['name']} {have}{t['need']}, {t['points']} Points"


def daily_task_table(raw):
    """{id: info} for TDailyTask from the database file (compressed or not). Records (little
    endian, after a u32 id): Type, EventType, Rewards, Smallpicture, Point, Cancel, Taskname,
    Rate, Isgoto, Instant, KillTime (the target count), Description."""
    import zlib
    d = zlib.decompress(raw) if raw[:1] == b"\x78" else raw
    first = struct.pack("<I", 16300001)               # the table's first quest ("Clear Stage")
    i = d.find(first)
    while i != -1:
        n = struct.unpack_from("<I", d, i - 4)[0]
        if 0 < n < 500:
            try:
                return _daily_task_rows(d, i, n)
            except (struct.error, UnicodeDecodeError, ValueError):
                pass
        i = d.find(first, i + 1)
    raise ValueError("TDailyTask table not found")


def _daily_task_rows(d, p, n):
    def u32():
        nonlocal p
        p += 4
        return struct.unpack_from("<I", d, p - 4)[0]

    def text():
        nonlocal p
        k = u32()
        if k > 5000:
            raise ValueError("not a string")
        p += k
        return d[p - k:p].decode("utf-8")
    out = {}
    for _ in range(n):
        tid, typ, event, reward, _pic, points, cancel, name = u32(), u32(), u32(), text(), u32(), u32(), u32(), text()
        rate, goto, instant, need, desc = u32(), u32(), text(), u32(), text()
        out[tid] = dict(name=name, need=need, points=points, event=event, rate=rate, type=typ,
                        can_cancel=bool(cancel), go=bool(goto), reward=reward, instant=instant, desc=desc)
    return out


# CONST_INVENTORY categories; 2/4/6/7 are read as equipment (CATEGORY_Equipments), the rest as appliances
CATEGORIES = {1: "normal", 2: "equipment", 3: "gem", 4: "treasure", 5: "material", 6: "accessory", 7: "medal"}


def _item(r):
    """One bag item: TUnstreamizerInventoryReference.UnstreamizationPerform_Inventory."""
    cat = r.u8()
    # TUnstreamizerInventory.UnstreamizationPerform_CommonProperties
    it = dict(category=CATEGORIES.get(cat, cat), uid=(r.u32(), r.u32()), template=r.u32(), quantity=r.u16(),
              level=r.u8(), timing_category=r.u8(), timing_state=r.u8(), timing_time=r.u32(),
              timer_end=r.u32(), obtain_type=r.u8())  # timer_end: Unix seconds, 0 = no timer
    info = items().get(it["template"])
    if info:
        it["name"] = info["name"]
    if cat in (2, 4, 6, 7):  # TUnstreamizerEquipment.UnstreamizationPerform_EquipmentProperties
        # append attributes (medals: TUnstreamizerMedalAppendAttribute, the 2nd field is the new id)
        it["attributes"] = [(r.u32(), r.u32(), r.u16()) for _ in range(r.u16())]
        it["weapon_skill"] = r.u32()
        it["gems"] = [dict(category=CATEGORIES.get(c, c), template=t) for c, t in
                      ((r.u8(), r.u32()) for _ in range(r.u16()))]
        it.update(suit=r.i32(), extra_holes=r.u8(), enchant=r.i32())
    else:  # InventoryUnstreamizerSpecialProcessing: 17 bytes the client reads and drops
        r.p += 17
    return it


def _bag(r):
    """TProcessorBackpack.PerformPacket_SC_LoadBagResult: the bag, then the temporary bag
    (TUnstreamizerCharacter.UnstreamizeInventories / UnstreamizeTemporaryInventories; the
    'classification' step in between only sorts the items into tabs and reads nothing)."""
    err = r.u8()
    if err:
        return {"error": err}
    return {"items": [_item(r) for _ in range(r.u16())], "temporary": [_item(r) for _ in range(r.u16())]}


def _arena_update(r):
    """TProcessorArena.PacketPerform_SC_Update -> TUnstreamizerArena.UnstreamizationBaseInfo
    (the challenge board's heroes and reports follow; not read)."""
    err = r.u32()
    if err:
        return {"error": err}
    out = dict(box_type=r.u8(), box_ranking=r.u16(), box_level=r.u32(), fight_times=r.u8(),
               add_times=r.u8(), cooldown_until=r.u32(), best_rank=r.u16(), rank=r.u16(), streak=r.u16())
    try:   # the board (UnstreamizeArena_FightHero): [u16 n] x (u32 id0, u32 id1, u8 country, u16 rank,
        board = []   # u32 military, u32 hero, UTF nick, u32 level = rebirth * 1000 + level)
        for _ in range(r.u16()):
            board.append(dict(id=(r.u32(), r.u32()), country=r.u8(), rank=r.u16(), military=r.u32(),
                              hero=r.u32(), name=_str(r), level=r.u32()))
        out["board"] = board
    except struct.error:
        pass
    return out


def _fight_rank(r):
    """TProcessorShinobidoPractise.PerformPacket_SC_ALLFightRankRet: the server's Battle Points
    ranking, [u32 error][i16 n] x (u32 rank, u32 family, UTF name, u32 level, u32 high, u32 low)."""
    if r.u32():
        return None
    out = []
    for _ in range(r.i16()):
        rank, family, name, level, hi, lo = r.u32(), r.u32(), _str(r), r.u32(), r.u32(), r.u32()
        out.append(dict(rank=rank, family=family, name=name, level=level, power=(hi << 32) | lo))
    return {"players": out}


def _xmas2(r):
    """TProcessorChristmas2016's Christmas Match tab (TUnstreamizerChristmas2016.UnstreamizationPerform_2,
    after the window's tab list): hearts = FreeCount (free heart opens), badges = ShopExchangePoint,
    the 40 heart cells (0 = closed), the shop (price in badges, limit = buys left), and the daily
    tasks (TUnstreamizerBaseActivityTask: id, step, reset, process, status)."""
    etype, _z = r.u32(), r.u32()
    tabs = [dict(id=r.u32(), name=_str(r), state=r.u32(), opens=r.u32(), _x=r.u32()) for _ in range(r.i16())]
    act, begin, end = r.u32(), r.u32(), r.u32()
    for _ in range(r.i16()):
        _str(r)
    total_score, badges, box_price, all_price, reset_price, free, recharge = (r.u32() for _ in range(7))

    def items():
        return [(r.u32(), r.u32(), r.u32()) for _ in range(r.u16())]
    gift = dict(price=r.u32(), count=r.u32(), items=items())
    cells = [r.u32() for _ in range(r.i16())]
    titles = [dict(price=r.u32(), status=r.i32(), id=r.u32()) for _ in range(r.i16())]
    shop = [dict(level=r.u32(), price=r.u32(), limit=r.u32(), items=items()) for _ in range(r.i16())]
    for _ in range(r.i16()):
        r.p += 20                              # the equipment on show (5 x u32)
    score, max_score = r.u32(), r.u32()
    boxes = [r.i32() for _ in range(r.i16())]
    tasks = [dict(id=r.i32(), step=r.u32(), reset=r.u32(), process=r.u32(), status=r.i32()) for _ in range(r.i16())]
    return dict(event=etype, tabs=tabs, activity=act, begin=begin, end=end, total_score=total_score,
                badges=badges, box_price=box_price, open_all_price=all_price, reset_price=reset_price,
                hearts=free, recharge=recharge, gift=gift, cells=cells, titles=titles, shop=shop,
                score=score, max_score=max_score, boxes=boxes, tasks=tasks, pet=r.u32())


def _xmas3(r):
    """The Christmas Carnival's tab 3, Christmas Tree Wish (TUnstreamizerChristmas2016.
    UnstreamizationPerform_3, after the same tab list as _xmas2): free = Count (today's free wishes;
    the window's wish click is free only while it is > 0, else a 200-gold buy), stars = Score (Wishing
    Stars), the Wish Pack, and the five ornaments (price in gold, status 1 = the one to click)."""
    etype, _z = r.u32(), r.u32()
    tabs = [dict(id=r.u32(), name=_str(r), state=r.u32(), opens=r.u32(), _x=r.u32()) for _ in range(r.i16())]
    act, begin, end = r.u32(), r.u32(), r.u32()
    for _ in range(r.i16()):
        _str(r)
    ten, free, stars, recharge, pool, pool_max = (r.u32() for _ in range(6))
    pack = dict(count=r.u32(), items=[(r.u32(), r.u32(), r.u32()) for _ in range(r.i16())])
    sweets = [dict(price=r.u32(), status=r.i32()) for _ in range(r.u16())]
    return dict(event=etype, tabs=tabs, activity=act, begin=begin, end=end, ten_price=ten, free=free,
                stars=stars, recharge=recharge, pool=pool, pool_max=pool_max, pack=pack, sweets=sweets)


def _friend_inquiry(r):
    """TProcessorFriend.PerformPacket_SC_Friend_InquiryFriendIDRet: [u32 error][u32 id0][u32 id1]."""
    err = r.u32()
    return {"error": err} if err else {"error": 0, "id": (r.u32(), r.u32())}


def server_players():
    """Names on the server's own player lists this bot has seen (the Battle Points ranking and the
    arena board): who nwFriendAddByName may look up (direct.ALLOWED)."""
    import state                                 # the stored copies outlive page reloads
    names = set()
    for p in (state.latest("SC_FightingShow_ALLFightRankRet") or {}).get("players", []):
        names.add(p["name"])
    for p in (state.latest("SC_Arena_Update") or {}).get("board", []):
        names.add(p["name"])
    return names


def _elite_record(r):
    """TProcessorCrossServerWar.PacketPerform_SC_EliteRecRet -> TUnstreamizerEliteRecord.
    challenges_left is CurFightTimes (Challenge with 0 opens the gold "+1" dialog)."""
    return dict(rank_yesterday=r.u32(), rank=r.u32(), pvp_power=r.u32(), group=r.u32(),
                points_yesterday=r.u32(), points=r.u32(), challenges_left=r.u32(), last_fight=r.u32(),
                applied=r.u32(), toasts=r.u32(), tokens=r.u32(), orange_souls=r.u32(),
                join_skip=r.u8(), buys_left=r.u32(), applied_yesterday=r.u32())


def _eight_gates(r):
    """TProcessorWindowManEightDoor.PACKETID_S2C_Eight_Inner_Gates_Mission (the gate map):
    vigor is GodStoreCount (what opening a node spends), guides_used is PiShanCount (Lee's
    Guide presses today, 20 a day), then the last opened node."""
    return dict(vigor=r.u32(), guides_used=r.u32(), guides_bought=r.u32(), last_opened=r.u32())


def _elite_chart(r):
    """TProcessorCrossServerWar.PacketPerform_SC_EliteTargetChartRet: two lists (the floors' rivals,
    then the "skip" list), each [u16 n] + TUnstreamizerCrossServerPlayer records: [u32 index]
    [utf name][utf server][u32 hero][u16 n][n x u32 heroes][u32 level (1048 = 1 RI Lv.48)]
    [u32 quality][u32 power hi][u32 power lo][u32 pet][u32 points][u8 defeated]."""
    def rec():
        o = dict(index=r.u32(), name=_str(r), server=_str(r))
        r.u32()
        for _ in range(r.u16()):
            r.u32()
        lv = r.u32()
        r.u32()
        o.update(level=lv % 1000, ri=lv // 1000, power=(r.u32() << 32) | r.u32(), pet=r.u32(),
                 points=r.u32(), ko=bool(r.u8()))
        return o
    rivals = [rec() for _ in range(r.u16())]
    return dict(rivals=rivals, skip=[rec() for _ in range(r.u16())])


def _fate_roulette(r):
    """TProcessorActivityManager.PerformPacket_SC_LoadInfoRet (activity id) ->
    TProcessorFateRoulette.ProcessorOnLoadInfoRet (error) -> TUnstreamizerFateRoulette:
    chances is FreeCount ("Remaining chances"), lucky_stars is GameValue (the window's
    TF_GameValue); trailing balls/rewards/boxes/shop/titles/gifts/quests decoded EOF-safely."""
    out = dict(activity=r.i32())
    err = r.i32()
    if err:
        out["error"] = err
        return out
    out.update(begin=r.u32(), end=r.u32())
    out["desc"] = [_str(r) for _ in range(r.i16())]
    out.update(score=r.u32(), shop_points=r.u32(), lucky_stars=r.i32(), chances=r.u32(),
               score_price=r.u32(), auto_price=r.u32(), status=r.i32(), gold_spent=r.u32(),
               reward_index=r.u32())
    try:
        out["balls"] = [r.i32() for _ in range(r.i16())]
        out["game_rewards"] = [dict(score=r.u32(), count=r.u32()) for _ in range(r.i16())]
        out["boxes"] = [dict(status=r.i32(), price=r.u32(),
                             items=[dict(type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.u16())])
                        for _ in range(r.i16())]
        out["shop"] = [dict(limit=r.u32(), price=r.u32(), hot=r.u32(),
                            items=[dict(type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.u16())])
                       for _ in range(r.i16())]
        out["show_items"] = [dict(new_type=r.u32(), new_id=r.u32(), type=r.u32(), id=r.u32(), qty=r.u32())
                             for _ in range(r.i16())]
        out["titles"] = [r.u32() for _ in range(r.i16())]
        out["gifts"] = [dict(status=r.i32(), price=r.u32(),
                             items=[dict(type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.i16())])
                        for _ in range(r.i16())]
        out["task_score"] = r.u32()
        out["task_max"] = r.u32()
        out["task_boxes"] = [r.i32() for _ in range(r.i16())]
        out["quests"] = [dict(id=r.i32(), step=r.u32(), reset=r.u32(), process=r.u32(), status=r.i32())
                         for _ in range(r.i16())]
    except (struct.error, IndexError):
        pass
    return out


def _capsule_toys(r):
    """TUnstreamizerCapsuleToys.UnstreamizationPerform (egg_smash, event 59)."""
    out, ok = _event_head(r)
    if not ok:
        return out
    out["desc"] = [_str(r) for _ in range(r.i16())]
    out.update(shop_points=r.u32(), total_gold=r.u32(), fresh_time=r.u32(), fresh_cost=r.u32(),
               play_price=r.u32(), auto_price=r.u32(), free=r.u32())
    out["all_items"] = [dict(new_type=r.u32(), type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.i16())]
    out["sale_items"] = [dict(type=r.u32(), status=r.i32()) for _ in range(r.i16())]
    out["eggs"] = [r.i32() for _ in range(r.i16())]
    out["consume_gifts"] = [dict(price=r.i32(), status=r.i32(),
                                 items=[dict(type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.u16())])
                            for _ in range(r.i16())]
    out["shop"] = [dict(limit=r.u32(), price=r.u32(), hot=r.u32(),
                        items=[dict(type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.u16())])
                   for _ in range(r.i16())]
    out["show_items"] = [dict(new_type=r.u32(), new_id=r.u32(), type=r.u32(), id=r.u32(), qty=r.u32())
                         for _ in range(r.i16())]
    out.update(badge_count=r.u32(), badge_cost=r.u32(), shear_index=r.i32(), last_shear=r.u32(), cur_sock=r.u32())
    out["bars"] = [dict(price=r.u32(), count=r.u32()) for _ in range(r.i16())]
    out["socks"] = [r.u32() for _ in range(r.i16())]
    return out


def _potency_cap(level):
    if level >= 3001:
        return 200 + min(level - 3000, 50)
    if level >= 2001:
        return 150 + min(level - 2000, 50)
    if level >= 1001:
        return 100 + min(level - 1000, 50)
    return min(level, 100)


def char_name():
    return (latest("SC_Account_CharInfoNtf") or {}).get("name")


def _ninja_relation_info(r):
    heroes = [r.u32() for _ in range(r.u16())]
    groups = [dict(team_id=r.u32(), exp=r.u32(), level=r.u32()) for _ in range(r.u16())]
    return dict(heroes=heroes, groups=groups)


def _ninja_relation_add_exp(r):
    err = r.u32()
    return _error_or(err) if err else dict(error=0, team_id=r.u32(), exp=r.u32(), level=r.u32())


def _tavern_recruit(r):
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(error=0, hero=r.u32(), potential_lv=r.u32(), potential_exp=r.u32(),
                level=r.u32(), exp_hi=r.u32(), exp_lo=r.u32())


def _reincarnation_ret(r):
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(error=0, old_hero=r.u32(), new_hero=r.u32(), machamp=r.u32(),
                level=r.u32(), exp_hi=r.u32(), exp_lo=r.u32())


def _rune_refined_ret(r):
    err = r.i32()
    return _error_or(err) if err else dict(error=0, op=r.u32(), slot=r.u32(), attr_id=r.u32())


def _spirit_beasts(r):
    """TPressorWindowTongLing.Animal_Back (Spiritual Beast): every beast, then the raise slots
    open. A beast being raised has raise_slot > 0 and raise_until (Unix seconds) when it's done;
    raise_mode is the Raise Mode picked (Common / Advanced / Epic Training)."""
    beasts = []
    for _ in range(r.u16()):
        b = dict(uid=(r.u32(), r.u32()), template=r.u32(), position=r.u32(), status=r.u32(),
                 level=r.u32(), exp=r.u32(), raise_slot=r.u32(), raise_mode=r.u32(),
                 raise_type=r.u32(), raise_until=r.u32())
        b["wash"] = [(r.u32(), r.u32()) for _ in range(r.u16())]
        b["washing"] = [(r.u32(), r.u32()) for _ in range(r.u16())]
        beasts.append(b)
    return dict(beasts=beasts, open_slots=r.u32())


def _error_or(code, **ok):
    """{"error": code, "error_text": ...} for a failed reply, else `ok`."""
    return dict(error=code, error_text=error_text(code)) if code else ok


# TLeadLevelGifts (the town's "Main Level" window): row id -> character level of its chest
# (1001 = "1 RI Lv.1"). Free chest = Gifts; "Claim" = Topupgifts, needs Topupnum gold recharged.
LEAD_LEVEL_GIFTS = dict(zip(
    [11000001, 11000002, 11000003, 11000004, 11000005, 11000006] + list(range(21000001, 21000008))
    + list(range(31000001, 31000009)) + list(range(41000001, 41000011)),
    [20, 40, 60, 80, 90, 100, 105, 110, 120, 1001, 1005, 1010, 1015, 1020, 1025, 1030, 1035, 1040,
     1045, 1050, 2001, 2005, 2010, 2015, 2020, 2025, 2030, 2035, 2040, 2045, 2050]))


def _lead_level_gifts(r):
    """TProcessorLeadLevelGifts.PerformPacket_SC_LeadLevelGifts_Info -> TUnstreamizerLeadLevelGifts
    (sent when the Main Level window opens): [i16 n] x [u32 id][u32 stage][i32 reward][i32 top].
    reward is the free chest: -1 level not reached, 0 claimable (the chest glows), 1 claimed
    (TUILeadLevelGifts.SetDate shows "MC_Got"). top is the recharge tier (-1 = not eligible)."""
    rows = [dict(id=r.u32(), stage=r.u32(), reward=r.i32(), top=r.i32()) for _ in range(r.i16())]
    for x in rows:
        x["level"] = LEAD_LEVEL_GIFTS.get(x["id"])
    nxt = [x["level"] for x in rows if x["reward"] == -1 and x["level"]]
    return dict(rows=rows, claimable=[x["level"] for x in rows if x["reward"] == 0],
                next_level=min(nxt) if nxt else None)


def _smithy_strengthen(r):
    """TProcessorSmithy.PerformPacket_SC_Strengthen (one Fortify press): [u32 result], then on 0
    the piece's new fortify level (u16) and the fortify cooldown left (u32 seconds; each press
    adds ~118 s). The level can't pass the character's level (STRING_SMITHY's "cannot surpass
    character level", seen live 10-22: a piece stopped at 95 with Pajeet at Lv95)."""
    err = r.u32()
    return _error_or(err) if err else dict(level=r.u16(), cooldown=r.u32())


def _pet_info(r):
    """TProcessorPet.PerformPacket_SC_PetInfoResponse -> TUnstreamizerPet (the Summoned Beast,
    sent at login): [u32 error], soul id and EXP (TPetMonsterExp), the beast's EXP toward its next
    star (TBasePet.NeedExp) and attributes, then its TBasePet id (the client skips it)."""
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(soul=r.u32(), exp=r.u32(), soul_exp=r.u32(), power=r.u32(), agile=r.u32(),
                intelligence=r.u32(), life=r.u32(), beast=r.u32())


# Chakra Practice (TProcessorBigDipper, TServenStar): the 7 stars. Their level cap is the current
# S.Ability point's (data/sability_points.json chakra_cap); 3 free practices a day (60103002).
CHAKRA_STARS = {19110000: "Wind", 19120000: "Wood", 19130000: "Earth", 19140000: "Water",
                19150000: "Metal", 19160000: "Lightning", 19170000: "Fire"}


def _chakra_stars(r):
    """SC_BigDipper_StartsInfoRet (login, and when the window opens) -> TUnstreamizerStarsInfor:
    [i8 free practices used today][i16 n] x [u32 star][u32 exp][u32 level], then [u32 plays]."""
    used = r.i8()
    stars = {CHAKRA_STARS.get(s, s): dict(exp=e, level=lv)
             for s, e, lv in ((r.u32(), r.u32(), r.u32()) for _ in range(r.i16()))}
    return dict(free_used=used, free_left=max(0, 3 - used), stars=stars, plays=r.u32())


def _chakra_practice(r):
    """SC_BigDipper_UpgradeStartsInfoRet (one Go) -> TUnstreamizerUpgradeInfor: [i8 result
    1 no match / 2 two / 3 three / 50 the x50][u32 silver cost, 0 = a free one][i8 free used]
    [i16 n] x [u32 star][u32 exp gained][u32 exp now][u32 level now]."""
    out = dict(result=r.i8(), silver=r.u32(), free_used=r.i8())
    out["stars"] = {CHAKRA_STARS.get(s, s): dict(gained=g, exp=e, level=lv)
                    for s, g, e, lv in ((r.u32(), r.u32(), r.u32(), r.u32()) for _ in range(r.i16()))}
    return out


def _stage_autoplay(r):
    """SC_LOBBY_WorldMap_AutoBattleInfo (story-stage auto-play; TUnstreamizerAutoBattleInfo):
    [i32 seconds left][i8 world level][i16 runs reported], then per run the wave rewards, the
    end reward and an extra item (TTurnResult; not read here). Sent when auto-play starts and
    again after a reload while it runs (TProcessorWorldMap caches it). Each run is 180 s."""
    return dict(seconds_left=r.i32(), world_level=bool(r.i8()), runs=r.i16())


def _task_event(r):
    """SC_ActivityA_LoadInfoRet (a server-defined task event, sent when its window opens):
    TProcessorActivityManager [i32 activity][i32 error], then TUnstreamizerActivityA: [u32 begin]
    [u32 end][str name][str tab name][str description][u32 return type (gold or coupons)]
    [u32 big reward item][i32 status][u16 n] x ([i32 status][str desc1][str desc2]
    [u32 reward type][u32 reward code][u32 quantity]). The task texts come from the server, so
    this is where an event like "consume N Vitality" would show its thresholds."""
    out = dict(activity=r.i32())
    err = r.i32()
    if err:
        out["error"] = err
        return out
    out.update(begin=r.u32(), end=r.u32(), name=_str(r), tab=_str(r), desc=_str(r),
               return_type=r.u32(), big_reward=r.u32(), status=r.i32())
    out["tasks"] = [dict(status=r.i32(), desc1=_str(r), desc2=_str(r), reward_type=r.u32(),
                         reward_code=r.u32(), quantity=r.u32()) for _ in range(r.u16())]
    return out


def _kaguya_info(r):
    """SC_Dark_Bright_Get_Info (Ohtsutsuki Kaguya Power, the gold-bought privilege subscription;
    TProcessorOhtsutsukiKaguya): [u32 error][u32 daily pack claimable][u32 level total EXP]
    [u32 end time][u32 EXP][u32 level][u32 open state: 0 never activated (the window then shows
    the Free Trial frame, CS_Dark_Bright_Get_Free), 1 active, 2 expired]; more follows (not read)."""
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(daily_pack=bool(r.u32()), level_exp=r.u32(), end_time=r.u32(), exp=r.u32(),
                level=r.u32(), state=r.u32())


def _svip_info(r):
    """SC_ConsumeVip_InfoRet (SVIP, from gold spent; TUnstreamizerConsumeVip): [u32 gold spent]
    [u32 daily award flag][i16 n] x [u32 daily buys][u32 level][i16 n] x [u32 pack flag][u32 level].
    10-22: gold_spent 1626, daily_award 0, buys 0 and pack flag 1 for all 20 levels."""
    out = dict(gold_spent=r.u32(), daily_award=r.u32())
    out["daily_buys"] = {lv: v for v, lv in ((r.u32(), r.u32()) for _ in range(r.i16()))}
    out["packs"] = {lv: v for v, lv in ((r.u32(), r.u32()) for _ in range(r.i16()))}
    return out


def _potency_ret(r):
    """SC_NinJaPractice_ExpRet_Ret (TProcessorNinJaPractice.PerformPacket_SC_JinJaPractice_GetRewardOk),
    the answer to a pill use (CS_NinJaPractice_AddExp_Rep [u32 hero][u16 n] x [u32 x2 pill stack uid]
    [u32 count], up to 6 stacks): [u32 error], then the hero, its new potency level and the EXP
    inside that level."""
    err = r.u32()
    return _error_or(err) if err else dict(hero=r.u32(), potency=r.u32(), exp=r.u32())


def _sability_point(r):
    """SC_GeneralStar_PointRet (CS_GeneralStar_PointReq, no payload, lights the next point):
    [u32 error] (105 = not enough S.Ability), then the new star_map (TStarPoint id)."""
    err = r.u32()
    return _error_or(err) if err else dict(star_map=r.u32())


# TProcessorAccount.ConstructCharBaseInfos: SC_Account_CharBaseInfoUpdate type ids (BASEINFOINDEX_*)
BASE_INFO = {0: "silver", 1: "coupons", 2: "military_orders", 3: "gold", 4: "soul", 5: "prestige",
             6: "strengthen_cd", 7: "blue_soul", 8: "purple_soul", 9: "gold_soul", 10: "orange_soul",
             11: "exp", 12: "exp_target", 13: "integral", 14: "vip_level", 15: "level", 16: "state",
             17: "vip_exp", 18: "family", 19: "military_orders_buff", 20: "hero_add_times"}


def _char_base_info(r):
    """TProcessorAccount.PacketPerform_SC_CharBaseInfoUpdate: changed character numbers, each
    [u8 type] + 3 u32 words (ProcessorCharBaseInfo<Type>). Silver is the first two words as a
    64-bit number; every other type keeps the first word (gold, coupons, exp, souls...; the
    client ignores "level" here). Sent whenever one changes."""
    out = {}
    for _ in range(r.u16()):
        k, w1, w2, _w3 = r.u8(), r.u32(), r.u32(), r.u32()
        out[BASE_INFO.get(k, f"type{k}")] = (w1 << 32) | w2 if k == 0 else w1
    return out


def _hero(r):
    """One hero of the login message (TUnstreamizerCharacter.UnstreamizationPerform_HeroProperties):
    [u32 id][u32 level][u64 exp][u8 profession][u8 formation position, 0 = not fielded]
    [u16 n] x skills ([u32 id][u8 mounted]), [u16 n] x 4-byte attributes (BaseAttributes),
    [u16 n] x worn items (bag item layout; EquipmentsMounted), then potential level / EXP,
    an inherited flag and the awakening level / skill."""
    h = dict(hero=r.u32(), level=r.u32(), exp=(r.u32() << 32) | r.u32(), profession=r.u8(),
             position=r.u8())
    h["skills"] = [(r.u32(), r.u8()) for _ in range(r.u16())]
    n = r.u16()                                    # (r.p += 4 * r.u16() would lose the u16)
    r.p += 4 * n
    h["items"] = [_item(r) for _ in range(r.u16())]
    h.update(potential_level=r.u32(), potential_exp=r.u32(), inherited=r.i8(), awake_level=r.u32(),
             awake_skill=r.u32())
    return h


def _char_info(r):
    """TProcessorAccount.PacketPerform_SC_CharInfoNtf (login): the character's basic properties
    (TUnstreamizerCharacter.UnstreamizationPerform_BasicProperties), then the heroes with their
    worn items ("hero_list", see _hero; equipment() sorts the items into slots). The first hero
    is the main one, so its level is the character's level ("hero", "level", "exp")."""
    out = dict(operator=r.u32(), server=r.u32(), user=_str(r))
    r.u32(), r.u32()                               # (character id, two halves)
    out.update(name=_str(r), country=r.u32(), rank=r.u32(), prestige=r.u32())
    out["silver"] = (r.u32() << 32) | r.u32()
    out.update(gold=r.u32(), coupons=r.u32(), military_orders=r.u32())
    r.u32(), r.u32()
    out.update(bag_capacity=r.u16(), bag_expands=r.u8(), town=r.u32(), star_map=r.u32(),
               soul=r.u32(), blue_soul=r.u32(), purple_soul=r.u32(), gold_soul=r.u32(),
               orange_soul=r.u32())
    for _ in range(6):                             # wing, jade, transform, hide wing, formation, first
        r.u32()
    [r.u32() for _ in range(r.u16())]
    heroes = r.u16()
    out["heroes"] = heroes
    start = r.p
    if heroes:
        out.update(hero=r.u32(), level=r.u32(), exp=(r.u32() << 32) | r.u32())
    r.p = start
    try:
        out["hero_list"] = [_hero(r) for _ in range(heroes)]
    except struct.error:                           # keep the basics if a hero record misreads
        pass
    return out


# Worn item slots: the item's minor type (TArticle MinorType) in its category's order
# (CONST_INVENTORY INDEXEQUIPMENTMOUNTED / INDEXTREASUREMOUNTED / INDEXACCESSORIES / INDEXMEDALS).
SLOTS = {
    "equipment": ["Weapon", "Headgear", "Clothing", "Cloak", "Shoe", "Sash"],               # minor 1-6
    "treasure": ["Force S.Wpn", "Chakra S.Wpn", "Agility S.Wpn", "Life S.Wpn"],            # 7-10
    "accessory": ["Headwear", "Jade", "Bracelet", "Glove", "Necklace", "Amulet", "Hand Chain", "Ring"],  # 11-18
    "medal": ["Vanguard Badge", "Middle Badge", "Back Badge"],                             # 19-21
}
SLOT_BASE = {"equipment": 1, "treasure": 7, "accessory": 11, "medal": 19}
_data = {}


def _data_file(name, key):
    if (name, key) not in _data:
        try:
            with open(os.path.join(os.path.dirname(ITEMS_PATH), name), encoding="utf-8") as f:
                _data[name, key] = {int(k): v for k, v in json.load(f)[key].items()}
        except (OSError, ValueError, KeyError):
            _data[name, key] = {}
    return _data[name, key]


ADVANCES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "hero_advances.json")


def _hero_list(info):
    """info["hero_list"] with every Name Hall advance confirmed after this login applied: the old
    ninja's entry becomes the new form (id, the form's level, nothing worn: its gear came off
    first). The server sends no new hero list after an advance until the next login (10-29 13:32
    Nine-Tail Naruto: the formation and the gear lists kept the old id, and bagspace was about to
    sell 7 Aromatic Mirrors as worn by nobody); modules/namehall.py writes data/hero_advances.json
    ([{"from", "to", "level", "t"}]) and entries older than the login are ignored."""
    try:
        with open(ADVANCES_PATH, encoding="utf-8") as f:
            adv = json.load(f)
    except (OSError, ValueError):
        adv = []
    out = list(info["hero_list"])
    for a in adv:
        if a.get("t", 0) > info.get("_t", 0) and any(h["hero"] == a["from"] for h in out):
            out = [dict(h, hero=a["to"], level=a["level"], items=[]) if h["hero"] == a["from"] else h for h in out]
    return out


def roster(since=None):
    """Every owned hero in the order the hero lists show them (Fortify, Potency Advance,
    Formation...): THeros.SortOnField = the main hero first, then heroes in the formation, then
    quality (higher first), level (higher first) and hero id (higher first). Each:
    {"hero", "name", "level", "quality", "position" (formation slot, 0 = benched), "in_team",
    "row" (0-based list row)}. From the newest login message, with every formation change
    (SC_TacticalDeploymentChangePositonRet) and level-up (SC_Account_CharUpgradeNtf) since then
    applied. None without the tap or a login. Heroes recruited after the login appear at the
    next login."""
    info = latest("SC_Account_CharInfoNtf", since)
    if not info or "hero_list" not in info:
        return None
    names, quality = _data_file("heroes.json", "heroes"), _data_file("heroes.json", "quality")
    main = info["hero_list"][0]["hero"] if info["hero_list"] else None
    heroes = {h["hero"]: dict(hero=h["hero"], level=h["level"], position=h["position"])
              for h in _hero_list(info)}
    names_ = {"SC_TacticalDeploymentChangePositonRet", "SC_Account_CharUpgradeNtf"}
    for _t, name, d, _p in messages(info["_t"] - 1, names_) or []:
        if not d:
            continue
        if name == "SC_Account_CharUpgradeNtf":
            for u in d.get("heroes", []):
                if u["hero"] in heroes:
                    heroes[u["hero"]]["level"] = u["level"]
        elif d.get("result") == 0 and d.get("hero") in heroes:
            moved, new = heroes[d["hero"]], d["position"]
            for h in heroes.values():          # whoever held the slot takes the mover's old one
                if h is not moved and h["position"] and h["position"] == new:
                    h["position"] = moved["position"]
            moved["position"] = new
    out = []
    for h in heroes.values():
        h.update(name=info.get("name") if h["hero"] == main else names.get(h["hero"]),
                 quality=quality.get(h["hero"], 0), in_team=h["position"] > 0)
        out.append(h)
    out.sort(key=lambda h: (h["hero"] != main, not h["in_team"], -h["quality"], -h["level"], -h["hero"]))
    for i, h in enumerate(out):
        h["row"] = i
    return out


def team(since=None):
    """The heroes in the formation (position > 0), in list order: roster() filtered. None without
    the tap or a login."""
    r = roster(since)
    return None if r is None else [h for h in r if h["in_team"]]


def _worn(it):
    """One worn item for equipment(): its slot, gems and holes."""
    info = items().get(it["template"], {})
    kind = it["category"]
    slot = (info.get("minor") or 0) - SLOT_BASE.get(kind, 0)
    names = SLOTS.get(kind, [])
    gems = [g["template"] for g in it.get("gems", [])]
    base = _data_file("equip_holes.json", "holes").get(it["template"])
    return dict(kind=kind, slot=slot, slot_name=names[slot] if 0 <= slot < len(names) else None,
                uid=it["uid"], template=it["template"], name=it.get("name"), level=it["level"],
                gems=gems, gem_names=[items().get(g, {}).get("name") for g in gems],
                holes=None if base is None else base + it.get("extra_holes", 0),
                extra_holes=it.get("extra_holes"), enchant=it.get("enchant"),
                attributes=it.get("attributes"))


def potency(since=None):
    """{hero id: {"name", "level", "position", "potency", "exp", "cap", "exp_to_cap"}} from the
    newest login (each hero's PotentialLv / PotentialExp), with every SC_NinJaPractice_ExpRet_Ret
    since then applied. cap = min(ninja level, 100) (TNinJaPractice NeedLv; 100 without
    reincarnation); exp_to_cap is the potency EXP a pill can still add (more is lost). Feed
    pills to the fielded ninja (position > 0) with the lowest potency: 0->1 gives ~35x the
    stats per EXP of 92->93 (docs/potency.md). None without the tap or a login."""
    info = latest("SC_Account_CharInfoNtf", since)
    if not info or "hero_list" not in info:
        return None
    try:
        with open(os.path.join(os.path.dirname(ITEMS_PATH), "potency.json"), encoding="utf-8") as f:
            levels = json.load(f)["levels"]
    except (OSError, ValueError, KeyError):
        levels = {}
    names = _data_file("heroes.json", "heroes")
    out = {}
    hl = _hero_list(info)
    for h in hl:
        out[h["hero"]] = dict(name=info.get("name") if h is hl[0] else names.get(h["hero"]),
                              level=h["level"], position=h["position"], potency=h["potential_level"],
                              exp=h["potential_exp"])
    for _t, _n, d, _p in messages(info["_t"] - 1, {"SC_NinJaPractice_ExpRet_Ret"}) or []:
        if d and "hero" in d and d["hero"] in out:
            out[d["hero"]].update(potency=d["potency"], exp=d["exp"])
    for p in out.values():
        p["cap"] = _potency_cap(p["level"])
        top, cur = levels.get(str(p["cap"]), {}), levels.get(str(p["potency"]), {})
        p["exp_to_cap"] = (top.get("total", 0) - cur.get("total", 0) - p["exp"]) if top and cur else None
    return out


# The bag's tabs (TCharacter Appliances / Equipments / Gems / Treasures / Materials / Accessories /
# Medals, one per item category). Sorting the bag into tabs (LoadBagResult and every SendThings:
# TUnstreamizerCharacter.UnstreamizationPerform_Classification_Inventories) sorts these with
# TInventories.SortFieldCopy and the rest with SortField; a mount or dismount re-sorts the tab it
# touched with SortField.
TABS_SORTED_COPY = {"equipment", "treasure", "accessory", "medal"}


def _tab_key(it, copy):
    """TInventories.SortFieldCopy (copy) or SortField as a sort key. SortField: the item's sort
    index ascending, the stack's level and the template descending. SortFieldCopy: the stack's
    level, the item's required level and the template, all descending."""
    t = items().get(it["template"], {})
    if copy:
        return -it["level"], -t.get("level", 0), -it["template"]
    return t.get("sort", it["template"]), -it["level"], -it["template"]


def _slot_kind(minor):
    """The worn-item kind of a slot code (the item's minor type): CONST_INVENTORY's INDEX lists,
    with medals as the fallback, as in PerformPacket_SC_Heros_Dismount."""
    for kind, base in SLOT_BASE.items():
        if base <= minor < base + len(SLOTS[kind]):
            return kind
    return "medal"


_inv_cache = {}
_inv_lock = threading.Lock()


def _inventory(since=None):
    """_inventory_build(since), reused until a new message arrives (window.__nwn, the tap's
    counter): bag(), equipment(), bag_held() and the plans call it many times a lap."""
    tap = _get_tap()
    n = None
    if tap is not None:
        try:
            n = tap.eval("window.__nwn || 0")
        except Exception:
            n = None
    import copy
    key = (since, n, id(tap))
    with _inv_lock:
        if n is not None and key in _inv_cache:
            return copy.deepcopy(_inv_cache[key])      # callers may change what they get (accessories)
    out = _inventory_build(since)
    if n is not None:
        with _inv_lock:
            _inv_cache.clear()
            _inv_cache[key] = copy.deepcopy(out)
    return out


def _inventory_build(since=None):
    """(bag, worn, login): the bag and every hero's worn items, replayed as the client keeps them
    from the newest SC_Backpack_LoadBagResult and SC_Account_CharInfoNtf:
    - SC_Backpack_SendThings: new stacks (bag 1 = the temporary bag), then every tab re-sorted;
    - SC_Backpack_InventoryNtf: updates a bag stack in place, else a worn item, by uid. It never
      adds a stack (TProcessorBackpack.ProcessorInventoryUpdateByBackpack);
    - SC_Backpack_ReduceThings: stacks deleted;
    - SC_Heros_Mount: the bag item takes the hero's slot for its minor type, and the piece there
      goes back to the bag (it isn't in the message), then that tab is re-sorted with SortField;
    - SC_Heros_Dismount: each listed slot's piece goes back to the bag, then the last one's tab is
      re-sorted (none when the last slot was empty).
    bag = {uid: item} in each tab's order, temporary stacks last (temporary=True); worn = {hero:
    {uid: item}}; login = the SC_Account_CharInfoNtf. Parts whose login message is missing are None.
    SC_Heros_OneKeySwap carries only an error code, so a swap leaves both stale until a login."""
    info = latest("SC_Account_CharInfoNtf", since)
    full = latest("SC_Backpack_LoadBagResult", since)
    info = info if info and "hero_list" in info else None
    full = full if full and "items" in full else None
    if not info and not full:
        return None, None, None
    worn = {h["hero"]: {it["uid"]: it for it in h["items"]} for h in info["hero_list"]} if info else None
    if info:
        for h in _hero_list(info):          # an advanced form starts bare (its old id keeps the
            worn.setdefault(h["hero"], {})  # snapshot's pieces for the dismounts replayed below)
    stacks, temp, tabs = {}, {}, {}

    def sort_tabs(kinds, copy=None):
        for k in kinds:
            if k in tabs:
                tabs[k].sort(key=lambda u: _tab_key(stacks[u], k in TABS_SORTED_COPY if copy is None else copy))

    def to_bag(it, kind):
        stacks[it["uid"]] = it
        tabs.setdefault(kind, []).append(it["uid"])

    def drop(uid):
        it = stacks.pop(uid, None)
        if it is not None:
            tabs[it["category"]].remove(uid)
        temp.pop(uid, None)

    def in_slot(hero, minor):
        return next((it for it in (worn or {}).get(hero, {}).values()
                     if items().get(it["template"], {}).get("minor") == minor), None)

    if full:
        for it in full["items"]:
            to_bag(it, it["category"])
        temp = {it["uid"]: dict(it, temporary=True) for it in full.get("temporary", [])}
        sort_tabs(list(tabs))
    on_bag = on_worn = False
    bases = {"SC_Backpack_LoadBagResult", "SC_Account_CharInfoNtf"}
    names_ = bases | {"SC_Backpack_InventoryNtf", "SC_Backpack_SendThings", "SC_Backpack_ReduceThings",
                      "SC_Heros_Mount", "SC_Heros_Dismount"}
    start = min(x["_t"] for x in (info, full) if x)
    for t, name, d, _p in messages(start - 1, names_) or []:
        d = d or {}
        if name in bases:        # the replay starts at the snapshots themselves
            on_bag |= bool(full) and name == "SC_Backpack_LoadBagResult" and abs(t - full["_t"]) < 1e-6
            on_worn |= bool(info) and name == "SC_Account_CharInfoNtf" and abs(t - info["_t"]) < 1e-6
        elif name == "SC_Backpack_SendThings" and on_bag:
            for it in d.get("items", []):
                if d.get("bag"):
                    temp[it["uid"]] = dict(it, temporary=True)
                else:
                    to_bag(it, it["category"])
            sort_tabs(list(tabs))
        elif name == "SC_Backpack_ReduceThings" and on_bag:
            for uid in d.get("uids", []):
                drop(uid)
        elif name == "SC_Backpack_InventoryNtf":
            for it in d.get("items", []):
                u = it["uid"]
                if on_bag and (u in stacks or u in temp):
                    if not it["quantity"]:
                        drop(u)
                    elif u in temp:
                        temp[u] = dict(it, temporary=True)
                    else:
                        stacks[u] = it
                elif on_worn:
                    for g in worn.values():
                        if u in g:
                            g[u] = it
        elif name == "SC_Heros_Mount" and d.get("error") == 0 and on_bag and d["uid"] in stacks:
            item = stacks[d["uid"]]
            kind = item["category"]
            old = in_slot(d["hero"], items().get(item["template"], {}).get("minor"))
            drop(item["uid"])
            if old:
                to_bag(old, kind)
            sort_tabs([kind], copy=False)
            if on_worn and d["hero"] in worn:
                if old:
                    worn[d["hero"]].pop(old["uid"], None)
                worn[d["hero"]][item["uid"]] = item
        elif name == "SC_Heros_Dismount" and d.get("error") == 0:
            last = None
            for code in d.get("slots", []):
                kind, old = _slot_kind(code), in_slot(d["hero"], code)
                last = kind if old else None
                if old and on_worn and d["hero"] in worn:
                    worn[d["hero"]].pop(old["uid"], None)
                if old and on_bag:
                    to_bag(old, kind)
            if last and on_bag:
                sort_tabs([last], copy=False)
    out = None
    if full:
        out = {u: stacks[u] for tab in tabs.values() for u in tab}
        out.update(temp)
    return out, worn, info


def bag(since=None):
    """{uid: item} for the bag, each tab in the client's order (_inventory: the login bag with every
    SendThings / InventoryNtf / ReduceThings / Heros_Mount / Heros_Dismount since). Worn gear isn't
    in it (equipment()). Stacks in the temporary bag (bag full) come last, with temporary=True.
    None without the tap or a bag message."""
    return _inventory(since)[0]


def bag_held(since=None):
    """How many stacks the main bag holds: the server's capacity counts these, not the temporary
    bag's. bag() lists both, so its length says 249 while the bag window says 211/211 (10-25).
    None without the tap."""
    b = bag(since)
    return None if b is None else sum(1 for it in b.values() if not it.get("temporary"))


POTENCY_GRID_PAGE = 10          # Potency Boost "Choose Consumables": 10 stacks a page


def potency_grid(since=None):
    """The Potency Boost window's "Choose Consumables" grid, in its order: every bag stack whose
    item converts to potency EXP (TPropSwitch; data/potency.json "convertible"), normal items
    first, then accessories, then materials (TProcessorNinJaPractice.godrelation over
    Character.Appliances / Accessories / Materials), each tab in the client's order (bag()):
    - normal and materials (TInventories.SortField): the item's sort index ascending, then the
      stack's level descending, then template descending;
    - accessories (SortFieldCopy): the stack's level descending, then the item's required level
      descending, then template descending (10-23: the Mist set, all required Lv.60, runs from
      Ring 14850028 down to Headwear 14850021). After an accessory mount or dismount the client
      re-sorts that tab with SortField until the next SendThings or login; bag() follows that.
    Worn accessories and the temporary bag aren't in it. Stacks that tie on every key (copies of
    one item) come in no fixed order, so check the template, not the uid. Each: index, page
    (0-based), slot (0-9), uid, template, name, quantity, exp (per item) and pill (True only for
    the potency pills, the only stacks to feed). None without the tap or a bag message."""
    stacks = bag(since)
    if stacks is None:
        return None
    try:
        with open(os.path.join(os.path.dirname(ITEMS_PATH), "potency.json"), encoding="utf-8") as f:
            pot = json.load(f)
    except (OSError, ValueError):
        return None
    conv, pills = pot.get("convertible", {}), pot.get("pills", {})
    group = {"normal": 0, "accessory": 1, "material": 2}
    cells = [it for it in stacks.values() if str(it["template"]) in conv and it["category"] in group
             and not it.get("temporary")]
    cells.sort(key=lambda it: group[it["category"]])     # stable: each tab keeps bag()'s order
    return [dict(index=i, page=i // POTENCY_GRID_PAGE, slot=i % POTENCY_GRID_PAGE, uid=it["uid"],
                 template=it["template"], name=it.get("name"), quantity=it["quantity"],
                 exp=conv[str(it["template"])], pill=str(it["template"]) in pills)
            for i, it in enumerate(cells)]


def equipment(since=None):
    """{hero id: {"name", "level", "position", "items": [worn item, by kind and slot]}} from the
    newest login message (SC_Account_CharInfoNtf), with every change since then replayed
    (_inventory): SC_Backpack_InventoryNtf by uid (jade inlay/removal, fortify, enchant...),
    SC_Heros_Mount and SC_Heros_Dismount. None when the tap isn't live or no login is held. Worn
    items: kind (equipment / treasure = S.Wpn / accessory / medal = badge), slot (0-based) and
    slot_name, uid, template, name, level, gems (templates) and gem_names, holes (base + drilled)
    and extra_holes."""
    _bag, worn, info = _inventory(since)
    if worn is None:
        return None
    names = _data_file("heroes.json", "heroes")
    gear = {}
    hl = _hero_list(info)
    for h in hl:
        gear[h["hero"]] = dict(name=info.get("name") if h is hl[0] else names.get(h["hero"]),
                               level=h["level"], position=h["position"], items=worn.get(h["hero"], {}))
    for g in gear.values():
        g["items"] = sorted((_worn(it) for it in g["items"].values()),
                            key=lambda w: (list(SLOT_BASE).index(w["kind"]) if w["kind"] in SLOT_BASE else 9, w["slot"]))
    return gear


def _mount(r):
    """TProcessorHeros.PerformPacket_SC_Heros_Mount: [u16 error][u32 hero][u32 x2 uid of the bag
    item now worn]. The piece it replaces isn't in the message: the client takes the hero's item
    in the slot for the new item's minor type and puts it back in the bag (_inventory does too)."""
    err = r.u16()
    return {"error": err} if err else dict(error=0, hero=r.u32(), uid=(r.u32(), r.u32()))


def _dismount(r):
    """TProcessorHeros.PerformPacket_SC_Heros_Dismount: [u32 error][u32 hero][u16 n] x [u8 slot =
    the worn item's minor type, 1-21 (SLOTS)]. Those slots' items go back to the bag; their uids
    aren't in the message."""
    err = r.u32()
    return {"error": err} if err else dict(error=0, hero=r.u32(), slots=[r.u8() for _ in range(r.u16())])


def _char_upgrade(r):
    """TProcessorAccount.PacketPerform_SC_CharUpgradeNtf: heroes that levelled up, each
    [u32 hero id][u32 level][u64 exp]. Any hero, not only the main one: the client reacts only
    when the hero IsMain (TProcessorLobby.ProcessorAccountOnUserLevelUp). A ninja can't pass the
    character's level, so "level" (the highest) is the character's level only when the main
    hero is in the list; level_up() checks that."""
    heroes = [dict(hero=r.u32(), level=r.u32(), exp=(r.u32() << 32) | r.u32()) for _ in range(r.u16())]
    return dict(heroes=heroes, level=max((h["level"] for h in heroes), default=None))


def _fight_value(r):
    """TProcessorAccount.PacketPerform_SC_UserFightVauleRet (login, and whenever it changes):
    [u64 PVE power][u64 PVP power][u32 n]. PVE is what the town avatar shows as Battle Points
    (TWindowAvatar.UpdateCharacterFightingPower) and what the game's recommended powers (Trials'
    RecommendForce...) compare with. A login sends it 3x as 0 first: 0 = not known yet."""
    return dict(pve=(r.u32() << 32) | r.u32(), pvp=(r.u32() << 32) | r.u32(), n=r.u32())


def _seven_king(r):
    """TProcessorSevenKing.PacketPerform_SC_Enter_SevenKing (the Top Kages window opens):
    [u16 CurBattleTimes][u32 CurProgressFlag = the next Kage stage to fight, a TSevenHeroArmy id
    (live 10-22: 82000006 = the Mizukage, with Kirigakure Vanguard/Elite beaten)][u16 n x u8
    per-Kage flags (1 = practised today)][u16 m x u32 Kage's Soul owned, by soul index]."""
    out = dict(battles=r.u16(), progress=r.u32())
    out["flags"] = [r.u8() for _ in range(r.u16())]
    out["souls"] = [r.u32() for _ in range(r.u16())]
    return out


TRIALS = {15110001: "Genin's Trial", 15110002: "Akatsuki's Trial", 15110003: "Kage's Trial",
          15110004: "Warlord's Trial", 15110005: "God's Trial", 15110006: "Samsara Trial",
          15110007: "Mentor's Trial", 15110008: "Reanimation Trial", 15110009: "Trial of the Nine Tails"}


def _world_map(r):
    """SC_Enter_WorldMap (sent each time the world map is entered) -> TProcessorWorldMap with
    TUnstreamizerNodal: [u32][i16 n] stage stars (i32 id, i8 stars), [i16 n] camps (i32 id, 3 i8),
    [i16 n] trial campaigns (i32 id + TUnstreamizerCampaign: Diffculty, LayerIndex, EnemyIndex,
    EnterCount, ResetCount). The Trials window shows "Challenged <EnterCount>/1"
    (TCampChoose.UpdataUI), so entered = today's challenges of that trial."""
    r.u32()
    stages = {r.i32(): r.i8() for _ in range(r.i16())}
    camps = [(r.i32(), r.i8(), r.i8(), r.i8()) for _ in range(r.i16())]
    trials = []
    for _ in range(r.i16()):
        tid = r.i32()
        trials.append(dict(id=tid, name=TRIALS.get(tid, f"#{tid}"), difficulty=r.i8(), layer=r.i8(),
                           enemy=r.i8(), entered=r.i8(), resets=r.i8()))
    # camp_stars: a trial mode (TSingle id, e.g. 15200011 Samsara simple) -> its best stars; the
    # third byte (TUnstreamizerNodal: SetCampStarByID). A mode not cleared yet isn't listed, and
    # Hard is selectable only once Normal has stars (TCampChoose.UpdataUI).
    return dict(stages=len(stages), stars=sum(stages.values()), stage_stars=stages, camps=len(camps),
                camp_stars={c[0]: c[3] for c in camps}, trials=trials)


# ---- main / side quests (TProcessorQuest). At login the server sends SC_Task_AlreadyAcceptTaskRet
# (the accepted quests with their counts), SC_Task_AlreadyFinishTaskRet (every quest handed in) and
# then SC_Task_CompleteSendInfor (no payload read), after which the client sorts the quest table
# (TTask, data/tasks.json) by state. Later changes: SC_Task_QuestActionRet (accept / hand in /
# abandon). There is NO progress message: the client adds 1 to every accepted kill quest whose
# stage is the one just cleared, on SC_LOBBY_Hurdle_Assessment (TProcessorBattleScene
# .PacketPerform_SC_StarInfo -> OnCheckTask = TProcessorQuest.NotifyKillMonster(stage, 1)), and
# the server keeps the same count (checked on the 10-22 recording: every login count = the
# previous count + the clears in between). quests() does the same sums.
QUEST_ACTIONS = {0: "accepted", 1: "handed in", 2: "abandoned"}   # CONST_QUEST.ACTIONID_*


def _quests_accepted(r):
    """PerformPacket_SC_AlreadyAcceptTask -> TUnstreamizerQuests: [u16 n] x [u32 quest][u16 count]
    (the quest's CurrentfKillTime: stage clears so far; may pass the need, 10-22: 78/10)."""
    return {"accepted": {q: c for q, c in ((r.u32(), r.u16()) for _ in range(r.u16()))}}


def _quests_finished(r):
    """PerformPacket_SC_AlreadyFinishTask -> TUnstreamizerFinishedQuests: [i16 n] x [i32 quest],
    every main and side quest ever handed in (226 on 10-22)."""
    return {"finished": [r.i32() for _ in range(r.i16())]}


def _quest_action(r):
    """PerformPacket_SC_QuestActionRet -> TUnstreamizerQuestAction: [u32 result][u32 quest]
    [i8 action] (0 accepted, 1 handed in, 2 abandoned; the request CS_Task_QuestActionReq is
    [i32 quest][i8 action]). A non-zero result is an error the client shows as text."""
    err, quest, action = r.u32(), r.u32(), r.i8()
    out = dict(quest=quest, action=QUEST_ACTIONS.get(action, action))
    t = task(quest)
    if t:
        out["name"] = t["name"]
    if err:
        out.update(error=err, error_text=error_text(err))
    return out


def _hurdle_assessment(r):
    """SC_LOBBY_Hurdle_Assessment (TProcessorBattleScene.PacketPerform_SC_StarInfo): a stage
    cleared - [u32 error], then [u32 city][u32 stage][u8 stars]. Sent once per cleared stage, after
    its last fight; the client then counts the stage toward accepted quests (see above)."""
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(city=r.u32(), stage=r.u32(), stars=r.u8())


TASKS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "tasks.json")
_tasks = None


def tasks():
    """{quest id: game data} for every main/side quest, from data/tasks.json ({} until generated
    with `statehook.py tasks`)."""
    global _tasks
    if _tasks is None:
        try:
            with open(TASKS_PATH, encoding="utf-8") as f:
                _tasks = {int(k): v for k, v in json.load(f).items()}
        except (OSError, ValueError):
            _tasks = {}
    return _tasks


def task(tid):
    """Game data for a main/side quest (TTask): name, kind ("main" / "side"), stage (the story
    stage to clear, TTask Complete.campId), need (clears), level (TTask Accept), pre (the main
    quest that must be handed in first), silver / exp / items rewards, npc ids. None if unknown."""
    return tasks().get(int(tid))


def task_table(raw):
    """{id: info} for TTask (main / side quests) from the database file (compressed or not).
    Records (little endian, after a u32 id; TTask.ReadDataByStream): Type, EventType, Point,
    Rewards (JSON), Cancel, Name, PreTaskId, Accept, TransLevel, AutoAccept, Instant, Complete
    (JSON: task[0].campId / value), Content (JSON: task[0].init), Plot, Description, GuideBefor,
    Guide, GuideEnd, TalkBefor, TalkEnd, StartNpcId, FinishNpcId."""
    import zlib
    d = zlib.decompress(raw) if raw[:1] == b"\x78" else raw
    first = struct.pack("<I", 16100001)               # the first main quest, "Stolen Scroll"
    i = d.find(first)
    while i != -1:
        n = struct.unpack_from("<I", d, i - 4)[0]
        if 0 < n < 5000:
            try:
                return _task_rows(d, i, n)
            except (struct.error, UnicodeDecodeError, ValueError, KeyError):
                pass
        i = d.find(first, i + 1)
    raise ValueError("TTask table not found")


_npc_names = {}


def _npc_name(d, nid):
    """An NPC's name from the database (TNPC records start [u32 id][u32 length][name], e.g.
    22200007 "Gaara"), or None."""
    if nid not in _npc_names:
        _npc_names[nid] = None
        i = d.find(struct.pack("<I", nid)) if nid else -1
        while i != -1:
            k = struct.unpack_from("<I", d, i + 4)[0] if i + 8 <= len(d) else 0
            if 0 < k < 40:
                try:
                    s = d[i + 8:i + 8 + k].decode("utf-8")
                    if s.isprintable() and any(ch.isalpha() for ch in s):
                        _npc_names[nid] = s
                        break
                except UnicodeDecodeError:
                    pass
            i = d.find(struct.pack("<I", nid), i + 1)
    return _npc_names[nid]


def _task_rows(d, p, n):
    def u32():
        nonlocal p
        p += 4
        return struct.unpack_from("<I", d, p - 4)[0]

    def text():
        nonlocal p
        k = u32()
        if k > 20000:
            raise ValueError("not a string")
        p += k
        return d[p - k:p].decode("utf-8")
    out = {}
    for _ in range(n):
        tid, typ, event, point, rewards, cancel, name = u32(), u32(), u32(), u32(), text(), u32(), text()
        pre, accept, _trans, auto, instant = u32(), u32(), u32(), u32(), u32()
        complete, content = text(), text()
        for _s in range(7):                            # plot, description, guides, talks
            text()
        start_npc, finish_npc = u32(), u32()
        goal = (json.loads(complete or "{}").get("task") or [{}])[0]
        init = (json.loads(content or "{}").get("task") or [{}])[0]
        row = dict(name=name.strip(), kind={1: "main", 2: "side"}.get(typ, typ), event=event,
                   stage=goal.get("campId", 0), need=goal.get("value", 0), init=init.get("init", 0),
                   level=accept, pre=pre, city=point, auto=bool(auto), instant=bool(instant),
                   cancel=bool(cancel), start_npc=start_npc, finish_npc=finish_npc)
        row["start_npc_name"], row["finish_npc_name"] = _npc_name(d, start_npc), _npc_name(d, finish_npc)
        for rw in json.loads(rewards or "{}").get("rewards", []):   # type 0: silver/gold/coupons
            key = {(0, 0): "silver", (0, 1): "gold", (0, 2): "coupons", (2, 0): "exp"}.get((rw.get("type"), rw.get("code")))
            if key:
                row[key] = row.get(key, 0) + rw.get("amount", 0)
            else:
                row.setdefault("items", []).append([rw.get("type"), rw.get("code"), rw.get("amount")])
        out[tid] = row
    return out


QUEST_MESSAGES = ("SC_Task_QuestActionRet", "SC_LOBBY_Hurdle_Assessment")


def _quest_messages(after):
    """messages(after, QUEST_MESSAGES), filtered in the page: quests() runs every bot lap, and a
    game load's queue holds thousands of messages (the unfiltered call copies them all over CDP)."""
    tap = _get_tap()
    ids = [p for p in (_pid(n) for n in QUEST_MESSAGES) if p]
    if tap is None or not ids:
        return messages(after, set(QUEST_MESSAGES))
    try:
        q = tap.eval(f"(window.__nwq || []).filter(e => e[1] >= {int(after * 1000)} && ("
                     + " || ".join(f"e[2] == {i}" for i in ids) + "))") or []
    except Exception:
        return None
    out = []
    for n, t, i, d in q:
        name, payload = tap.names.get(i, hex(i)), base64.b64decode(d)
        try:
            dec = decode(name, payload)
        except struct.error:
            dec = None
        out.append((t / 1000, name, dec, payload))
    return out


def quests(level=None):
    """The main and side quests as the server has them, or None (tap not live, or no login quest
    info in this game load). Built like the client does (TProcessorQuest): the login lists, then
    every accept / hand-in / abandon since, and +1 per clear of an accepted quest's stage.

    {"level", "accepted": [quest], "completable": [quest], "available": [quest],
     "next_main": quest or None (the next main quest, waiting for its level), "finished": n,
     "since": login time, "changed": time of the newest message that changed the quest state}
    A quest: {"id", "name", "kind" (main/side), "stage", "need", "progress", "level", "silver", "exp"}.

    Available = what the tracker's "Available" tab lists and the server accepts: the first main
    quest not done whose previous main quest is handed in and whose level is reached
    (SeleteMainQuestCanAccept); side quests in id order while their main quest is handed in
    (SelectSubQuestCanAccept stops at the first one that isn't), within the level."""
    acc, fin = latest("SC_Task_AlreadyAcceptTaskRet"), latest("SC_Task_AlreadyFinishTaskRet")
    if fin and "finished" in fin and not acc:
        # the server leaves the accepted list out when nothing is accepted (none since 11-19: every
        # game load then had no quest state, and fights' first lap after each bot start took the
        # old tracker look and stopped on 'no-stage-picker', 50 times): the finished list alone
        acc = {"accepted": {}, "_t": fin["_t"]}
    if not acc or not fin or "accepted" not in acc or "finished" not in fin:
        return None
    since = min(acc["_t"], fin["_t"])
    if level is None:                             # login level, or a later level-up of the main hero
        info = latest("SC_Account_CharInfoNtf") or {}
        up = latest("SC_Account_CharUpgradeNtf", info.get("_t", since)) or {}
        main = [h["level"] for h in up.get("heroes", []) if h["hero"] == info.get("hero")]
        level = max([info.get("level") or 0] + main) or None
    accepted = {q: dict(progress=c, since=acc["_t"]) for q, c in acc["accepted"].items()}
    finished = set(fin["finished"])
    changed = acc["_t"]
    for t, name, d, _p in _quest_messages(since - 1) or []:
        if not d or d.get("error"):
            continue
        if name == "SC_Task_QuestActionRet":
            q, info = d["quest"], task(d["quest"]) or {}
            if d["action"] == "accepted":
                accepted[q] = dict(progress=info.get("init", 0), since=t)
            elif d["action"] == "handed in":
                accepted.pop(q, None)
                finished.add(q)
            elif d["action"] == "abandoned":
                accepted.pop(q, None)
            changed = t
        else:
            for q, a in accepted.items():
                info = task(q) or {}
                if t >= a["since"] and info.get("stage") == d["stage"] and info.get("event") == 2:
                    before = a["progress"] >= info.get("need", 0)
                    a["progress"] += 1
                    if not before and a["progress"] >= info.get("need", 0):
                        changed = t                     # this clear made it completable

    def entry(q, progress=None):
        info = task(q) or {}
        e = dict(id=q, name=info.get("name", f"#{q}"), kind=info.get("kind"), stage=info.get("stage"),
                 need=info.get("need"), level=info.get("level"), silver=info.get("silver", 0),
                 exp=info.get("exp", 0))
        if progress is not None:
            e["progress"] = progress
        return e
    acc_list = [entry(q, a["progress"]) for q, a in sorted(accepted.items())]
    done = [e for e in acc_list if (task(e["id"]) or {}).get("event") == 1 or e["progress"] >= (e["need"] or 0)]
    table = tasks()
    avail, next_main = [], None
    mains = sorted(q for q, v in table.items() if v["kind"] == "main" and q not in finished and q not in accepted)
    if mains:
        q = mains[0]
        info = table[q]
        if not info["pre"] or info["pre"] in finished:
            if level and info["level"] <= level:
                avail.append(entry(q))
            elif not any(table.get(a, {}).get("kind") == "main" for a in accepted):
                next_main = entry(q)
    for q in sorted(q for q, v in table.items() if v["kind"] == "side"):
        if q in finished or q in accepted:
            continue
        info = table[q]
        if info["pre"] not in finished:
            break
        if level and info["level"] <= level:
            avail.append(entry(q))
    return dict(level=level, accepted=acc_list, completable=done, available=avail, next_main=next_main,
                finished=len(finished), since=since, changed=changed)


def _wansheng2(r):
    """Five Kages' state (TUnstreamizerWanSheng2.UnstreamizationPerform, after [u32 activity 77]
    [u32 error]): begin/end, description ids, then the numbers, the consumption and top-up boxes,
    the 5 Sweets (attack icons: Price in Energy Scrolls, Status 1 = can use) and the 5 Kages
    (Count = kill boxes to claim, Max, Min)."""
    r.u32()
    err = r.i32()
    if err:
        return _error_or(err)
    out = dict(begin=r.u32(), end=r.u32())
    for _ in range(r.i16()):
        _str(r)
    names = ("spirit", "rank_point", "my_rank", "scrolls", "scroll_price", "ten_price", "boss", "max_hp", "hp",
             "eggs_left", "egg_price", "silver_refresh", "gold_refresh", "topped_up", "consumed")
    out.update({k: r.u32() for k in names})
    r.i32(), r.i32()                                    # the consumption box: count, price
    for _ in range(r.u16()):                            # top-up boxes: status, price, items
        r.i32(), r.i32()
        for _ in range(r.u16()):
            r.u32(), r.u32(), r.u32()
    out["sweets"] = [dict(price=r.u32(), status=r.i32()) for _ in range(r.u16())]
    out["bosses"] = [dict(count=r.i32(), max=r.i32(), min=r.i32()) for _ in range(r.u16())]
    return out


def _str(r):
    """TUtilityString.FetchUTF: u32 length + UTF-8 bytes (readUTFBytes)."""
    n = r.u32()
    s = r.b[r.p:r.p + n].decode("utf-8", "replace")
    r.p += n
    return s


DECODERS = {
    "SC_Arena_Update": _arena_update,
    "SC_TopTeam_Sys_Open_Ret": lambda r: {"status": r.u32()},
    "SC_Enter_OrganizationWar": lambda r: _error_or(r.u32()),
    "SC_FightingShow_ALLFightRankRet": _fight_rank,
    "SC_Friend_InquiryFriendIDRet": _friend_inquiry,
    "SC_Christmas2_2016_LoadInfoRet": _xmas2,
    "SC_Christmas3_2016_LoadInfoRet": _xmas3,
    "SC_CrossServerWar_EliteRecRet": _elite_record,
    # PerformPacket_SC_EliteFightRet: [u32 error]; on 0 the battle report follows (read by the
    # battle code) and then the result. 282 = "Challenge Cooldown" (pressed too soon after a fight).
    "SC_CrossServerWar_EliteFightRet": lambda r: _error_or(r.u32(), started=True),
    "S2C_Eight_Inner_Gates_Mission": _eight_gates,
    "SC_FateRoulette_LoadInfoRet": _fate_roulette,
    "SC_CrossServerWar_EliteTargetChartRet": _elite_chart,
    "SC_TongLingAnimal_Back": _spirit_beasts,
    "SC_Account_CharBaseInfoUpdate": _char_base_info,
    "SC_Account_CharUpgradeNtf": _char_upgrade,
    "SC_Account_CharInfoNtf": _char_info,
    "SC_Account_UserFightVauleRet": _fight_value,
    "SC_Enter_SevenKing": _seven_king,
    "SC_Enter_WorldMap": _world_map,
    "SC_Backpack_LoadBagResult": _bag,
    "SC_DailyTask_InfoRet": _daily_task_info,
    "SC_DailyTask_TaskRet": _daily_task_ret,
    # PerformPacket_SC_DailyTask_FinishCountRet: the accepted quest's new progress (the "have")
    "SC_DailyTask_FinishCountRet": lambda r: {"progress": r.i8()},
    "SC_DailyTask_FreshRet": _daily_task_fresh,
    "SC_DailyTask_RewardRet": _daily_task_reward,
    "SC_DailyTask_TargetTaskFreshRet": lambda r: {"targets": _targets(r)},
    # TProcessorArena.PacketPerform_SC_ColdTime: when the next fight is allowed (Unix seconds;
    # the game shows it minus STimingCore.GetServerTick())
    "SC_Arena_ColdTime_Ret": lambda r: {"cooldown_until": r.u32()},
    "SC_LeadLevelGifts_Info": _lead_level_gifts,
    "SC_SmithyStrengthenResponse": _smithy_strengthen,
    # Lost Tower (TProcessorTower; docs/speed-trials-towers.md): lives ("Left HP"), free explores,
    # HP bought, then each tower's index and current stage id (10001001 + (index-1)*1000 + stage-1)
    "SC_Tower_LoadInfo_Ret": lambda r: dict(hp=r.u32(), free_explores=r.u32(), hp_bought=r.u32(),
                                            towers={r.u32(): r.u32() for _ in range(r.i16())}),
    "SC_Tower_Challenge_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        is_win=r.u32(), index=r.u32(), tower_id=r.u32(), hp=r.u32(), free_explores=r.u32()))(r.u32()),
    # TProcessorLobby.PacketPerform_SC_Enter_Hurdle: [u32 err][i32 city][i32 stage][i8 layer][i8 enemy]
    # (docs/speed-fights.md; 10-22 always 0, 15100010, <stage>, 0, 0)
    "SC_Enter_Hurdle": lambda r: (lambda e: _error_or(e) if e else dict(city=r.i32(), stage=r.i32(), layer=r.i8(),
                                                                       enemy=r.i8()))(r.u32()),
    # TProcessorGroupBattle.PerformPacket_SC_BatttleResult_Ret (Ninja Crusade): [i8 WinType, 0 = won,
    # 1 = lost][i16 n rewards]... (docs/speed-trials-towers.md; 10-23 losses read 01 0000)
    "SC_GroupBattlt_BatttleResult_Ret": lambda r: {"win_type": r.i8(), "rewards": r.i16()},
    "SC_PetInfoResponse": _pet_info,
    # TProcessorPet.PerformPacket_SC_PetTrainResponse (the Summon window's Boost): [u32 error]
    # [u32 pet][u32 EXP now][u8 small crits][u8 big crits]...
    "SC_PetTrainResponse": lambda r: (lambda e: _error_or(e) if e else dict(
        pet=r.u32(), exp=r.u32(), small_crit=r.u8(), big_crit=r.u8()))(r.u32()),
    "SC_BigDipper_StartsInfoRet": _chakra_stars,
    "SC_BigDipper_UpgradeStartsInfoRet": _chakra_practice,
    "SC_GeneralStar_PointRet": _sability_point,
    "SC_LOBBY_WorldMap_AutoBattleInfo": _stage_autoplay,
    "SC_ActivityA_LoadInfoRet": _task_event,
    "SC_Dark_Bright_Get_Info": _kaguya_info,
    "SC_NinJaPractice_ExpRet_Ret": _potency_ret,
    # TProcessorTacticalDeployment.PerformPacket_SC_TD_ChangePositionRet (formation change):
    # [u8 result, 0 = done][u32 hero][u8 new position, 0 = taken off]; a hero already in that
    # slot moves to the mover's old position (roster() applies this).
    "SC_TacticalDeploymentChangePositonRet": lambda r: (
        {"result": r.u8()} if r.b[0] else dict(result=r.u8(), hero=r.u32(), position=r.u8())),
    "SC_ConsumeVip_InfoRet": _svip_info,
    # TProcessorBackpack.PerformPacket_SC_InventoryNtf: changed items, matched by uid against the
    # bag and then every hero's worn equipment / S.Wpns / accessories / badges (equipment()).
    "SC_Backpack_InventoryNtf": lambda r: {"items": [_item(r) for _ in range(r.u16())]},
    # TProcessorBackpack (checked 10-22 by the hook session): [u8 bag: 0 main, 1 temporary (bag
    # full)][u16 n] x bag item. Only new stacks, with their total (the client never merges by uid);
    # a top-up of an existing stack comes as InventoryNtf with the new total.
    "SC_Backpack_SendThings": lambda r: (lambda b: {"bag": b, "items": [_item(r) for _ in range(r.u16())]})(r.u8()),
    # [u8 bag][u16 n] x [u32 uid hi][u32 uid lo]: those stacks are gone (no quantity; partial use
    # is an InventoryNtf with what remains, the last unit a ReduceThings).
    # TProcessorBackpack.PerformPacket_SC_SellItem / _SC_DepotToBag: [u32 error] (0 = done); the
    # stacks themselves move by ReduceThings / SendThings / InventoryNtf
    "SC_Backpack_SellItem": lambda r: {"error": r.u32()},
    # TProcessorSmithy.PerformPacket_SC_Equip_Make / _SC_SmithyInheritResponse: [u32 result], 0 = done
    # (1 = "failure" shows nothing in the client; 6 bag full, 13 silver, 16 gold/coupons, 18 materials)
    "SC_Equip_Make": lambda r: {"result": r.u32()},
    # Sakura's Q&A (TProcessorNarutoHelper): [u32 error][u32 question level][u32 a question waiting]
    "SC_NarutoHelper_Progress_Ret": lambda r: dict(error=r.u32(), level=r.u32(), waiting=r.u32()),
    # TProcessorSmithy.PerformPacket_SC_Enchant: [u32 result] 0 done, 1 failed (level kept), else an error
    "SC_SmithyEnchant": lambda r: {"result": r.u32()},
    # TProcessorWorldMatch.PerformPacket_SC_Buy: [i32 error] (0 = bought; the goods move by bag messages)
    "SC_WorldMatch_Buy": lambda r: {"error": r.i32()},
    # Senjutsu (Mount Myoboku, TMagicData; docs/attention-rings.md): the window's open message,
    # [i16 n] x [u32 id][u32][u32] energies, then [u32 silver trainings used today] (5 a day)
    "SC_Magic_InitEnergyRet": lambda r: (lambda n: dict(
        energies=[(r.u32(), r.u32(), r.u32()) for _ in range(n)], silver_used=r.u32()))(r.i16()),
    "SC_Magic_InitStageRet": lambda r: {"stage": r.u32()},
    # a Senjutsu training's reply: [u32 error][u32 type] (1 = Silver Training; 10-25 live: five
    # error-0 replies, then 289 once the 5 a day were used), the rest unmapped
    "SC_Magic_LevelupRet": lambda r: dict(error=r.u32(), type=r.u32()),
    "SC_KingWar_Buy_Ret": lambda r: {"error": r.i32()},
    # Proof Redeem (TProcessorNewProofChange): [u32 error], 0 = converted (the proofs move by bag messages)
    "SC_TreasureMap_NewProof": lambda r: {"error": r.u32()},
    "SC_SmithyInheritResponse": lambda r: {"result": r.u32()},
    "SC_Backpack_DepotToBag": lambda r: {"error": r.u32()},
    # TProcessorBackpack.PerformPacket_SC_UseAppliance: [u32 error], then (error 0) [u32 template]
    # [i16 n] x [i16 type][u32 template][u32 quantity] = what the use gave
    "SC_Backpack_UseAppliance": lambda r: (lambda e: {"error": e} if e else dict(
        error=0, template=r.u32(), got=[(r.i16(), r.u32(), r.u32()) for _ in range(r.i16())]))(r.u32()),
    "SC_Backpack_ReduceThings": lambda r: (lambda b: {"bag": b, "uids": [(r.u32(), r.u32()) for _ in range(r.u16())]})(r.u8()),
    # TProcessorJade replies: only a result byte (0 = done); the changed items follow in
    # SC_Backpack_InventoryNtf. Requests (TProcessorJade.PacketPerform_C2S_*):
    #   CS_JadeEquipMount [u32 hero, 0 = bag][u32 x2 gear uid][u32 x2 jade uid]
    #   CS_JadeEquipUnMount [u32 hero][u32 x2 gear uid][u8 hole]
    #   CS_OneKeyJadeEquipUnMount [u32 hero][u32 x2 gear uid]
    #   CS_JadeCombine [u8][u32 x2 jade uid][u16 count][u8]; CS_OneKeyJadeHeCheng [u8][u8]
    "SC_Heros_Mount": _mount,
    # a base-activity box draw (Weapon Guide's Treasure House...): [u32 activity][i32 error] then the items
    "SC_BaseActivity_BuyBoxRet": lambda r: (r.u32(), _error_or(r.i32(), done=True))[1],
    # Five Kages (modules/fivekages.py): its state, and the reply to any of its actions
    "SC_WanSheng2_LoadInfoRet": _wansheng2,
    "SC_AllActivity_Ret": lambda r: (r.u32(), _error_or(r.i32(), done=True))[1],     # [u32 activity][i32 error]
    # TProcessorTalisman.PacketPerform_SC_TalismanUpgradeResponse: [u8 result] (0 = "Upgraded!")
    "SC_TalismanUpgradeResponse": lambda r: {"result": r.u8()},
    "SC_Heros_Dismount": _dismount,
    "SC_JadeEquipMount": lambda r: {"result": r.u8()},
    "SC_JadeEquipUnMount": lambda r: {"result": r.u8()},
    "SC_JadeCombine": lambda r: {"result": r.u8()},
    "SC_OneKeyJadeHeCheng": lambda r: {"result": r.u8()},
    "SC_OneKeyJadeEquipUnMount": lambda r: {},
    # TProcessorSmithy.PerformPacket_SC_PunchHole (drill a gem hole): [u32 result]
    "SC_SmithyPunchHole": lambda r: _error_or(r.u32(), done=True),
    # main / side quests (quests() puts them together)
    "SC_Task_AlreadyAcceptTaskRet": _quests_accepted,
    "SC_Task_AlreadyFinishTaskRet": _quests_finished,
    "SC_Task_CompleteSendInfor": lambda r: {},     # end of the login quest info (nothing read)
    "SC_Task_QuestActionRet": _quest_action,
    "SC_LOBBY_Hurdle_Assessment": _hurdle_assessment,
}


# ---- "ready?" from server state (docs/speed-polling.md, 2026-10-23): the messages modules used to
# open windows for. Layouts checked against the 10-22 recording by the research agent.
def _tree(r):
    """SC_Organization_ShowRet -> TUnstreamizerOrganization.UnstreamizationPerformTreasureTree."""
    err = r.u32()
    if err:
        return _error_or(err)
    water = [dict(member=(r.u32(), r.u32()), next_water=r.u32()) for _ in range(r.i16())]
    fruits = [dict(fruit=r.u32(), level=r.u32(), mature=r.u32(), evolve=r.u32()) for _ in range(r.i16())]
    out = dict(water=water, fruits=fruits, guild_fruit_mature=r.u32(), guild_fruit_picks=r.u32(),
               picks_left=r.u32(), waters_left=r.u32(), injects_left=r.u32(), guild_fruit_update=r.u32(),
               tree_exp=r.u32(), inject_rest=r.u32())
    out["online"] = [(r.u32(), r.u32()) for _ in range(r.i16())]
    for _ in range(r.i16()):                       # the tree log (TOperatingShowInfo), skipped
        r.u32(); r.u32(); _str(r)
        for _k in range(7):
            r.u32()
    out.update(inject_cd=r.u32(), picked_guild_fruit=r.u32())
    return out

def _fruit_pick(r):     # SC_Organization_PickUserFruitRet
    err = r.u32()
    return _error_or(err) if err else dict(index=r.u32(), fruit=r.u32(), mature=r.u32())

def _tree_inject(r):    # SC_Organization_AddExpRet
    err = r.u32()
    return _error_or(err) if err else dict(tree_exp=r.u32(), inject_cd=r.u32())

def _mentorship(r):     # SC_Mentorship_LoadBaseDataRet (no error field)
    out = dict(identity=r.u8(), arrests=r.u32(), rescues=r.u32(), exp_today=r.u32(),
               interactions=r.u32(), sos=r.u32(), resists=r.u32(), master=(r.u32(), r.u32()),
               master_name=_str(r), master_level=r.u32(), master_hero=r.u32(), master_guild=_str(r),
               interact_cd=r.u32())
    out["slaves"] = [dict(uid=(r.u32(), r.u32()), name=_str(r), level=r.u32(), hero=r.u32(),
                          guild=_str(r), interact_cd=r.u32(), work_start=r.u32(), draw_time=r.u32(),
                          exp=r.u32()) for _ in range(r.i16())]
    out["work_start"] = r.u32()
    return out


def _wing_load_info(r):
    """SC_Wing_LoadInfoRet (TUnstreamizerWing)."""
    err = r.i32()
    if err:
        return _error_or(err)
    out = dict(error=0, wing_id=r.u32(), cur_exp=r.u32(), transform_id=r.u32(), transform_time=r.u32())
    modes = []
    for _ in range(r.u16()):
        modes.append(dict(count=r.u32(), exp=r.u32(), price=r.u32(), small_crit=r.u32(), big_crit=r.u32()))
    out["modes"] = modes
    if modes:
        out["coin_count"], out["coin_exp"], out["coin_price"] = modes[0]["count"], modes[0]["exp"], modes[0]["price"]
    out["colorful_feather"] = r.u32()
    out["stone"] = r.u32()
    out["campaigns"] = [dict(id=r.u32(), cur_stage=r.u32(), history_stage=r.u32(), resets=r.u32())
                        for _ in range(r.u16())]
    return out


def _wing_common(r):
    """SC_Wing_CommonRet (TProcessorWing.ProcessorOnCommonRet)."""
    err = r.i32()
    if err:
        return _error_or(err)
    op = r.u32()
    n = r.i16()
    out = dict(error=0, op=op, n=n)
    if op in (1, 2) and n >= 11:
        out.update(crit_type=r.u32(), exp_gained=r.u32(), cur_exp=r.u32(), wing_id=r.u32(),
                   price=r.u32(), count_left=r.u32(), exp_per=r.u32(),
                   small_crits=r.u32(), big_crits=r.u32(),
                   colorful_feather=r.u32(), stone=r.u32())
    elif op == 7:
        if len(r.b) - r.p >= 8:
            out.update(colorful_feather=r.u32(), stone=r.u32())
        if len(r.b) - r.p >= 4:
            out["tail_hex"] = r.b[r.p:min(len(r.b), r.p + 24)].hex()
    elif op == 8:
        out["extra"] = r.u32()
        out["cur_stage"] = r.u32()
        cnt = r.i32()
        items = []
        for _ in range(max(0, cnt)):
            items.append((r.u32(), r.u32(), r.u32()))
        out["items"] = items
        if len(r.b) - r.p >= 8:
            out.update(colorful_feather=r.u32(), stone=r.u32())
    return out


def _illustrated_load_info(r):
    """SC_Illustrated_LoadInfoRet (TProcessorIllustrated.ProcessorOnLoadInfoRet)."""
    err = r.i32()
    if err:
        return _error_or(err)
    out = dict(error=0, chapter_count=r.u32(), exp=r.u32(),
               chapter_upgrades=r.u32(), gold_upgrades=r.u32())
    entries = []
    for _ in range(r.u16()):
        eid = r.u32()
        parts = [r.u32() for _ in range(r.u16())]
        entries.append(dict(id=eid, parts=parts))
    out["entries"] = entries
    return out


def _beast_put_take(r):
    err = r.u32()
    if err:
        return _error_or(err)
    extra = r.u32() if len(r.b) - r.p >= 4 else 0
    return dict(error=0, extra=extra)


DECODERS.update({
    "SC_TongLingZhenXingPut_Back": _beast_put_take,
    "SC_TongLingZhenXingTake_Back": _beast_put_take,
    "Jade_SC_Load_User_Ret": lambda r: dict(cur_exp=r.i32(), cur_level=r.i32(), cur_use_count=r.i32()),
    "Jade_SC_Level_Up_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, cur_exp=r.i32(), cur_use_count=r.i32()))(r.i32()),
    "Jade_SC_Active_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, cur_exp=r.i32(), cur_level=r.i32()))(r.i32()),
    "SC_Wing_LoadInfoRet": _wing_load_info,
    "SC_Wing_CommonRet": _wing_common,
    "SC_Illustrated_LoadInfoRet": _illustrated_load_info,
    "SC_Illustrated_UpgradeRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0))(r.i32()),
    "SC_Illustrated_ExchangeRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0))(r.i32()),
    "S2C_Awaken_Exchange_Idolum_Info": lambda r: _error_or(r.u32(), error=0),
    "SC_Organization_ShowRet": _tree,
    "SC_Organization_PickUserFruitRet": _fruit_pick,
    "SC_Organization_AddExpRet": _tree_inject,
    "SC_Mentorship_LoadBaseDataRet": _mentorship,
    # SalaryState = (byte == 0): 0 = claimable (0xFF all 10-22 afternoon, 0x00 at the 10-23 00:02 login)
    "SC_MilitaryRank_MilitaryRankInfoRet": lambda r: dict(rank=r.u32(), credit=r.u32(), salary_ready=r.i8() == 0),
    "SC_MilitaryRank_ReceiveSalaryRet": lambda r: dict(result=r.i8()),
    # a promotion's reply (11-24 12:03 live: 00 | 0263e0b4 = rank 40100020): [u8 result][u32 new rank] ...
    "SC_MilitaryRank_UpgradeRet": lambda r: dict(result=r.u8(), rank=r.u32()),
    "SC_Enter_Arena": _arena_update,                       # same layout as SC_Arena_Update
    "SC_Arena_GetReward_Ret": lambda r: _error_or(r.u32(), done=True),
    "SC_CrossServerWar_EntrantStatus": lambda r: dict(today_is_join=r.u8()),
    # Guild Vault (TProcessorOrganization.PerformPacket_SC_Organization_LoadGulidDepotRet, sent when
    # the Vault tab opens; the reply to an assignment lists what went): [u32 error][i16 n] x
    # [u32 uid hi][u32 uid lo][u32 template][u32 quantity]
    "SC_Organization_LoadGulidDepotRet": lambda r: (lambda e: _error_or(e) if e else dict(items=[
        dict(uid=(r.u32(), r.u32()), template=r.u32(), quantity=r.u32()) for _ in range(r.i16())]))(r.u32()),
    "SC_Organization_AssignGulidDepotRet": lambda r: (lambda e: _error_or(e) if e else dict(items=[
        dict(uid=(r.u32(), r.u32()), template=r.u32(), quantity=r.u32()) for _ in range(r.i16())]))(r.u32()),
    # TProcessorCrossServerWar.PacketPerform_SC_EliteApplyRet (the Join button): [u32 error], 0 = in
    "SC_CrossServerWar_EliteApplyRet": lambda r: _error_or(r.u32(), applied=True),
    # TProcessorCrossServerWar.PacketPerform_SC_EliteToastRet (Plum Wine toast): [u32 error], 0 = ok
    "SC_CrossServerWar_EliteToastRet": lambda r: _error_or(r.u32(), toasted=True),
    "SC_CrossServerWar_SeasonStatusRet": lambda r: dict(status=r.u32(), start=r.u32(), end=r.u32(),
                                                        next_start=r.u32(), battle=r.u32()),
    "SC_TopTeam_Left_Btl_Cnt_Ret": lambda r: (lambda e: _error_or(e) if e else dict(rest=r.u32()))(r.u32()),
    "SC_TopTeam_Sys_Open_Ret": lambda r: dict(status=r.u32()),     # 2 opened, 3 closed, 1/4 window, 0 no
    "S2C_World_Tree_Get_Info": lambda r: dict(online=r.u32(), offline=r.u32(), server_time=r.u32(),
        bonus_end=r.u32(), begin=r.u32(), x=r.u32(), props=r.u32(), tree_exp=r.u32(), tree_level=r.u32(),
        watering=r.u32(), rain=r.u32(), state=r.u32()),
    "SC_Organization_ChangeActivityRet": lambda r: dict(type=r.i8(), status=r.i8()),
    "SC_Organization_ActivityStatusRet": lambda r: dict(status={t: r.i8() for t in (2, 4, 5, 6, 7, 8, 9)}),
    # TUnstreamizerRamen.UnstreamizationPerform: our shop, then UnstreamizationFriendRamen: [u16 n] x
    # ([u32 uid hi][u32 uid lo][u32 sends][u32 level][u32 exp]) = the friend panel's shops
    "SC_Ramen_QueryInfoRet": lambda r: (lambda e: _error_or(e) if e else dict(level=r.u32(), exp=r.u32(),
        sends=r.u32(), bowls=r.u32(), send_cd=r.u32(), friends=[dict(uid=(r.u32(), r.u32()), sends=r.u32(),
        level=r.u32(), exp=r.u32()) for _ in range(r.u16())]))(r.u32()),
    "SC_Counter_CounterRet": lambda r: dict(counters={k: v for k, v in ((r.u32(), r.u32()) for _ in range(r.u16()))}),
    "SC_Enter_KillHeros": lambda r: (lambda e: _error_or(e) if e else dict(rounds=[
        dict(round=r.u32(), entered=r.i8(), resets=r.i8()) for _ in range(r.i16())]))(r.i32()),
    "SC_LOBBY_KillHeros_Notify": lambda r: dict(rounds=[
        dict(round=r.u32(), entered=r.i8(), resets=r.i8()) for _ in range(r.i16())]),
})


# ---- Occult Techniques, Treasure Hunt, Ninja Crusade (decoded 10-26 from the client and checked
# against the stored payloads; every byte read but the 1-4 trailing ones all messages carry)
# Occult Techniques / Gather Spirits (TProcessorNijiaMystic; docs/occult.md)
_OCC = lambda r: [r.u32() for _ in range(r.i16())]   # [i16 n] n x u32

# PerformPacket_SC_InitRet (login, after CS_NijiaMystic_InitReq): no error field.
# spirits: 9 totals, index 0 Universe, 1 Fire .. 8 Wood; ids: 8 technique ids (key+1)*1e6 + level;
# orbs: the 8 ring slots, orb id prefix*1e6 + level (prefix 9 = Universe), 0 = empty;
# resets_today = FlushTimes (free while < 3: TConfigValue 60500101 has 3 zeros);
# harvests_today = CollectTimes (never read by the client; 4 after 4 harvests on 10-26)
def _occult_init(r):
    out = dict(spirits=_OCC(r), ids=_OCC(r), equipped=r.u32(), orbs=_OCC(r),
               resets_today=r.u32(), harvests_today=r.u32())
    out["free_resets_left"] = max(3 - out["resets_today"], 0)
    return out

DECODERS.update({
    "SC_NijiaMystic_InitRet": _occult_init,
    # PerformPacket_SC_CollectRecordRet (after CS_NijiaMystic_CollectRecordReq): no error field.
    "SC_NijiaMystic_CollectRecordRet": lambda r: (lambda orbs, resets, harvests: dict(
        orbs=orbs, resets_today=resets, harvests_today=harvests, free_resets_left=max(3 - resets, 0)
    ))(_OCC(r), r.u32(), r.u32()),
    # PerformPacket_SC_CollectResetRet: [u32 err][i16 n=8] n x [u32 orb id]; the client adds 1 to
    # FlushTimes itself. 794 = orbs still on the ring.
    "SC_NijiaMystic_CollectResetRet": lambda r: (lambda e: _error_or(e) if e else dict(orbs=_OCC(r)))(r.u32()),
    # PerformPacket_SC_CollectTask (= the Harvest reply): [u32 err][i16 n] n x [u32 spirit total];
    # the client then empties all 8 slots. The server sends n = 0 (10-26 05:02): the new totals come
    # in SC_NijiaMystic_EffectRecordRet, pushed just before it. 795 = nothing to harvest.
    "SC_NijiaMystic_CollectRet": lambda r: (lambda e: _error_or(e) if e else dict(spirits=_OCC(r)))(r.u32()),
    # PerformPacket_SC_EffectRecordRet: no error; spirits, technique ids, equipped (a push, e.g. before CollectRet)
    "SC_NijiaMystic_EffectRecordRet": lambda r: dict(spirits=_OCC(r), ids=_OCC(r), equipped=r.u32()),
    # PerformPacket_SC_UpgradeRet: [u32 err][u32 mystic_id][i16 n] n x [u32 spirits]
    "SC_NijiaMystic_UpgradeRet": lambda r: (lambda e: _error_or(e) if e else dict(mystic_id=r.u32(), spirits=_OCC(r)))(r.u32()),
})

# ---- Treasure Hunt (TProcessorTreasureMap; TUnstreamizerTreasureMap)
def _tm_hero(r):
    """UnstreamizeTreasureMap_FightHero, one map hero. last_time = Unix seconds the hunt started
    (StartRet 10-26 04:13:12.371 carried 1793002392); the window counts down
    Digging[quality].Digtime (1200 s for all five maps) - (300 s, TConfigValue 60150004, if won)
    - (now - last_time)."""
    uid = (r.u32() << 32) | r.u32()
    return dict(uid=uid, user_index=r.u8(), hero=r.u32(), nick=_str(r), military=r.u32(),
                level=r.u16(), guild=_str(r), dial_won=bool(r.u8()), last_time=r.u32(),
                robbed=r.u8(), quality=r.u32())

def _tm_report(r):
    return dict(nick=_str(r), star=r.u32(), robber=_str(r), robber_star=r.u32(), quality=r.u32())

def _treasure_map(r):
    """[u32 err] then UnstreamizationBaseInfo [u8 hunts_used][u8 refreshes_used][u32 quality =
    the offered map, Digging id 101 Death Coffin .. 105 Golem Treasure][u8 hunting][u8 robberies],
    [u16 n] n x hero, [u16 m] m x report. Limits: 5 hunts (60150014), 4 robberies (60150013);
    refreshes 60150006 = 5 silver (1,000 each) then 10 gold (10 each): "Silver Refresh(N)" with
    N = 5 - refreshes_used, then "Gold Refresh(15 - refreshes_used)"."""
    e = r.u32()
    if e:
        return _error_or(e)
    out = dict(hunts_used=r.u8(), refreshes_used=r.u8(), quality=r.u32(), hunting=bool(r.u8()),
               robberies=r.u8())
    out["heroes"] = [_tm_hero(r) for _ in range(r.u16())]
    out["reports"] = [_tm_report(r) for _ in range(r.u16())]
    out["hunts_left"] = max(5 - out["hunts_used"], 0)
    out["silver_refreshes_left"] = max(5 - out["refreshes_used"], 0)
    return out

DECODERS.update({
    # TProcessorLobby.PacketPerform_SC_Enter_TreasureMap -> TProcessorTreasureMap.PacketPerform_SC_Enter_TreasureMap
    "SC_Enter_TreasureMap": _treasure_map,
    # TProcessorTreasureMap.PacketPerform_SC_TreasureMap_UpdataUserBaseInfo: same Unstreamize
    "SC_TreasureMap_UpdataUserBaseInfo": _treasure_map,
    # PacketPerform_SC_TreasureMap_StartRet: [u32 err][u16 n] n x hero (the client sets hunting, hunts_used += 1)
    "SC_TreasureMap_StartRet": lambda r: (lambda e: _error_or(e) if e else dict(
        heroes=[_tm_hero(r) for _ in range(r.u16())]))(r.u32()),
    # PacketPerform_SC_TreasureMap_RefreshRet: [u32 err][u32 new quality]; refreshes_used += 1 client-side
    "SC_TreasureMap_RefreshRet": lambda r: (lambda e: _error_or(e) if e else dict(quality=r.u32()))(r.u32()),
    # PacketPerform_SC_TreasureMap_UpdataMapHero: [u32 err][u16 n] n x hero
    "SC_TreasureMap_UpdataMapHero": lambda r: (lambda e: _error_or(e) if e else dict(
        heroes=[_tm_hero(r) for _ in range(r.u16())]))(r.u32()),
})

# ---- Ninja Crusade (TProcessorGroupBattle.PerformPacket_SC_LeagueInfoNtf_Ret; sent at login after
# TProcessorAccount's CS_GroupBattlt_LeagueInfoNtf_Req). No error field.
# [i16 PVPTimes][i16 PVETimes = "Battles left today: %0" (FORMAT_RestPlayCount)][u32 HonorPoint]
# [i16 n] n x [u32 TLeagueMapPve id the server has open]. Ring 23 = pve_left > 0.
DECODERS["SC_GroupBattlt_LeagueInfoNtf_Ret"] = lambda r: dict(
    pvp_left=r.i16(), pve_left=r.i16(), honor=r.u32(), levels=[r.u32() for _ in range(r.i16())])


# ---- Global Arena, Ninja Training, Transformation, Yggdrasil doll, Top Kages practice (decoded
# 10-26 from the client and checked against the stored payloads)
def _world_match_info(r):
    """TProcessorWorldMatch.PerformPacket_SC_Info -> TUnstreamizerWorldMatch.UnstreamizerWorldMatchReport:
    [i32 ? (unused)][i32 CurTimes = "Challenges Chance : N"][i32 WinCount][i32 FBuyCnt], then [i16 n] x
    [utf rival][u8 0 = we attacked][i16 rank change][u32 when, Unix s][utf report id]."""
    out = dict(unknown=r.i32(), chances=r.i32(), wins=r.i32(), bought=r.i32())
    out["reports"] = [dict(rival=_str(r), we_attacked=r.u8() == 0, rank_change=r.i16(), when=r.u32(),
                           report=_str(r)) for _ in range(r.i16())]
    return out


def _world_match_user(r):
    """TProcessorWorldMatch.PerformPacket_SC_UserInfo -> UnstreamizeInquirePlayerInfo: [i16 n] x ([u32 uid hi]
    [u32 uid lo][utf server][utf name][u32 level][u32 power][u32 pet][i16 m x u32 heroes][u32 hero][u32 rank];
    our own plate included), [i32 SelfRank][i32 RewardConditon]; the chest glows if cond & 1 on day
    12/13/27/28 (IfDuringAwardPeriod)."""
    players = []
    for _ in range(r.i16()):
        o = dict(uid=(r.u32(), r.u32()), server=_str(r), name=_str(r))
        lv = r.u32()
        o.update(level=lv % 1000, ri=lv // 1000, power=r.u32(), pet=r.u32())
        o["heroes"] = [r.u32() for _ in range(r.i16())]
        o.update(hero=r.u32(), rank=r.u32())
        players.append(o)
    rank, cond = r.i32(), r.i32()
    return dict(rank=rank, reward_condition=cond, reward_ready=bool(cond & 1),
                me=next((p for p in players if p["rank"] == rank), None),
                rivals=sorted((p for p in players if p["rank"] != rank), key=lambda p: p["rank"]))


def _challenge_camp(r):
    """TProcessorChallengeCamp.PerformPacket_SC_ChallengeCamp_Info_Ret -> TUnstreamizerChallengeCamp:
    [i32 err][u16 n] x [i32 stage][i32 Status][i32 SpecialStatus][i32 BattleStatus][i32 LimitCount][i32 BuyCount].
    attempts = that stage's "Challenge Attempts"; battle -1 locked / 0 open / 1 cleared; status 1 = reward taken."""
    err = r.i32()
    if err:
        return _error_or(err)
    return dict(stages=[dict(id=r.i32(), status=r.i32(), special=r.i32(), battle=r.i32(), attempts=r.i32(),
                             buy=r.i32()) for _ in range(r.u16())])


def _copy_heroes(r):
    """TProcessorCopyClassroom.PerformPacket_SC_Copy_LoadingHeroListRet -> TUnstreamizerCopyHero: [u16 n] x
    [u32 card][u8 State (1 = transformed now)]. Free tries: SC_Counter_CounterRet id 1 (300004 bought left)."""
    return dict(cards={c: s for c, s in ((r.u32(), r.u8()) for _ in range(r.u16()))})


RISK_TOY_FREE = (1, 0, 0)   # TConfigValue 90800004 EverydayRiskCount; 90800005 ticket cost [1, 9, 25]


def _risk_toy(r):
    """TProcessorWindowTheWorldTree.PACKETID_S2C_RISK_TOY_GET_USER_INFO: [u32 tickets][3 x u32 played today]
    [u32 progress (0 = no game)][u32 mode 1-3][u32 SystemBid][i16 n x (u32,u32)][i16 m x (u32 Unix s, u32 silver)];
    free = EverydayRiskCount - played (DuoTasking_ChangeType.UpdateFreeCount)."""
    out = dict(tickets=r.u32(), played=[r.u32(), r.u32(), r.u32()], progress=r.u32(), mode=r.u32(), offer=r.u32())
    out["free"] = [max(0, f - p) for f, p in zip(RISK_TOY_FREE, out["played"])]
    out["opened"] = [(r.u32(), r.u32()) for _ in range(r.i16())]
    out["records"] = [(r.u32(), r.u32()) for _ in range(r.i16())]
    return out


def _tree_settle(r):
    """TProcessorWindowTheWorldTree.PACKETID_S2C_World_Tree_Get_Calcu_Info ("Settle rewards"): [u32 err] then
    seconds and u64 EXP (hi, lo): online, drop, VIP, bought, Kaguya; total exp, treePower, total time, base, level."""
    err = r.u32()
    if err:
        return _error_or(err)
    def u64():
        return (r.u32() << 32) | r.u32()
    return dict(online_s=r.u32(), online_exp=u64(), drop_s=r.u32(), vip_s=r.u32(), vip_exp=u64(),
                buy_s=r.u32(), buy_exp=u64(), kaguya_s=r.u32(), kaguya_exp=u64(), exp=u64(), energy=r.u32(),
                total_s=r.u32(), base_exp=u64(), tree_level=r.u32())


def _seven_king_respect(r):
    """TProcessorSevenKing.PacketPerform_SC_RespectRet: [u32 err][u32 soul id (index = id % 100)][u32 gained]
    [u32 crit][u8 one-key]. Free practice = SC_Enter_SevenKing flags[kage] == 0 (not in this message)."""
    err = r.u32()
    if err:
        return _error_or(err)
    soul = r.u32()
    return dict(soul=soul, index=soul % 100 if soul % 100 < 8 else 0, gained=r.u32(), crit=r.u32(),
                one_key=bool(r.u8()))


DECODERS.update({
    "SC_WorldMatch_Info": _world_match_info,
    "SC_WorldMatch_UserInfo": _world_match_user,
    "SC_ChallengeCamp_Info_Ret": _challenge_camp,
    # PerformPacket_SC_ChallengeCamp_Fight_Ret: [u32 stage][i32 -> Status; 27090312 seen, meaning unknown]
    "SC_ChallengeCamp_Fight_Ret": lambda r: dict(stage=r.u32(), status=r.i32()),
    "SC_CopyHero_LoadingHeroRet": _copy_heroes,
    "S2C_RISK_TOY_GET_USER_INFO": _risk_toy,
    "S2C_World_Tree_Get_Calcu_Info": _tree_settle,
    "SC_SevenKing_RespectRet": _seven_king_respect,
})


# ---- More Events (the per-event open notices), their free sub-events, Daily Benefit, the guild,
# Road to Hokage, Eight Gates and the slave catch list (decoded 10-26 from the client, checked
# against the stored payloads; SC_CatWomen_LoadInfoRet from the code only: none stored yet)
EVENT_IDS = {28: "happy_scratch", 55: "ferris_wheel", 59: "egg_smash", 61: "ancient_treasure",
             71: "stamp_spree", 76: "wheel_of_fate", 79: "cats_giveback"}

# TProcessorActivityManager.PerformPacket_SC_OpenActiveRet: one per More Events item at login
# (and when one opens/closes): [u32 event (TYPE_NewActiveList_*)][u8 open][i32 end Unix s]
_event_open = lambda r: dict(event=r.u32(), open=r.u8() != 0, end=r.i32())


def _activity_info(r):
    """TProcessorActivityData.PacketPerform_SC_LoadActiviesInfoRet: the "Events" window's gift/rank
    activities (group = KEY_Activity_*: 1 online gift bag ... 30 level gift, 33 recharge ranking),
    not the More Events panel. [u16 n] x [u32 id][u32 group][u32 begin][u32 end][u8 on]."""
    return dict(rows=[dict(id=r.u32(), group=r.u32(), begin=r.u32(), end=r.u32(), on=r.u8() != 0)
                      for _ in range(r.u16())])


# PacketPerform_SC_ActivieStatusRet: [u16 n] x [u32 id][u32 group][i8 ActiveStatus]
_activity_status = lambda r: dict(rows=[dict(id=r.u32(), group=r.u32(), status=r.i8()) for _ in range(r.u16())])


def _event_head(r):
    """TProcessorActivityManager.PerformPacket_SC_LoadInfoRet: [i32 event][i32 error] (then the event's
    own ProcessorOnLoadInfoRet), [u32 begin][u32 end] Unix s."""
    out = dict(activity=r.i32())
    err = r.i32()
    if err:
        out["error"] = err
        return out, False
    out.update(begin=r.u32(), end=r.u32())
    return out, True


def _event_items(r):
    return [dict(type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.u16())]


def _happy_scratch(r):
    out, ok = _event_head(r)
    if not ok:
        return out
    out.update(desc=_str(r), free_points=r.u32(), free_status=r.i32(), points=r.u32(), gold=r.u32(),
               gold_rate=r.u32(), point_rate=r.u32())
    out["tiers"] = [dict(credit=r.u32(), points=r.u32(), status=r.i32()) for _ in range(r.u16())]
    out["boxes"] = [dict(price=r.u32(), discount=r.u32(), items=_event_items(r)) for _ in range(r.u16())]
    return out


def _wheel_items(r):
    return [dict(fire=r.u32(), new=r.u32(), type=r.u32(), id=r.u32(), qty=r.u32()) for _ in range(r.i16())]


def _ferris_wheel(r):
    out, ok = _event_head(r)
    if not ok:
        return out
    out["desc"] = [_str(r) for _ in range(r.i16())]
    out.update(gold_spins=r.u32(), today=r.u32(), max=r.u32(), free=r.u32(), gold_add=r.u32(),
               recharge_gold=r.u32(), free_other=r.u32())
    out["gold_prizes"], out["coupon_prizes"] = _wheel_items(r), _wheel_items(r)
    out["news"] = []
    for _ in range(r.u16()):
        nick = _str(r)
        out["news"].append(dict(nick=nick, type=r.u32(), id=r.u32(), qty=r.u32(), source=r.u32(), t=r.u32()))
    return out


def _ancient_treasure(r):
    out, ok = _event_head(r)
    if not ok:
        return out
    out["desc"] = [_str(r) for _ in range(r.i16())]
    out.update(game_status=r.i32(), sign_status=r.i32(), cell=r.u32(), surprise_status=r.i32())
    out["cells"] = [dict(cell=r.u32(), kind=r.u32(), type=r.u32(), id=r.u32(), qty=r.u32())
                    for _ in range(r.i16())]
    return out


def _cats_giveback(r):
    out, ok = _event_head(r)
    if not ok:
        return out
    out["desc"] = [_str(r) for _ in range(r.i16())]
    out.update(total_recharge=r.u32(), recharge=r.u32(), server_recharge=r.u32(), discount=r.u32(),
               daily_status=r.i32(), daily_items=_event_items(r))
    return out


def _daily_welfare(r):
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(world_level=r.u32(), boxes={r.u32(): r.i32() for _ in range(r.u16())})


def _wash_beast_ret(r):
    err = r.u32()
    if err:
        return _error_or(err)
    uid = (r.u32(), r.u32())
    return dict(uid=uid, attrs=[(r.u32(), r.u32()) for _ in range(r.u16())])


def _wash_beast_confirm_ret(r):
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(uid=(r.u32(), r.u32()), confirm=r.u32())


def _retrieve(r):
    rows = [dict(times=r.u32(), module=r.u32(), status=r.u32()) for _ in range(r.i16())]
    return dict(rows=rows, retrievable=sum(x["status"] == 1 for x in rows), end_timer=r.i32(), offdays=r.i32())


def _guild_donate(r):
    err = r.u32()
    return _error_or(err) if err else dict(contribution=r.u32(), exploit=(r.u32() << 32) | r.u32(), funds=r.u32())


def _guild_info(r):
    out = dict(guild=r.u32())
    if out["guild"]:
        out.update(name=_str(r), family=r.i16(), funds=r.u32(), leader=_str(r), level=r.u32(),
                   contribution=r.u32(), members=r.u32(), exploit=(r.u32() << 32) | r.u32(),
                   notice=_str(r), power=r.i8())
        out["bonuses"] = [dict(type=r.u32(), level=r.u32()) for _ in range(r.i16())]
    return out


def _hokage_shown(r):
    out = dict(task=r.u32(), count=r.u32(), status=r.i8())
    out["stages"] = [dict(reward=r.i8(), complete=r.i8()) for _ in range(r.u16())]
    out["receivable"] = any(s["reward"] for s in out["stages"])
    return out


def _hokage_tasks(r):
    err = r.u32()
    if err:
        return _error_or(err)
    out = dict(group=r.u32())
    out["tasks"] = [dict(id=r.u32(), status=r.i8(), count=r.u32(), reward=r.i8(), vip_reward=r.i8())
                    for _ in range(r.u16())]
    out["bought"] = [r.i8() for _ in range(r.u16())]
    out["receivable"] = [t["id"] for t in out["tasks"] if t["status"] == 2 and t["reward"] == 0]
    return out


def GATE_NEED(node):
    """Vigor the Eight Gates node needs (TEightInnerGates_Attr.Consumption, checked against all 192
    rows): 40 x the gate (24 nodes each) x the node's place in it."""
    return 40 * ((node - 10000001) // 24 + 1) * ((node - 10000001) % 24 + 1)


def _gate_boxes(r):
    boxes = []
    for _ in range(r.i16()):
        box = r.u32()
        boxes.append(dict(box=box, prizes=[dict(type=r.i16(), id=r.u32(), qty=r.u32()) for _ in range(r.i16())]))
    return boxes


def _gates_blast(r):
    err = r.u32()
    return _error_or(err) if err else dict(boxes=_gate_boxes(r))


def _gates_blast_award(r):
    return dict(boxes=_gate_boxes(r), flag=r.u32(), vigor=r.u32())


def _catch_list(r):
    err = r.u32()
    if err:
        return _error_or(err)
    return dict(players=[dict(list=r.u8(), uid=(r.u32(), r.u32()), name=_str(r), level=r.u16(), guild=_str(r),
                              identity=r.u8(), slaves=r.u16(), interact_cd=r.u32(), master=_str(r))
                         for _ in range(r.i16())])


DECODERS.update({
    "SC_BaseActivity_OpenActivityRet": _event_open,
    "SC_Activity_LoadActivityInfoRet": _activity_info,
    "SC_Activity_ActivityStatusRet": _activity_status,
    "SC_GuaGuaLe_LoadInfoRet": _happy_scratch,
    "SC_FerrisWheel_LoadInfoRet": _ferris_wheel,
    "SC_AncientTreasure_LoadInfoRet": _ancient_treasure,
    "SC_CapsuleToys_LoadInfoRet": _capsule_toys,
    "SC_CatWomen_LoadInfoRet": _cats_giveback,
    "SC_COMMON_ChangeStatusRet": lambda r: dict(
        entries=[dict(pos=r.u32(), type=r.u32(), status=r.u32()) for _ in range(r.i16())]),
    "SC_OrganizationWar_CommandRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cmd=r.u32(), status=r.i32()))(r.u32()),
    "SC_DailyWelfare_LoadInfo_Ret": _daily_welfare,
    "SC_DailyGetBackRecordRet": _retrieve,
    "SC_DailyGetBackGroupRewardRet": lambda r: _error_or(r.u32(), ok=True),
    "SC_Reward_NewInfo": lambda r: dict(last_id=r.u32(), month=r.u32(), claimable=r.u32(), total_days=r.u32()),
    "SC_Reward_NewGet": lambda r: _error_or(r.u32(), claimed=True),
    "SC_WashBeast_Ret": _wash_beast_ret,
    "SC_WashBeastConfirm_Ret": _wash_beast_confirm_ret,
    "SC_TongLingGet_Back": lambda r: (lambda e: _error_or(e) if e else dict(error=0, slot=r.u32(), exp=r.u32()))(r.u32()),
    "SC_TavernRecruitRet": _tavern_recruit,
    "SC_NinjaRelation_Get_Hero_Ret": _ninja_relation_info,
    "SC_NinjaRelation_Add_Exp_Ret": _ninja_relation_add_exp,
    "SC_NinjaReincarnation_Emergence_Ret": _reincarnation_ret,
    "SC_Rune_UpgradeRet": lambda r: _error_or(r.i32(), upgraded=True),
    "SC_Rune_RefinedRet": _rune_refined_ret,
    "SC_Emblem_Info_Ret": lambda r: dict(
        emblems=[dict(id=r.i32(), type=r.i32(), name=_str(r), unlock=r.i32()) for _ in range(r.i16())],
        emblem_id=r.i32(), ring_id=r.i32(), emblem_num=r.i32(), ring_exp=r.i32(), currid=r.i32()),
    "SC_Emblem_Upgrade_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, ring_id=r.i32(), ring_exp=r.i32()))(r.i32()),
    "SC_Emblem_Update_Ret": lambda r: dict(emblem_id=r.i32(), name=_str(r)),
    "SC_Emblem_Unlock_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, emblem_id=r.i32(), ok=True))(r.i32()),
    "SC_Emblem_Set_Ret": lambda r: dict(emblem_id=r.i32(), ok=True),
    # Wave T.2: Ten-Tail wallet/activity
    "SC_TenTail_LoadInfoRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, identify=r.u32(), begin=r.u32(), end=r.u32(), pay_end=r.u32(),
        name=_str(r), tab=_str(r), desc=_str(r), desc2=_str(r),
        cur_soul=r.u32(), cur_tentail=r.u32(), exchange_scale=r.u32(), fire_color=r.u32(),
        rewards=[dict(id=r.u32(), status=r.i8(), color=r.u32()) for _ in range(r.u16())],
        display_soul=[r.u32() for _ in range(r.u16())],
        real_soul=[r.u32() for _ in range(r.u16())],
        cert=[r.u32() for _ in range(r.u16())],
        display_tentail=[r.u32() for _ in range(r.u16())],
        real_tentail=[r.u32() for _ in range(r.u16())]))(r.i32()),
    "SC_TenTail_GetRewardRet": lambda r: _error_or(r.i32(), claimed=True),
    # Wave T.2: Blood Limit (act=33, FBB_*)
    "FBB_S2C_LoadDB_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, free_blood=r.u32(), free_btn=r.u32(), debris_id=r.u32(), debris_num=r.u32(),
        bag_cap=r.u32(), debris_hi=r.u32(), debris_lo=r.u32(),
        fives=[dict(idx=r.u32(), state=r.u32()) for _ in range(r.u16())],
        numen=[dict(id=r.u32(), hi=r.u32(), lo=r.u32()) for _ in range(r.u16())],
        bag=[dict(pos=r.u32(), id=r.u32(), exp=r.u32(), lv=r.u32(), qual=r.u32(), hi=r.u32(), lo=r.u32()) for _ in range(r.u16())],
        mounted=[dict(hero=r.u32(), pos=r.u32(), id=r.u32(), exp=r.u32(), lv=r.u32(), qual=r.u32(), hi=r.u32(), lo=r.u32()) for _ in range(r.u16())]))(r.u32()),
    "FBB_S2C_PickUp_Ret": lambda r: _error_or(r.u32(), ok=True),
    "FBB_S2C_SaleOut_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, sold=[dict(unk=r.u32(), hi=r.u32(), lo=r.u32()) for _ in range(r.i16())]))(r.u32()),
    "FBB_S2C_Devour_Ret": lambda r: _error_or(r.u32(), ok=True),
    "FBB_S2C_Exchange_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, debris_id=r.u32(), debris_num=r.u32()))(r.u32()),
    "FBB_S2C_AddSync_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, op=r.u32(), hero=r.u32(), pos=r.u32(), id=r.u32(),
        exp=r.u32(), lv=r.u32(), qual=r.u32(), hi=r.u32(), lo=r.u32()))(r.u32()),
    "FBB_S2C_DeleteSync_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, hero=r.u32(), hi=r.u32(), lo=r.u32()))(r.u32()),
    "FBB_S2C_EquipOn_Ret": lambda r: _error_or(r.u32(), ok=True),
    "FBB_S2C_EquipOff_Ret": lambda r: _error_or(r.u32(), ok=True),
    "FBB_S2C_OnekeySync_Ret": lambda r: (lambda e: _error_or(e) if e else (lambda mi, ni, fb, fn, bid: dict(
        error=0, master_idx=mi, next_idx=ni, free_blood=fb, free_btn=fn, id=bid,
        hi=r.u32() if bid else 0, lo=r.u32() if bid else 0))(
        r.u32(), r.u32(), r.u32(), r.u32(), r.u32()))(r.u32()),
    # Wave T.2: Epic Equip (act=34, TransmigrationTrial)
    "SC_TransmigrationTrial_BaseInfo_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0,
        camps=[dict(camp_id=r.u32(), cur=r.u32(), best=r.u32(), resets=r.u32()) for _ in range(r.u16())],
        scores={r.u32(): r.u32() for _ in range(r.u16())}))(r.u32()),
    "SC_TransmigrationTrial_Challenge_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, stage=r.u32(), score_type=r.u32(), score_delta=r.u32()))(r.u32()),
    "SC_TransmigrationTrial_ChangeFragment_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, src_id=r.u32(), src_val=r.u32(), dst_id=r.u32(), dst_val=r.u32()))(r.u32()),
    "SC_TransmigrationTrial_AutoFight_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, camp_id=r.u32(), stage=r.u32(),
        items=[(r.u16(), r.u32(), r.u32()) for _ in range(r.u16())]))(r.u32()),
    "SC_TransmigrationTrial_MakeEquip_Ret": lambda r: _error_or(r.u32(), ok=True),
    "SC_TransmigrationTrial_EquipGodCast_Ret": lambda r: _error_or(r.u32(), ok=True),
    # Wave T.2: Transmigration Accessory (act=37)
    "SC_TransmigrationAccessory_BaseInfo_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0,
        camps=[dict(camp_id=r.u32(), cur=r.u32(), best=r.u32(), resets=r.u32()) for _ in range(r.u16())]))(r.u32()),
    "SC_TransmigrationAccessory_Challenge_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, stage=r.u32()))(r.u32()),
    "SC_TransmigrationAccessory_AutoFight_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, camp_id=r.u32(), stage=r.u32(),
        items=[(r.u16(), r.u32(), r.u32()) for _ in range(r.u16())]))(r.u32()),
    "SC_TransmigrationAccessory_MakeAccessory_Ret": lambda r: _error_or(r.u32(), ok=True),
    "SC_TransmigrationAccessory_AccessoryLevelup_Ret": lambda r: _error_or(r.u32(), ok=True),
    "SC_TransmigrationAccessory_AccessoryUpgrade_Ret": lambda r: _error_or(r.u32(), ok=True),
    # Wave T.3: Single battle result + Chakra Nature (TProcessorWuxing)
    "SC_SingleBattleResult": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, win=bool(r.u8())))(r.i32()),
    "SC_Elements_Info_Ret": lambda r: dict(
        heroes=[dict(hero=r.u32(), bit=r.u32(), point=r.u32()) for _ in range(r.i16())],
        elements=[dict(element=r.u32(), exp=r.u32()) for _ in range(r.i16())]),
    "SC_Elements_AddPoint_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, hero=r.u32(), delta=r.u32()))(r.u32()),
    "SC_Elements_LevelUp_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, element=r.u32(), exp=r.u32()))(r.u32()),
    "SC_Elements_Active_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, hero=r.u32(), element=r.u32()))(r.u32()),
    # Wave T.2: Undertown / Dungeons (act=40)
    "S2C_Dungeons_Get_BaseInfo": lambda r: dict(
        last_floor=r.u32(), best_floor=r.u32(), rest_count=r.u32(),
        buy_count=r.u32(), cost_count=r.u32(), awaken_soul=r.u32()),
    "S2C_Dungeons_FightBoss": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, floor=r.u32(), win=r.u32()))(r.u32()),
    "S2C_Dungeons_Occupation_Tower": lambda r: _error_or(r.u32(), ok=True),
    "S2C_Dungeons_Get_Practise_Award": lambda r: _error_or(r.u32(), ok=True),
    "S2C_Dungeons_Get_Practise_Info": lambda r: dict(
        entries=[dict(drop_time=r.u32(), all_time=r.u32(), type=r.u8(), name=_str(r),
                      awards=[(r.i16(), r.u32(), r.u32()) for _ in range(r.i16())]) for _ in range(r.i16())]),
    "S2C_Dungeons_Get_Drop": lambda r: dict(
        ts=r.u32(), items=[(r.i16(), r.u32(), r.u32()) for _ in range(r.i16())]),
    # Wave T.2+T.3: Alien Invasion / Plane (act=46)
    "SC_Plane_LoadRet": lambda r: dict(
        stages=[dict(id=r.u32(), status=r.u32()) for _ in range(r.i16())],
        catalog=[dict(id=r.u32(), val=r.u32()) for _ in range(r.i16())]),
    "SC_Plane_AllCleanRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, stages=[r.u32() for _ in range(r.i16())]))(r.i32()),
    "SC_Plane_FightRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, a=r.u32(), b=r.u32()))(r.i32()),
    "SC_Plane_CleanRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, stage=r.u32()))(r.i32()),
    "SC_Plane_ExchangeRet": lambda r: _error_or(r.i32(), ok=True),
    # Wave T.2: Taboo (act=35)
    "S2C_Taboo_Skill_Get_Bag": lambda r: dict(
        items=[dict(id=r.u32(), count=r.u32()) for _ in range(r.i16())]),
    "S2C_Taboo_Skill_Get_Learn": lambda r: dict(
        learned=[dict(skill_id=r.u32(), count=r.u32(), hero_id=r.u32()) for _ in range(r.i16())]),
    "S2C_Taboo_Skill_Use_Learn": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, skill_id=r.u32(), hero_id=r.u32()))(r.u32()),
    "S2C_Taboo_Skill_Use_Synth": lambda r: _error_or(r.u32(), ok=True),
    "S2C_Taboo_Tower_Get_Info": lambda r: dict(
        cur_stage=r.u32(), surplus=r.u32(),
        floors=[dict(stage_id=r.u32(), got=r.u32()) for _ in range(r.i16())]),
    "S2C_Taboo_Tower_Tower_Fight": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, refresh=r.u32()))(r.u32()),
    "S2C_Taboo_Tower_Auto_Fight": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, floors=[dict(floor_id=r.u32(), drops=[(r.i16(), r.u32(), r.u32()) for _ in range(r.i16())]) for _ in range(r.i16())]))(r.u32()),
    "S2C_Taboo_Tower_Get_Award": lambda r: _error_or(r.u32(), ok=True),
    "S2C_OnLineMicroLogin_Info": lambda r: dict(shown=r.u32(), tier=r.u32(), online=r.u32()),
    "S2C_OnLineMicroLogin_Get_Award": lambda r: _error_or(r.u32(), claimed=True),
    "SC_Organization_DonateRet": _guild_donate,
    "SC_Organization_GetGulidInfoRet": _guild_info,
    "SC_Organization_UpGradeRet": lambda r: (lambda e: _error_or(e) if e else dict(level=r.u32(), type=r.u32(), funds=r.u32()))(r.u32()),
    "SC_Organization_UpGradeGuildTechRet": lambda r: (lambda e: _error_or(e) if e else dict(type=r.u32(), level=r.u32(), exploit=(r.u32() << 32) | r.u32()))(r.u32()),
    "SC_Organization_GetCampRet": lambda r: (lambda e: _error_or(e) if e else dict(camps={r.u32(): r.u32() for _ in range(r.i16())}))(r.u32()),
    "SC_Organization_PickGuildFruitRet": lambda r: _error_or(r.u32(), picked=True),
    "SC_LeadLevelGifts_Reward": lambda r: (lambda e: _error_or(e) if e else dict(id=r.i32(), type=r.i32()))(r.i32()),
    "SC_TrainSoulResponse": lambda r: (lambda e: _error_or(e) if e else dict(soul=r.u32(), soul_exp=r.u32(), small_crit=r.u16(), big_crit=r.u16(), gain_exp=r.u32()))(r.u32()),
    "SC_Discord_CDKAwardRet": lambda r: _error_or(r.i32(), received=True),
    "SC_Heros_OneKeySwap": lambda r: _error_or(r.u32(), swapped=True),
    # Wave U.1: NewMall Tab 6 info, refresh, and buy replies
    "SC_NewMall_Get_Info": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0,
        rows=[dict(id=r.u32(), bought=r.u32()) for _ in range(r.i16())],
        has_refreshed=r.u32()))(r.u32()),
    "SC_NewMallRefrese_Ret": lambda r: _error_or(r.u32(), ok=True),
    "SC_NewMall_BuyGoods": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, bought=r.u32()))(r.u32()),
    "SC_NarutoRoad_LoadTaskRet": _hokage_shown,
    "SC_NarutoRoad_TaskDataRet": _hokage_tasks,
    "S2C_Eight_Inner_Gates_Open_Gates": lambda r: _error_or(r.u32(), opened=True),
    "S2C_Eight_Inner_Gates_Blast_Cliffs": _gates_blast,
    "S2C_Eight_Inner_Gates_Blast_Award": _gates_blast_award,
    "S2C_Eight_Inner_Gates_Blast_Double": lambda r: (lambda e: _error_or(e) if e else dict(a=r.u32(), kind=r.u32()))(r.u32()),
    "SC_Mentorship_CatchListRet": _catch_list,
})


def _awards(r):
    """[i16 n] x [i16 award type][u32 template][u32 count]: a reward list."""
    return [(r.i16(), r.u32(), r.u32()) for _ in range(r.i16())]


def _attrs(r):
    return [(r.u32(), round(r.f32(), 4)) for _ in range(r.i16())]


def _activity_b(r):
    out, ok = _event_head(r)
    if not ok:
        return out
    out["desc"] = _str(r)
    out["total_money"] = r.u32()
    boxes = []
    for idx in range(1, r.u16() + 1):
        st, pr, cpr, cnt, bcnt, pt, hot = (r.i32(), r.u32(), r.u32(), r.u32(), r.u32(), r.u32(), r.u32())
        d1, d2, d3 = _str(r), _str(r), _str(r)
        ityp, iid, iqty = r.u32(), r.u32(), r.u32()
        boxes.append(dict(idx=idx, status=st, price=pr, cur_price=cpr, count=cnt, buy_count=bcnt,
                          desc1=d1, desc2=d2, desc3=d3, item_type=ityp, item_id=iid, qty=iqty))
    out["boxes"] = boxes
    return out


def _lottery_info(r):
    out = dict(free_exp=r.u32(), gold_exp=r.u32(), point=r.u32(), next_time=r.u32(),
               stage=r.u32(), begin_time=r.u32(), end_time=r.u32(), vip_lv=r.u32())
    out["name"] = _str(r)
    out["desc"] = _str(r)
    out.update(one_price=r.u32(), ten_price=r.u32(), fifty_price=r.u32(), cd_time=r.u32(),
               get_point=r.u32(), get_progress=r.u32(), cost_progress=r.u32())
    return out


# The Lv.100 functions (docs/lv100-functions.md; layouts checked against the 10-25 live captures
# where one was seen). Each reply starts with [u32 error], 0 = OK.
DECODERS.update({
    # Samsara Land (TProcessorWindowRebirthRealmAllManager)
    # the login message SC_RebirthRealm_AttributeInitili_Ret has the base id (named SC_RebirthRealm)
    "SC_RebirthRealm": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, today_times=r.u32(), today_type=r.u32(), cur_custom=r.u32(), spins=r.u32(),
        six_samsara=r.u32(), gained=_attrs(r), wheel_today=_attrs(r)))(r.u32()),
    "SC_RebirthRealm_Combat_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_custom=r.u32(), win=r.u32(), spins=r.u32()))(r.u32()),
    "SC_RebirthRealm_turntable_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, attr=r.u32(), value=round(r.f32(), 4), spins=r.u32()))(r.u32()),
    "SC_RebirthRealm_Upgrade_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, six_samsara=r.u32()))(r.u32()),
    # Six Paths Arcanum (TProcessorWindowSixFairyMain)
    "SC_SixFairyMan_CustomsInitili_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_custom=r.u32(), reward_state=r.u32(), losses=r.u32(), awards=_awards(r),
        statue=r.u32()))(r.u32()),
    "SC_SixFairyMan_AttributeInitili_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, pet=r.u32(), exp=r.u32(), gold_times=r.u32()))(r.u32()),
    "SC_SixFairyMan_Combat_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_custom=r.u32(), win=r.u32()))(r.u32()),
    "SC_SixFairyMan_Practice_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, kind=r.u32(), small=r.u32(), big=r.u32(), pet=r.u32(), added=r.u32(), exp=r.u32(),
        times=r.u32()))(r.u32()),
    "SC_SixFairyMan_Breakthrough_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, kind=r.u32(), success=r.u32()))(r.u32()),
    "SC_SixFairyMan_GetReward_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, awards=_awards(r)))(r.u32()),
    # Forbidden Jutsu Lab = Blood Soul Purgatory (TProcessorWindowBloodSoulPurgatoryMain)
    "SC_BloodSoulPurgatory_Customs_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_custom=r.u32(), reward_taken=r.u32()))(r.u32()),
    # live 10-25: [i16 n] x [u32 soul id = type*1000000 + level][u32 exp][u32 gold practices], then
    # one [u32 silver practices today] for the whole lab (the popup's "Basic Research 0/5")
    "SC_BloodSoulPurgatory_Initili_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, souls=[dict(soul=r.u32(), exp=r.u32(), gold_times=r.u32()) for _ in range(r.i16())],
        silver_times=r.u32()))(r.u32()),
    "SC_BloodSoulPurgatory_Practice_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, kind=r.u32(), small=r.u32(), big=r.u32(), slot=r.u32(), soul=r.u32(), added=r.u32(),
        exp=r.u32(), times=r.u32()))(r.u32()),
    "SC_BloodSoulPurgatory_Combat_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_custom=r.u32(), win=r.u32()))(r.u32()),
    "SC_BloodSoulPurgatory_GetReward_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, awards=_awards(r)))(r.u32()),
    # Jinchuriki Awakening (AwakenLogicDate): per statue type 1-3, free-explore timer (Unix s) and
    # today's counts; the explore reply is [u32 error] then what it found
    # TProcessorOnLineLiBao.PACKETID_S2C_OnLineLiBao_InforMation (at login and after each claim):
    # [u32 shown (the town icon)][u32 tier: TDailyOnlineReward id, 0 = every tier taken today]
    # [u32 seconds online]; the tier is claimable once online reaches its NeedTime
    # (data/online_reward.json), the town timer's OnLineGiftTime - (tick + online)
    # TProcessorOnLineLiBao.PACKETID_S2C_OnLineLiBao_Get_Award: [u32 error]; on 0 the client asks for
    # the next tier (OnLine_Req -> S2C_OnLineLiBao_InforMation)
    "S2C_OnLineLiBao_Get_Award": lambda r: _error_or(r.u32(), claimed=True),
    # TProcessorSuperHero.HeroSLevel_SC_Enlist: [i32 error]; on 0 the client refreshes the Name Hall
    # (the new or advanced ninja itself arrives in a fresh SC_Account_CharInfoNtf)
    "SC_HeroSLevel_EnlistRet": lambda r: _error_or(r.i32(), enlisted=True),
    "S2C_OnLineLiBao_InforMation": lambda r: dict(shown=r.u32(), tier=r.u32(), online=r.u32()),
    # TProcessorBackpack.PACKETID_SC_Backpack_OnlineExtendInforMation_Ret -> the bag window's
    # SetTimeAndBegin: [u32 online slots taken][u32 seconds online toward the next][u32 level slots
    # taken]; the next online slot needs data/bag_ladders.json online[taken][1] seconds, the next
    # level slot main level >= level[taken][1] (TProcessorWindowUserAssets.UpdateTime/GetMainLevelNum)
    "SC_Backpack_OnlineExtendInforMation_Ret": lambda r: dict(online_taken=r.u32(), online_secs=r.u32(),
                                                               level_taken=r.u32()),
    "S2C_Awaken_Get_Idolum_Info": lambda r: dict(statues={t: dict(next_free=nf, redeemed=a, redeem_used=b,
        singles=c, bulks=d) for t, nf, a, b, c, d in
        [(r.u32(), r.u32(), r.u32(), r.u32(), r.u32(), r.u32()) for _ in range(r.i16())]}),
    "S2C_Awaken_Search_Idolum_Info": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, found=_awards(r)))(r.u32()),
    "S2C_Awaken_Get_Bag_Info": lambda r: dict(pieces=[(r.u32(), r.u32()) for _ in range(r.i16())], general=r.u32()),
    # a bag change after a synthesis/explore: [u32 id][u32 new total] (0 = gone)
    "S2C_Awaken_Change_Bag": lambda r: dict(id=r.u32(), count=r.u32()),
    "S2C_Awaken_Synthesis_Skill_Info": lambda r: (lambda e: _error_or(e) if e else dict(error=0, general=r.u32()))(r.u32()),
    # the equip / take-off reply (PACKETID_S2C_Awaken_OnOff_Skill_Info): [u32 error]
    "S2C_Awaken_OnOff_Skill_Info": lambda r: _error_or(r.u32(), done=True),
    "S2C_Awaken_Get_OnOff_Skill_Info": lambda r: dict(heroes={h: (sp, no) for h, sp, no in
        [(r.u32(), r.u32(), r.u32()) for _ in range(r.i16())]}),
    # Jinchuriki Battle (TProcessorSummonBattle; docs/jinchuriki-battle.md)
    "SC_SummonBattle_Field_Ret": lambda r: _summon_field(r),
    "SC_SummonBattle_Occupy_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, a=r.u32(), b=r.u32(), fight=r.u32()))(r.u32()),
    "SC_SummonBattle_Finish_Ret": lambda r: dict(seconds=r.u32(), points=r.u32()),
    "SC_SummonBattle_Buy_Ret": lambda r: _error_or(r.i32(), done=True),
    # Tournament Ninja Badge shop (TProcessorTopTeam): the balance, and a buy's [u32 error] then
    # (on 0) [u32 ?][u32 badges left]
    "SC_TopTeam_LoadPointShopInfo_Ret": lambda r: dict(points=r.u32()),
    "SC_TopTeam_Charge_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, x=r.u32(), points=r.u32()))(r.u32()),
    # Ninja Gacha (TProcessorRecruit; docs/gacha.md): card lists are [u16 n] x [u32 hero][u32 activated]
    # [u32 star][u32 copies]
    "SC_Recruit_Info_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cards=_cards(r), score=r.i32(), point=r.i32()))(r.i32()),
    "SC_Recruit_Draw_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, type=r.i32(), count=r.i32(), cards=_cards(r)))(r.i32()),
    "SC_Recruit_Activate_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, cards=_cards(r)))(r.i32()),
    "SC_Recruit_UpStar_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, cards=_cards(r)))(r.i32()),
    "SC_Recruit_WarOrder_Info_Ret": lambda r: dict(
        gifts=[dict(id=r.u32(), reward=r.i32(), top_reward=r.i32()) for _ in range(r.u16())], score=r.i32()),
    "SC_Recruit_WarOrder_Reward_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, id=r.i32(), type=r.i32()))(r.i32()),
    "SC_Recruit_Buy_Ret": lambda r: _error_or(r.i32(), done=True),
    "SC_Recruit_Open_Ret": lambda r: dict(open=r.u32(), x=r.u32()),
    # Check-in (every login, 32 B): bytes 12-15 are the Login Points (docs/state-db-plan.md: matched
    # every "integral" change in the 10-22/23 recording); the rest isn't mapped
    # Top Kages Ninja Stars (TProcessorNijiaStar; live 10-25): per hero its 10 Kage slots, each the
    # TSevenHeroLittleStar id of the newest star (0 none yet, -1 locked: that Kage not beaten), e.g.
    # Pajeet Kazekage 82300002 = star 2; the souls held (8 u32; [1] = Kazekage's Soul, 110 on 10-25
    # with the window's pink row); a star's reply is [u32 error]
    "SC_NijiaStar_NijiaStarUpdate": lambda r: dict(heroes={h: s for h, s in
        [(r.u32(), [r.i32() for _ in range(10)]) for _ in range(r.u16())]}),
    "SC_NijiaStar_NijiaSoulUpdate": lambda r: dict(souls=[r.u32() for _ in range(8)]),
    "SC_NijiaStar_LevelUpRet": lambda r: _error_or(r.u32(), done=True),
    "SC_Sign_Load": lambda r: (lambda e: _error_or(e) if e else (lambda w: dict(
        error=0, month=w[0], bitmask=w[1], points=w[2], reward_id=w[3],
        sign_total_days=w[4], server_start_date=w[5], words=[0] + w[:3]))([r.u32() for _ in range(6)]))(r.u32()),
    # Wave K: Ninja Talent, Beast Devour, Tavern Mora
    "SC_NinjaTalent_Info_Ret": lambda r: dict(
        cur_id=r.i32(), cur_exp=r.i32(), cur_hero=r.u32(),
        slots=[r.u32() for _ in range(r.i16())], pending=[r.u32() for _ in range(r.i16())]),
    "SC_NinjaTalent_Refresh_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, id=r.u32(), pos=r.u32(), op=r.u32()))(r.i32()),
    "SC_NinjaTalent_Set_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_hero=r.u32()))(r.i32()),
    "SC_DevourBeast_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, dst=(r.u32(), r.u32()), src=(r.u32(), r.u32()), flag=r.u32(),
        wash=[(r.u32(), r.u32()) for _ in range(r.u16())],
        cur_exp=r.u32() if len(r.b) - r.p >= 4 else 0,
        level=r.u32() if len(r.b) - r.p >= 4 else 0))(r.u32()),
    "SC_TavernMoraRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, mora_type=r.u8(),
        heroes=[dict(hero=r.u32(), win=bool(r.u8()), return_money=r.u32()) for _ in range(r.u16())]))(r.u32()),
    "SC_TavernNormalMoraRet": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, hero=r.u32(), win=bool(r.u8()), return_money=r.u32()))(r.u32()),
    # Wave L: Ninja Talent upgrade/force, Beast raise, Login Points, Accessory enhance, 1-click rewards/apply
    "SC_NinjaTalent_Upgrade_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur_id=r.i32(), cur_exp=r.i32()))(r.i32()),
    "SC_RefreshTalent_Force": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, id=r.u32(), pos=r.u32()))(r.i32()),
    "SC_TongLingPeiYang_Back": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, endtime=r.u32()))(r.u32()),
    "SC_Mall_Buy": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, mall_id=r.u32()))(r.u32()),
    "SC_Accessory_Intensity_Req": lambda r: _error_or(r.u32(), done=True),
    "SC_WorldMatch_Reward": lambda r: _error_or(r.i32(), claimed=True),
    "SC_KingWar_Apply_Ret": lambda r: _error_or(r.u32(), applied=True),
    # Wave M: zero-UI daily, claims, hokage, transform, bagclock, masterslave, ramen, ActivityB, Lottery
    "SC_Sign_Commit": lambda r: (lambda e: _error_or(e) if e else dict(error=0, day=r.u32()))(r.u32()),
    "SC_Sign_Reward": lambda r: (lambda e: _error_or(e) if e else dict(error=0, next_reward_id=r.u32()))(r.u32()),
    "SC_Load_CircleRet": lambda r: dict(circle_reward_id=r.u32(), circle_days=r.u32(), can_get=r.u32()),
    "SC_Reward_CircleRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, next_circle_id=r.u32()))(r.u32()),
    "SC_DailyWelfare_GetReward_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, box=r.u32(), get_type=r.u32()))(r.u32()),
    "SC_ConsumeVip_AwardRet": lambda r: _error_or(r.i32(), claimed=True),
    "SC_NarutoRoad_GetRewardRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, task_id=r.u32(), reward_type=r.u32()))(r.u32()),
    "SC_CopyHero_CopyingHeroRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, cd_time=r.u32(), card_id=r.u32()))(r.u32()),
    "SC_Backpack_OnlineExtend_Ret": lambda r: _error_or(r.u32(), extended=True),
    "SC_Mentorship_IntercationRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, uid=(r.u32(), r.u32()), interact_cd=r.u32(), interactions=r.u32()))(r.u32()),
    "SC_Mentorship_GetExpRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, command=r.u32(), uid=(r.u32(), r.u32()), work_start=r.u32(), draw_time=r.u32(), today_exp=r.u32(), extra=r.u32(), add_up_exp=(r.u32() if len(r.b) - r.p >= 4 else 0)))(r.u32()),
    "SC_Ramen_SendMaterialRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, type=r.u8()))(r.u32()),
    "SC_Ramen_MakeNooldeRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, mode=r.u8(), silver=r.u32(), count=r.u32()))(r.u32()),
    "SC_Ramen_GiveNoodleRet": lambda r: _error_or(r.u32(), received=True),
    "SC_ActivityB_LoadInfoRet": _activity_b,
    "SC_Lottery_OpenActiveRet": lambda r: dict(open=r.u8() != 0, end=r.u32()),
    "SC_Lottery_LoadInfoRet": _lottery_info,
    "SC_Lottery_FreeLotteryRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, item_id=r.u32()))(r.i32()),
    # Wave V.2: Titles, Ninja Clash (Palace), Lost Mystery (MAZE), Ultimate Challenge,
    # Stamp Spree (LoginGift), Global Arena Streak, Awaken Auto-Decompose, Undertown Ranking, S.Wpn Combine
    "SC_Title_LoadTitleList_Ret": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, cur=r.u32(),
        titles=[dict(id=r.u32(), end=r.u32()) for _ in range(r.u16())]))(r.u32()),
    "SC_Title_EquipTitle_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, cur=r.u32()))(r.u32()),
    "SC_Title_AddTitle_Ret": lambda r: (lambda e: _error_or(e) if e else dict(error=0, id=r.u32(), end=r.u32()))(r.u32()),
    "S2C_Dungeons_Auto_FightBoss": lambda r: dict(
        end_ts=r.u32(), stages=[r.u32() for _ in range(max(0, r.i16()))]),
    "SC_Title_DelTitle_Ret": lambda r: dict(id=r.u32()),
    "SC_DragonHall_EnterRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, status=r.u32()))(r.u32()),
    "SC_DragonHall_UserRecordRet": lambda r: dict(
        yesterday_rank=r.u32(), rank=r.u32(), power=r.u32(),
        times=r.u32(), buy_times=r.u32(), last_time=r.u32()),
    "SC_DragonHall_AllFightersRet": lambda r: _palace_fighters(r),
    "SC_DragonHall_FightRet": lambda r: (lambda e: _error_or(e) if e else dict(error=0, win=r.u32()))(r.u32()),
    "SC_DragonHall_SelfRankRet": lambda r: dict(rank=r.u32()),
    "SC_DragonHall_StatusNotify": lambda r: dict(status=r.u32()),
    "S2C_MAZE_Get_Info": lambda r: dict(
        ap=r.u32(), event_id=r.u32(), buy_skip=r.u32(), used_skip=r.u32(),
        buy_change=r.u32(), used_change=r.u32(), buy_ap=r.u32(), points=r.u32(),
        mist_cleared=r.u32(), question_id=r.u32(), x=r.u32(), y=r.u32(),
        started=r.u32(), state=r.u32(), resets=r.u32(), base_val=r.u32()),
    "S2C_MAZE_Start_Game": lambda r: _error_or(r.u8(), started=True),
    "S2C_MAZE_Move_Position": lambda r: (lambda e: _error_or(e) if e else dict(error=0, event_id=r.u32()))(r.u32()),
    "S2C_MAZE_Moved_Position": lambda r: dict(cells=[(r.u32(), r.u32()) for _ in range(max(0, r.i16()))]),
    "S2C_MAZE_Get_Event_Info": lambda r: dict(
        events=[(r.u32(), r.u32(), r.u32()) for _ in range(max(0, r.i16()))]),
    "S2C_MAZE_Deal_Event": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, qid=r.u32(), minigame_res=r.u32(), res_type=r.u32(), pts=r.u32()))(r.u32()),
    "S2C_MAZE_Answer_Question": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, right=r.u32(), pts=r.u32()))(r.u32()),
    "S2C_MAZE_Over_Game": lambda r: _error_or(r.u32(), done=True),
    "S2C_MAZE_Forge_Sacre": lambda r: _error_or(r.u32(), ok=True),
    "S2C_MAZE_Sacre_Level_Up": lambda r: _error_or(r.u32(), ok=True),
    "S2C_MAZE_Get_Award": lambda r: dict(awards=_awards(r)),
    "SC_Challenge_LoadInfoRet": lambda r: _challenge_info(r),
    "SC_Challenge_CommonRet": lambda r: _challenge_common(r),
    "SC_LoginGift_LoadInfoRet": lambda r: _login_gift_info(r),
    "SC_WorldMatchStreak_Info": lambda r: dict(
        rows=[dict(id=r.u32(), _u=r.u32(), reward=r.i32(), top_reward=r.i32(), count=r.u32())
              for _ in range(max(0, r.i16()))]),
    "SC_WorldMatchStreak_Reward": lambda r: (lambda e: _error_or(e) if e else dict(
        error=0, gift_type=r.i32(), id=r.i32()))(r.i32()),
    "S2C_Awaken_Auto_Fenjie": lambda r: (lambda e: _error_or(e) if e else dict(error=0, dust=r.u32()))(r.u32()),
    "S2C_Dungeons_Get_RankingList": lambda r: dict(
        stage=r.u32(),
        rows=[dict(flag=r.u8(), b2=r.u8(), uid=(r.u32(), r.u32()), ts=r.u32(), name=_str(r))
              for _ in range(max(0, r.i16()))]),
    "SC_TalismanCombinResponse": lambda r: (lambda e: _error_or(e) if e else dict(error=0, count=r.u32()))(r.u32()),
})


def _palace_fighters(r):
    fighters = []
    for _ in range(r.u16()):
        rank = r.u32()
        name = _str(r)
        server = _str(r)
        hero = r.u32()
        if hero != 0:
            lv, wing, title = r.u32(), r.u32(), r.u32()
        else:
            lv = wing = title = 0
        fighters.append(dict(rank=rank, name=name, server=server, hero=hero, level=lv, wing=wing, title=title))
    my_rank = r.u32() if len(r.b) - r.p >= 4 else 0
    return dict(fighters=fighters, my_rank=my_rank)


def _challenge_info(r):
    err = r.i32()
    if err:
        return _error_or(err)
    front = [r.u32() for _ in range(r.u16())]
    mid = [r.u32() for _ in range(r.u16())]
    back = [r.u32() for _ in range(r.u16())]
    cur_boss, cur_price, limit_cnt, cur_cnt, max_cnt, total_cnt, begin, end, cur_rank, point = (
        r.u32() for _ in range(10))
    cur_hurt = _str(r)
    ranks = []
    for _ in range(r.u16()):
        un = _str(r)
        fp = (r.u32() << 32) | r.u32()
        lv, rk = r.u32(), r.u32()
        desc, sid = _str(r), _str(r)
        ranks.append(dict(name=un, power=fp, level=lv, rank=rk, desc=desc, server=sid))
    mall = [dict(id=r.u32(), buys=r.i32()) for _ in range(r.u16())]
    daily = [dict(id=r.u32(), status=r.i32()) for _ in range(r.u16())]
    return dict(error=0, front=front, mid=mid, back=back, cur_boss=cur_boss, cur_price=cur_price,
                limit_count=limit_cnt, cur_count=cur_cnt, max_count=max_cnt, total_count=total_cnt,
                begin=begin, end=end, rank=cur_rank, point=point, hurt=cur_hurt,
                ranks=ranks, mall=mall, daily=daily)


def _challenge_common(r):
    err = r.i32()
    if err:
        return _error_or(err)
    req_type = r.u32()
    r.i16()
    if req_type == 2:
        dead_cnt = r.u32()
        dead = [r.u32() for _ in range(dead_cnt)] if dead_cnt > 0 else []
        return dict(error=0, req_type=2, dead=dead)
    if req_type == 4:
        rid = r.u32()
        items = [(r.u32(), r.u32(), r.u32()) for _ in range(r.u32())]
        pt = r.u32() if len(r.b) - r.p >= 4 else 0
        return dict(error=0, req_type=4, reward_id=rid, items=items, point=pt)
    if req_type == 3:
        return dict(error=0, req_type=3, item_id=r.u32(), point=r.u32())
    return dict(error=0, req_type=req_type)


def _login_gift_info(r):
    out, ok = _event_head(r)
    if not ok:
        return out
    out["desc"] = [_str(r) for _ in range(max(0, r.i16()))]
    out.update(sign_price=r.u32(), sign_status=r.i32(), max_sign=r.u32(), cur_sign=r.u32())
    return out


def _cards(r):
    return [dict(hero=r.u32(), active=r.u32(), star=r.u32(), copies=r.u32()) for _ in range(r.u16())]


def _summon_field(r):
    """SC_SummonBattle_Field_Ret: one page of the map (9 beasts), the defence reports, our Points
    and the page holding our beast (0 = none). Holder id 0/0 = an empty beast."""
    e = r.u32()
    if e:
        return _error_or(e)
    beasts = []
    for _ in range(r.i16()):
        page, slot, agent, end = r.i32(), r.i32(), r.i32(), r.i32()
        uid = (r.u32(), r.u32())
        _str(r)
        name, level, pvp = _str(r), r.u32(), r.u32() * 2 ** 32 + r.u32()
        r.u32()
        heroes = [r.u32() for _ in range(r.i16())]
        r.u32()
        beasts.append(dict(page=page, slot=slot, agent=agent, end=end, uid=uid, name=name, level=level,
                           pvp=pvp, heroes=heroes, empty=uid == (0, 0)))
    reports = []
    for _ in range(r.i16()):
        a = [r.u32() for _ in range(4)]
        r.u8()
        r.u32(), r.u32()
        nick = _str(r)
        r.u32()
        when, won = r.u32(), r.u16()
        reports.append(dict(nick=nick, when=when, attacker_won=won, ids=a))
    return dict(error=0, beasts=beasts, reports=reports, points=r.i32(), my_page=r.i32())


def decode(name, payload):
    """A dict for messages with a decoder, else None. Raises struct.error on a short payload."""
    fn = DECODERS.get(name)
    return fn(Buf(payload)) if fn else None


# ---- item names: the game's item table (TArticle) is the first table of its database file,
# Resources/Bin/CombinServer/01000000.bin (zlib). Records are little-endian and read by
# TArticle.ReadDataByStream after a u32 id. `statehook.py items [URL|FILE]` -> data/items.json.
ITEMS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "items.json")
ITEMS_URL = "https://narutous.plaync100.net/public/2026101414/Resources/Bin/CombinServer/01000000.bin"
_items_url = [None]


def items_url():
    """The game database the client loaded in this game load (its build path moves with each update:
    12-10 the game read public/2026120814 while ITEMS_URL still named the 10-14 build, so 78 newer
    items had no names), else the last one seen (data/items_url.txt), else ITEMS_URL."""
    if _items_url[0]:
        return _items_url[0]
    saved = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "items_url.txt")
    try:
        tap = _get_tap()
        urls = tap.eval("performance.getEntriesByType('resource').map(e => e.name)"
                        ".filter(n => n.indexOf('/CombinServer/01000000.bin') >= 0)") if tap else None
        if urls:
            _items_url[0] = urls[-1].split("?")[0]
            with open(saved, "w", encoding="utf-8") as f:
                f.write(_items_url[0])
            return _items_url[0]
    except Exception:
        pass
    try:
        return open(saved, encoding="utf-8").read().strip() or ITEMS_URL
    except OSError:
        return ITEMS_URL


def item_table(raw):
    """{id: info} from the database file (compressed or not)."""
    import zlib
    d = zlib.decompress(raw) if raw[:1] == b"\x78" else raw
    p = 0

    def u32():
        nonlocal p
        p += 4
        return struct.unpack_from("<I", d, p - 4)[0]

    def text():
        nonlocal p
        n = u32()
        p += n
        return d[p - n:p].decode("utf-8", "replace")
    out = {}
    for _ in range(u32()):
        i, name = u32(), text()
        major, minor, level, quality, card, sort, stack, bind, obtain = (u32() for _ in range(9))
        text(), u32()  # description, picture
        flags = [f == "1" for f in text().split("_")]  # EXPANDINDEX_Usable, IsCanSell, IsCanDiscard, ...
        cost, sell, function, value, exchange, gold = (u32() for _ in range(6))
        out[i] = dict(name=name, major=major, minor=minor, level=level, quality=quality, stack=stack, sell=sell,
                      usable=flags[0], can_sell=flags[1], can_discard=flags[2], sort=sort)
    return out


# level = the item's required level; sort = the bag's sort index (TInventory.SortIndex)
ITEM_FIELDS = ["name", "major", "minor", "level", "quality", "stack", "sell", "usable", "can_sell", "can_discard",
               "sort"]
_items = None


def items():
    """{template id: {name, quality, stack, sell, ...}} from data/items.json ({} until generated)."""
    global _items
    if _items is None:
        try:
            with open(ITEMS_PATH, encoding="utf-8") as f:
                d = json.load(f)
            _items = {int(k): dict(zip(d["fields"], v)) for k, v in d["items"].items()}
        except OSError:
            _items = {}
    return _items


def load_names():
    try:
        with open(IDS_PATH, encoding="utf-8") as f:
            out = {int(k): v for k, v in json.load(f).items()}
    except OSError:
        out = {}
    out.update(EXTRA_PACKET_NAMES)
    return out


class Tap:
    """Reads what the hooked client queued in the game frame. Uses its own DevTools
    connection, so it doesn't disturb the bot's. Read-only: it never touches the game."""

    def __init__(self):
        import cdp
        self.s = cdp.Session(cdp.game_page())
        self.ctx = None
        self.names = load_names()
        self._lock = threading.RLock()       # the bot loop and bot.DirectWorker share this connection

    def _context(self):
        """The game frame's page (main-world) JavaScript context; the tap's data lives there."""
        tree = self.s.send("Page.getFrameTree")["frameTree"]
        frame = next((c["frame"]["id"] for c in tree.get("childFrames", [])
                      if GAME_HOST in c["frame"].get("url", "")), None)
        if not frame:
            raise RuntimeError("game frame not found")
        self.s.events.clear()
        self.s.send("Runtime.enable")  # announces every existing context first
        self.s.send("Runtime.disable")
        for ev in self.s.events:
            c = ev["params"].get("context", {}) if ev.get("method") == "Runtime.executionContextCreated" else {}
            aux = c.get("auxData", {})
            if aux.get("frameId") == frame and aux.get("isDefault"):
                self.ctx = c["id"]
        self.s.events.clear()
        if self.ctx is None:
            raise RuntimeError("game frame context not found")

    def eval(self, expr):
        import websocket
        try:
            with self._lock:
                return self._eval(expr)
        except (TimeoutError, OSError, websocket.WebSocketException):
            reset_tap(expected=self)
            raise

    def _eval(self, expr):
        import websocket
        for attempt in (0, 1):
            if self.ctx is None:
                self._context()
            try:
                r = self.s.send("Runtime.evaluate", _timeout=10.0, contextId=self.ctx, expression=expr, returnByValue=True)
                return r["result"].get("value")
            except (TimeoutError, OSError, websocket.WebSocketException):
                self.ctx = None
                try:
                    self.s.close()
                except Exception:
                    pass
                raise
            except RuntimeError:  # context gone (page reloaded): find the new one once
                self.ctx = None
                try:
                    import direct
                    direct.invalidate_cache()
                except Exception:
                    pass
                if attempt:
                    raise

    def hooked(self):
        """Messages seen since the game frame loaded (None = the tap isn't in this load)."""
        return self.eval("window.__nwn")

    def drain(self):
        """New messages since the last drain: [(seq, time_ms, id, name, payload bytes)].
        A gap in seq means the queue overflowed in between (drain more often)."""
        q = self.eval("(() => { const q = window.__nwq || []; window.__nwq = []; return q; })()") or []
        return [(n, t, i, self.names.get(i, hex(i)), base64.b64decode(d)) for n, t, i, d in q]

    def last(self, pid):
        """The latest message with this id (int, or name like 'SC_Backpack_LoadBagResult'):
        (seq, time_ms, payload bytes) or None."""
        if isinstance(pid, str):
            pid = next(k for k, v in self.names.items() if v == pid)
        v = self.eval(f"(window.__nwlast || {{}})[{int(pid)}] || null")
        return (v[0], v[1], base64.b64decode(v[2])) if v else None


# ---- for modules: read the tap without disturbing anyone else (nothing is drained), and get
# None whenever the tap isn't live, so callers fall back to OCR.
_tap = None
_tap_down_until = 0.0
_tap_ok_at = 0.0


_tap_lock = threading.RLock()


def _get_tap():
    """The shared Tap, or None when it can't be had (no client, or the load isn't hooked).
    The hook is re-checked every 5 s; after a failure the tap isn't retried for 30 s, so a
    module's OCR fallback stays fast. Thread-safe (bot.DirectWorker)."""
    with _tap_lock:
        return _get_tap_locked()


def _get_tap_locked():
    global _tap, _tap_down_until, _tap_ok_at
    now = time.time()
    if now < _tap_down_until:
        return None
    if _tap is not None and now - _tap_ok_at < 5:
        return _tap
    try:
        if _tap is None:
            _tap = Tap()
        if _tap.hooked() is None:
            raise RuntimeError("tap not in this game load")
        _tap_ok_at = now
        return _tap
    except Exception:
        if _tap is not None:
            try:
                _tap.s.close()
            except Exception:
                pass
        _tap, _tap_down_until = None, now + 4
        return None


def reset_tap(expected=None):
    """Close the shared Tap and clear backoff timers (after a client restart / reload).
    If `expected` is given, only reset when it is still the active Tap (avoids closing a newer one)."""
    global _tap, _tap_down_until, _tap_ok_at
    with _tap_lock:
        if expected is not None and _tap is not expected:
            return
        if _tap is not None:
            try:
                _tap.s.close()
            except Exception:
                pass
        _tap, _tap_down_until, _tap_ok_at = None, 0.0, 0.0
    try:
        import direct
        direct.invalidate_cache()
    except Exception:
        pass


def live():
    """True when the hooked client is feeding messages."""
    return _get_tap() is not None


def logic_level(lv):
    """Mirror SWF TCharacter.GetMainHeroLogicLevel (m8732): 1RI Lv.1015 -> 135, 2RI Lv.2015 -> 185, 3RI Lv.3015 -> 235."""
    if lv is None:
        return None
    lv = int(lv)
    if lv >= 3000:
        return 220 + (lv - 3000)
    if lv >= 2000:
        return 170 + (lv - 2000)
    if lv >= 1000:
        return 120 + (lv - 1000)
    return lv


def level_meets(hero_lv, req_lv):
    """Mirror SWF FilterEquipmentRequirementLevel (m23386): req >= 1000 compares raw RI level, else logic_level."""
    if hero_lv is None or req_lv is None:
        return False
    hero_lv, req_lv = int(hero_lv), int(req_lv)
    return hero_lv >= req_lv if req_lv >= 1000 else logic_level(hero_lv) >= req_lv


_rings_cache = (0.0, None)


def _parse_rings(raw):
    if not isinstance(raw, str) or raw.startswith("ERR:"):
        return None
    out = {"da": {}, "tt": None, "act": [], "fn": [], "ev": {}}
    for part in raw.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        if k == "da":
            for item in v.split(","):
                if ":" in item:
                    a, b = item.split(":", 1)
                    try:
                        out["da"][int(a)] = int(b)
                    except ValueError:
                        pass
        elif k == "tt":
            vals = v.split(",")
            if len(vals) == 3:
                try:
                    st_v = int(vals[0]) if vals[0].isdigit() else (1 if vals[0] == "true" else 0)
                    out["tt"] = dict(open=st_v in (1, 2), status=st_v, rest=int(vals[1]), points=int(vals[2]))
                except ValueError:
                    pass
        elif k in ("act", "fn"):
            out[k] = [c == "1" for c in v]
        elif k == "ev":
            for item in v.split(","):
                ps = item.split(":")
                if len(ps) == 3:
                    try:
                        eid = int(ps[0])
                        prev = out["ev"].get(eid, (False, False))
                        out["ev"][eid] = (prev[0] or ps[1] == "1", prev[1] or ps[2] == "1")
                    except ValueError:
                        pass
    return out


def rings(ttl=3.0):
    """Live golden-ring / visibility / DA / TT snapshot from TProcessorLobby.nwRings(), cached `ttl` s."""
    global _rings_cache
    now = time.time()
    if now - _rings_cache[0] < ttl and _rings_cache[1] is not None:
        return _rings_cache[1]
    import direct
    try:
        if not direct.available("__nwRings"):
            return None
        raw = direct.call("__nwRings")
    except Exception:
        return None
    parsed = _parse_rings(raw)
    if parsed is not None:
        _rings_cache = (now, parsed)
    return parsed


def ring_act(idx, ttl=1.0):
    r = rings(ttl)
    if r is None or not r.get("act") or idx < 0 or idx >= len(r["act"]):
        return None
    return r["act"][idx]


def ring_fn(idx, ttl=1.0):
    r = rings(ttl)
    if r is None or not r.get("fn") or idx < 0 or idx >= len(r["fn"]):
        return None
    return r["fn"][idx]


def event_lit(ev_id, ttl=1.0):
    r = rings(ttl)
    if r is None or "ev" not in r:
        return None
    e = r["ev"].get(int(ev_id))
    return None if e is None else e[1]


def event_vis(ev_id, ttl=1.0):
    r = rings(ttl)
    if r is None or "ev" not in r:
        return None
    e = r["ev"].get(int(ev_id))
    return None if e is None else e[0]


def _pid(name):
    tap = _get_tap()
    return next((k for k, v in tap.names.items() if v == name), None) if tap else None


def latest(name, since=None):
    """The newest `name` message decoded (a dict with its arrival time as "_t", Unix seconds),
    or None: tap not live, none seen, none since `since`, or no decoder for it (then
    {"_t", "_raw"} with the payload bytes)."""
    tap, pid = _get_tap(), _pid(name)
    if tap is None or pid is None:
        return None
    try:
        v = tap.eval(f"(window.__nwlast || {{}})[{pid}] || null")
    except Exception:
        return None
    if not v or (since is not None and v[1] / 1000 < since):
        return None
    return _decoded(name, v[1], base64.b64decode(v[2]))


def _decoded(name, t_ms, payload):
    try:
        d = decode(name, payload)
    except struct.error:
        d = None
    d = dict(d) if d is not None else {"_raw": payload}
    d["_t"] = t_ms / 1000
    return d


def wait_for(name, after, timeout=5.0, poll=0.05):
    """The first `name` message that arrived at or after `after` (Unix seconds, taken just
    before the click), decoded; None on timeout or when the tap isn't live. Replaces fixed
    sleeps after an action: `t = time.time(); click(); r = statehook.wait_for(NAME, t)`."""
    end = time.time() + timeout
    while time.time() < end:
        d = latest(name, since=after)
        if d is not None:
            return d
        if _get_tap() is None:
            return None
        time.sleep(poll)
    return None


def day_start():
    """Unix time of today's 00:00 US Eastern, the game's daily reset: a day counter read from a
    message older than this is stale (the midnight push covers only some of them)."""
    import datetime as dt
    from zoneinfo import ZoneInfo
    now = dt.datetime.now(ZoneInfo("America/New_York"))
    return now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def wallet(since=None):
    """The character's numbers (silver, gold, coupons, blue/purple/gold/orange souls, level...):
    the login SC_Account_CharInfoNtf with every later SC_Account_CharBaseInfoUpdate applied.
    None without the tap or a login message."""
    info = latest("SC_Account_CharInfoNtf", since)
    if not info:
        return None
    out = {k: v for k, v in info.items() if isinstance(v, int)}
    for _t, _n, d, _p in messages(info["_t"] - 1, {"SC_Account_CharBaseInfoUpdate"}) or []:
        out.update(d or {})
    return out


def vitality():
    """Vitality an entry can spend now: military_orders (the stock) + military_orders_buff (Extra
    Vitality, spent first), from the newest login / change messages carrying them; None without
    the tap. A story stage costs 1, a realm round 3; at 0 the client refuses and offers the gold
    purchase (docs/vitality.md)."""
    tap = _get_tap()
    ids = [p for p in (_pid("SC_Account_CharBaseInfoUpdate"), _pid("SC_Account_CharInfoNtf")) if p]
    if tap is None or not ids:
        return None
    try:
        q = tap.eval("(window.__nwq || []).filter(e => " + " || ".join(f"e[2] == {i}" for i in ids)
                     + ").slice(-60)") or []
    except Exception:
        return None
    stock = buff = None
    for n, t, i, d in reversed(q):
        try:
            dec = decode(tap.names.get(i), base64.b64decode(d)) or {}
        except struct.error:
            continue
        if stock is None and dec.get("military_orders") is not None:
            stock = dec["military_orders"]
        if buff is None and dec.get("military_orders_buff") is not None:
            buff = dec["military_orders_buff"]
        if stock is not None and buff is not None:
            break
    return None if stock is None else stock + (buff or 0)


def level():
    """The highest ninja level the server has sent (the login snapshot, then a level-up push).
    Bench ninjas never pass the main one, so the maximum is Pajeet's. None without the tap."""
    levels = [d["level"] for d in (latest("SC_Account_CharInfoNtf"),
                                   latest("SC_Account_CharUpgradeNtf"))
              if d and d.get("level")]
    return max(levels) if levels else None


def messages(after, names=None):
    """All messages since `after` (Unix seconds) still in the tap's queue, oldest first, as
    (time, name, decoded-or-None, payload); None when the tap isn't live. Nothing is removed."""
    tap = _get_tap()
    if tap is None:
        return None
    # filtered in the page: the queue holds up to 20,000 messages and every unfiltered call copied
    # them all over CDP (10-25 timing pass: ~100 min a day of idle laps between modules went to
    # ready() checks reading the bag this way)
    ids = [k for k, v in tap.names.items() if v in names] if names else None
    if names and not ids:
        return []
    cond = f"e[1] >= {int(after * 1000)}" + (f" && ({{{','.join(f'{i}:1' for i in ids)}}})[e[2]]" if ids else "")
    try:
        q = tap.eval(f"(window.__nwq || []).filter(e => {cond})") or []
    except Exception:
        return None
    out = []
    for n, t, i, d in q:
        name = tap.names.get(i, hex(i))
        if names and name not in names:
            continue
        payload = base64.b64decode(d)
        try:
            dec = decode(name, payload)
        except struct.error:
            dec = None
        out.append((t / 1000, name, dec, payload))
    return out


def level_up(since):
    """The character's level-up since `since` (Unix seconds): {"level", "exp", "_t"} from the
    newest SC_Account_CharUpgradeNtf that lists the main hero (the first hero of the login's
    SC_Account_CharInfoNtf), or None (none yet, only ninjas levelled, or the tap isn't live).
    Without a login message in the tap, the highest hero of the newest level-up is taken."""
    ms = messages(since, {"SC_Account_CharUpgradeNtf"})
    if not ms:
        return None
    info = latest("SC_Account_CharInfoNtf")
    main = info.get("hero") if info else None
    for t, _name, d, _payload in reversed(ms):
        heroes = (d or {}).get("heroes", [])
        if main is None and heroes:
            h = max(heroes, key=lambda h: h["level"])
            return dict(level=h["level"], exp=h["exp"], _t=t)
        for h in heroes:
            if h["hero"] == main:
                return dict(level=h["level"], exp=h["exp"], _t=t)
    return None


def _check(path):
    """Offline: patch, re-parse both ways, check every method, and print the patched loop."""
    import fpsboost
    import swfabc
    raw = open(path, "rb").read()
    new = patch(raw)
    abc = abcfile.read_swf(new)
    bad = [bd["method"] for bd in abc.bodies if abcfile.check_body(abc, bd)]
    swfabc.find_const(swfabc.swf_body(new), "STAGE_FrameRate")  # the old minimal parser still reads it
    boosted, old = fpsboost.patch_swf(new, 60, "TApplication.swf")  # and fpsboost's own edits still apply
    again = abcfile.read_swf(boosted)
    print(f"{os.path.basename(path)}: {len(raw):,} -> {len(new):,} bytes (uncompressed); "
          f"{len(abc.bodies)} bodies, {len(bad)} fail the check; fpsboost on top: fps {old} -> 60, "
          f"tap kept: {JS_TAP in again.strings}")
    mi = abc.find_method("TApplication", "Process_Network")
    print("TApplication.Process_Network after the patch:")
    print(abcfile.disassemble(abc, mi))
    return not bad


def _watch(secs):
    tap, end = Tap(), time.time() + secs
    print("messages so far:", tap.hooked())
    while time.time() < end:
        for n, t, i, name, d in tap.drain():
            try:
                shown = str(decode(name, d) or d[:24].hex(" "))[:300]
            except struct.error as e:
                shown = f"decode failed ({e}): {d[:24].hex(' ')}"
            print(f"{time.strftime('%H:%M:%S', time.localtime(t / 1000))} #{n} {name} ({i:#x}) "
                  f"{len(d)} B  {shown}", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "check":
        sys.exit(0 if _check(sys.argv[2]) else 1)
    elif cmd == "ids":
        raw = open(sys.argv[2], "rb").read()
        names, handlers = packet_names(raw), packet_handlers(raw)
        with open(IDS_PATH, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in sorted(names.items())}, f, indent=0)
        with open(HANDLERS_PATH, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(handlers.items())), f, indent=0)
        print(f"{len(names)} packet ids -> {IDS_PATH}\n{len(handlers)} with handlers -> {HANDLERS_PATH}")
    elif cmd == "items":
        src = sys.argv[2] if len(sys.argv) > 2 else items_url()
        if src.startswith("http"):
            import urllib.request
            with urllib.request.urlopen(src, timeout=60) as r:
                raw = r.read()
        else:
            raw = open(src, "rb").read()
        table = item_table(raw)
        with open(ITEMS_PATH, "w", encoding="utf-8") as f:  # one item per line, values in ITEM_FIELDS order
            rows = (f'"{k}":{json.dumps([v[x] for x in ITEM_FIELDS], ensure_ascii=False, separators=(",", ":"))}'
                    for k, v in sorted(table.items()))
            f.write('{"fields":' + json.dumps(ITEM_FIELDS) + ',"items":{\n' + ",\n".join(rows) + "\n}}\n")
        print(f"{len(table)} items -> {ITEMS_PATH}")
    elif cmd == "dailytasks":
        src = sys.argv[2] if len(sys.argv) > 2 else items_url()
        if src.startswith("http"):
            import urllib.request
            with urllib.request.urlopen(src, timeout=60) as r:
                raw = r.read()
        else:
            raw = open(src, "rb").read()
        table = daily_task_table(raw)
        with open(DAILY_TASKS_PATH, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in sorted(table.items())}, f, indent=0, ensure_ascii=False)
        print(f"{len(table)} daily quests -> {DAILY_TASKS_PATH}")
    elif cmd == "tasks":
        src = sys.argv[2] if len(sys.argv) > 2 else items_url()
        if src.startswith("http"):
            import urllib.request
            with urllib.request.urlopen(src, timeout=60) as r:
                raw = r.read()
        else:
            raw = open(src, "rb").read()
        table = task_table(raw)
        with open(TASKS_PATH, "w", encoding="utf-8") as f:   # one quest per line
            f.write("{\n" + ",\n".join(f'"{k}":{json.dumps(v, ensure_ascii=False, separators=(",", ":"))}'
                                       for k, v in sorted(table.items())) + "\n}\n")
        print(f"{len(table)} main/side quests -> {TASKS_PATH}")
    elif cmd == "quests":
        q = quests()
        if q is None:
            print("no quest state (tap not live, or no login quest info in this game load)")
        else:
            print(f"Lv{q['level']}, {q['finished']} handed in")
            for k in ("completable", "accepted", "available"):
                for e in q[k]:
                    have = f" {e['progress']}/{e['need']}" if "progress" in e else ""
                    print(f"  {k:11} {e['kind']:4} {e['id']} {e['name']}: stage {e['stage']}{have}, "
                          f"Lv{e['level']}, {e['exp']} EXP + {e['silver']} silver")
            if q["next_main"]:
                print(f"  next main quest at Lv{q['next_main']['level']}: {q['next_main']['name']}")
    elif cmd == "errors":
        src = sys.argv[2] if len(sys.argv) > 2 else items_url()
        if src.startswith("http"):
            import urllib.request
            with urllib.request.urlopen(src, timeout=60) as r:
                raw = r.read()
        else:
            raw = open(src, "rb").read()
        table = error_table(raw)
        with open(ERRORS_PATH, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in sorted(table.items())}, f, indent=0, ensure_ascii=False)
        print(f"{len(table)} error codes -> {ERRORS_PATH}")
    elif cmd == "watch":
        _watch(float(sys.argv[2]) if len(sys.argv) > 2 else 60)
    else:
        print(__doc__)
