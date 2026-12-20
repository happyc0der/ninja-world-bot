"""Configuration loader for Ninja World Bot.

Precedence:
  1. Environment variables (NW_CONFIG, NW_SERVER_ID, NW_PSRC, NW_CHAR_NAME,
     NW_CDP_PORT, NW_SHORTCUT, NW_CREDS_PATH, NW_NEVER_YIELD)
  2. Local gitignored config.json (repo root or ~/.ninjaworldbot/config.json)
  3. Live server auto-detection (SC_Account_CharInfoNtf / open CDP tab)
  4. Safe conservative public defaults (strict F2P, opt-in selling/coupons)
"""
import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
USER_DIR = os.path.join(os.path.expanduser("~"), ".ninjaworldbot")

DEFAULTS = {
    "server": {
        "base_url": "https://www.plaync100.net",
        "server_id": None,
        "psrc": None,
        "timezone": "America/New_York",
    },
    "account": {
        "character_name": None,
    },
    "client": {
        "cdp_port": 9333,
        "shortcut_path": None,
        "mute_audio": True,
        "auto_login_creds_path": "~/.ninjaworldbot/login.json",
    },
    "safety": {
        "always_idle": True,
        "never_yield": False,
        "game_click_grace": 20,
        "coupons_daily_double_reward": 6,
        "coupon_shop_enabled": False,
        "coupon_shop_reserve": 1000,
    },
    "resources": {
        "chakra_daily_target": 20,
        "chakra_silver_floor": 50_000_000,
        "beastwash_silver_floor": 450_000_000,
        "eightgates_max_guide_cost": 5_000_000,
        "max_friends": 40,
        "health_reload_mb": 900,
        "health_freshen_mb": 600,
    },
    "plans": {
        "useitems_lv110_order": [],
        "useitems_ri1_priority": [],
        "prep_proof_threshold": 550,
        "awaken_guard_hero_ids": None,
    },
    "integrations": {
        "notifications_enabled": True,
        "quiz_ollama_url": None,
        "quiz_ollama_model": "gemma4:12b",
    },
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


_cache = None


def _config_file():
    env_p = os.environ.get("NW_CONFIG")
    if env_p:
        return env_p
    repo_p = os.path.join(HERE, "config.json")
    if os.path.exists(repo_p):
        return repo_p
    user_p = os.path.join(USER_DIR, "config.json")
    if os.path.exists(user_p):
        return user_p
    return None


def load(force=False):
    global _cache
    if _cache is not None and not force:
        return _cache
    raw = {}
    p = _config_file()
    if p and os.path.exists(p):
        try:
            with open(p, encoding="utf-8-sig") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            raw = {}
    _cache = _merge(DEFAULTS, raw)
    return _cache


def get(dotted, default=None):
    cur = load()
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def data_path(filename):
    """Prefer gitignored data/<stem>.local.<ext> when present, else data/<filename>."""
    stem, ext = os.path.splitext(filename)
    local = os.path.join(DATA_DIR, f"{stem}.local{ext}")
    if os.path.exists(local):
        return local
    return os.path.join(DATA_DIR, filename)


def server_id():
    return os.environ.get("NW_SERVER_ID") or (str(get("server.server_id")) if get("server.server_id") is not None else None)


def psrc():
    env = os.environ.get("NW_PSRC")
    if env is not None:
        return env or None
    val = get("server.psrc")
    return str(val) if val else None


def base_url():
    return (get("server.base_url") or "https://www.plaync100.net").rstrip("/")


def server_path():
    sid = server_id()
    if not sid:
        return "/game/ninjaworld/play/"
    p = psrc()
    return f"/game/ninjaworld/play/{sid}/psrc/{p}" if p else f"/game/ninjaworld/play/{sid}"


def game_url():
    sid = server_id()
    if not sid:
        return base_url() + "/"
    return base_url() + server_path()


def server_label():
    sid = server_id()
    if not sid:
        return "auto"
    p = psrc()
    return f"server {sid} ({p})" if p else f"server {sid}"


def char_name(default=""):
    env = os.environ.get("NW_CHAR_NAME")
    if env:
        return env
    cfg_val = get("account.character_name")
    if cfg_val:
        return cfg_val
    try:
        import statehook
        live = statehook.char_name()
        if live:
            return live
    except Exception:
        pass
    return default


def cdp_port():
    env = os.environ.get("NW_CDP_PORT")
    if env:
        try:
            return int(env)
        except ValueError:
            pass
    return int(get("client.cdp_port") or 9333)


def shortcut_path():
    env = os.environ.get("NW_SHORTCUT")
    if env:
        return os.path.expanduser(env)
    val = get("client.shortcut_path")
    if val:
        return os.path.expanduser(val)
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Ninja World (bot mode).lnk")


def creds_path():
    env = os.environ.get("NW_CREDS_PATH")
    if env:
        return os.path.expanduser(env)
    val = get("client.auto_login_creds_path") or "~/.ninjaworldbot/login.json"
    return os.path.expanduser(val)


def never_yield():
    env = os.environ.get("NW_NEVER_YIELD")
    if env is not None:
        return env.strip().lower() in ("1", "true", "yes", "on")
    return bool(get("safety.never_yield", False))
