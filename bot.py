"""Ninja World AFK bot: runs modules automatically while you are away.

  uv run python bot.py                 run all due modules in a loop while you're away
  uv run python bot.py --once NAME     run one module now (ignores the away check)
  uv run python bot.py --list          list modules and when they last ran

Needs the client open via the "Ninja World (bot mode)" shortcut.
"""
import os
# numpy's OpenBLAS reserves a buffer per thread for every logical core at import: 743 MB of the bot's
# 770 MB private memory (12-03), for matrix maths the bot never does (no dot/matmul/linalg anywhere;
# image maths is element-wise or OpenCV). One thread: 31 MB, same speed. Before anything imports numpy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
try:
    import cv2 as _cv2
    _cv2.setNumThreads(2)  # prevent 24 OpenCV worker threads on high-core CPUs
except Exception:
    pass
import argparse
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import json
import logging
import re
import time
from zoneinfo import ZoneInfo

import safety
import vision
from window import client_window, user32
from game import Game

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
ALREADY_RUNNING = 3   # exit code for supervisor.py: wait instead of starting it again at once
import config
SERVER_TZ = ZoneInfo(config.get("server.timezone") or "America/New_York")

os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
_handlers = [logging.FileHandler(os.path.join(HERE, "logs", "bot.log"), encoding="utf-8")]
if os.environ.get("NW_SUPERVISED") != "1":
    _handlers.append(logging.StreamHandler())
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=_handlers)
log = logging.getLogger("bot")


def server_day():
    return dt.datetime.now(SERVER_TZ).strftime("%Y-%m-%d")


