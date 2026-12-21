# Ninja World Bot

A strict-F2P, state-driven AFK automation bot for **Ninja World** (`www.plaync100.net`) on Windows.

It drives the official Electron/Flash client through Chrome DevTools Protocol (`127.0.0.1:9333`), reads live game state directly from decoded server packets via an in-memory SWF tap (`statehook.py`), and refuses to spend real gold.

## Key Features

- **Strict F2P safety rails**
  - Gold-spending packets are not hooked and gold-spend buttons are guarded by `safety.FORBIDDEN`.
  - `_gold_watch()` continuously compares server gold updates (`SC_Account_CharInfoNtf`, `SC_Account_CharBaseInfoUpdate`). Any drop halts the bot with exit code `42` so `supervisor.py` will not restart it.
  - Per-module tripwires write `data/<module>_stopped` and send Windows toast notifications if an unexpected gold/coupon change or BP drop occurs.
  - Coupon spending is opt-in (`coupon_shop_enabled: false` by default) and capped for Daily Task Double Reward (`coupons_daily_double_reward: 6`).
  - Stale-gear selling is opt-in (`data/sell_policy.json` defaults to `{"enabled": false}`).
- **Server-state driven (minimal stuck screens)**
  - `statehook.py` injects a lightweight SWF packet tap + direct sender bridges (196 allowlisted callbacks verified by `direct.py`, including Wave N–P zero-UI Daily Task / Pet / Occult / Jutsu Lab / Treasure Refresh / Lead Level Gifts / Elite Toast / Six Paths non-combat / Samsara non-combat / Top Kages Practice / Xmas bag fortify hooks, UI null-guards across 17 classes, and live golden-ring gating via `__nwRings()`) and keeps messages across reloads in `data/state.db`.
  - `fpsboost.py` intercepts the SWF load in memory so no game binaries on disk are modified, drops idle FPS to conserve CPU, and forces a clean reload if Flash leaks memory or freezes.
- **90 modular tasks** covering dailies, fights, trials, events, BP upgrades, bag cleanup, and recovery:
  - *Progression & Combat:* `arena`, `crusade`, `elite`, `fights`, `fivekages`, `globalarena`, `globalarenareward`, `jbattle`, `jutsulab`, `kaguya`, `losttower`, `samsara`, `sixpaths`, `timed`, `topkages`, `tournament`, `trials`, `wings`, `worldwar`
  - *Battle Points & Gear:* `accessories`, `awaken`, `badges`, `beastraise`, `beastwash`, `chakra`, `channeling`, `collections`, `eightgates`, `enchant`, `fortify`, `jades`, `makeequip`, `militaryrank`, `myoboku`, `namehall`, `ninjabond`, `ninjastars`, `ninjatalent`, `ninjatraining`, `potency`, `reincarnate`, `sability`, `seektruth`, `swpn`, `transform`, `weaponguide`
  - *Economy, Shops & Maintenance:* `arenashop`, `badgeshop`, `bag`, `bagclock`, `bagspace`, `bequick`, `claims`, `codes`, `couponshop`, `daily`, `dailytask`, `eventwatch`, `freebies`, `friends`, `gacha`, `gatherspirits`, `guildcamp`, `guildvault`, `health`, `hokage`, `janken`, `loginpoints`, `mail`, `masterslave`, `ninjatreasure`, `nwwshop`, `online`, `proofredeem`, `quests`, `quiz`, `ramen`, `realm`, `sellstale`, `slavecatch`, `thanksgiving`, `treasurehunt`, `treasuretree`, `tsunadedice`, `tsunadewish`, `useitems`, `warlordshop`, `wheeloffate`, `xmasmatch`, `yggdrasil` (run `bot.py --list` for the live schedule).
- **Low footprint**
  - `OPENBLAS_NUM_THREADS=1` prevents NumPy/OpenBLAS thread bloat.
  - Background `supervisor.py` auto-restarts on code updates and cleanly tracks process state without spawning visible terminals.

## Requirements

