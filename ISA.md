---
project: kraken-bot
phase: verify
started: 2026-05-20
updated: 2026-12-15
---

# Kraken Bot — Project ISA

This is the living articulation of the kraken-bot project. It is the system of record for what this bot is, what it must do, and how we verify done. Iteration on the bot is iteration on this file.

## Problem

A meme coin trading bot is running 24/7 on a Hetzner VPS with real CAD on the line, but the project has almost no engineering scaffolding: no tests, no project docs beyond a setup README, no observability beyond `print` statements, no kill switch, no runbook, no security policy, no project ISA. Three signal sources (news, pump, listings) all funnel into one `trader.py` function with mixed concerns. Without scaffolding, a single bad cycle, a stuck deploy, or a Kraken API change can take the bot down silently, and Evan can't show recruiters a portfolio-grade system, only a working prototype.

## Vision

A meme coin trading bot that a recruiter could clone, read, run, and admire. Code that is typed, tested, logged, monitored, and documented. A kill switch I trust. A runbook that survives me forgetting the SSH command. Trade history queryable as JSONL. Daily PnL summaries on demand. Drawdown circuit breakers. Telegram alerts on every trade. Deploys with one command. A README with an architecture diagram and a status badge that stays green. When someone asks "what have you shipped" — this is the answer.

## Out of Scope

- Trading anything other than Kraken CAD pairs
- Margin, futures, or leveraged trading (spot only)
- Custodial features for other users (single-user system)
- A web UI (CLI + logs + notifications are the interface)
- Backtesting framework (live forward testing only for now)
- Multi-account / multi-exchange routing
- Tax accounting (export trades, hand off to other tooling)
- Faking commits or any GitHub activity-inflation tactic

## Principles

- **Real-money discipline.** Every change that affects runtime behavior is dry-runnable before it ships live. `DRY_RUN=true` is sacred.
- **Observability before optimization.** You cannot improve what you cannot measure. Logs, metrics, and trade history come before strategy tuning.
- **Small, scoped, daily commits.** Iteration beats refactors. Backlog and journal live in the repo.
- **The bot earns trust by surviving boring days.** Resilience to rate limits, network blips, and stale data matters more than alpha.
- **Fail loud, recover fast.** Crashes are fine; silent failures are not. Heartbeats, retries with backoff, kill switches, and circuit breakers are first-class concerns.
- **The repo is the system of record.** Anything that exists only on the server is a future outage.

## Constraints

- Kraken REST API only (no WebSocket subscriptions yet)
- Python 3.10+ (per requirements.txt; raised from 3.8+ Day 87 — the Hetzner image ships 3.12)
- Hetzner CX23 (1 vCPU, 4 GB RAM) — keep memory and compute light
- CAD-denominated account, ZCAD balance
- `.env` holds secrets and is never committed
- One systemd unit, one process — no microservices, no queues
- Anthropic Claude API for news signal (claude-opus-4-6)
- `MAX_TRADE_AMOUNT`, `DAILY_LOSS_LIMIT`, `STOP_LOSS_PCT`, `TAKE_PROFIT_PCT` are user-tunable env vars and must not be hardcoded
- Code changes that affect live trading require local dry-run validation before deploy

## Goal

Operate a transparent, observable, resilient meme coin trading bot on Kraken CAD that ships a real engineering improvement every day, never silently fails, never trades outside its configured risk envelope, and serves as a portfolio-grade demonstration of Evan's ability to design and run a production system end-to-end.

## Criteria

This is a seed set. The Daily Iteration backlog (`DAILY_ITERATIONS.md`) will expand this list as each task lands. ID-stability rule applies: never re-number on edit.

### Operational

- [x] ISC-1: Bot runs as a systemd unit (`kraken-bot.service`) on Hetzner with `Restart=always`
- [x] ISC-2: Bot reads all secrets from `.env`; `.env` is gitignored
- [x] ISC-3: Daily loss limit (`DAILY_LOSS_LIMIT`) halts trading for the day when breached
- [x] ISC-4: Stop-loss (`STOP_LOSS_PCT`) and take-profit (`TAKE_PROFIT_PCT`) trigger per-position exits
- [x] ISC-5: A `KILL` file in the repo root cleanly stops the bot on the next cycle (Day 24)
- [x] ISC-6: A `last_run.txt` heartbeat exists and is updated at the end of each cycle (Day 21)
- [x] ISC-7: `OPS_RUNBOOK.md` exists with SSH, systemd, log, deploy, rollback, and triage procedures (Day 5, expanded through Day 74)

### Signals

- [x] ISC-8: News signals — Claude AI analyzes RSS headlines and emits `(coin, action, confidence, reasoning)` records
- [x] ISC-9: Pump signals — coins with ≥3x normal volume are flagged with a confidence scaled by spike size
- [x] ISC-10: New listing signals — Kraken blog RSS triggers an immediate buy on listing day
- [x] ISC-11: `STRATEGY.md` documents the three signal sources and their combination rules end to end (Day 4, kept current through Day 69)

### Trading

- [x] ISC-12: Open orders are cancelled at the start of each cycle to free funds
- [x] ISC-13: `MAX_TRADE_AMOUNT` caps per-trade CAD spend
- [x] ISC-14: Sells are skipped for coins not currently held
- [x] ISC-15: Positions (`entry_price`, `amount_cad`) are recorded on buy and removed on sell

### Observability

- [x] ISC-16: All trade events append one JSON object per trade to `trades.jsonl` (Day 20)
- [x] ISC-17: Every Kraken API method logs its latency (Day 22)
- [x] ISC-18: `scripts/daily_pnl.py` aggregates `trades.jsonl` into a daily PnL summary (Day 23, gained `--since`/`--until` Day 60)
- [x] ISC-19: A JSON status file is written each cycle (Day 45; shipped as `status.json`, not the originally-named `latest_status.json` — see Decisions). Field names and count are `status.write_status()`'s real payload — tracked by the Verification table's ISC-19 row below and locked against drift by `tests/test_status.py::test_isa_status_json_schema_claim_matches_reality` — not restated here, since the original wording ("run timestamp, balance, holdings, last decision, errors") named three keys (`holdings`, `last decision`, `errors`) that `write_status()` has never written

### Quality

- [x] ISC-20: Pytest scaffold present and `pytest --collect-only` exits 0 (Day 9)
- [x] ISC-21: At least one test per module in `tests/` (Days 10-13, 77, 78 — every root `.py` module now has direct or near-direct coverage; `main.py` is exercised by `test_cli_flags.py`/`test_graceful_shutdown.py` rather than a file literally named `test_main.py`)
- [x] ISC-22: GitHub Actions runs CI on every push — `pytest` + coverage gate, `pip-audit`, `bandit`, `shellcheck`, `yamllint` (Day 13; `pip-audit` added Day 58, `bandit` Day 118, `shellcheck` Day 115, `yamllint` Day 116); README shows the badge
- [x] ISC-23: `kraken_client.py` has type hints on every function (mypy clean) (Day 15, locked by `tests/test_kraken_client_types.py`)
- [x] ISC-24: `trader.py` has type hints on every function (mypy clean) (Day 16, locked by `tests/test_trader_types.py`)
- [x] ISC-25: Every function in `kraken_client.py` has a docstring (Day 15; remaining modules covered Day 67)

### Resilience

- [x] ISC-26: Every Kraken API call is wrapped in `@retry` with exponential backoff (Day 18)
- [x] ISC-27: A rate limiter enforces ≥1 second between Kraken API calls (Day 19)
- [x] ISC-28: Drawdown circuit breaker liquidates positions on a configurable session drawdown (Day 27; shipped default is `MAX_DRAWDOWN_PCT=0.20`, not the originally-conjectured 15% — see Decisions)