class Bot:
    def __init__(self, lock=True):
        self.g = Game(lock=lock)
        self._parked = None

    # --- screen ---------------------------------------------------------------
    def shot(self):
        return self.g.shot()

    def find(self, name, threshold=0.85, region=None, screen=None):
        return vision.find(screen or self.shot(), name, threshold, region)

    def wait_for(self, name, timeout=15, threshold=0.85, region=None, every=0.5):
        end = time.time() + timeout
        while time.time() < end:
            hit = self.find(name, threshold, region)
            if hit:
                return hit
            time.sleep(every)
        return None

    def save(self, label):
        path = os.path.join(HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-{label}.jpg")
        try:
            self.shot().save(path, quality=85)
            return path
        except Exception:
            return "(shot-failed)"

    # --- input ----------------------------------------------------------------
    def click(self, gx, gy, wait=0.8):
        self.g.click(gx, gy)  # Game.click screens every click against safety.FORBIDDEN
        time.sleep(wait)

    def click_tpl(self, name, threshold=0.85, region=None, wait=0.8, timeout=0):
        hit = self.wait_for(name, timeout, threshold, region) if timeout else \
            self.find(name, threshold, region)
        if not hit:
            return False
        self.click(hit[0], hit[1], wait)
        return True

    # --- window ---------------------------------------------------------------
    def park(self):
        """Move the client off every screen (it keeps rendering; minimizing would not)."""
        hwnd = client_window()
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        self._parked = (hwnd, r.left, r.top)
        vx = user32.GetSystemMetrics(76)
        user32.SetWindowPos(hwnd, 0, vx - (r.right - r.left) - 200, r.top, 0, 0, 0x15)

    def unpark(self):
        if self._parked:
            hwnd, x, y = self._parked
            user32.SetWindowPos(hwnd, 0, x, y, 0, 0, 0x15)
            self._parked = None


# --- scheduling ---------------------------------------------------------------
def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_state(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE)


COMBAT_MODULES = {"fights", "trials", "timed", "losttower", "samsara", "sixpaths", "crusade", "tournament",
                  "arena", "elite", "worldwar", "globalarena", "myoboku", "ninjatraining", "topkages",
                  "realm", "eightgates", "slavecatch", "jbattle", "fivekages",
                  "epicequip", "riaccessory", "undertown", "alien", "taboo",
                  "palace", "lostartifacts", "challenge"}
HIGH_FPS_MODULES = COMBAT_MODULES | {"treasurehunt"}
HEAVY_GC_MODULES = {"trials", "crusade", "samsara", "sixpaths", "myoboku", "losttower", "realm", "timed", "tournament"}
_fights_gc_count = [0]


def _reconnect(bot):
    old_g = getattr(bot, "g", None)
    new_g = Game(lock=False)
    if old_g is not None and getattr(old_g, "s", None) is not None:
        try:
            old_g.s.close()
        except Exception:
            pass
    bot.g = new_g
    bot.g.yield_to_user = True


def due(mod, st):
    last = st.get(mod.NAME, {})
    if time.time() - last.get("error_ts", 0) < 1800:
        return False  # failed in the last 30 min: don't hammer it
    if mod.NAME == "health" and getattr(mod, "needs_restart", None) and mod.needs_restart():
        return True
    if getattr(mod, "DAILY", False):
        return last.get("day") != server_day()
    return time.time() - last.get("ts", 0) >= mod.EVERY


_fail_shot = 0.0  # when the last "not found" screenshot was saved
_not_found = []   # modules whose last run couldn't find their window, newest last
_fails = {}       # module -> failed runs in a row (notification at 4)
_lock_log = {}    # module -> last time lock contention was logged


def run_module(bot, mod, st):
    import game
    urgent = bool(getattr(mod, "urgent", None) and mod.urgent())
    if not game.try_lock(urgent=urgent):
        now = time.time()
        if now - _lock_log.get(mod.NAME, 0.0) >= 15.0:
            _lock_log[mod.NAME] = now
            log.info("== %s: another script is driving the game; next lap", mod.NAME)
        time.sleep(1.0)
        return False
    _lock_log.pop(mod.NAME, None)
    try:
        _run_module(bot, mod, st)
        return True
    finally:
        game.release_lock()


def _run_module(bot, mod, st):
    log.info("== %s", mod.NAME)
    import state
    state.SOURCE = mod.NAME                  # the item ledger credits what changes to this module
    boost_fps = False
    recovered_here = False
    t_start = time.time()
    is_instant_noop = False
    try:
        if mod is not _IDLE and mod.NAME in HIGH_FPS_MODULES:
            import direct
            if direct.available("__nwSetFps"):
                try:
                    direct.call("__nwSetFps", 30)
                    boost_fps = True
                except Exception:
                    pass
        result = mod.run(bot)
        st[mod.NAME] = {"ts": time.time(), "day": server_day(), "result": result}
        global LAST_WORK
        if mod is not _IDLE and not (isinstance(result, str) and NOOP.match(result.strip())):
            LAST_WORK = time.time()
        missed = isinstance(result, str) and bool(MISSED.search(result)) and not DID.search(result)
        if isinstance(result, str) and ("not found" in result or "stuck" in result) and not DID.search(result):
            st[mod.NAME]["error_ts"] = time.time() - 1200   # back off 10 min (the check uses 30)
            st[mod.NAME]["day"] = None
            bot.save(f"{mod.NAME}-stuck")
        if missed:
            if time.time() - _last_miss[0] > 600:
                _not_found.clear()            # misses count as "in a row" only within 10 min
            _last_miss[0] = time.time()
            _not_found.append(mod.NAME)
            try:
                from modules import health
                black = health.blank(bot.shot())
            except Exception:
                black = False
            if black or (len(set(_not_found[-3:])) == 3 and len(_not_found) >= 3):
                # three different modules in a row couldn't open their window: the game UI is
                # stuck (2026-10-21 01:30: clicks landed, no window opened). Reload the page.
                from modules import health
                recovered_here = True
                ok, killed = health.recover(bot)
                log.info("   %s: %s", "the game draws black" if black else "three modules in a row found nothing",
                         f"Flash plugin restarted + reload ({ok})" if killed else f"reloaded the game ({ok})")
                _not_found.clear()
                if not ok:
                    _reload_fails[0] += 1
                    if _reload_fails[0] >= 2:
                        import client
                        log.warning("reload failed %d times in a row: killing plugin and reopening client",
                                    _reload_fails[0])
                        health.kill_plugin()
                        try:
                            if client.reopen_game(log.info):
                                _reconnect(bot)
                                reok = health.wait_for_town(bot, 150)
                                log.info("after escalated reopen: %s", "in town" if reok else "town not back yet")
                                if reok:
                                    _reload_fails[0] = 0
                        except Exception as re_err:
                            log.warning("escalated reopen failed: %s", re_err)
                    # the reload didn't bring the town back (11-17 04:43): the very next miss tries
                    # again instead of waiting for three more (that spell lasted to 05:30)
                    if _reload_fails[0]:
                        _not_found.extend(["_reload_failed_a", "_reload_failed_b"])
                else:
                    _reload_fails[0] = 0
        elif mod is not _IDLE and not (isinstance(result, str) and (NOOP.match(result.strip())
                                                                   or "nothing done" in result)):
            _not_found.clear()            # only real work clears it: no-op runs in between don't (12-03
        is_instant_noop = (mod is not _IDLE and time.time() - t_start < 0.5
                           and isinstance(result, str) and bool(NOOP.match(result.strip()))
                           and "not found" not in result and "stuck" not in result)
        log.info("   %s: %s", mod.NAME, result)   # 13:33-13:47, a black page: 14 min, never 3 in a row)
        failed = isinstance(result, str) and ("not found" in result or "stuck" in result) and not DID.search(result)
        global _fail_shot
        if failed and time.time() - _fail_shot > 600:   # what covered the screen (11-04 02:26-02:53: 27 min of
            _fail_shot = time.time()                    # "not found" with no picture of why)
            try:
                bot.shot().convert("RGB").save(os.path.join(HERE, "logs", f"{time.strftime('%m%d-%H%M%S')}-{mod.NAME}-notfound.jpg"), quality=70)
            except Exception:
                pass
        _fails[mod.NAME] = _fails.get(mod.NAME, 0) + 1 if failed else 0
        if _fails[mod.NAME] >= 4:
            import notify
            notify.send("Ninja World bot", f"{mod.NAME} failed 4 runs in a row: {str(result)[:150]}",
                        key=f"stuck-{mod.NAME}", every=6 * 3600)
    except safety.UserBack:
        log.info("   %s: you're back; handed the game over", mod.NAME)
        return  # not marked done: it runs again next time you're away
    except safety.Forbidden as e:
        log.error("   %s stopped by safety rule: %s (screenshot %s)", mod.NAME, e, bot.save("forbidden"))
        st[mod.NAME] = {"ts": time.time(), "day": None, "result": f"forbidden: {e}", "error_ts": time.time()}
    except Exception as e:
        log.exception("   %s failed (screenshot %s)", mod.NAME, bot.save("error"))
        _fails[mod.NAME] = _fails.get(mod.NAME, 0) + 1
        if _fails[mod.NAME] >= 4:
            import notify
            notify.send("Ninja World bot", f"{mod.NAME} raised an error 4 runs in a row: {e}"[:200],
                        key=f"stuck-{mod.NAME}", every=6 * 3600)
        st[mod.NAME] = {"ts": time.time(), "day": None, "result": f"error: {e}", "error_ts": time.time()}
        if mod is not _IDLE:
            try:
                import ui
                ui.to_town(bot, tries=4)
            except Exception:
                pass
    finally:
        if boost_fps:
            try:
                import direct
                direct.call("__nwSetFps", 15)
            except Exception:
                pass
        if not is_instant_noop:
            try:
                time.sleep(1)                # the last reply's bag/wallet changes, then book them
                state.sync()
                state.ledger_sync()
            except Exception:
                pass
        do_gc = mod is not _IDLE and mod.NAME in HEAVY_GC_MODULES
        if mod.NAME == "fights":
            _fights_gc_count[0] += 1
            if _fights_gc_count[0] >= 5:
                _fights_gc_count[0] = 0
                import perf
                fp = perf.flash_process()
                try:
                    if fp and fp.memory_info().private >= 500 * 2**20:
                        do_gc = True
                except Exception:
                    pass
        if do_gc:
            try:
                import direct
                if direct.available("__nwGC"):
                    direct.call("__nwGC")
            except Exception:
                pass
        state.SOURCE = None
    if mod is not _IDLE and not recovered_here:
        r_str = (st.get(mod.NAME) or {}).get("result") or ""
        if isinstance(r_str, str) and any(k in r_str for k in ("not found", "unknown screen", "didn't open", "STOP:")):
            try:
                import ui
                ui.to_town(bot, tries=4)
            except Exception:
                pass
    if not is_instant_noop:
        save_state(st)


def all_modules():
    import modules
    return modules.ALL


_instance = None


def _single_instance():
    """One bot.py at a time: an exclusive byte-range lock held for the process's life (released
    by Windows when it exits, even on a crash)."""
    global _instance
    import msvcrt
    path = os.path.join(os.path.expanduser("~"), ".ninjaworldbot", "bot.lock")   # not AppData: see game.py
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a+")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return False
    _instance = f
    return True


IDLE_AFTER = 8        # seconds with no module doing anything before an idle session in Yggdrasil
                      # (120 until 10-26: 76 waits of ~1 min each = 73 min idle in town that day; 30
                      # until 12-03: with the lap's sleep, 47 waits of 35-60 s = 30 min in 13.8 h)
LAST_WORK = time.time()
# results that mean "nothing to do" (tournament/timed say so every minute): not work
NOOP = re.compile(r"(not |no |nothing|none |(?:done today|all .* done today)$|.*: not ready$|.* not running|flash \d+ MB|GC freed)", re.I)
# a run that couldn't reach its screen (the game UI may be stuck or drawing black)
_last_miss = [0.0]
MISSED = re.compile(r"not found|stuck|didn't open|not in town|couldn't settle")
DID = re.compile(r"won in|[1-9]\d* stages? cleared|claimed|received|bought|handed in|joined")


YGG_DIRECT_HOOKS = {
    "useitems": ("__nwUseItem", "__nwUseExp"),
    "bag": ("__nwUseItem", "__nwUsePick"),
    "jades": ("__nwUseItem", "__nwJadeOn", "__nwJadeOff", "__nwJadeCombine", "__nwPunchHole"),
    "mail": ("__nwMailReceive",),
    "online": ("__nwOnlineClaim",),
    "claims": ("__nwReceiveSalary", "__nwConsumeVipDaily", "__nwArenaReward"),
    "bequick": ("__nwActivityBInfo", "__nwActivityBClaim"),
    "ninjatreasure": ("__nwLotteryInfo", "__nwLotteryFree"),
    "bagclock": ("__nwBagOnlineInfo", "__nwBagOnlineExtend"),
    "ramen": ("__nwRamenInfo", "__nwRamenCountReq", "__nwRamenMakeFree",
              "__nwRamenSendSelf", "__nwRamenReceive", "__nwRamenSend"),
    "friends": ("__nwFriendShareInfo", "__nwFriendSendAll", "__nwFriendClaimAll"),
    "guildcamp": ("__nwOrgInfo", "__nwOrgCampInfo", "__nwOrgDonateSilver", "__nwOrgUpgrade", "__nwOrgTech"),
    "guildvault": ("__nwVaultLoad", "__nwVaultTake"),
    "treasuretree": ("__nwOrgTreeShow", "__nwOrgPickFruit", "__nwOrgInjectChakra"),
    "hokage": ("__nwHokageLoad", "__nwHokageTasks", "__nwHokageClaim"),
    "transform": ("__nwCopyCounters", "__nwCopyList", "__nwCopyHero"),
    "ninjastars": ("__nwNinjaStarSouls", "__nwNinjaStarList", "__nwNinjaStarUp"),
    "masterslave": ("__nwSlaveInfo", "__nwSlaveInteract", "__nwSlaveExtract"),
    "loginpoints": ("__nwSignExchange",),
    "codes": ("__nwDiscordCDK",),
    "proofredeem": ("__nwProofChange",),
    "couponshop": ("__nwMallInfo", "__nwMallFreeRefresh", "__nwMallBuy"),
    "arenashop": ("__nwWorldMatchBuy",),
    "badgeshop": ("__nwTopTeamBuy", "__nwTopTeamPoints"),
    "nwwshop": ("__nwKingWarBuy",),
    "channeling": ("__nwPetTrainScroll", "__nwPetTrainSoul"),
    "potency": ("__nwPotencyAddExp",),
    "sability": ("__nwStarPoint",),
    "chakra": ("__nwDipOne", "__nwDipInfo"),
    # Wave O: Category (a1) zero-UI direct modules (15)
    "daily": ("__nwSignToday", "__nwSignPack", "__nwSignNewGet",
              "__nwDailyWelfareClaim", "__nwDailyRetrieveFree", "__nwMailReceive"),
    "eightgates": ("__nwEightGatesInfo", "__nwEightGatesGuide", "__nwEightGatesStop", "__nwEightGatesOpen"),
    "accessories": ("__nwMount", "__nwAccessoryEnhance"),
    "globalarenareward": ("__nwWorldMatchReward",),
    "worldwar": ("__nwKingWarApply",),
    "jutsulab": ("__nwLabInfo", "__nwLabMaterials", "__nwLabBasicResearch", "__nwLabJadeResearch"),
    "dailytask": ("__nwDailyInfo", "__nwDailyReward", "__nwDailyRefresh",
                  "__nwDailyAccept", "__nwDailyFinish", "__nwDailyAbandon", "__nwPetTrainSilver"),
    "ninjatalent": ("__nwTalentInfo", "__nwTalentRefresh", "__nwTalentSet", "__nwTalentUpgrade"),
    "enchant": ("__nwEnchant",),
    "bagspace": ("__nwSellItem", "__nwDepotToBag"),
    "sellstale": ("__nwSellItem",),
    "swpn": ("__nwMount", "__nwSWpnEnhance"),
    "fortify": ("__nwFortify", "__nwSmithyCD"),
    "janken": ("__nwTavernMoraStart", "__nwTavernMoraThrow"),
    "eventwatch": (),
    # Wave O: Category (a2) modules with surgical used_ui / direct-first fixes (12)
    "beastraise": ("__nwBeastLoad", "__nwBeastClaim", "__nwBeastRaise", "__nwBeastPut", "__nwBeastTake", "__nwBeastDevour"),
    "beastwash": ("__nwBeastLoad", "__nwBeastWash", "__nwBeastWashConfirm"),
    "awaken": ("__nwAwakenIdolumInfo", "__nwAwakenExplore", "__nwAwakenBag", "__nwAwakenSkills"),
    "militaryrank": ("__nwRankUp", "__nwReceiveSalary"),
    "wings": ("__nwWingLoad", "__nwWingAct"),
    "ninjabond": ("__nwNinjaBondInfo", "__nwNinjaBondAddExp", "__nwTavernRecruit"),
    "quests": ("__nwQuestAction",),
    "badges": ("__nwMount", "__nwMedalUpgrade", "__nwMedalRefine"),
    "gatherspirits": ("__nwMysticCollect", "__nwMysticReset", "__nwMysticUpgrade", "__nwMysticRecord"),
    "myoboku": ("__nwMagicPractice",),
    "gacha": ("__nwRecruitInfo", "__nwRecruitDraw", "__nwRecruitActivate",
              "__nwRecruitUpStar", "__nwRecruitGift", "__nwRecruitBuy"),
    "makeequip": ("__nwMakeEquip", "__nwMount", "__nwJadeOff", "__nwInherit"),
    # Wave P: 7 newly zero-UI / direct-first modules (guarded SWF replies + dedicated direct hooks)
    "seektruth": ("__nwJadeLoad", "__nwJadeLevelUp", "__nwJadeActive"),
    "collections": ("__nwCollLoad", "__nwCollUpgrade"),
    "warlordshop": ("__nwShopBuy",),
    "elite": ("__nwEliteApply", "__nwEliteRecReq", "__nwEliteToast"),
    "sixpaths": ("__nwSixFairyAttr", "__nwSixFairyCustoms", "__nwSixFairyClaim",
                 "__nwSixFairyPractice", "__nwSixFairyPromote"),
    "samsara": ("__nwRebirthSpin", "__nwRebirthUpgrade"),
    "topkages": ("__nwSevenKingInfo", "__nwSevenKingRespect"),
    # Wave T.2: zero-UI jbattle/slavecatch + 6 new 1RI endgame systems (non-combat only when WORKER_DIRECT)
    "jbattle": ("__nwSummonField", "__nwSummonFinish", "__nwSummonBuy"),
    "slavecatch": ("__nwSlaveCatchList",),
    "bloodlimit": ("__nwBloodLoad", "__nwBloodRoll", "__nwBloodPick", "__nwBloodSell", "__nwBloodEquip", "__nwBloodDevour", "__nwBloodExchange"),
    "epicequip": ("__nwEpicInfo", "__nwEpicAutoFight", "__nwEpicExchange", "__nwEpicMake", "__nwEpicGodCast"),
    "riaccessory": ("__nwRIAccInfo", "__nwRIAccAutoFight", "__nwRIAccMake", "__nwRIAccLevelup", "__nwRIAccUpgrade"),
    "chakranature": ("__nwWuxingInfo", "__nwWuxingLevelup", "__nwWuxingActive"),
    "undertown": ("__nwDungeonInfo", "__nwDungeonPracticeInfo", "__nwDungeonPracticeAward", "__nwDungeonAutoFight", "__nwDungeonCleanEnd", "__nwDungeonDrop"),
    "alien": ("__nwPlaneLoad", "__nwPlaneAllClean"),
    "taboo": ("__nwTabooTowerInfo", "__nwTabooBagInfo", "__nwTabooLearnInfo", "__nwTabooAward", "__nwTabooAuto", "__nwTabooSynth", "__nwTabooLearn"),
    # Wave V.2: zero-UI titles + non-combat sub-steps of lostartifacts/challenge
    "titles": ("__nwTitleLoad", "__nwTitleEquip"),
    "lostartifacts": ("__nwMazeInfo", "__nwMazeForge", "__nwMazeLevelUp"),
    "challenge": ("__nwChallengeInfo", "__nwChallengeDaily"),
}


class _NoUIGame:
    def __init__(self, g):
        self._g = g

    def shot(self):
        return self._g.shot()

    def frame(self):
        return self._g.frame()

    def _forbid(self, *a, **kw):
        import ui
        raise ui.NeedsUI("input blocked during ygg-direct")

    click = move = drag = type_text = type_keys = clear_field = key = _forbid

    def __getattr__(self, name):
        return getattr(self._g, name)


class _NoUIBot:
    direct_only = True

    def __init__(self, bot):
        self._bot = bot
        self.g = _NoUIGame(bot.g)

    def _forbid(self, *a, **kw):
        import ui
        raise ui.NeedsUI("bot UI method blocked during ygg-direct")

    click = click_tpl = park = unpark = _forbid

    def __getattr__(self, name):
        return getattr(self._bot, name)


class _IDLE:
    """The idle session as a module for run_module (modules/yggdrasil.idle)."""
    NAME = "yggdrasil_idle"
    EVERY = 0

    @staticmethod
    def run(bot):
        from modules import health, yggdrasil
        fresh = health.freshen(bot)            # a bloated Flash reloads here, in idle time (12-03)
        out = yggdrasil.idle(bot, _IDLE.work, _IDLE.tick_direct) or "no time before the next window"
        return f"{fresh}; {out}" if fresh else out

    @staticmethod
    def next_window():
        from modules import yggdrasil
        return yggdrasil.next_window()

    work = None       # set by the loop: the name of a module with real work waiting, or None
    tick_direct = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", help="comma-separated module names to run, e.g. fortify,timed")
    ap.add_argument("--only-until", help="HH:MM server time: --only applies until then, then every module "
                                         "runs (e.g. 00:00, the daily reset)")
    a = ap.parse_args()
    mods = all_modules()
    if a.only:
        wanted = [n.strip() for n in a.only.split(",")]
        mods = [m for m in mods if m.NAME in wanted or m.NAME == "health"]
    st = load_state()
    if a.list:
        for m in mods:
            print(f"{m.NAME:12} due={due(m, st)!s:5} last={st.get(m.NAME)}")
        return
    if not a.once and not _single_instance():
        log.info("another bot.py is already running: exiting")   # 10-22 08:15-09:24 two bots (two
        return ALREADY_RUNNING                                   # runners) blocked each other's modules
    import client
    client.ensure_running(log.info)   # after a crash or reboot: relaunch the client, open the game
    bot = Bot(lock=False)   # the lock is taken per module (run_module), not for the whole loop
    if not a.once:
        _startup_wait(bot)
    if a.once:
        run_module(bot, next(m for m in mods if m.NAME == a.once), st)
        return
    switch_at = None
    if a.only and a.only_until:
        import datetime as dt
        now = dt.datetime.now(SERVER_TZ)
        h, mi = map(int, a.only_until.split(":"))
        switch_at = now.replace(hour=h, minute=mi, second=0, microsecond=0)
        if switch_at <= now:
            switch_at += dt.timedelta(days=1)
        log.info("all modules from %s server time", switch_at.strftime("%Y-%m-%d %H:%M"))
    import netwatch
    off = netwatch.startup_gap(os.path.join(HERE, "logs", "bot.log"))
    if off is not None and off > 10:
        log.info("the bot was off for %s (laptop off or asleep, or stopped): catching up on the day",
                 f"{off / 60:.1f} h" if off >= 90 else f"{off:.0f} min")
    netwatch.start()
    log.info("bot started: runs %s; waits %d s after your last click in the game",
             ", ".join(m.NAME for m in mods), safety.GAME_CLICK_GRACE)
    import perfboost
    log.info("client boost: %s", perfboost.apply())
    import client
    client.ensure_muted_shortcut(log.info)
    fps = None
    try:
        import fpsboost
        fps = fpsboost.FpsBoost(fpsboost.BOT_FPS)
        fps.start_thread()
        fps_on[0] = True
        log.info("fps boost: %d fps / %s quality on the next game load", fpsboost.BOT_FPS, fpsboost.QUALITY)
    except Exception as e:
        log.warning("fps boost not started: %s", e)
    def _restart_fps_hook(target=None):
        nonlocal fps
        try:
            if fps is not None:
                fps.close()
        except Exception:
            pass
        try:
            import cdp, fpsboost
            if target is None:
                try:
                    target = cdp.game_page()
                except Exception:
                    pages = [tg for tg in cdp.targets() if tg.get("type") == "page"]
                    target = pages[0] if pages else None
            fps = fpsboost.FpsBoost(fpsboost.BOT_FPS, target=target)
            fps.start_thread()
            fps_on[0] = True
            log.info("fps boost: re-attached after client restart (%d fps / %s)", fpsboost.BOT_FPS, fpsboost.QUALITY)
            return True
        except Exception as e:
            log.warning("fps boost re-attach failed: %s", e)
            fps = None
            return False
    from modules import health as _health_mod
    _health_mod.REATTACH_HOOK = _restart_fps_hook
    bot.g.yield_to_user = True
    try:
        import direct
        if direct.available("__nwHoldSet"):
            direct.call("__nwHoldSet", 1)
        if direct.available("__nwSetFps"):
            direct.call("__nwSetFps", 15)
        if direct.available("__nwSetQuality"):
            direct.call("__nwSetQuality", "medium")
    except Exception:
        pass
    worker = DirectWorker()
    worker.start()
    import state                    # the tap's messages kept across reloads (docs/state-db-plan.md)
    state_rec = state.Recorder(log)
    state_rec.start()
    recorder = None if safety.NEVER_YIELD else Recorder()
    stamp = _code_stamp()
    errors = 0                                  # laps in a row that ended in the handler below
    while True:
        if _code_changed(stamp):   # the runner (scratchpad runbot.sh) starts the new code
            log.info("code changed: restarting between modules")
            if fps is not None:
                fps.close()
            return
        if safety.user_away():
            try:
                why_net = netwatch.check(bot, log)   # internet loss, laptop sleep, the disconnect box
                if why_net:
                    import client
                    log.info("reconnecting the game: %s", why_net)
                    if client.reopen_game(log.info):
                        _reconnect(bot)
                        from modules import health
                        log.info("after reconnecting: %s", "in town" if health.wait_for_town(bot, 120)
                                 else "town not back yet (the next lap tries again)")
                    errors = 0
                    continue
            except Exception as ne:
                log.warning("netwatch reconnect failed: %r", ne)
        import client
        if client.logged_out(log.info):
            if client.auto_login(log.info):
                _reconnect(bot)
                from modules import health
                import config
                log.info("auto-login back on %s: %s", config.server_label(),
                         "in town" if health.wait_for_town(bot, 180) else "town not back yet")
                continue
            time.sleep(60)
            if not client.logged_out(log.info):
                client.ensure_running(log.info)
                _reconnect(bot)
                from modules import health
                log.info("signed in again: %s", "in town" if health.wait_for_town(bot, 180) else "town not back yet")
            continue
        if client.wrong_server():
            import config
            log.info("client is on the wrong server: switching to %s", config.server_label())
            if client.ensure_running(log.info):
                _reconnect(bot)
                from modules import health
                log.info("after server switch: %s", "in town" if health.wait_for_town(bot, 180) else "town not back yet")
            continue
        if switch_at:
            import datetime as dt
            if dt.datetime.now(SERVER_TZ) >= switch_at:
                mods, switch_at = all_modules(), None
                log.info("daily reset: now running every module: %s", ", ".join(m.NAME for m in mods))
        try:
            if not safety.user_away():
                t = time.time()
                while time.time() - t < 2:   # react to clicks quickly, full frames every ~2 s
                    if recorder.clicks:
                        recorder._log_clicks(bot)
                    time.sleep(0.05)
                recorder.tick(bot)
                continue
            if not worker.thread.is_alive():
                log.warning("direct worker thread had died: restarting it")
                worker = DirectWorker()
                worker.start()
            if not state_rec.is_alive():
                log.warning("state recorder thread had died: restarting it")
                state_rec = state.Recorder(log)
                state_rec.start()
            if fps is not None and not fps.alive():   # its thread died: interception left on
                fps.close()                            # hangs every game load (10-22 06:20-07:30)
                import fpsboost
                fps = fpsboost.FpsBoost(fpsboost.BOT_FPS)
                fps.start_thread()
                log.warning("fps boost thread had died: restarted it (paused loads released)")
            if fps is not None:
                _hook_watch(bot)
            _gold_watch()
            _daily_summary(st)
            _audit_watch()
            _compact_watch()
            _level_watch(st, mods)
            _vitality_watch(st)
            _ninja_watch(st)
            _equipped_watch(st)
            ran = no_game = busy = False
            for m in mods:
                if not safety.user_away():
                    break
                # Timed events / the tournament can't wait for a lap of modules (2026-10-21: the
                # beast event was reached 22 min late): an open window runs before anything else.
                for u in mods:
                    if (u is not m and hasattr(u, "urgent") and u.urgent() and due(u, st)
                            and safety.user_away()):
                        if run_module(bot, u, st):
                            ran = True
                        else:
                            busy = True
                            break
                if busy:
                    break
                if getattr(m, "ENABLED", True) and due(m, st):
                    if fps is not None:
                        _hook_watch(bot)
                    if hasattr(m, "ready") and not _ready(m, bot):
                        continue  # its cooldown is still running (town sidebar); check again next lap
                    if not _game_gate(bot):
                        no_game = True        # no game to drive: recovered or not, start the lap again
                        break
                    if run_module(bot, m, st):
                        ran = True
                    else:
                        busy = True
                        break
                    # Keshav: "make sure fortify is happening at the same time" - check it after
                    # every other module instead of once a lap, so long modules can't starve it.
                    # Never ahead of an open event window (10-25 20:59 fortify ran first and Konoha
                    # Defence was reached with its battle 2 s away).
                    pri = next((x for x in mods if x.NAME == "fortify"), None)
                    urgent_now = any(hasattr(u, "urgent") and u.urgent() and due(u, st) for u in mods)
                    if pri and m is not pri and not urgent_now and safety.user_away() and due(pri, st) \
                            and _ready(pri, bot):
                        if not run_module(bot, pri, st):
                            busy = True
                            break
                    if _code_changed(stamp):
                        break                 # restart at the top of the loop, between modules
            if _code_changed(stamp):
                continue
            if no_game:
                time.sleep(5)                 # not Yggdrasil on a page with no game: the gate again
                continue
            if busy:
                if not any(hasattr(u, "urgent") and u.urgent() and due(u, st) for u in mods):
                    time.sleep(4.0)
                else:
                    time.sleep(1.0)
                continue
            if (time.time() - LAST_WORK > IDLE_AFTER and safety.user_away()
                    and not any(hasattr(u, "urgent") and u.urgent() for u in mods)
                    and _IDLE.next_window() - 90 >= 180):
                # nothing to do for a while (Keshav 10-26: "either it should be fighting
                # trials/stages or go afk in the yggdrasil"): comprehend until the next window,
                # through run_module (the game lock, "you're back", the log)
                # leave only for a module whose own server-state ready() says it has work (not
                # for timers like health/mail/timed: they run when the session ends)
                _ygg_needs_ui = set()

                def _ygg_direct_ok(m):
                    hks = YGG_DIRECT_HOOKS.get(m.NAME)
                    if hks is None or m.NAME in _ygg_needs_ui:
                        return False
                    import direct, lv100
                    if lv100.stopped(m.NAME):
                        return False
                    return all(direct.available(h) for h in hks)

                def _tick_direct():
                    import state, ui
                    from modules import health
                    try:
                        hres = health.check_passive()
                        if hres is not None:
                            st["health"] = {"ts": time.time(), "day": server_day(), "result": hres}
                            save_state(st)
                    except Exception as he:
                        log.warning("   ygg-direct health passive failed: %r", he)
                    for m in mods:
                        if not getattr(m, "ENABLED", True) or not due(m, st):
                            continue
                        if not _ygg_direct_ok(m) or (hasattr(m, "ready") and not _ready(m, bot)):
                            continue
                        if not safety.user_away():
                            break
                        if any(hasattr(u, "urgent") and u.urgent() and due(u, st) for u in mods):
                            break
                        state.DIRECT = m.NAME
                        try:
                            res = m.run(_NoUIBot(bot))
                            st[m.NAME] = {"ts": time.time(), "day": server_day(), "result": res}
                            log.info("   ygg-direct %s: %s", m.NAME, res)
                        except ui.NeedsUI as nu:
                            _ygg_needs_ui.add(m.NAME)
                            log.info("   ygg-direct %s needs UI (%s); leaving Yggdrasil next tick", m.NAME, nu)
                            continue
                        except Exception as de:
                            log.warning("   ygg-direct %s failed: %r", m.NAME, de)
                        finally:
                            state.DIRECT = None
                        try:
                            state.sync()
                            state.ledger_sync()
                        except Exception:
                            pass
                        save_state(st)

                _IDLE.tick_direct = staticmethod(_tick_direct)
                def _idle_work():
                    if _code_changed(stamp):
                        return "code_changed"
                    from modules import health
                    if health.needs_restart() and due(health, st):
                        return "health"
                    return _unhooked() or next(
                        (m.NAME for m in mods if getattr(m, "ENABLED", True) and hasattr(m, "ready") and m.NAME != "health"
                         and due(m, st)
                         and not _ygg_direct_ok(m)
                         # a module whose last run did nothing ("not tournament time": its ready()
                         # only counts matches) waits for the session's end (11-17 it woke one at 3 min);
                         # bypass NOOP if ygg-direct just deferred this module via NeedsUI!
                         and (m.NAME in _ygg_needs_ui
                              or (st.get(m.NAME) or {}).get("day") != server_day()
                              or not NOOP.match(str((st.get(m.NAME) or {}).get("result") or "x").strip()))
                         and _ready(m, bot)), None)
                _IDLE.work = staticmethod(_idle_work)
                if run_module(bot, _IDLE, st):
                    globals()["LAST_WORK"] = time.time()
                continue
            # an empty lap waits only until the next module is due (a flat 30 s left a ~35 s gap
            # after every one-stage fights run, 10-26)
            waits = [st.get(m.NAME, {}).get("ts", 0) + getattr(m, "EVERY", 3600) - time.time()
                     for m in mods if not getattr(m, "DAILY", False)]
            soon = min((w for w in waits if w > 0), default=30)     # due-but-not-ready ones: 30 s
            to_idle = IDLE_AFTER - (time.time() - LAST_WORK)
            if to_idle > 0:
                soon = min(soon, to_idle + 0.5)  # wake when the idle session is due, not up to 30 s later
            wait_s = 1 if ran else max(1, min(30, soon))
            idle_fps = False
            try:
                if wait_s >= 5:
                    import direct
                    if direct.available("__nwSetFps"):
                        direct.call("__nwSetFps", 10)
                        idle_fps = True
                time.sleep(wait_s)
            finally:
                if idle_fps:
                    try:
                        import direct
                        direct.call("__nwSetFps", 15)
                    except Exception:
                        pass
            errors = 0
        except safety.UserBack:
            continue
        except GoldSpent as e:
            log.error("STOPPED: %s (strict F2P: gold never spent); supervisor.py won't restart the bot", e)
            if fps is not None:
                fps.close()
            return 42
        except Exception as e:
            errors += 1
            log.exception("loop error %d in a row; reconnecting in 10 s", errors)
            if errors == 6:                     # 10-24 21:43: the page was an error page and the
                import notify                   # bot spun like this for eleven hours unseen
                notify.send("Ninja World bot", f"The bot failed six laps in a row and keeps trying: "
                            f"{str(e)[:150]} (logs/bot.log)", key="loop-errors", every=3600)
            if errors >= 30:                    # ~5 min of failed laps: a fresh process (the
                log.error("%d failed laps in a row: exiting so the supervisor starts a fresh bot", errors)
                if fps is not None:             # supervisor restarts it in 5 s) re-runs the
                    fps.close()                 # whole client check
                return 2
            time.sleep(10)
            if errors in (3, 9, 15, 21):         # escalate: the page may hold no game frame at all
                try:
                    import client
                    from modules import health
                    if client.reopen_game(log.info):
                        _reconnect(bot)
                        log.info("after reopening the game: %s", "in town" if health.wait_for_town(bot, 90)
                                 else "town not back yet")
                except Exception as e2:
                    log.warning("reopening the game failed: %r", e2)
            try:
                import client
                if client.ensure_running(log.info) and fps is not None and not fps.alive():
                    import fpsboost
                    fps = fpsboost.FpsBoost(fpsboost.BOT_FPS)       # the old interceptor died with the client
                    fps.start_thread()
                _reconnect(bot)
            except Exception:
                pass


GOLD_WATCH = os.path.join(HERE, "logs", "gold_watch.json")
_watch_since = [time.time()]


class GoldSpent(Exception):
    pass


def _gold_watch():
    """Strict F2P: never spend real gold. Every gold value the server sends (SC_Account_CharInfoNtf
    at login, SC_Account_CharBaseInfoUpdate on each change) is compared with the last one known;
    if it went down, notify him and stop the bot (supervisor.py doesn't restart it). Coupons are
    only logged: they're spent on purpose (Double Reward ramen, an Arena chance)."""
    import statehook
    msgs = statehook.messages(_watch_since[0] - 1, ["SC_Account_CharInfoNtf", "SC_Account_CharBaseInfoUpdate"])
    if msgs is None:
        return
    _watch_since[0] = time.time()
    try:
        known = json.load(open(GOLD_WATCH, encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    changed = False
    for t, name, d, _ in msgs:
        for key in ("gold", "coupons"):
            if not d or d.get(key) is None:
                continue
            old, new = known.get(key), d[key]
            if old is not None and new < old:
                log.warning("%s went %s -> %s (%s at %s)", key, old, new, name, time.strftime("%H:%M:%S", time.localtime(t)))
                if key == "gold":
                    import notify
                    notify.send("Ninja World bot STOPPED", f"Gold went {old} -> {new} at "
                                f"{time.strftime('%H:%M:%S', time.localtime(t))}. The bot stopped itself; "
                                "check logs/clicks before restarting it.", key="gold", every=0)
                    known[key] = new
                    json.dump(known, open(GOLD_WATCH, "w", encoding="utf-8"))
                    raise GoldSpent(f"gold {old} -> {new}")
            if old != new:
                known[key], changed = new, True
    if changed:
        json.dump(known, open(GOLD_WATCH, "w", encoding="utf-8"))


class DirectWorker:
    """Direct-send work alongside the screen modules (Keshav 10-25: "since we are using direct packet
    sends, we can parallelize some of the work"). The screen is one, so everything that clicks stays
    in the main loop; this thread only calls the client's own senders, never clicks:
    - fortify presses: the cooldown drains in real time and can't be banked, so the minutes inside
      a long module (a 14-min Trial) were lost presses; a refusal ends the worker's run instead of
      teaching a cap (it may press while a module fights);
    - the day's chakra practices (modules/chakra.py TARGET).
    Every WORKER_EVERY s, only while Keshav is away; each module keeps its own gold checks, and a
    module's own run and the worker's never overlap (their busy locks)."""
    WORKER_EVERY = 90

    def __init__(self):
        import threading
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, name="direct-worker", daemon=True)

    def start(self):
        self.thread.start()
        log.info("direct worker started: fortify presses and chakra practices alongside the modules")

    def _loop(self):
        import game
        while not self.stop.wait(self.WORKER_EVERY):
            try:
                if not safety.user_away() or game.script_waiting():
                    continue
                import direct
                import state
                if state.SOURCE in ("timed", "tournament"):
                    continue
                from modules import chakra, fortify
                state.WORKER_DIRECT = "fortify"
                if direct.available("__nwFortify") and fortify._all_capped() is False:
                    cd = fortify._cooldown()
                    if cd is None or cd <= fortify.CD_LIMIT - 120:
                        out = fortify._run_direct(None, learn=False)
                        if out and out not in ("UI", "busy") and "fortified 0 times" not in out \
                                and not out.startswith("no gear data"):
                            log.info("   worker fortify: %s", out)
                state.WORKER_DIRECT = "chakra"
                if direct.available("__nwDipOne") and not os.path.exists(chakra.STOP):
                    n = chakra.plays_today()
                    if n is not None and n < chakra._target():
                        out = chakra._run_direct(None)
                        if out and out != "busy":
                            log.info("   worker chakra: %s", out)
                state.sync()
                state.ledger_sync()
                state.WORKER_DIRECT = None
            except StopIteration:
                log.info("   worker stopped iteration cleanly")
                __import__("state").WORKER_DIRECT = None
            except Exception as e:
                log.warning("direct worker: %r", e)
                __import__("state").WORKER_DIRECT = None


_compact_at = [0.0]


def _compact_watch():
    """Keep the client window just big enough for the game (window.compact; Keshav 11-24): checked
    every 10 min, so a client restart that opens it full screen again is caught."""
    if time.time() - _compact_at[0] < 600:
        return
    _compact_at[0] = time.time()
    try:
        import window
        window.compact(log.info)
    except Exception as e:                      # no game frame yet (loading): the next check
        log.debug("compact window: %r", e)


_audit_at = [0.0]


def _audit_watch():
    """logs/audit.md (audit.py: work done today, what is left) rewritten every 30 min."""
    import statehook
    if _audit_at[0] == 0.0 and not statehook.live():
        return
    if time.time() - _audit_at[0] < 1800:
        return
    _audit_at[0] = time.time()
    try:
        import audit
        with open(audit.OUT, "w", encoding="utf-8") as f:
            f.write(audit.build() + "\n")
    except Exception as e:
        log.warning("audit not written: %r", e)


def _daily_summary(st):
    """Once a server day: a notification with yesterday's outcome (details: report.py)."""
    day = server_day()
    if st.get("_summary_day") == day:
        return
    if st.get("_summary_day") is None:            # first run: start counting from today
        st["_summary_day"] = day
        save_state(st)
        return
    prev = st["_summary_day"]
    st["_summary_day"] = day
    save_state(st)
    lines = [ln for ln in open(os.path.join(HERE, "logs", "bot.log"), encoding="utf-8", errors="replace")
             if ln.startswith(prev)]
    runs = sum(1 for ln in lines if " INFO    " in ln)
    bad = sum(1 for ln in lines if " INFO    " in ln and ("not found" in ln or "stuck" in ln)) \
        + sum(1 for ln in lines if " ERROR " in ln)
    tasks = next((ln.rsplit("done today", 1)[0].split()[-1] for ln in reversed(lines)
                  if "INFO    dailytask:" in ln and "done today" in ln), "?")
    import statehook
    info = statehook.latest("SC_Account_CharInfoNtf") or {}
    try:
        gold = json.load(open(GOLD_WATCH, encoding="utf-8")).get("gold")
    except (OSError, ValueError):
        gold = None
    import notify
    notify.send("Ninja World bot", f"{prev}: {runs} module runs, {bad} problems, daily tasks {tasks}, "
                f"Lv{info.get('level', '?')}, gold {gold}. Details: uv run python report.py {prev}",
                key=f"summary-{prev}", every=0)


def _vitality_watch(st):
    """One notification when the Vitality stock falls below 80: from then on it regenerates
    (+1/30 min, plus 5 at 12:00 and 18:00), about 60 stage entries a day instead of ~40 an hour
    (docs/vitality.md)."""
    import statehook
    v = statehook.vitality()
    if v is None:
        return
    if v >= 100 and st.get("_vit_low"):
        st["_vit_low"] = False
        save_state(st)
    elif v < 80 and not st.get("_vit_low"):
        st["_vit_low"] = True
        save_state(st)
        import notify
        notify.send("Ninja World bot", f"Vitality is down to {v}: the stock is spent. It now refills about 60 "
                    "a day, so story-stage EXP drops to ~2.4M/day.", key="vitality-low", every=0)


_ready_err = {}


def _ready(m, bot):
    """m.ready(bot), but a check that fails means "run as before" (ready() reads server state; a
    decoder surprise mustn't drop into the loop's reconnect). Logged once an hour per module."""
    try:
        return m.ready(bot)
    except (safety.UserBack, GoldSpent):
        raise
    except Exception as e:
        if time.time() - _ready_err.get(m.NAME, 0) > 3600:
            _ready_err[m.NAME] = time.time()
            log.warning("   %s: ready() failed (%r): running it anyway", m.NAME, e)
        return True


def _equipped_watch(st):
    """Remember what every ninja wears (equipped.py, Keshav 2026-10-24: "the bot should have
    memory as to what we have equipped"). The tap's equipment() empties on a health reload until
    the login message arrives again, and a module then sees no worn gear at all."""
    import equipped
    if time.time() - (st.get("_equipped_at") or 0) < 600:
        return
    st["_equipped_at"] = time.time()
    save_state(st)
    if equipped.save(note="auto") and equipped.summary():
        log.info("   equipped: %s", equipped.summary()[:300])


def _ninja_watch(st):
    """The F2P ninja plan (ninjagoals.py): one row of proof/soul counts a day (income rates), and
    one notification when a Name Hall recruit or advance becomes affordable without gold
    (modules/namehall.py takes it)."""
    import ninjagoals
    have = ninjagoals.holdings()
    if have is None:
        return
    if ninjagoals.log_day(have):
        log.info("   ninja goals: %s", ninjagoals.summary(ninjagoals.status(have)))
    seen = set(st.get("_ninja_ready", []))
    for g, _parts, ready in ninjagoals.status(have):
        if ready and g["name"] not in seen:
            seen.add(g["name"])
            st["_ninja_ready"] = sorted(seen)
            save_state(st)
            import notify
            notify.send("Ninja World bot", f"{g['name']} ({g['act']}) is affordable now in the Shinobi Name "
                        "Hall, no gold: the namehall module takes it (an advance that would cost levels "
                        "waits for your OK).", key=f"ninja-{g['name']}", every=0)


LEVEL_UP_MODULES = ("quiz", "fortify", "realm", "fights", "sellstale", "losttower", "freebies",
                    "bloodlimit", "epicequip", "riaccessory", "undertown", "alien", "taboo",
                    "myoboku", "trials", "makeequip", "useitems", "guildcamp",
                    "titles", "lostartifacts", "challenge")


def _level_watch(st, mods):
    """Pajeet's level from the state tap (SC_Account_CharInfoNtf at login; SC_Account_CharUpgradeNtf
    when any ninja levels up - bench ninjas never pass him, so the highest level is his). A rise
    is logged and notified, and the modules that depend on the level run on the next lap: quiz (a
    new question), fortify (a higher cap), realm (new pages at Lv100), fights (level-gated main
    quests), sellstale (the gear tier), losttower. Modules may also define on_level_up(level)."""
    import statehook
    levels = [d["level"] for d in (statehook.latest("SC_Account_CharInfoNtf"),
                                   statehook.latest("SC_Account_CharUpgradeNtf")) if d and d.get("level")]
    if not levels:
        return
    level, old = max(levels), st.get("_level")
    if old is not None and level <= old:
        return
    st["_level"] = level
    save_state(st)
    if old is None:
        return                                   # first reading: nothing to compare with
    log.info("LEVEL UP: Lv%s -> Lv%s; next lap runs %s", old, level, ", ".join(LEVEL_UP_MODULES))
    for name in LEVEL_UP_MODULES:
        if isinstance(st.get(name), dict):
            st[name]["ts"], st[name]["day"] = 0, None
    save_state(st)
    for m in mods:
        if hasattr(m, "on_level_up"):
            try:
                m.on_level_up(level)
            except Exception:
                log.exception("%s.on_level_up failed", m.NAME)
    import notify
    handled, todo = _unlocks(level)
    import config
    msg = f"{config.char_name('Character')} reached Lv{level}."
    if handled:
        msg += " Bot handles: " + ", ".join(handled) + "."
    if todo:
        msg += " NOT automated yet: " + ", ".join(todo) + "."
    log.info("   %s", msg)
    with open(os.path.join(HERE, "logs", "levelups.md"), "a", encoding="utf-8") as f:
        f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {msg}\n")
    notify.send("Ninja World bot", msg[:400], key=f"level-{level}", every=0)


def _unlocks(level):
    """What data/level_unlocks.json says opens at `level` (from the game data, 10-22), split into
    what the bot already does and what it doesn't (new functions, events, trials it doesn't know)."""
    try:
        entries = json.load(open(os.path.join(HERE, "data", "level_unlocks.json"), encoding="utf-8")).get(str(level), [])
    except (OSError, ValueError):
        return [], []
    from modules import trials
    names = {"story_stages": "new stages + their quests (fights)", "main_quest": None, "side_quests": None,
             "fortify_cap": "fortify cap +1", "quiz": "new quiz question", "gift": "Main Level chest (freebies)"}
    handled, todo = [], []
    for e in entries:
        kind, what = e.get("kind"), e.get("what", "")
        title = what.split(" (")[0].split(":")[0]
        if kind in names:
            if names[kind] and names[kind] not in handled:
                handled.append(names[kind])
        elif kind == "realm":
            handled.append(f"{title} (realm pages forward)")
        elif kind == "trial" and any(k in what.lower().replace("'", "") for k in trials.ROWS):
            handled.append(title)
        else:
            todo.append(title)
    return handled, todo


_unhooked_since = [None]


_reload_fails = [0]
_stale_reload = [0.0]
STALE_AFTER = 15 * 60


def _stale_watch(bot):
    """The tap can go quiet while the page stays up (11-19 11:10:57: no message for 30+ min).
    Works even off-town (modal/splash/frozen scene): tries to_town(), then reloads if still stale."""
    import game
    import statehook
    import ui
    try:
        newest = statehook._get_tap().eval("(function(){var q=window.__nwq||[];return q.length?q[q.length-1][1]:0})()")
    except Exception:
        return
    if not newest or time.time() - newest / 1000 < STALE_AFTER or time.time() - _stale_reload[0] < 1800:
        return
    if not game.try_lock():
        return
    try:
        from modules import crusade, health
        img = bot.shot()
        if bot.find("skip", screen=img) or crusade.state(img) in ("battle", "prep", "victory"):
            return
        if not ui.in_town(img):
            ui.to_town(bot, tries=4)
            time.sleep(2)
            try:
                newest2 = statehook._get_tap().eval("(function(){var q=window.__nwq||[];return q.length?q[q.length-1][1]:0})()")
                if newest2 and time.time() - newest2 / 1000 < STALE_AFTER:
                    return
            except Exception:
                pass
        _stale_reload[0] = time.time()
        log.info("state tap silent for %d min (no server message): to_town + reload (%s)",
                 (time.time() - newest / 1000) // 60, health.reload_game(bot))
    finally:
        game.release_lock()


def _startup_wait(bot):
    """The first module waits for the game (12-03 09:11, after a reboot: chakra, sellstale and
    dailytask ran on a loading page and took 13 min to fail "not found"). A game frame that is
    drawing and not the PLAY/loading splash counts as ready, whatever scene it shows (a code-change
    restart can land in Yggdrasil or a stage: modules find their own way to town). Otherwise up to
    3 min for the town (wait_for_town clicks PLAY), then the game is opened again once."""
    from modules import health
    import client
    if _game_ready(bot):
        return
    t = time.time()
    if health.wait_for_town(bot, 180):
        log.info("game ready after %d s", time.time() - t)
        return
    log.info("no game 3 min after the start: reopening it (%s)", client.reopen_game(log.info))
    _reconnect(bot)
    log.info("after reopening: %s", "in town" if health.wait_for_town(bot, 150) else "town not back yet")


def _game_ready(bot):
    """A game frame that draws something other than black or the PLAY/loading splash."""
    from modules import health
    import ui
    if not _game_frame(bot):
        return False
    try:
        img = bot.shot()
    except Exception:
        return False
    if health.blank(img) or ui._flash_splash(img):
        return False
    return not bot.find("play_btn", 0.85, region=(400, 480, 1259, 645), screen=img)


_gate = {"reopened": 0.0}


def _game_frame(bot):
    try:
        return bot.g.frame() is not None
    except Exception:
        return False


def _game_gate(bot):
    """False when the page holds no game frame (a loading, error or reopened page). Then the due
    module isn't started (each would spend 2-3 min failing to find the town: 12-03 09:11-09:25, 13
    min) and the game is opened again at once, at most every 3 min, under the game lock. Costs one
    page eval per module run (the frame lookup every shot makes anyway)."""
    import game
    if _game_frame(bot):
        return True
    time.sleep(5)                              # a page mid-navigation: look once more
    if _game_frame(bot):
        return True
    if time.time() - _gate["reopened"] < 180 or not game.try_lock():
        return False
    try:
        import client
        from modules import health
        _gate["reopened"] = time.time()
        log.info("no game frame before a module: reopening the game (%s)", client.reopen_game(log.info))
        _reconnect(bot)
        log.info("after reopening: %s", "in town" if health.wait_for_town(bot, 150) else "town not back yet")
    finally:
        game.release_lock()
    return False


def _unhooked():
    """'state hook' when the game page runs without the tap (Yggdrasil idle leaves for the reload),
    else None."""
    import fpsboost
    import statehook
    return "state hook" if fps_on[0] and fpsboost.STATE_HOOK and not statehook.live() else None


fps_on = [False]


def _hook_watch(bot):
    """fpsboost patches the game as it loads (state hook, 60 fps); a load while no bot ran (the
    runner's 30 s restart gap, a manual reload) has neither. A page still unhooked a minute later
    is reloaded once from town, under the game lock (10-22 14:09 a script reloaded in the gap)."""
    import fpsboost
    import game
    import statehook
    import ui
    if fpsboost.STATE_HOOK and statehook.live():
        _unhooked_since[0] = None
        _stale_watch(bot)
        return
    if not fpsboost.STATE_HOOK:
        _unhooked_since[0] = None
        return
    if _unhooked_since[0] is None:
        _unhooked_since[0] = time.time()
        return
    if time.time() - _unhooked_since[0] < 60 or not game.try_lock():
        return
    try:
        try:
            town = ui.in_town(bot.shot())
        except Exception:
            town = None                   # no game frame to shoot (a black page)
        if town:
            from modules import health
            log.info("game page loaded without the state hook: reloading (%s)", health.reload_game(bot))
            _unhooked_since[0] = None
        elif time.time() - _unhooked_since[0] >= 90:
            # no tap and no town for 90 s: a black page whose game frame is gone or stuck at the
            # login (10-26 05:17-05:22 until Keshav saw it): open the game again
            import client
            log.info("no game for 90 s (black page): reopening the game (%s)", client.reopen_game(log.info))
            _reconnect(bot)
            from modules import health      # 12-03 09:14: modules ran on the reopening page, 6 min of
            log.info("after reopening: %s", "in town" if health.wait_for_town(bot, 150)  # "not found"
                     else "town not back yet")
            _unhooked_since[0] = None
    finally:
        game.release_lock()


_code_check = [0.0, 0.0]


def _code_changed(stamp, settle=60):
    """The code changed since `stamp` and has been left alone for `settle` s: a burst of commits
    restarts the bot once, not once per commit (10-22 15:44-15:47: three restarts, ~40 s each)."""
    now = time.time()
    if now - _code_check[0] >= 15:
        _code_check[0] = now
        _code_check[1] = _code_stamp()
    newest = _code_check[1]
    return newest > stamp and now - newest >= settle


def _code_stamp():
    """Newest modification time of the bot's code (*.py here and in modules/): a change makes
    the loop exit between modules, so new code goes live without killing a module halfway
    (10-22: a kill mid-Trials lost the run)."""
    import glob
    return max(os.path.getmtime(f) for f in glob.glob(os.path.join(HERE, "*.py"))
               + glob.glob(os.path.join(HERE, "modules", "*.py")))


class Recorder:
    """While Keshav plays: learn from him without touching the game.

    - Saves a frame whenever the screen changes (rec/, newest 3000 kept).
    - Logs every left click inside the game in game coordinates to rec/clicks.csv,
      with the frame before the click and frames 0.4 s / 1.5 s after it, so new
      screens and the buttons he presses can be turned into bot steps.
    """

    def __init__(self, keep=3000):
        import threading
        self.dir = os.path.join(HERE, "rec")
        os.makedirs(self.dir, exist_ok=True)
        self.keep, self.last, self.last_name = keep, None, ""
        self.clicks = []
        self.lock = threading.Lock()
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        threading.Thread(target=self._watch_mouse, daemon=True).start()

    def _watch_mouse(self):
        down = False
        while True:
            pressed = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
            if pressed and not down:
                pt = wt.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                with self.lock:
                    self.clicks.append((time.time(), pt.x, pt.y))
            down = pressed
            time.sleep(0.05)   # 20 Hz still sees every click (~100 ms long); was 100 Hz (11-29: CPU)

    def _shot(self, bot):
        g = bot.g
        g.yield_to_user = False  # recording is passive: never interrupted
        try:
            return g.shot()
        except Exception:
            return None
        finally:
            g.yield_to_user = True

    def _save(self, img, suffix=""):
        name = f"{time.strftime('%m%d-%H%M%S')}{suffix}.jpg"
        img.save(os.path.join(self.dir, name), quality=85)
        return name

    def _to_game(self, bot, sx, sy):
        try:
            hwnd = client_window()
            pt = wt.POINT(0, 0)
            user32.ClientToScreen(hwnd, ctypes.byref(pt))
            fx, fy, fw, fh, dpr = bot.g.frame()
            gx, gy = (sx - pt.x) / dpr - fx, (sy - pt.y) / dpr - fy
            if 0 <= gx < fw and 0 <= gy < fh:
                return round(gx * 1259 / fw), round(gy)
        except Exception:
            pass
        return None

    def _log_clicks(self, bot):
        with self.lock:
            clicks, self.clicks = self.clicks, []
        for t, sx, sy in clicks:
            pos = self._to_game(bot, sx, sy)
            if not pos:
                continue
            before = self.last_name
            after = []
            prev = getattr(self, "_prev_click", None)
            self._prev_click = (t, pos)
            repeat = prev and t - prev[0] < 3 and abs(pos[0] - prev[1][0]) < 15 and abs(pos[1] - prev[1][1]) < 15
            for delay in (() if repeat else (0.4, 1.5)):  # rapid repeats (SKIP spam): log only
                time.sleep(max(0, t + delay - time.time()))
                img = self._shot(bot)
                if img is not None:
                    after.append(self._save(img, f"-click{len(after) + 1}"))
            path = os.path.join(self.dir, "clicks.csv")
            new = not os.path.exists(path)
            with open(path, "a", encoding="utf-8") as f:
                if new:
                    f.write("time,gx,gy,before,after1,after2\n")
                stamp = time.strftime('%H:%M:%S', time.localtime(t))
                f.write(f"{stamp},{pos[0]},{pos[1]},{before},{','.join(after)}\n")

    def tick(self, bot):
        import numpy as np
        self._log_clicks(bot)
        img = self._shot(bot)
        if img is None:
            return
        small = np.asarray(img.resize((160, 82))).astype(np.int16)
        if self.last is not None and np.abs(small - self.last).mean() <= 6:
            return
        self.last = small
        self.last_name = self._save(img)
        files = sorted(f for f in os.listdir(self.dir) if f.endswith(".jpg"))
        for f in files[:-self.keep]:
            os.remove(os.path.join(self.dir, f))


if __name__ == "__main__":
    raise SystemExit(main() or 0)
