# Operations Runbook

This bot trades real CAD on a live Kraken account from a Hetzner VPS. When something looks wrong, this file is the first place to look. Every section is concrete commands you can paste, not descriptions.

> **Quick reference card**
> - **Server:** `root@204.168.204.221` (Hetzner CX23, Ubuntu 24.04, ships Python 3.12 by default)
> - **Service:** `kraken-bot.service` (systemd, `Restart=always`)
> - **Python floor:** 3.10+ (Day 87 — see `SECURITY.md` bump procedure for why)
> - **Server path:** `/root/kraken-bot/`
> - **Local path:** `/Users/evanoseen/kraken-bot/`
> - **Live config:** `/root/kraken-bot/.env` on the server (NEVER committed)
> - **Live trading toggle:** `DRY_RUN=false` in `.env`

---

## 1. SSH access

### Connect to the server

```bash
ssh root@204.168.204.221
```

The Hetzner CX23 runs Ubuntu 24.04. The bot lives at `/root/kraken-bot/` and runs as root under systemd.

### One-shot remote commands (no full shell)

```bash
ssh root@204.168.204.221 'systemctl status kraken-bot --no-pager'
ssh root@204.168.204.221 'journalctl -u kraken-bot -n 50 --no-pager'
ssh root@204.168.204.221 'cat /root/kraken-bot/positions.json'
ssh root@204.168.204.221 'tail -50 /root/kraken-bot/bot.log'
```

### If SSH fails

```bash
# 1. Verify the VPS is up
ping -c 3 204.168.204.221

# 2. Check the Hetzner console at hetzner.cloud (reset / VNC / power-cycle)
#    Account holder: Evan. Project: cyber-tools.

# 3. If ping works but SSH does not, the SSH daemon may be wedged.
#    Use the Hetzner console to log in and run:
systemctl restart sshd
```

---

## 2. Systemd commands

The bot runs as a single systemd unit: `kraken-bot.service`. Unit file lives at `/etc/systemd/system/kraken-bot.service` on the server.

### Status

```bash
# Is the bot running right now?
systemctl status kraken-bot --no-pager

# Active / inactive / failed in one line
systemctl is-active kraken-bot

# Enabled at boot?
systemctl is-enabled kraken-bot
```

### Lifecycle

```bash
systemctl start kraken-bot     # start a stopped bot
systemctl stop kraken-bot      # stop the bot
systemctl restart kraken-bot   # graceful: stop + start
systemctl reload kraken-bot    # NOT supported — use restart

# Disable autostart on reboot (keeps the bot stopped after server reboots)
systemctl disable kraken-bot

# Re-enable autostart
systemctl enable kraken-bot
```

### After editing the unit file

```bash
# Edit
nano /etc/systemd/system/kraken-bot.service

# Reload systemd's view of unit files
systemctl daemon-reload

# Apply changes
systemctl restart kraken-bot
```

---

## 3. Log inspection

The bot writes to two places: systemd's journal (everything stdout sees) and `bot.log` on disk (configured in `main.py`).

### journalctl — the systemd journal

```bash
# Tail the last 50 lines (most common command)
journalctl -u kraken-bot -n 50 --no-pager

# Live-follow new log lines (Ctrl-C to exit)
journalctl -u kraken-bot -f

# Last 30 minutes
journalctl -u kraken-bot --since "30 min ago" --no-pager

# Errors and warnings only
journalctl -u kraken-bot -p warning --no-pager

# A specific day
journalctl -u kraken-bot --since "2026-05-25 00:00" --until "2026-05-25 23:59" --no-pager
```

### bot.log — the file logger

`bot.log` rotates at 5MB, keeping up to 5 backups (`bot.log.1`-`bot.log.5`, ~30MB ceiling total), configured in `main.py`'s `RotatingFileHandler` (Day 54) — it will never grow unbounded even if nobody runs `scripts/archive_trades.py`.