### Security

- [x] ISC-29: `SECURITY.md` documents API key storage, rotation, kill switch, network exposure, and incident response (Day 8, re-audited Days 58 and 75)
- [x] ISC-30: `.env.example` exists and lists every environment variable with a placeholder value (Day 6, locked in sync by `tests/test_env_example.py` since Day 63)
- [x] ISC-45: Production dependency surface is minimized — `requirements.txt` holds runtime-only deps (what `main.py` imports); pytest/mypy/pip-audit/bandit live in `requirements-dev.txt` and are never installed on the VPS (Day 122, `requirements.txt`'s own header comment plus `SECURITY.md` section 5's posture bullet)

### Deploy

- [ ] ISC-31: `deploy/kraken-bot.service` matches the systemd unit running on the VPS
- [x] ISC-32: `scripts/deploy.sh` runs tests and the Day 119 lint gates, rsyncs the repo, restarts the service, and verifies the heartbeat advanced (Day 57 — rsync instead of the originally-conjectured scp, so `.env` on the server is never clobbered; lint gates added Day 120)

### Extended (Days 18-83, seeded Day 85)

The original 38 ISCs described the project as it stood at Day 2. Day 79's re-audit deliberately checked those against reality without adding new criteria for everything shipped since — six of the highest-risk-relevant post-seed features, named explicitly in that day's Decisions entry, got their own ISCs here (ISC-39 through ISC-44). Day 151 closed the one piece of that gap Days 79 and 85 both deliberately deferred: `blacklist.py`, `cooldown.py`, and `headline_cache.py` now have their own ISCs (ISC-46 through ISC-48). Day 155 closes the last two modules Day 151's own Decisions entry named as still untracked: `coin_trade_counter.py` and `portfolio.py` (ISC-49, ISC-50) — see Decisions.

- [x] ISC-39: Confidence-scaled position sizing — `trader.size_position()` (Day 62) scales trade size linearly over `[MIN_CONFIDENCE, 1.0]`; a signal at the confidence floor sizes `MIN_TRADE_AMOUNT`, a maximum-confidence signal sizes `MAX_TRADE_AMOUNT`
- [x] ISC-40: Trailing stop — `TRAILING_STOP_PCT` (Day 69), when set, exits a position on a pullback from its peak price since entry, checked before the fixed stop-loss/take-profit thresholds and only once the peak has moved above entry
- [x] ISC-41: Config validation at load time — `Config.validate()` (Day 73) rejects out-of-range or contradictory tunables (e.g. `MIN_TRADE_AMOUNT > MAX_TRADE_AMOUNT`) at startup via `health.run_checks()`, before any trading cycle runs
- [x] ISC-42: Positions reconciliation — `scripts/reconcile_positions.py` (Day 74) diffs live Kraken holdings against `positions.json` and reports (Telegram-alerts, unless `--no-alert`) any coin held on one side but not the other
- [x] ISC-43: Test coverage measured and enforced — `make coverage` (Day 72) scopes to bot source via `.coveragerc`; CI fails the build if overall coverage drops below 97% (Day 83, raised 95% -> 96% on Day 94, then -> 97% on Day 112)
- [x] ISC-44: Automated dependency update PRs — `.github/dependabot.yml` (Day 76) proposes weekly grouped minor/patch updates for the `pip` ecosystem, gated by the same CI (`pytest` + coverage, `pip-audit`, `bandit`, `shellcheck`, `yamllint`) as any human-authored PR
- [x] ISC-46: Coin blacklist — `blacklist.is_blacklisted()` (Day 39) reads `COIN_BLACKLIST` as a case-insensitive comma-separated set; in `trader.run_trading_cycle`'s per-signal loop it is the first entry-gate check, ahead of the per-coin trade cap and cooldown, with an empty/unset variable allowing all coins
- [x] ISC-47: Per-coin trade cooldown — `cooldown.is_on_cooldown()` (Day 29) blocks re-entry on a coin for `TRADE_COOLDOWN_MINUTES` after `mark_traded()` fires on it; state is in-process only (`cooldown.reset()` clears it, and a bot restart clears it implicitly) so a crash-restart never leaves a coin stuck on cooldown forever
- [x] ISC-48: News headline dedup cache — `headline_cache.filter_new()` (Day 47) drops articles already passed to `mark_seen()` this session, keyed by `url` falling back to `title`, so a repeated headline across cycles doesn't re-burn an `analyze_news_for_trades` Claude call or re-emit a signal for stale news
- [x] ISC-49: Per-coin trade cap — `coin_trade_counter.at_cap()` (Day 41) blocks a coin once `increment()` has fired `MAX_TRADES_PER_COIN` times this session; in `trader.run_trading_cycle`'s per-signal loop it is the second entry-gate check, after the blacklist and before cooldown, with an unset variable allowing unlimited trades per coin
- [x] ISC-50: Portfolio value — `portfolio.compute_value()` (Day 49) sums cash balance plus every open position at its current market price; called twice per cycle in `trader.run_trading_cycle` (a mid-cycle log line, then the `portfolio_value_cad` field `status.write_status()` writes at cycle end), and never raises — a coin whose price fetch fails is valued at 0 and logged as a warning instead
- [x] ISC-51: CSV trade log — `trade_logger.append_trade()` (Day 42) appends one row per real trade to `trades.csv`, a second, human-readable record alongside ISC-16's `trades.jsonl`; wired into `trader.run_trading_cycle` as `csv_log()` immediately after every `log_trade()` call, so every logged trade action reaches both files (Day 176 fixed the one call site — `buy_newlisting` — that had drifted out of that pairing, see Decisions)
- [x] ISC-52: News/Twitter headline fetch — `news_fetcher.fetch_top_headlines()` / `format_headlines_for_prompt()` (Day 11, Twitter/Nitter failover Day 70) blend six RSS feeds with ~50 tracked X accounts and feed the result, untouched, into `market_matcher.analyze_news_for_trades`'s Claude prompt — the exact pipeline `SECURITY.md` section 7 names as the prompt-injection surface ("interpolates fetched RSS headlines ... directly into the prompt sent to Claude, unescaped")

### Anti-criteria