- **OS:** Windows 10/11 (uses WinRT OCR, Windows window management, and optional toast notifications)
- **Python:** 3.12+ managed with [`uv`](https://docs.astral.sh/uv/)
- **Client:** Official `www.plaync100.net` desktop client launched with `--remote-debugging-port=9333` (and optional `--mute-audio`)

## Setup

1. **Clone and install dependencies:**
   ```powershell
   git clone https://github.com/happyc0der/ninja-world-bot.git
   cd ninja-world-bot
   uv sync
   ```

2. **Create your local config (gitignored):**
   ```powershell
   Copy-Item config.example.json config.json
   ```
   Edit `config.json` to set your server (`server.server_id`, `server.psrc`) and optional preferences:
   - Leave `server.server_id` as `null` to auto-detect from the open tab.
   - Leave `safety.never_yield` as `false` so the bot pauses whenever you move the mouse or type (set `true` only on a dedicated AFK machine).
   - Enable `safety.coupon_shop_enabled` only if you want excess coupons above `coupon_shop_reserve` spent on recruit proofs.
   - Optional local auto-login credentials live outside the repo at `~/.ninjaworldbot/login.json` (`{"email": "...", "password": "..."}`). Never commit credentials.

3. **Optional per-account plan overrides (gitignored):**
   Copy any default JSON you want to customize to `data/<name>.local.json`:
   - `data/makeequip_plan.local.json` — gear crafting order (`$main` and `$team` expand dynamically to your active formation).
   - `data/jade_plan.local.json` — custom main/carry/fastest hero IDs (defaults to auto-detect).
   - `data/formation_plan.local.json` — bench ninjas to feed before swapping in.
   - `data/sell_policy.local.json` — set `{"enabled": true}` to allow selling stale gear & duplicate accessories.
   - `data/skip_policy.local.json` — auto-written when a battle SKIP prompt asks for a card or gold.

4. **Launch the game client in bot mode:**
   Create a shortcut (for example in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\`) pointing to `www.plaync100.net.exe` with:
   ```text
   --remote-debugging-port=9333 --mute-audio --disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows
   ```
   Log into your server once, then start the bot.

## CLI Usage

```powershell
# Run continuously under the watchdog supervisor
uv run python supervisor.py

# Install / stop / uninstall the background Windows Scheduled Task
uv run python supervisor.py --install
uv run python supervisor.py --stop
uv run python supervisor.py --uninstall

# Check live status (read-only)
uv run python supervisor.py --status

# Run the bot directly in the foreground
uv run python bot.py

# List all registered modules and last run times
uv run python bot.py --list

# Run a single module immediately
uv run python bot.py --once daily

# Generate a read-only daily activity report (logs/audit.md)
uv run python audit.py

# Verify SWF bytecode hooks offline
uv run python statehook.py check path\to\TApplication.swf
```

## Configuration Precedence

1. Environment variables: `NW_CONFIG`, `NW_SERVER_ID`, `NW_PSRC`, `NW_CHAR_NAME`, `NW_CDP_PORT`, `NW_SHORTCUT`, `NW_CREDS_PATH`, `NW_NEVER_YIELD`
2. Local gitignored `config.json` (repo root or `~/.ninjaworldbot/config.json`)
3. Live game-state auto-detection (`SC_Account_CharInfoNtf` / open CDP tab)
4. Safe conservative public defaults (`config.py`)

## Troubleshooting

- **Bot halted with exit code `42`:** Gold decreased. Inspect `logs/gold_watch.json` and `logs/bot.log` before restarting.
- **A module stopped running:** Check for `data/<module>_stopped`, inspect the reason inside, and delete the file only after verifying the cause.
- **No direct senders / `statehook.live()` is `False`:** Trigger a page reload (`health.reload_game`) so `fpsboost.py` intercepts the SWF load cleanly.
- **High Flash memory or blank screen:** `health.py` automatically restarts the Flash plugin and reloads when private RAM exceeds `health_reload_mb` (default `900` MB) or CPU stalls.

## License

[MIT](LICENSE)