```bash
# Tail the last 50 lines
tail -n 50 /root/kraken-bot/bot.log

# Live-follow
tail -f /root/kraken-bot/bot.log

# Grep for trade activity
grep -E "STOP-LOSS|TAKE-PROFIT|Order placed" /root/kraken-bot/bot.log

# Grep for errors
grep -E "ERROR|error" /root/kraken-bot/bot.log | tail -n 50
```

### State files

```bash
ls -la /root/kraken-bot/
# Files of interest:
#   positions.json       — currently held buys (entry_price, amount_cad, timestamp)
#   seen_listings.json   — listing IDs already actioned (de-dup)
#   trades.csv           — append-only trade history
#   bot.log              — full log
#   .env                 — secrets and tunables (NEVER commit)

cat positions.json     # current open positions
tail -n 20 trades.csv  # recent trades
```

### Trade log archiving (Day 59)

`trades.csv` and `trades.jsonl` are append-only forever — same problem `bot.log` had before Day 54 rotated it, just slower growing since a trade is rarer than a log line. `scripts/archive_trades.py` splits entries older than N days (default 90) into a dated archive pair (`trades_archive_<cutoff-date>.csv/.jsonl`) next to the live files, rewriting the live files atomically so a crash mid-run can't corrupt them.

```bash
# Preview what would move, without writing anything
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/archive_trades.py --dry-run'

# Actually archive entries older than 90 days (the default)
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/archive_trades.py'

# Custom cutoff
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/archive_trades.py --days 30'
```