- [x] ISC-33: Anti: no auto-commit cron, no GitHub-activity-inflation script, no fake-commit automation lives in this repo
- [x] ISC-34: Anti: no secret values (`KRAKEN_API_KEY`, `KRAKEN_PRIVATE_KEY`, `ANTHROPIC_API_KEY` actual values) appear in any committed file
- [x] ISC-35: Anti: the bot does not trade outside CAD pairs (enforced in `pump_detector.py`'s quote filter and `kraken_client.get_tradable_coins`)
- [x] ISC-36: Anti: live trading never runs without `DAILY_LOSS_LIMIT` configured (`Config.validate()`, Day 73, rejects `DAILY_LOSS_LIMIT <= 0` at startup)
- [x] ISC-37: Anti: code that affects runtime behavior is not deployed without a local dry-run (documented in `OPS_RUNBOOK.md`'s pre-deploy checklist)

### Antecedent

- [x] ISC-38: Antecedent: `DAILY_ITERATIONS.md` has an open task for any unchecked ISC in this list (ISC-31 maps to Day 56, currently blocked on VPS SSH access — see Decisions; this criterion is a standing discipline, not a one-time check, and should be re-verified whenever a new unchecked ISC is added)

## Test Strategy

| isc | type | check | threshold | tool |
|-----|------|-------|-----------|------|
| ISC-1 | systemd | `systemctl is-active kraken-bot` returns `active` | `active` | `ssh + systemctl` |
| ISC-2 | git | `.env` not tracked; gitignore contains `^\.env$` | yes | `git ls-files \| grep ; grep .gitignore` |
| ISC-3 | log | daily-loss-limit warning fires in `journalctl` when threshold crossed | observed | `journalctl -u kraken-bot \| grep "Daily loss limit"` |
| ISC-4 | log | stop-loss / take-profit log lines appear when triggered | observed | `journalctl \| grep "STOP-LOSS\\|TAKE-PROFIT"` |
| ISC-5 | bash | `touch KILL` causes next cycle to exit cleanly | observed | manual + log |
| ISC-6 | file | `last_run.txt` mtime within last 2 × `RUN_INTERVAL_MINUTES` | within window | `stat + date` |
| ISC-7 | file | `OPS_RUNBOOK.md` exists with 6 sections | ≥6 sections | `Read + grep ^##` |
| ISC-8..15 | code | feature behavior visible in `trader.py` and signal modules | code present | `Grep` |
| ISC-16 | file | `trades.jsonl` parses as JSONL | each line valid | `python3 json.loads` |
| ISC-17 | log | every Kraken API method emits a latency log | observed | `journalctl \| grep "kraken\\..*took"` |
| ISC-18 | bash | `python3 scripts/daily_pnl.py` exits 0 and prints a table | exit 0 | Bash |
| ISC-19 | file | `status.json` has 10 fields after a cycle | 10 keys | `python3 + json` |
| ISC-20..22 | bash | pytest collects and passes; GH Actions green | exit 0 | `pytest ; gh run list` |
| ISC-23..24 | bash | `mypy` clean on the named file | 0 errors | `mypy` |
| ISC-25 | bash | every function has a docstring | 100% | `ast.parse` |
| ISC-26..27 | code | decorators / rate limiter present and unit-tested | tests pass | `pytest` |
| ISC-28 | code | drawdown breaker unit test fires liquidation on 21% sim drawdown | test pass | `pytest` |
| ISC-29..30 | file | `SECURITY.md` and `.env.example` exist with required content | yes | `Read + grep` |
| ISC-31 | diff | `deploy/kraken-bot.service` matches what is on the VPS | identical | `ssh cat + diff` |
| ISC-32 | bash | `./scripts/deploy.sh` end to end exits 0 on no-op change | exit 0 | Bash |
| ISC-39 | code | `trader.size_position()` unit-tested at confidence floor and ceiling | tests pass | `pytest tests/test_position_sizing.py` |
| ISC-40 | code | trailing-stop unit tests cover peak-tracking, the losing-exit branch, and the never-ran-up no-op case | tests pass | `pytest tests/test_trailing_stop.py` |
| ISC-41 | bash | `Config.validate()` raises on `MIN_TRADE_AMOUNT > MAX_TRADE_AMOUNT`; `health.run_checks()` exits 1 | tests pass, exit 1 | `pytest tests/test_config_validation.py` |
| ISC-42 | bash | `scripts/reconcile_positions.py` reports a synthetic coin-only-in-Kraken and coin-only-in-positions.json case | both reported | `pytest tests/test_reconcile_positions.py` |
| ISC-43 | bash | `make coverage` reports ≥97% overall; CI fails on a synthetic drop below it | ≥97%, gate fires | `make coverage ; gh run list` |
| ISC-44 | file | `.github/dependabot.yml` is valid YAML and triggers a real Dependabot workflow run after push | run observed | `python3 -c "import yaml..." ; gh api .../actions/runs` |
| ISC-46 | code | blacklist unit-tested case-insensitive, empty, and unset-env cases; integration test confirms a blacklisted coin is skipped in `trader.run_trading_cycle` | tests pass | `pytest tests/test_blacklist.py` |
| ISC-47 | code | cooldown unit-tested for mark/check, per-coin isolation, expiry, and `reset()` | tests pass | `pytest tests/test_cooldown.py` |
| ISC-48 | code | headline cache unit-tested for url-priority keying, title-fallback keying, missing-key-always-new, and `reset()` | tests pass | `pytest tests/test_headline_cache.py` |
| ISC-49 | code | per-coin cap unit-tested for increment/get_count, case-insensitivity, at-cap/below-cap/unlimited (`None`), and `reset()`; integration test confirms a capped coin is skipped in `trader.run_trading_cycle` | tests pass | `pytest tests/test_coin_trade_counter.py` |
| ISC-50 | code | portfolio value unit-tested for no-holdings, single/multiple positions, failed-price-fetch and `None`-price exclusion (never raises), and the empty-holdings short circuit; wiring test confirms `status.write_status()` receives the real `compute_value()` result | tests pass | `pytest tests/test_portfolio.py tests/test_isa_portfolio_wiring.py` |
| ISC-51 | code | `trade_logger.append_trade()` unit-tested for file/header creation and row content; structural test derives every action string passed to `log_trade(` and to `csv_log(` in `trader.py` and asserts the two sets are equal, so a future call site can't log to one file and silently skip the other | tests pass | `pytest tests/test_trade_logger.py tests/test_trade_log_symmetry.py` |
| ISC-52 | code | `fetch_top_headlines`/`format_headlines_for_prompt` unit-tested for RSS dedup/skip/cap and Nitter failover; a dedicated wiring test threads a crafted injection-shaped headline through the real, unmocked pipeline and asserts it reaches the mocked Claude call's prompt string verbatim, matching `SECURITY.md` section 7's "unescaped" claim | tests pass | `pytest tests/test_news_fetcher.py tests/test_news_fetcher_security_wiring.py` |
| ISC-33 | scan | no auto-commit script anywhere in repo | none | `grep -r "git commit" scripts/` |
| ISC-34 | scan | no committed file contains a real secret-shaped value | none | `git log -p \| grep` |
| ISC-35 | code | trading pairs restricted to CAD | enforced | `Grep` |
| ISC-36 | code | startup refuses live trading without `DAILY_LOSS_LIMIT` | enforced | unit test |
| ISC-37 | discipline | OPS_RUNBOOK deploy step requires dry-run validation | documented | `Read` |
| ISC-38 | cross-ref | every unchecked ISC maps to a DAILY_ITERATIONS task | 100% | manual |

## Features

| name | satisfies | depends_on | parallelizable |
|------|-----------|------------|----------------|
| operational hardening | ISC-5, ISC-6, ISC-7 | none | yes |
| docs & runbook | ISC-7, ISC-11, ISC-29, ISC-30 | none | yes |
| observability layer | ISC-16, ISC-17, ISC-18, ISC-19, ISC-51 | none | yes |
| signal pipeline security | ISC-29, ISC-52 | signals | no |
| quality bar | ISC-20..25 | observability | partial |
| resilience | ISC-26, ISC-27, ISC-28, ISC-40 | observability | no |
| deploy automation | ISC-31, ISC-32 | resilience | no |
| risk-aware sizing & startup safety | ISC-39, ISC-41 | quality bar | yes |
| ops hygiene | ISC-42, ISC-43, ISC-44 | observability, quality bar | yes |
| dependency hygiene | ISC-45 | quality bar | yes |
| entry-side guardrails | ISC-46, ISC-47, ISC-48, ISC-49 | none | yes |
| portfolio valuation | ISC-50 | observability | yes |

## Decisions

- 2026-05-20 **decision:** Seeded the project ISA tonight rather than running a full Interview workflow. Reason: Day 2 done-when only requires the six core sections + frontmatter; a full Interview run would burn the day's budget. Refinement will happen organically as each daily iteration lands.
- 2026-05-20 **decision:** Anti-criteria include "no auto-commit / no fake-activity script" as an explicit guardrail. Reason: the original ask was for GitHub activity inflation; the ISA names what we will not become.
- 2026-05-20 **decision:** Existing already-built behavior is marked `[x]` (operational + signals + trading core). Reason: ISCs describe end-state, not new work; the bot already operates many of these — they belong in Verification immediately.
- 2026-05-20 **decision:** `ISC-38` (antecedent) binds the ISA to `DAILY_ITERATIONS.md`. Reason: the two artifacts must stay in sync — every gap names a backlog item.
- 2026-08-29 **decision:** This pass checks off the original 38 ISCs against reality and fixes the two places reality diverged from the Day-2 conjecture (`status.json` vs. the originally-named `latest_status.json`; `MAX_DRAWDOWN_PCT=0.20` shipped vs. the originally-conjectured 15%), but does **not** add new ISCs for every feature shipped since Day 2 (trailing stop, confidence-scaled sizing, config validation, positions reconciliation, coverage tooling, Dependabot, blacklist/cooldown/headline-cache, and more). Reason: this file's own first line says "iteration on the bot is iteration on this file," and that discipline broke down completely for 78 days — the honest fix today is closing the gap that already exists, not compounding scope into a same-day rewrite of the whole ISC set. A proper "ISA v2: define ISCs for Days 18-79" pass is queued as its own backlog task so it gets the attention a from-scratch criteria set deserves, instead of being bolted onto a catch-up.
- 2026-08-29 **decision:** Verification entries now cite function/file names instead of line numbers. Reason: the original Verification section cited exact line numbers (`trader.py:168`, etc.) and at least one had already gone factually wrong by Day 62 (the formula it described was replaced) well before anyone noticed — the same class of drift this project has independently rediscovered and fixed in READMEs, STRATEGY.md, and SECURITY.md on Days 55, 63, 64, 66, and 75. A function name survives a refactor; a line number is a promise that decays the moment the file changes.
- 2026-09-09 **decision:** ISC-39..44 cover the six features Day 79 explicitly named as highest risk-relevance, and stop there — `blacklist.py`, `cooldown.py`, `headline_cache.py`, and other guardrails shipped in the same window are not given ISCs today. Reason: the backlog task's own instruction was "prioritize risk-relevant ones... over cosmetic ones," and Day 84's journal entry (written three days before this one) specifically flagged the risk of responding to "docs went stale" by adding more process rather than fixing the underlying habit. Exhaustively cataloging every guardrail into ISC form would be real work, but doing it reactively, in the same sitting as the six that were already named, would repeat the exact pattern being cautioned against. If those guardrails need ISA-level tracking later, that's a task to pick deliberately, not a scope creep to absorb here.
- 2026-09-09 **decision:** New ISCs are seeded pre-checked (`[x]`), with test-file citations rather than bare code references. Reason: unlike the Day 2 seed (checking off behavior that existed but had no tests yet) or the Day 79 re-verification (checking off behavior that shipped without ISA tracking), all six of these features already had dedicated tests on the day they shipped — Days 62, 69, 72, 73, 74, 76, and 83 all closed with a green suite. Citing the test file, not just the implementation, means a future reader can re-run the actual verification instead of taking the checkbox on faith.
- 2026-10-20 **decision:** Split `requirements.txt` into runtime-only deps plus a new `requirements-dev.txt` for test/lint/security tooling (Day 122). Reason: every doc's VPS first-time-setup instructions did a blanket `pip install -r requirements.txt`, which — before this split — pulled pytest, mypy, pip-audit, and bandit onto the live trading box along with the seven packages `main.py` actually imports, with zero functional reason to be there; `SECURITY.md`'s own dependency threat model already names "a compromised PyPI package executes arbitrary code under root on the VPS" as the risk, so four extra packages (and their transitive trees) running as root for no reason was exactly the kind of avoidable surface that threat model argues against. Fixed, not just conjectured: `SECURITY.md` section 5's own VPS-audit one-liner (`ssh ... pip-audit -r requirements.txt`) would have broken the moment pip-audit stopped being installed there, so it was rewritten to pull the VPS venv's frozen package list over SSH and audit it from a dev machine instead of installing audit tooling onto production. CI, `make lint`, and `scripts/deploy.sh` all updated to install/audit both files; the VPS install instructions in `README.md`/`OPS_RUNBOOK.md` are unchanged in content (`pip install -r requirements.txt`) but now actually mean runtime-only, which was the point.
- 2026-09-12 **decision:** Raised the project's Python floor from 3.8+ to 3.10+ (Day 87), without live SSH access to the VPS to confirm its installed interpreter. Reason: `OPS_RUNBOOK.md` already documents the server as Hetzner's stock Ubuntu 24.04 image, which ships Python 3.12 by default — a fact that doesn't require a live login to know, since it's a property of the documented OS release, not of anything mutable on the box. CI already runs 3.11, so both the deploy target and the test pipeline clear a 3.10 floor with room to spare; only this project's local dev docs and pin were stale. Verified rather than assumed: built a real Python 3.11 venv (`/opt/homebrew`), installed `requirements.txt` with `feedparser` restored to Dependabot's originally-proposed `>=6.0.14` (the exact bump Day 86 had to revert), and ran the full suite plus the coverage gate — 466 passed, 98.06% coverage, both clean. Deliberately did NOT reopen or merge the closed `pytest` 9.x or `anthropic` 1.x PRs in the same sitting — those are major-version bumps needing their own scrutiny (`anthropic`'s tests are fully mocked; a mock passing proves nothing about the real 1.x surface). Queued as their own backlog days rather than bolted onto today's floor change.
- 2026-10-24 **decision** (backfilled Day 141, 2026-11-08): Fixed ISC-19's Verification-table row from `latest_status.json` / 5 fields to `status.json` / 10 keys (Day 126), and backed it with `tests/test_status.py::test_isa_status_json_schema_claim_matches_reality`, which regexes the live claim out of `ISA.md` and asserts it against a real `write_status()` call. Reason: the checklist bullet above the table had already been corrected to `status.json` at some earlier point, but the table kept its own separate, uncorrected copy of the same claim, and the real payload had grown from the originally-conjectured 5 keys to 10 (`portfolio_value_cad`, `starting_balance_cad`, `session_pnl_cad`, `win_rate`, and more, added after this row was written) with nothing watching the count. No Decisions entry was logged on Day 126 itself — this entry exists only because Day 141 found the omission while backfilling the log against its own `git log -- ISA.md` history.
- 2026-10-25 **decision** (backfilled Day 141, 2026-11-08): Reworded ISC-21's Verification-table row away from a hardcoded coverage snapshot ("`kraken_client.py` 75%, `trader.py` 82%, both queued as follow-up work") to an anchor in the ISC-43 CI coverage gate (`--cov-fail-under=97`) plus the specific test files that closed each module (Day 127). Reason: both modules had actually been at 100% coverage for roughly 45 days by the time this was caught — `JOURNAL.md`'s own Day 80/91/92/93 entries documented exactly when — meaning the row had been stating a false "still open" claim the entire time, with nothing pointing at the drift. Deliberately did not add a new lock test: coverage is already measured and gated by the pytest run itself, so a second test re-measuring it from inside the suite would be circular. No Decisions entry was logged on Day 127 itself; backfilled here for the same reason as the 2026-10-24 entry above.
- 2026-10-27 **decision** (backfilled Day 141, 2026-11-08): Reworded the ISC-19 checklist bullet away from restating status.json's field list ("run timestamp, balance, holdings, last decision, errors") to pointing at the Verification table's ISC-19 row and its Day 126 lock test instead (Day 129). Reason: three of the five named fields (`holdings`, `last decision`, `errors`) have never existed in `status.write_status()`'s real payload — the bullet was wrong from the start, not just stale — and restating a field list in two places invites exactly the kind of fork the 2026-10-24 entry above already found once. No Decisions entry was logged on Day 129 itself; backfilled here for the same reason as the two entries above.
- 2026-11-01 **decision** (backfilled Day 141, 2026-11-08): Fixed the Test Strategy table's ISC-28 row from "fires liquidation on 16% sim drawdown" to the real 21%, and locked it with `tests/test_isa_sim_drawdown_claim_matches_reality`, which parses the claimed percentage out of `ISA.md`'s live text and actually simulates that exact drawdown through `trader.run_trading_cycle()` (Day 134). Reason: the real test simulates a 21% drawdown against the shipped `MAX_DRAWDOWN_PCT=0.20` default; 16% sits below that threshold and would never have fired the breaker at all — likely a leftover from this file's own pre-ship "originally conjectured 15%" drawdown-default guess (see the 2026-08-29 entry above) that nobody reconciled once the real 20% default and its test shipped. No Decisions entry was logged on Day 134 itself; backfilled here for the same reason as the three entries above.
- 2026-11-04 **decision:** Added a Features-table row and a Verification entry for ISC-45 (Day 137), and backed its claim with a real test for the first time. Reason: ISC-45 was added Day 122, already checked `[x]`, but — unlike every other checked ISC in this file, 1-44 — it had neither a Features-table row nor a Verification-section bullet, and `tests/` had no test referencing `requirements.txt`/`requirements-dev.txt` at all; the Day 122 split's claim ("requirements.txt holds exactly what main.py imports") was true but resting entirely on manual review, the same unverified-claim shape Days 126/127/129/134 each found and fixed in this file's other ISCs, just this time as a missing entry rather than a wrong one. `tests/test_requirements_split.py` now derives the expected package set from an AST walk of every root module and `scripts/*.py` (mirroring `tests/test_env_example.py`'s approach) rather than a hardcoded list, so it can't drift the way a maintained list would.
- 2026-11-08 **decision:** Backfilled the four Decisions-log entries above (Days 126, 127, 129, 134), each dated to its real commit date and marked as backfilled rather than inserted silently (Day 141). Reason: `git log --follow -- ISA.md` showed each of those four commits materially corrected an ISC claim — exactly the kind of change the 2026-10-20 and 2026-11-04 entries both logged for themselves at the time — yet none of the four got a matching Decisions entry when it happened, leaving the log itself silently incomplete about its own history for up to 15 days. Scope note: this sandbox's clone of the repo is shallow (`git log --oneline` here starts at Day 121's mypy bump), so the check against `git log -- ISA.md` only covers commits from Day 121 onward; it cannot rule out an equivalent gap in the file's pre-Day-121 history (Days 2 through roughly 120), which isn't reachable from this environment.
- 2026-11-13 **decision:** Fixed the Verification section's ISC-7 row from "9 numbered sections as of Day 74" to "10 numbered sections as of Day 88" (Day 146), and backed it with `tests/test_isa_ops_runbook_section_count.py`, which derives the real count from `OPS_RUNBOOK.md`'s own `## N.` headers rather than hardcoding one. Reason: Section 10 ("Maintenance cadence") was added on Day 88 to document the weekly Dependabot review cadence, but ISC-7's count — last written during the Day 79 re-verification pass, when the real count was 9 — was never bumped afterward, the same "doc claim nothing derives from source" shape Days 102/103/125/126/127/129/134 each found and fixed in a different row or file. Logged here at the time, per the discipline the 2026-11-08 entry above exists specifically to restore.
- 2026-11-14 **decision:** Fixed the Verification section's ISC-29 row from "6 numbered sections plus a hardening backlog, re-audited Days 58 and 75" to "7 numbered sections as of Day 138, plus a hardening backlog, re-audited Days 58 and 75" (Day 147), and backed it with `tests/test_isa_security_section_count.py`, which derives the real count from `SECURITY.md`'s own `## N.` headers rather than hardcoding one. Reason: Section 7 ("Untrusted content reaching the Claude signal pipeline") was added on Day 138 to document the LLM-prompt-injection threat model, but ISC-29's count — last touched during the Day 75 re-audit, when the real count was 6 — was never bumped afterward, the fifth instance of the same "doc claim nothing derives from source" shape this table has now caught (after ISC-19, ISC-19's bullet, ISC-21, ISC-28, and ISC-7), this time in the one remaining numbered-section-count row nobody had checked yet.
- 2026-11-17 **decision:** Fixed three places that all understated `.github/workflows/test.yml`'s real CI gate list — the ISC-22 checklist bullet (line 95), the ISC-22 Verification-table row, and the ISC-44 checklist bullet — each of which still named only `pytest` + `pip-audit` (or `pytest` alone) when the workflow has run five gates (`pytest` + coverage, `pip-audit`, `bandit`, `shellcheck`, `yamllint`) since Day 116 (Day 150), and backed all three with `tests/test_isa_ci_gates_claim_matches_reality.py`, which derives the real gate list from `test.yml`'s own single-line `run:` steps rather than hardcoding one. Reason: Day 115's own `DAILY_ITERATIONS.md` entry explicitly flagged ISC-22 as carrying a stale gate list when `shellcheck` was added and deliberately deferred the fix to "a dedicated ISA re-audit pass" like Day 79 or Day 85 — but neither of the two re-audit passes since then (Days 146, 147) happened to land on this specific row, so the gap Day 115 named sat unfixed for 35 days across three bandit/shellcheck/yamllint additions (Days 115, 116, 118), the sixth instance of this table's "doc claim nothing derives from source" shape (after ISC-19, ISC-19's bullet, ISC-21, ISC-28, ISC-7, and ISC-29) and the first to span three separate lines in two separate sections rather than one.
- 2026-11-18 **decision:** Added ISC-46 through ISC-48 for `blacklist.py` (Day 39), `cooldown.py` (Day 29), and `headline_cache.py` (Day 47) — Features-table row, Test Strategy rows, and Verification entries included, all pre-checked with test-file citations (Day 151). Reason: Day 79's 2026-08-29 Decisions entry and Day 85's 2026-09-09 entry both named these three modules explicitly and both deliberately deferred giving them ISCs, calling the gap "lower-risk" and warning against turning a same-day catch-up into unbounded scope creep — a reasonable call twice, but 97 and 71 days respectively had since passed with the deferral never revisited as its own task, the same "a deferred-to-later doc gap needs to be itself tracked and re-surfaced, not just deferred" lesson Day 150's own closing note flagged about ISC-22 a day earlier. Unlike that case, this one was never a drift bug — the three modules' behavior and their `STRATEGY.md`/informal tracking were never wrong, only absent from the ISA — so there was nothing to "fix," only to add. Deliberately did not expand further to every helper in the codebase (e.g. `retry.py`'s decorator already has ISC-26, `coin_trade_counter.py` and `portfolio.py` remain untracked at the ISA level); per Day 84's original caution, closing the one gap that was explicitly named and twice deferred is the right-sized scope for today, not a third full completeness sweep.
- 2026-09-22 **decision** (backfilled Day 152, 2026-11-19): Raised ISC-43's checklist bullet and Test Strategy row from "drops below 95%" to "drops below 96%" (Day 94), matching the real `--cov-fail-under` gate bump landed the same commit. Reason: real coverage had held at 98%+ since Day 81 while the gate sat static at 95% since Day 83; Day 94 raised it to keep roughly the original headroom ratio and updated `ISA.md` in the same commit, same as the Makefile comment and the workflow file — but logged no Decisions entry for it. No entry was caught at the time because this exact gap-detection method (diffing `git log --follow -- ISA.md` against the Decisions log) wasn't established until Day 141, and even then Day 141's own check was limited to this sandbox's then-shallow clone, which started around Day 121 and couldn't see this commit at all.
- 2026-10-10 **decision** (backfilled Day 152, 2026-11-19): Raised the same ISC-43 checklist bullet and Test Strategy row again, "96%" to "97%" (Day 112), matching that day's further `--cov-fail-under` bump. Reason: real coverage had held at 99%+ for two-plus weeks since Day 94's gate, acting on the workflow file's own standing policy comment to raise the floor further once coverage "genuinely improves and stays there for a few days." Same omission as the 2026-09-22 entry above, and for the identical reason — outside the window Day 141's shallow-clone check could reach.
- 2026-10-18 **decision** (backfilled Day 152, 2026-11-19): Updated ISC-32's checklist bullet and Verification-section row to mention the Day 119 `make lint` gates (`pip-audit`, `bandit`, `shellcheck`, `yamllint`) now wired into `scripts/deploy.sh` ahead of the rsync/restart steps (Day 120), so a push green on `make test` alone could no longer reach the VPS without also clearing the four non-pytest gates CI already enforced. Reason: same pattern as the two entries above — a real, same-commit `ISA.md` correction that never got its own Decisions-log line, invisible to Day 141's check for the same shallow-clone reason.
- 2026-11-19 **decision:** Unshallowed this sandbox's clone of the repo (`git fetch --unshallow`) and reran Day 141's `git log --follow -- ISA.md` cross-check against the Decisions log over the file's full history back to Day 2, not just the Day-121-onward slice Day 141's clone could see (Day 152). Reason: Day 141's own entry (2026-11-08, above) named this exact limitation and left it as an open question rather than a closed one; Day 151's closing journal note separately suggested checking the Decisions log for other lurking "deferred, never revisited" items, and this was the concrete way to act on both at once. Found exactly three more gaps — the 2026-09-22, 2026-10-10, and 2026-10-18 entries above (Days 94, 112, 120) — all real same-commit `ISA.md` corrections with no matching log line, the same shape as the four Day 141 already backfilled, just outside the window it could reach. All 18 commits in `ISA.md`'s full `git log --follow` history now have a matching Decisions-log entry, checked one by one rather than sampled.
- 2026-11-22 **decision:** Added ISC-49 and ISC-50 for `coin_trade_counter.py` (Day 41) and `portfolio.py` (Day 49) — Criteria bullets, a Features-table update plus a new row, Test Strategy rows, and Verification entries, all pre-checked with test-file citations (Day 155). Reason: Day 151's own 2026-11-18 Decisions entry (above) named these two, and only these two, as "remain[ing] untracked at the ISA level" after that day closed `blacklist.py`/`cooldown.py`/`headline_cache.py`, and nobody had picked that specific, already-scoped pointer back up in the four days since — Day 154's closing journal note repeated the same reminder verbatim. Unlike Day 150's or Day 153's finds, this was never a drift bug: both modules' behavior was already correctly described informally (`trader.py`'s own inline Day 41/49 comments, `STRATEGY.md`) and both already had dedicated, 100%-covered, passing tests (`tests/test_coin_trade_counter.py`, `tests/test_portfolio.py`) — only the ISA-level tracking was missing, the same "honest but unenforced" shape Day 151 itself was. Added `tests/test_isa_portfolio_wiring.py` to lock the one claim in ISC-50 that wasn't already covered by an existing test or Day 151's own gate-order lock: that `portfolio.compute_value()` is called exactly twice in `trader.run_trading_cycle` and that the second call's return value is the one `status.write_status()` actually receives, verified by patching `trader.portfolio_value` to a sentinel float and asserting `write_status`'s `portfolio_value` kwarg equals it, rather than two independently-mocked calls that happen to look right in isolation. No new lock test was needed for ISC-49's guard-order claim — Day 151's `tests/test_isa_entry_gate_order.py` already derives and locks `coin_at_cap`'s position between blacklist and cooldown end to end; this entry only adds the module's own ISC on top of an order already locked.
- 2026-12-13 **decision:** Added ISC-51 for `trade_logger.py` (Day 42) — a Criteria bullet, a Features-table update, a Test Strategy row, and a Verification entry, pre-checked with test-file citations (Day 176). Reason: a full read-through of `ISA.md` for Day 176's "doc gone longest without either lens" pick found that `trade_logger.py`/`trades.csv` — documented as a real, standing artifact in README, `OPS_RUNBOOK.md`, `STRATEGY.md`, and `SECURITY.md` — had never been given ISA-level tracking at all, the same "honest but unenforced" shape Day 151/155 closed for `blacklist.py`/`cooldown.py`/`headline_cache.py`/`coin_trade_counter.py`/`portfolio.py`. Unlike those five, this one wasn't just a tracking gap: cross-checking `trader.py`'s `log_trade()`/`csv_log()` call sites while writing ISC-51 found that the new-listing buy path (`action="buy_newlisting"`) called `log_trade()` (writing `trades.jsonl`) but never `csv_log()` (writing `trades.csv`) — the only one of `trader.py`'s seven structured-log sites missing its pair, a real bug in production trade logging, not a doc problem. Fixed `trader.py` to call both on that path and added `tests/test_trade_log_symmetry.py`, which AST-walks `trader.py` and asserts the set of actions ever passed to `log_trade(` equals the set ever passed to `csv_log(`, so a future call site can't drift the same way silently; also added a direct behavioral assertion (`csv_log_mock.assert_any_call(...)`) to the existing `test_live_new_listing_buy_places_order` test. Verified both bite: reverting just the `trader.py` fix (`git stash -- trader.py`) failed both the new symmetry test and the updated existing test with the exact asymmetry; restoring (`git stash pop`) passed both again. STRATEGY.md's three `trader.py:N` line citations after the new line (392→393, 397→398, 453→454) were updated in the same commit since the fix shifted every line below it by one — caught immediately by `tests/test_strategy_line_refs.py` failing on the shift, not found by inspection. Six other modules remain without ISA-level tracking (`cycle_timer.py`, `news_fetcher.py`, `signals.py`, `scripts/archive_trades.py`, `scripts/check_heartbeat.py`, `scripts/next_day.py`) — deliberately not addressed today, same Day-84 scope-creep caution Day 151 named: `trade_logger.py` was picked because reading `ISA.md` directly surfaced it as the one piece of real, already-documented-elsewhere trade history with zero ISA presence, not because a sweep of every remaining module was done. A future day's own "doc gone longest without either lens" or "untracked module" pick should surface the rest one at a time.
- 2026-12-15 **decision:** Added ISC-52 for `news_fetcher.py` (Day 11/70) — a Criteria bullet, a Features-table row, a Test Strategy row, and a Verification entry, pre-checked with test-file citations (Day 178). Reason: Day 177's closing note named `news_fetcher.py` as the highest-value pick among the six modules Day 176 left untracked, specifically because of its tie to `SECURITY.md` section 7's prompt-injection threat model. Unlike `trade_logger.py` (Day 176), this one wasn't a pure tracking gap either: `SECURITY.md` section 7 makes a specific, checkable claim — that fetched headlines reach the Claude prompt "directly ... unescaped" — and nothing in `tests/test_market_matcher.py` or `tests/test_news_fetcher.py` had ever actually verified it, since every existing `analyze_news_for_trades` test hand-writes its own `headlines` string rather than running a real `news_fetcher` output through it. Added `tests/test_news_fetcher_security_wiring.py`, which threads a crafted, injection-shaped headline (quotes, braces, a newline, and literal "ignore previous instructions" text) through the real, unmocked `fetch_top_headlines`/`format_headlines_for_prompt` and into `analyze_news_for_trades`, mocking only the Anthropic client call, and asserts the crafted text reaches the sent prompt byte-for-byte. Verified the test actually bites: patching `format_headlines_for_prompt` to strip quotes/braces before interpolating made both new tests fail with the exact mismatch, confirming they'd catch SECURITY.md's claim going stale, not just restate it. Five modules remain without ISA-level tracking (`cycle_timer.py`, `signals.py`, `scripts/archive_trades.py`, `scripts/check_heartbeat.py`, `scripts/next_day.py`) — deliberately not addressed today, same scope-bounding reasoning as Day 176's own closing note.

## Changelog

- 2026-05-20 **seeded** | conjectured: "A meme coin bot only needs strategy code." | refuted by: "Three commits in two months, no tests, no runbook, no observability — the surface that fails first is the engineering scaffold, not the strategy." | learned: The project's risk surface is operational and observational, not just algorithmic. | criterion now: 38 ISCs cover ops, signals, trading, observability, quality, resilience, security, deploy, anti-criteria, and antecedent — the engineering scaffold IS the ISA.
- 2026-08-29 **re-verified after 78 days dark** | conjectured (implicitly, by neglect): "Once the ISA is seeded, the daily-iteration backlog is enough to keep the project honest on its own." | refuted by: this file's own frontmatter — `updated: 2026-05-20`, unchanged through 76 subsequent days of shipped work, while its Vision paragraph kept describing a kill switch, Telegram alerts, JSONL history, drawdown breakers, and a one-command deploy as aspirational, all of which had shipped and been verified working weeks or months earlier. `DAILY_ITERATIONS.md` and `JOURNAL.md` turned out to be necessary but not sufficient — they recorded that work happened, but nothing forced the record of *what the project actually is* to stay current, and the gap wasn't visible from inside any single day's task. | learned: A "living" document doesn't stay alive by being declared one; it needs the same kind of periodic, scheduled re-audit this project has now applied to every other doc (README Day 64, STRATEGY.md Day 66, SECURITY.md Day 75, `.env.example` continuously via Day 63's test) — and the highest-leverage one, the actual system of record, went the longest without it precisely because nothing was pointed at it. | criterion now: 34 of 38 ISCs checked with current, function-level (not line-number) verification; ISC-31 (systemd unit in repo) remains genuinely open, correctly mapped to Day 56; two ISCs' wording corrected to match what was actually shipped rather than the original conjecture.
- 2026-09-09 **ISA v2** | conjectured: "Checking the original 38 ISCs against reality (Day 79) closes the gap between this file and the codebase." | refuted by: it only closes the gap for features that existed when the ISA was seeded — six materially risk-relevant behaviors shipped afterward (confidence-scaled sizing Day 62, trailing stop Day 69, config validation Day 73, positions reconciliation Day 74, coverage enforcement Day 72/83, Dependabot Day 76) had no ISC at all, checked or unchecked, so re-verifying the original 38 alone would have quietly certified a smaller project than the one actually running. | learned: "the ISA describes the current project" and "every ISC in the ISA is accurate" are different claims — Day 79 satisfied the second without the first, and only writing this second wave surfaced the difference. | criterion now: ISC-39 through ISC-44 added, all pre-checked with test-file citations (not just code references) since each already has direct coverage from the day it shipped. Explicitly did not cover blacklist/cooldown/headline-cache or attempt full Days-18-79 exhaustiveness — see Decisions.

## Verification

Re-verified Day 79 (2026-08-29) — 34 of 38 ISCs updated from unchecked to checked with current evidence. References are by function/file name rather than line number on purpose: the Day-2 version of this section cited exact line numbers (`trader.py:168`, etc.) that had already drifted false by Day 62 (the sizing formula they described was replaced entirely) — the same brittleness this project has hit and fixed in READMEs and other docs repeatedly (Days 55, 63, 64, 66, 75). A function name survives a refactor; a line number doesn't.

- ISC-1: `systemctl is-active kraken-bot` returns `active` on `root@204.168.204.221` (per project memory and prior verification on Day 1 setup — not re-checked today, no current VPS access in this environment)
- ISC-2: `cat .gitignore` shows `.env`; `git ls-files | grep "^\.env$"` returns nothing
- ISC-3: `trader.run_trading_cycle`'s daily-loss gate compares `_starting_balance - balance` against `cfg.daily_loss_limit`
- ISC-4: `trader.check_exit_conditions`'s stop-loss/take-profit branches, now joined by a third: trailing stop (Day 69)
- ISC-5: `kill_switch.kill_switch_active()`, checked at the top of `trader.run_trading_cycle`
- ISC-6: `heartbeat.write_heartbeat()`, called from `main.py`'s `run_cycle()` after every trading cycle
- ISC-7: `OPS_RUNBOOK.md` — 10 numbered sections as of Day 88, well past the original 6
- ISC-8: `market_matcher.analyze_news_for_trades` produces signal records, called from `trader.run_trading_cycle`
- ISC-9: `pump_detector.find_pumping_coins`, confidence derived in `trader.py` from spike size — both now have direct unit tests (Day 77)
- ISC-10: `listing_monitor.check_new_listings` triggers immediate buy — now has direct unit tests (Day 77)
- ISC-11: `STRATEGY.md`'s "Signal sources" and "The trading cycle" sections
- ISC-12: `trader.run_trading_cycle` cancels open orders at cycle start
- ISC-13: `trader.size_position()` (Day 62) — replaced the original `MAX_TRADE_AMOUNT * confidence` multiplier with an explicit linear scale over `[MIN_CONFIDENCE, 1.0]`; documented in `STRATEGY.md`
- ISC-14: `trader.run_trading_cycle` skips sells for coins not in `holdings`
- ISC-15: `positions.record_buy` and `positions.remove_position` — now have direct unit tests at 100% coverage (Day 78)
- ISC-16: `positions.log_trade` writes one JSON object per line to `trades.jsonl`, verified by `tests/test_positions.py` and `tests/test_log_trade_jsonl.py`
- ISC-17: `kraken_client._call_private`/`_call_public` log `kraken.<kind>/<endpoint> took N.NNs`, verified by `tests/test_kraken_latency_logging.py`
- ISC-18: `python3 scripts/daily_pnl.py` exits 0 and prints a table; `--since`/`--until` added Day 60
- ISC-19: `status.write_status()`, called from `trader.run_trading_cycle` after every cycle; writes `status.json` (path from `STATUS_FILE`, default changed from the ISA's original `latest_status.json` — see Decisions)
- ISC-20: `pytest --collect-only` exits 0 (434+ tests as of Day 78)
- ISC-21: every root module has direct or near-direct test coverage, enforced by the ISC-43 CI gate (`make coverage` fails the build on any overall regression below its current 97% floor); the two modules this ISC originally flagged below that bar (`kraken_client.py` at 75%, `trader.py` at 82%, both since closed to 100% — see `tests/test_kraken_client.py` and `tests/test_trader_coverage_gaps.py`, and `JOURNAL.md`'s Day 80/92 entries) would now trip that gate immediately if either regressed again
- ISC-22: `.github/workflows/test.yml` runs 5 gates on every push — `pytest` + coverage, `pip-audit` (Day 58), `bandit` (Day 118), `shellcheck` (Day 115), `yamllint` (Day 116); README badge confirmed resolving Day 64
- ISC-23: `tests/test_kraken_client_types.py` pins `mypy --ignore-missing-imports kraken_client.py` at 0 errors
- ISC-24: `tests/test_trader_types.py` pins the same for `trader.py`
- ISC-25: `tests/test_config_notifier_status_blacklist_types.py` and manual docstring pass (Day 67) cover the remaining modules; `kraken_client.py`'s own docstrings date to Day 15
- ISC-26: `kraken_client._retry_kraken` (`tenacity`) decorates `_call_private`/`_call_public`
- ISC-27: `kraken_client._rate_limit()`, verified by `tests/test_kraken_rate_limit.py`
- ISC-28: `trader.run_trading_cycle`'s drawdown check against `cfg.max_drawdown_pct` (default `0.20`), verified by `tests/test_drawdown.py`
- ISC-29: `SECURITY.md`, 7 numbered sections as of Day 138, plus a hardening backlog, re-audited Days 58 and 75
- ISC-30: `.env.example`, kept in exact sync with the codebase by `tests/test_env_example.py` (Day 63)
- ISC-31: not yet done — `deploy/kraken-bot.service` doesn't exist in the repo; blocked on VPS SSH access this environment doesn't have (tracked as Day 56)
- ISC-32: `scripts/deploy.sh` — test, lint (Day 120), rsync, restart, poll the heartbeat until it advances or times out
- ISC-33: `grep -r "git commit" scripts/` returns nothing; no cron/auto-commit script exists anywhere in the repo
- ISC-34: `tests/test_env_example.py` and manual history review — no real secret-shaped value has ever been committed
- ISC-35: `pump_detector.find_pumping_coins` only builds `pair_info` for `quote in ("ZCAD", "CAD")`; `kraken_client.get_tradable_coins` filters to CAD/USD pairs
- ISC-36: `Config.validate()` (Day 73) raises `ValueError` at startup if `daily_loss_limit <= 0`, enforced via `health.run_checks()`
- ISC-37: `OPS_RUNBOOK.md` section 4's pre-deploy checklist requires a `DRY_RUN=true` dry-run cycle before every deploy
- ISC-38: the one remaining unchecked ISC (ISC-31) has an open, correctly-mapped `DAILY_ITERATIONS.md` entry (Day 56)

Added Day 85 (2026-09-09) — the six ISC-39..44 entries, seeded already-checked since all six describe already-shipped, already-tested behavior (same convention as the Day 2 seed).

- ISC-39: `trader.size_position()`, unit-tested in `tests/test_position_sizing.py` at the confidence floor (sizes `MIN_TRADE_AMOUNT`), the ceiling (sizes `MAX_TRADE_AMOUNT`), and mid-range
- ISC-40: `trader.check_exit_conditions`'s trailing-stop branch, unit-tested in `tests/test_trailing_stop.py` (peak-tracking, a losing exit, the never-ran-up no-op case) and `tests/test_trader_coverage_gaps.py` (a losing trailing-stop exit specifically)
- ISC-41: `Config.validate()`, unit-tested in `tests/test_config_validation.py` (41 cases) plus `tests/test_health.py`'s wiring tests; smoke-tested outside pytest on Day 73 against a genuinely broken `.env`-equivalent config
- ISC-42: `scripts/reconcile_positions.py`, unit-tested in `tests/test_reconcile_positions.py` — the literal Day 74 done-when (a coin only in Kraken, a coin only in `positions.json`, both reported) is `test_reconcile_finds_both_directions`
- ISC-43: `make coverage` / `.coveragerc`; the CI gate verified for real on Day 83 by temporarily removing a test file and confirming pytest exits 1 with the expected failure message, then restoring and confirming a clean pass
- ISC-44: `.github/dependabot.yml`; verified for real on Day 76 by watching GitHub trigger an actual `pip in /. - Update` workflow run immediately after the config was pushed, not just parsing the YAML locally

Added Day 122 (2026-10-20), verification entry closed Day 137 (2026-11-04) — see Decisions.

- ISC-45: `requirements.txt` holds exactly the 7 packages the bot's real source imports (`krakenex`, `anthropic`, `feedparser`, `python-dotenv`, `schedule`, `requests`, `tenacity`), none of `requirements-dev.txt`'s tooling; locked by `tests/test_requirements_split.py` (Day 137), which derives the expected package set from an AST walk of every root `.py` module and `scripts/*.py` rather than a hand-maintained list

Added Day 151 (2026-11-18) — see Decisions.

- ISC-46: `blacklist.is_blacklisted()`, wired into `trader.run_trading_cycle`'s per-signal loop as the first entry-gate check (ahead of the per-coin trade cap and cooldown); `tests/test_blacklist.py` covers case-insensitivity, empty/unset `COIN_BLACKLIST`, and an end-to-end trading-cycle integration case
- ISC-47: `cooldown.is_on_cooldown()` / `mark_traded()`, wired into the same per-signal loop after the blacklist and per-coin-cap checks; `tests/test_cooldown.py` covers per-coin isolation, expiry at the `TRADE_COOLDOWN_MINUTES` boundary (via a monkeypatched `time.monotonic`), and `reset()`
- ISC-48: `headline_cache.filter_new()` / `mark_seen()`, wired into `trader.py`'s news-signal path before `analyze_news_for_trades` runs; `tests/test_headline_cache.py` covers url-priority keying over title, title-fallback keying when `url` is absent, and `reset()`

Added Day 155 (2026-11-22) — see Decisions.

- ISC-49: `coin_trade_counter.at_cap()` / `increment()`, wired into `trader.run_trading_cycle`'s per-signal loop as the second entry-gate check (after the blacklist, before cooldown — order locked by `tests/test_isa_entry_gate_order.py`); `increment()` fires only after a successful, non-dry-run trade. `tests/test_coin_trade_counter.py` covers case-insensitive counting, the capped/below-cap/unlimited (`None`) states, `reset()`, and an end-to-end trading-cycle integration case
- ISC-50: `portfolio.compute_value()`, called twice in `trader.run_trading_cycle` — once mid-cycle for the logged portfolio-value line, once at cycle end to compute the `portfolio_value` passed to `status.write_status()` (the `portfolio_value_cad` field, ISC-19). `tests/test_portfolio.py` covers no-holdings, single/multiple positions, failed-price-fetch and `None`-price exclusion (the function never raises), and the empty-holdings short circuit; `tests/test_isa_portfolio_wiring.py` (Day 155) locks the call count and confirms the second call's return value is what `write_status()` actually receives, not just two independently-plausible mocks

Added Day 176 (2026-12-13) — see Decisions.

- ISC-51: `trade_logger.append_trade()`, called from `trader.run_trading_cycle` as `csv_log()` right after every `log_trade()` call, appending one row to `trades.csv` for every row `log_trade()` appends to `trades.jsonl`. `tests/test_trade_logger.py` covers file/header creation on first write and row content (coin, action, amount, price, confidence, pnl); `tests/test_trade_log_symmetry.py` (Day 176) derives the full set of actions passed to `log_trade(` and to `csv_log(` across `trader.py` by AST walk and asserts the two sets are equal — the test that would have caught, and does catch when reverted, the `buy_newlisting` gap Day 176 fixed
- ISC-52: `news_fetcher.fetch_top_headlines()` / `format_headlines_for_prompt()`, wired into `trader.py`'s news-signal path ahead of `market_matcher.analyze_news_for_trades`. `tests/test_news_fetcher.py` covers RSS dedup/skip/cap behavior and the three-instance Nitter failover; `tests/test_news_fetcher_security_wiring.py` (Day 178) locks the specific claim `SECURITY.md` section 7 makes about this pipeline — that a headline is interpolated into the Claude prompt "directly ... unescaped" — by threading a crafted, injection-shaped headline through the real (unmocked) `fetch_top_headlines`/`format_headlines_for_prompt` and asserting it reaches the mocked Anthropic call's prompt string byte-for-byte, with no sanitization at any stage