**Suggested monthly cron** (run on the VPS, first of the month, well outside market-open hours doesn't matter here since it never touches Kraken):
```cron
0 3 1 * * cd /root/kraken-bot && venv/bin/python3 scripts/archive_trades.py >> /root/kraken-bot/archive_trades.log 2>&1
```
Install with `ssh root@204.168.204.221 'crontab -e'` and paste the line above. The script is idempotent and network-free — a missed or double-run month is harmless.

### Heartbeat monitoring (Day 61)

Day 52 added a Telegram alert on *graceful* shutdown — but a hard crash, an OOM kill, or a wedged event loop never reaches that handler at all. `last_run.txt` (Day 21) just stops advancing, silently. `scripts/check_heartbeat.py` closes that gap: it compares the heartbeat's age against a threshold (default `2 * RUN_INTERVAL_MINUTES`) and fires a Telegram alert if it's stale or missing.

**This must run from a machine other than the VPS itself.** A cron job on the VPS can't alert you that the VPS is unresponsive — if the box is wedged, that cron job is wedged too. Run it from Evan's Mac (or any other always-on machine) instead, pulling the heartbeat over SSH:

```bash
# One-shot check from your Mac — pulls the timestamp over SSH, no state left behind
cd /Users/evanoseen/kraken-bot
venv/bin/python3 scripts/check_heartbeat.py \
  --timestamp "$(ssh root@204.168.204.221 'cat /root/kraken-bot/last_run.txt' 2>/dev/null)"

# Custom threshold instead of the config default
venv/bin/python3 scripts/check_heartbeat.py --threshold-minutes 30 \
  --timestamp "$(ssh root@204.168.204.221 'cat /root/kraken-bot/last_run.txt' 2>/dev/null)"
```

**Suggested cron on Evan's Mac** (every 10 minutes; adjust to comfortably undercut `2 * RUN_INTERVAL_MINUTES`):
```cron
*/10 * * * * cd /Users/evanoseen/kraken-bot && venv/bin/python3 scripts/check_heartbeat.py --timestamp "$(ssh -o ConnectTimeout=10 root@204.168.204.221 'cat /root/kraken-bot/last_run.txt' 2>/dev/null)" >> /Users/evanoseen/kraken-bot/heartbeat_check.log 2>&1
```
Install with `crontab -e` on the local machine (not the VPS). If the SSH pull itself fails (VPS unreachable, not just the bot hung), `--timestamp` receives an empty string, which `check_heartbeat.py` treats the same as a missing heartbeat — you still get alerted, just with "MISSING" instead of "STALE".

`ssh`-ing to fetch a single file every 10 minutes is deliberately simple over building a push-based agent — one dependency (SSH, already required for everything else in this runbook) instead of two.

### Positions reconciliation (Day 74)

The incident-response runbook (section 6) has always said to compare `positions.json` against the Kraken account ledger — but only as a manual step, during an incident. `scripts/reconcile_positions.py` does the same comparison proactively: it fetches live Kraken holdings, diffs them against `positions.json`, and Telegram-alerts on any coin held on one side but not the other (a manual trade, a partial fill, state corruption).

**Unlike `check_heartbeat.py`, this must run ON the VPS** (or anywhere with the real `KRAKEN_API_KEY`/`KRAKEN_PRIVATE_KEY`) — it needs live authenticated Kraken access, not just a file read over SSH.

```bash
# One-shot check
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/reconcile_positions.py'

# Print only, skip the Telegram alert (e.g. for a manual spot-check)
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/reconcile_positions.py --no-alert'
```

**Suggested daily cron on the VPS:**
```cron
0 6 * * * cd /root/kraken-bot && venv/bin/python3 scripts/reconcile_positions.py >> /root/kraken-bot/reconcile.log 2>&1
```
Install with `ssh root@204.168.204.221 'crontab -e'`. A mismatch alert doesn't necessarily mean something is wrong — a manual trade made outside the bot is expected to show up this way — but it's the earliest possible signal that `positions.json` and reality have diverged, whatever the cause.

### Daily PnL report (Day 23/60)

`scripts/daily_pnl.py` answers "how has the bot actually done?" without grepping `trades.jsonl` by hand: it aggregates trade events by calendar day (buy/sell counts, net CAD cash flow, realized PnL) and, unless skipped, fetches the live Kraken balance — the same lazy-import, fail-soft pattern `reconcile_positions.py` uses, so a network hiccup degrades to a missing balance line instead of crashing the report.

```bash
# Full report: every day on record, plus the live Kraken balance
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/daily_pnl.py'

# Skip the Kraken balance fetch (e.g. offline, or just the trade history)
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/daily_pnl.py --no-balance'

# One week only (Day 60), inclusive on both ends
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/daily_pnl.py --since 2026-07-25 --until 2026-07-31'

# Everything from a given day onward
ssh root@204.168.204.221 'cd /root/kraken-bot && venv/bin/python3 scripts/daily_pnl.py --since 2026-07-25'
```

Reads `trades.jsonl` (Day 20's structured log, not the legacy `trades.csv`) — `--file` points it at a different path if needed. Read-only and safe to run anytime: no state written, no Kraken calls beyond the one skippable balance fetch.

---

## 4. Deploy procedure

The local source of truth is `/Users/evanoseen/kraken-bot/` on Evan's Mac. The VPS copy is downstream — it gets overwritten.

### Standard deploy (Day 57)

```bash
make deploy
# or directly:
./scripts/deploy.sh
```

This runs the test suite, then the Day 119 lint gates (`pip-audit`, `bandit`, `shellcheck`, `yamllint` — the same four CI checks `make lint` runs locally, Day 120), rsyncs the repo to the VPS (`.env`, `.git`, `venv`, and `__pycache__` excluded so the live secrets file is never clobbered), restarts `kraken-bot.service`, then polls the Day 21 heartbeat file (`last_run.txt`) for up to 3 minutes until it advances past its pre-deploy value. Fails loudly and exits non-zero at whichever step breaks — tests, lint, rsync, restart, or a heartbeat that never advances (the strongest signal the restart actually broke something, not just that `systemctl restart` returned 0).

The script takes no arguments (Day 124): `-h`/`--help` prints usage and exits 0, and any other argument is rejected with a usage message and exit 1 — both before the test suite, lint gates, or anything VPS-facing ever runs. A bare `./scripts/deploy.sh` is the only invocation that deploys.

Healthy startup in the tailed logs looks like:
```
"Kraken Meme Coin NewsTrader starting..."
"Running every N minutes"
"Balance: $X.XX CAD"
```

### Manual deploy (fallback, if `scripts/deploy.sh` itself is broken)

```bash
# 1. From local repo root, push to the VPS — rsync, not scp, so .env is never clobbered
rsync -av --exclude='.env' --exclude='.git' --exclude='venv' --exclude='__pycache__' \
  /Users/evanoseen/kraken-bot/ root@204.168.204.221:/root/kraken-bot/

# 2. SSH in and restart the service
ssh root@204.168.204.221 'systemctl restart kraken-bot'

# 3. Tail logs to confirm the bot came back cleanly
ssh root@204.168.204.221 'journalctl -u kraken-bot -n 30 --no-pager'
```

If you ever fall back to `scp -r` instead of `rsync`, back up `.env` first — `scp -r` of the whole directory **will** clobber it:
```bash
ssh root@204.168.204.221 'cp /root/kraken-bot/.env /root/kraken-bot/.env.bak'
scp -r /Users/evanoseen/kraken-bot root@204.168.204.221:/root/
ssh root@204.168.204.221 'mv /root/kraken-bot/.env.bak /root/kraken-bot/.env'
```

### Pre-deploy checklist (do this every time)

1. `DRY_RUN=true` locally for a full cycle and watched the logs.
2. No uncommitted secrets in any file about to be synced.
3. `make lint` clean (or trust `scripts/deploy.sh`, which now runs the same gates before it ever touches the VPS — Day 120).
4. Confirm the service restarted with `systemctl status` showing `active (running)` (or trust `scripts/deploy.sh`'s heartbeat check, which verifies the same thing more precisely).

---

## 5. Rollback procedure

When a deploy breaks the bot, get back to a known-good state fast.

### Option A — Roll back via git (preferred)

```bash
# 1. Locally, identify the last known-good commit
git log --oneline -10

# 2. Check it out into a temp worktree (does not disturb your main branch)
git worktree add /tmp/kraken-rollback <commit-sha>

# 3. Deploy the rollback (rsync to avoid clobbering .env)
rsync -av --exclude='.env' --exclude='.git' /tmp/kraken-rollback/ root@204.168.204.221:/root/kraken-bot/

# 4. Restart and verify
ssh root@204.168.204.221 'systemctl restart kraken-bot && journalctl -u kraken-bot -n 30 --no-pager'

# 5. Clean up
git worktree remove /tmp/kraken-rollback
```

### Option B — In-place revert on the server (faster but uglier)

```bash
ssh root@204.168.204.221
cd /root/kraken-bot
# If the broken deploy was the only change since last working state:
git stash       # if a .git lives on the server; otherwise re-deploy from local
# Otherwise re-deploy from a local known-good commit as in Option A.
```

### Option C — Emergency stop (no rollback yet, just halt)

```bash
ssh root@204.168.204.221 'systemctl stop kraken-bot && systemctl disable kraken-bot'

# Bot is now down and will NOT auto-restart on next boot. Re-enable later with:
ssh root@204.168.204.221 'systemctl enable kraken-bot && systemctl start kraken-bot'
```

### After any rollback

- Watch `journalctl -u kraken-bot -f` for two full cycles (about 30 min at default `RUN_INTERVAL_MINUTES=15`).
- Verify `positions.json` still reflects reality. If a trade landed mid-deploy and the rollback lost it, manually edit the file.
- Note the incident in `JOURNAL.md` so the cause is captured.

---

## 6. Triage — "the bot is misbehaving"

Work top to bottom. The questions get less obvious; the first one that triggers is the answer.

### Symptom: no trades for hours

`run_trading_cycle()` has seven early-halt gates, checked in this order before it ever
reaches signal generation (Day 186's `STRATEGY.md` "Gate checks" stage walks the same
seven). Any one of them returning early looks identical from outside: the bot stays
`active`, but no new trades appear. Check them in the order they actually run — in
particular, the kill switch is checked *before* the "Starting trading cycle" line is
even logged, so step 2 below can look like "cycles aren't running" when the real cause
is step 1a.

```bash
# 1. Is the bot even running?
ssh root@204.168.204.221 'systemctl is-active kraken-bot'
# expected: active

# 1a. Is the kill switch active? (checked before anything else — see section 6
#     "Symptom: I want to stop trading RIGHT NOW" below)
ssh root@204.168.204.221 'test -f /root/kraken-bot/KILL && echo "KILL is present" || echo "KILL is absent"'
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "30 min ago" --no-pager | grep "KILL switch active"'

# 2. Are cycles running at all?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "30 min ago" --no-pager | grep "Starting trading cycle"'
# expected: at least one line in the last RUN_INTERVAL_MINUTES window
# (absent AND the kill switch is inactive -> see "Symptom: bot is in failed state" below)

# 3. Did the daily loss limit trip?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since today --no-pager | grep "Daily loss limit"'
# if YES: the bot is correctly halted for the day. Wait or restart in DRY_RUN to bypass.

# 4. Did the session profit target halt trading? (opt-in, Day 40, PROFIT_TARGET)
ssh root@204.168.204.221 'journalctl -u kraken-bot --since today --no-pager | grep "PROFIT TARGET reached"'
# if YES: the bot is correctly locking in gains for the session. Working as intended.

# 5. Did the drawdown circuit breaker trip? (Day 43, MAX_DRAWDOWN_PCT)
ssh root@204.168.204.221 'journalctl -u kraken-bot --since today --no-pager | grep "Drawdown circuit breaker triggered"'

# 6. Was today's trade cap reached? (Day 43, MAX_TRADES_PER_DAY)
ssh root@204.168.204.221 'journalctl -u kraken-bot --since today --no-pager | grep "Daily trade cap reached"'

# 7. Is balance under $5?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "1 hour ago" --no-pager | grep "Insufficient balance"'

# 8. Is available balance below the reserve floor? (Day 43, MIN_BALANCE_RESERVE)
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "1 hour ago" --no-pager | grep "Available balance"'

# 9. Are signals being generated but filtered?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "1 hour ago" --no-pager | grep -E "Found .* signal|No confident signals"'

# 10. Is Claude failing?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "1 hour ago" --no-pager | grep "Error in analysis"'
```

### Symptom: bot is in failed state

```bash
ssh root@204.168.204.221 'systemctl status kraken-bot --no-pager'

# Look at the most recent stderr / stdout:
ssh root@204.168.204.221 'journalctl -u kraken-bot -n 100 --no-pager | tail -n 100'

# Common causes:
#   ModuleNotFoundError  -> dependency missing, run pip install -r requirements.txt
#   PermissionError      -> .env or a state file lost its permissions; chmod 600 .env
#   KrakenError 'EAPI'   -> API key issue, check .env on server
#   ConnectionError      -> DNS / network, check the VPS itself
```

### Symptom: Kraken API errors

```bash
# How frequent?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since today --no-pager | grep -c "error"'

# What kind?
ssh root@204.168.204.221 'journalctl -u kraken-bot --since today --no-pager | grep -E "Balance error|AssetPairs error|Order error" | tail -n 30'

# If it's "EAPI:Rate limit" → throttled. Day 18-19 backlog items add retry + rate limiter.
#   Short-term fix: increase RUN_INTERVAL_MINUTES in .env, restart.

# If it's "EAPI:Invalid key" → API key expired / rotated. Re-set in .env.

# If it's "EService:Unavailable" → Kraken itself is down. Wait it out.
```

### Symptom: positions look wrong

```bash
# Compare what the bot thinks it holds vs what Kraken reports
ssh root@204.168.204.221 'cat /root/kraken-bot/positions.json'

# Then check Kraken's view via the API:
ssh root@204.168.204.221 'cd /root/kraken-bot && /root/kraken-bot/venv/bin/python -c "from kraken_client import get_client, get_holdings; print(get_holdings(get_client()))"'

# Reconcile by editing positions.json directly if the bot's view diverged
# (e.g. after a manual trade on the Kraken web UI, the bot's positions.json will not know about it).
```

### Symptom: I want to stop trading RIGHT NOW

```bash
# Fastest (no restart): drop the kill-switch file. The next cycle becomes a
# no-op — no network calls, no orders — and logs a clear warning. Day 24.
ssh root@204.168.204.221 'touch /root/kraken-bot/KILL'

# Confirm it took effect (look for the warning on the next cycle)
ssh root@204.168.204.221 'journalctl -u kraken-bot -n 20 --no-pager | grep "KILL switch"'

# Resume trading — just remove the file. No restart needed; next cycle runs normally.
ssh root@204.168.204.221 'rm -f /root/kraken-bot/KILL'

# Alternative: flip dry-run on the server, restart (keeps cycles fully running)
ssh root@204.168.204.221 'sed -i "s/^DRY_RUN=.*/DRY_RUN=true/" /root/kraken-bot/.env && systemctl restart kraken-bot'
# Bot keeps running but does not place orders. Logs still flow so you can see what
# it WOULD have done.
```

The kill switch beats both dry-run and `systemctl stop`: it's instant, needs no
restart, leaves the process and its logs alive, and reverses with a single `rm`.
The `KILL` file is git-ignored so it never ships in a deploy.

### Symptom: I want to halt fully

```bash
ssh root@204.168.204.221 'systemctl stop kraken-bot && systemctl disable kraken-bot'
```

---

## 7. Files on the server

A quick map so you do not have to remember.

```
/root/kraken-bot/
├── main.py                 # entry point under systemd
├── trader.py               # cycle orchestrator
├── kraken_client.py        # Kraken REST wrapper
├── market_matcher.py       # Claude news signal extractor
├── news_fetcher.py         # RSS + Nitter fetch
├── pump_detector.py        # obscure-pump scanner
├── listing_monitor.py      # Kraken blog listing watch
├── positions.py            # position state (positions.json)
├── trade_logger.py         # trade history writer (trades.csv, Day 42)
├── status.py               # cycle status snapshot (status.json, Day 45)
├── heartbeat.py            # liveness heartbeat (last_run.txt, Day 21)
├── kill_switch.py          # kill-switch check (KILL, section 6, Day 24)
├── config.py               # .env loader
├── requirements.txt        # pip deps — the only one actually installed here (Day 122)
├── requirements-dev.txt    # pytest/mypy/pip-audit/bandit pins — rsynced here like any other
│                           #   tracked file, but nothing on the VPS ever installs from it
├── venv/                   # virtualenv
├── .env                    # secrets and tunables — DO NOT COMMIT
├── KILL                    # kill-switch trigger (Day 24, section 6) — absent unless
│                           #   active; git-ignored like .env, never ships in a deploy
├── positions.json          # open positions (auto-managed)
├── seen_listings.json      # listing IDs already actioned
├── trades.csv              # trade history (append-only)
├── trades.jsonl            # trade history, JSONL shape (Day 20, append-only)
├── status.json             # latest_status.json successor (Day 26/45, polled instead of SSH)
├── last_run.txt            # heartbeat timestamp (Day 21)
└── bot.log                 # local logger output

/etc/systemd/system/
└── kraken-bot.service      # systemd unit (Day 56 backlog: commit a copy to deploy/, still blocked on VPS SSH access)
```

---

## 8. Environment variables

The full env contract lives in `config.py`. Quick reference:

| Variable | Purpose | Live default |
|----------|---------|--------------|
| `KRAKEN_API_KEY` | Kraken REST key (trade-enabled) | secret |
| `KRAKEN_PRIVATE_KEY` | Kraken REST private key | secret |
| `ANTHROPIC_API_KEY` | Claude API key (for `market_matcher`) | secret |
| `MAX_TRADE_AMOUNT` | CAD cap per trade before confidence scaling | `40.0` |
| `MIN_CONFIDENCE` | Filter floor for news signals | `0.80` |
| `RUN_INTERVAL_MINUTES` | Cycle cadence | `15` |
| `DAILY_LOSS_LIMIT` | CAD daily session stop | `100.0` |
| `STOP_LOSS_PCT` | Per-position stop loss (fraction) | `0.10` |
| `TAKE_PROFIT_PCT` | Per-position take profit (fraction) | `0.25` |
| `DRY_RUN` | Master live-trading toggle | `false` (live) |

### Inspect live env

```bash
ssh root@204.168.204.221 'cat /root/kraken-bot/.env'
```

### Change a tunable in flight

```bash
# Example: lower MAX_TRADE_AMOUNT to 20.0 CAD
ssh root@204.168.204.221 'sed -i "s/^MAX_TRADE_AMOUNT=.*/MAX_TRADE_AMOUNT=20.0/" /root/kraken-bot/.env && systemctl restart kraken-bot'
```

---

## 9. Verification after any change

Always run this trio after a deploy, rollback, env edit, or restart:

```bash
ssh root@204.168.204.221 << 'EOF'
echo "=== service ==="
systemctl is-active kraken-bot
echo "=== status snapshot ==="
cat /root/kraken-bot/status.json 2>/dev/null || echo "(no status file yet)"
echo "=== last 30 log lines ==="
journalctl -u kraken-bot -n 30 --no-pager
echo "=== positions ==="
cat /root/kraken-bot/positions.json 2>/dev/null || echo "(no positions file yet)"
echo "=== last 5 trades ==="
tail -n 5 /root/kraken-bot/trades.csv 2>/dev/null || echo "(no trades file yet)"
EOF
```

Healthy output: `active`, recent "Starting trading cycle" or "Trading cycle complete" lines, no unhandled exceptions in the tail. `status.json`'s `updated_at` should be no older than one `RUN_INTERVAL_MINUTES` cycle, and `balance_cad`/`session_pnl_cad`/`win_rate` give the fastest read on "did this change work" without parsing logs by hand (Day 45's whole point, per section 7's map).

## 10. Maintenance cadence

Dependabot (Day 76) opened its first 5 PRs on 2026-08-25 and nobody looked at one of them until Day 86, sixteen days later. A mechanism that opens PRs nobody reviews isn't actually closing the loop it was built for — this section names the interval so that doesn't happen again.

**Review open Dependabot PRs weekly.** Every Monday (or the next session touching this repo after one), run `gh pr list` and work through anything open — one dependency per commit, per `SECURITY.md`'s bump procedure, not as a batch merge.

For each PR, run the Day 86 checklist (`SECURITY.md` → "Bump procedure" → the "A green `make test` is not sufficient on its own" paragraph) before merging:
1. `pip download <package>==<proposed-version> --no-deps -d /tmp/checkme` against this project's actual required Python version (`README.md` Prerequisites) — catches a `Requires-Python` floor mismatch before any test runs.
2. If the bump crosses a major version on a library whose real behavior is mocked in tests (e.g. `anthropic`), a green suite only proves the mock still works — read the library's actual migration guide before merging.
3. If a bump is blocked by the Python floor, don't merge it and don't lower the floor to force it through — close it with a comment explaining why, and treat raising the floor as its own deliberate decision (see Day 87).
