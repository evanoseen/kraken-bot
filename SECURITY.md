# Security

This bot trades real CAD on a Kraken account from a single Hetzner VPS. The blast radius of a compromise is bounded by the per-trade and daily-loss caps in `config.py`, but the API keys themselves can fund-withdraw if their permissions are too broad. This document is the working threat model and the operator checklist that hardens against it.

> Reporting: if you find a vulnerability in this code, open a private issue at
> <https://github.com/evanoseen/kraken-bot/issues/new> with the `security` label,
> or email evan.e.oseen@gmail.com. Do not file a public report.

---

## 1. API key storage

### Threat
- Keys committed to git, ever, even briefly. GitHub indexes pushed commits within minutes; secret scanners harvest them before you can rotate.
- Keys readable by other processes on the VPS.
- Keys leaked through verbose logging (`logger.info(.env contents)`, accidental tracebacks that include request payloads).

### Posture
- All secrets live in `.env` on the VPS only. `.env` is listed in `.gitignore` and verified before each commit by the daily workflow.
- `.env.example` ships placeholder strings so a new clone never sees a real key.
- Kraken API keys are scoped to the minimum permissions the bot actually uses: **Query Funds**, **Query Open Orders**, **Modify Orders**, **Create / Cancel Orders**. Withdrawal permissions are **off**.
- The Anthropic key is per-project and rate-limited at the org level.
- **`bandit` runs as a SAST scan in CI (Day 118)** against every `.py` file the bot ships (`.github/workflows/test.yml`) — it would catch a hardcoded key or password literal (`B105`/`B106`/`B107`) landing in a commit even if a reviewer missed it, the same automated-gate shape the git-history grep below already uses for keys that slipped through once.

### Concrete actions
```bash
# 1. Confirm .gitignore still excludes .env
ssh root@204.168.204.221 'grep -E "^\.env$" /root/kraken-bot/.gitignore' || echo "FAIL"

# 2. Lock down .env file permissions
ssh root@204.168.204.221 'chmod 600 /root/kraken-bot/.env && ls -la /root/kraken-bot/.env'
# expected: -rw------- 1 root root ... .env

# 3. Audit the git history for any accidental commits
git log -p --all | grep -E "KRAKEN_(API|PRIVATE)_KEY=[A-Za-z0-9+/=]{20,}|ANTHROPIC_API_KEY=sk-ant-" \
  && echo "FAIL — key found in history, rotate immediately" \
  || echo "clean"

# 4. Confirm Kraken key permissions in the dashboard
#    https://www.kraken.com/u/security/api -> review the key used by this bot
#    Required: Query Funds, Query Open Orders, Modify Orders, Create/Cancel Orders
#    Forbidden: Withdrawal of Funds
```

---

## 2. Key rotation

### Threat
- A long-lived key that has touched any compromised surface (a leaked log, a stolen laptop, a careless paste) is silently weaponized.
- Rotation that takes the bot offline for hours creates pressure to skip it.

### Posture
- Rotate Kraken keys **quarterly** and immediately after any suspected leak (laptop loss, malware scare, accidental commit even if force-pushed away).
- Rotate the Anthropic key **annually** or on suspected leak.
- Rotation is a two-key window: create the new key, swap `.env`, restart, then disable the old key once two full cycles complete cleanly.

### Concrete actions
```bash
# 1. In the Kraken dashboard, create a NEW key with the same minimum permissions
#    (Query Funds, Query Open Orders, Modify Orders, Create/Cancel Orders).
#    Note the new public/private pair.

# 2. Stage the new key on the server
ssh root@204.168.204.221 << 'EOF'
cp /root/kraken-bot/.env /root/kraken-bot/.env.bak.$(date +%Y%m%d)
sed -i 's/^KRAKEN_API_KEY=.*/KRAKEN_API_KEY=NEW_PUBLIC_KEY_HERE/' /root/kraken-bot/.env
sed -i 's/^KRAKEN_PRIVATE_KEY=.*/KRAKEN_PRIVATE_KEY=NEW_PRIVATE_KEY_HERE/' /root/kraken-bot/.env
chmod 600 /root/kraken-bot/.env
systemctl restart kraken-bot
EOF

# 3. Watch two full cycles in journalctl to confirm the new key works
ssh root@204.168.204.221 'journalctl -u kraken-bot -n 60 --no-pager -f'
#    Look for: "Balance: $X.XX CAD" with no "EAPI:Invalid key" errors.

# 4. Once verified, delete the OLD key in the Kraken dashboard.
#    Same flow for ANTHROPIC_API_KEY via https://console.anthropic.com/.

# 5. Delete the .env.bak.YYYYMMDD file after verification.
ssh root@204.168.204.221 'shred -u /root/kraken-bot/.env.bak.*'
```

---

## 3. Kill switch design

### Threat
- A buggy signal source or runaway feedback loop drains the account between cycles. `systemctl stop` requires SSH, which costs seconds that a degenerate loop will eat.
- An attacker with shell access could re-enable the bot before you notice.

### Posture (current)
Three halt mechanisms exist today:
1. **`KILL` file in the repo root** (Day 24) — the trader checks for it at the top of each cycle and exits cleanly if present. No SSH-and-systemctl race. `touch KILL` from anywhere with file access stops the bot within one cycle; `rm KILL` resumes it.
2. **`DRY_RUN=true`** in `.env` then `systemctl restart kraken-bot`. Bot keeps cycling but places no orders. Use this when you want to keep observing behavior.
3. **`systemctl stop kraken-bot && systemctl disable kraken-bot`**. Bot is gone until you re-enable it. Use this for real incidents.

The **`DAILY_LOSS_LIMIT`** and **`MAX_DRAWDOWN_PCT`** (Day 27) in `config.py` are soft kills: when session loss or drawdown exceeds the configured threshold, the bot halts trading for the rest of the session.

### Concrete actions
```bash
# Fastest kill switch — no SSH needed if you already have a shell on the box
ssh root@204.168.204.221 'touch /root/kraken-bot/KILL'
# Resume: ssh root@204.168.204.221 'rm /root/kraken-bot/KILL'

# Dry-run kill switch
ssh root@204.168.204.221 'sed -i "s/^DRY_RUN=.*/DRY_RUN=true/" /root/kraken-bot/.env && systemctl restart kraken-bot'
# Bot now logs decisions but does not place orders.

# Full halt
ssh root@204.168.204.221 'systemctl stop kraken-bot && systemctl disable kraken-bot'

# Verify halt
ssh root@204.168.204.221 'systemctl is-active kraken-bot'
# expected: inactive
```

---

## 4. Network exposure of the VPS

### Threat
- Open SSH on a default port with password authentication invites brute force.
- A compromised VPS leaks `.env` regardless of how careful the repo workflow is.
- Outbound DNS to a hostile resolver intercepts API calls.

### Posture
- The Hetzner CX23 exposes **only port 22 (SSH)** to the internet. Bot makes only outbound HTTPS to Kraken, Anthropic, Telegram (`notifier.py`'s trade/shutdown/heartbeat/reconciliation alerts, Day 26), and RSS sources.
- SSH is **public-key only**; password auth disabled in `/etc/ssh/sshd_config` (`PasswordAuthentication no`).
- Root login is permitted but only via key. (Future hardening: create a non-root user, sudo for systemd ops, disable direct root SSH.)
- No reverse shell, no Telegram bot listener inbound, no web UI.

### Concrete actions
```bash
# 1. Audit open ports from outside (run from your laptop, not the VPS)
nmap -Pn 204.168.204.221
# expected: only port 22 (ssh) open

# 2. Confirm password auth is off
ssh root@204.168.204.221 'grep -E "^(PasswordAuthentication|PermitRootLogin|PubkeyAuthentication)" /etc/ssh/sshd_config'
# expected:
#   PasswordAuthentication no
#   PubkeyAuthentication yes
#   PermitRootLogin prohibit-password   (or "without-password")

# 3. Review recent SSH attempts
ssh root@204.168.204.221 'journalctl -u ssh --since "24 hours ago" --no-pager | grep -E "Failed|Accepted" | tail -n 50'
# Investigate any "Failed password" lines from unknown IPs.

# 4. Hetzner cloud firewall (optional, belt-and-suspenders):
#    https://console.hetzner.cloud -> Firewalls -> attach to this VPS
#    Allow: inbound TCP 22 only. Block all other inbound.
```

---

## 5. Dependency vulnerability policy

### Threat
- A compromised PyPI package (krakenex, anthropic, feedparser, schedule, python-dotenv, requests, tenacity) executes arbitrary code under root on the VPS.
- A typosquatted name (`kraken-ex`, `anthopic`) is installed instead of the real package.
- Stale deps accumulate known CVEs.

### Posture
- Dependencies are pinned in `requirements.txt`. Upgrades happen deliberately, not via `pip install --upgrade`.
- **Runtime deps are split from dev/CI tooling (Day 122).** `requirements.txt` holds only what `main.py` imports to run; pytest, mypy, pip-audit, and bandit live in `requirements-dev.txt`, installed in CI and local dev venvs but never on the production VPS (`OPS_RUNBOOK.md` section 4). Fewer packages running as root on the box holding live Kraken/Anthropic API keys means fewer compromised-package or typosquat vectors to worry about there — a test runner and a static analyzer have no business executing on production in the first place.
- Before any dep upgrade: read the changelog, scan the diff for unusual additions (new network endpoints, new file writes, new subprocess calls).
- **`pip-audit` runs in CI on every push and pull request** (Day 58, `.github/workflows/test.yml`) — a known CVE in any pinned dependency fails the build instead of waiting for a monthly manual run to catch it.
- Treat ANY new transitive dependency as a code review surface.

### Remediation when the CI scan fails
1. Read the `pip-audit` output — it names the vulnerable package, the installed version, the CVE/GHSA ID, and the first fixed version.
2. **Verify the fix version actually exists** with `pip index versions <package>` before assuming it's a one-line bump — on Day 58 (2026-08-04), all 8 findings in this repo's dependency tree named a fix version that isn't published on PyPI (confirmed with a freshly-upgraded pip against the real index, not a caching artifact), meaning there was nothing to upgrade to.
3. If a real fix version exists: bump that one dependency in `requirements.txt` to it. Don't bump unrelated deps in the same commit. Run `pip install -r requirements.txt -r requirements-dev.txt && pytest -v && pip-audit -r requirements.txt -r requirements-dev.txt` locally to confirm the fix and that nothing else broke. Commit with a message naming the CVE (`git commit -m "Bump requests to 2.32.6 (PYSEC-2026-2275)"`) so the fix is searchable in history.
4. If no fixed version exists yet: check whether the vulnerable code path is even reachable by this bot (e.g., a vuln in an HTTP server component of a library only used as a client). Add `--ignore-vuln <ID>` to the CI step (`.github/workflows/test.yml`) with a one-line comment reason, and log it in the table below. Re-check `pip index versions` for that package at the next audit — once a fix ships, remove the ignore and bump.
5. Never widen an ignore to a whole package or a version range — one `--ignore-vuln <ID>` per advisory, so a *different* future CVE in the same package still fails the build.

### Currently ignored (none, as of Day 104 — re-audited 2026-10-02)

The 8 advisories this table used to list (`PYSEC-2026-2275` on `requests`, `PYSEC-2026-142`/`PYSEC-2026-141` on `urllib3`, `PYSEC-2026-2270` on `python-dotenv`, `PYSEC-2026-1845` on `pytest`, `GHSA-6v7p-g79w-8964` on `msgpack`, `PYSEC-2026-1375`/`PYSEC-2026-1374` on `filelock`) were all tied to specific old installed versions (`requests` 2.32.5, `urllib3` 2.6.3, `python-dotenv` 1.2.1, `pytest` 8.4.2, `msgpack` 1.1.2, `filelock` 3.19.1). The Day 86/89/90/97 dependency reviews moved every one of those packages past the affected range in the normal course of routine bumps, not as a deliberate fix for these specific CVEs — nobody had gone back to check whether the ignore list was still earning its keep.

Re-ran `pip-audit -r requirements.txt` today with **zero** `--ignore-vuln` flags against the current pins (`requests` 2.34.2, `urllib3` 2.8.0, `python-dotenv` 1.2.4, `pytest` 9.1.1, `msgpack` 1.2.3, `filelock` 4.0.9, plus every other direct and transitive dependency): **no known vulnerabilities found**, exit code 0. All 8 `--ignore-vuln` flags were removed from `.github/workflows/test.yml`'s pip-audit step accordingly — keeping them would have been dead weight, and this project's own policy (point 5 above) is to keep the ignore list precise rather than let entries accumulate past their relevance.

If a future audit finds something real again, add it back here with the same ID → package → reachability → revisit-date shape this table used before.

### Upper-bound pins (Day 71)

Before Day 71, every line in `requirements.txt` was `package>=X.Y.Z` with no ceiling — a fresh install (a new machine, a rebuilt VPS, CI's own `pip install`) could silently pull a breaking major-version bump with zero warning, even though this section already said to read the changelog before any upgrade. The policy existed; nothing enforced it on first install. That's now fixed: every line has both a lower and an upper bound.

**Bound convention:** one major version above whatever's currently installed (`package>=X.Y.Z,<(X+1).0.0`) — except pre-1.0 packages, which get bounded at the next **minor** instead (`<0.X+1.0`), since SemVer treats any `0.x` release as potentially breaking, not just a major bump. (No currently-pinned package is pre-1.0 as of Day 104 — `anthropic` was the one example when this convention was written, but Day 90 bumped it across that exact boundary to `1.x`, so the rule is recorded here for whenever a pre-1.0 dependency gets added again, not as a description of today's `requirements.txt`.) `types-requests` is bounded to match `requests`' major, since its version scheme mirrors the package it stubs.

**Bump procedure** — one dependency per commit, never batch:
```bash
# 1. Check what's actually available before editing anything
pip index versions <package>

# 2. Bump ONLY that package's version bounds in requirements.txt
#    (lower bound to the new version, or leave it — upper bound per the
#    convention above if you're also crossing a major/minor boundary)

# 3. Reinstall and verify
pip install -r requirements.txt -r requirements-dev.txt
make test

# 4. Commit with the package and version in the message
git commit -m "Bump requests to 2.33.0"
```
If `make test` fails after a bump, that's the changelog-reading step this policy has always asked for, just enforced by the test suite instead of trusted to memory — read what changed, decide whether it's a real break or a test that needs updating, and fix accordingly before committing.

**A green `make test` is not sufficient on its own (Day 86).** Reviewing 5 Dependabot PRs on Day 86 found that `feedparser` 6.0.13+, `pytest` 9.x, and `anthropic` 1.x all silently require Python >=3.10 — a constraint that has nothing to do with this codebase's own logic, so no test can catch it. CI didn't flag any of the three, because GitHub Actions runs Python 3.11 (already above the new floor); the break only surfaced against this project's Python 3.8/3.9 dev environment and its then-stated README floor. Before merging *any* bump that crosses a major-version boundary:
1. `pip download <package>==<proposed-version> --no-deps -d /tmp/checkme` against the actual environment(s) this bot needs to run on (not just CI's) — a `Requires-Python` mismatch shows up immediately as a resolver error, before a single test runs.
2. For a bump to a library whose real behavior is fully mocked in tests (e.g. `anthropic` — see `tests/test_market_matcher.py`'s bare `MagicMock()` on `client.messages`), a passing suite proves the mock still works, not that the real API surface is unchanged. Read the actual migration guide for anything crossing a major version on a library used for something safety-relevant.
3. If a bump is blocked purely by the Python-floor mismatch, don't merge it and don't lower a project-wide constraint to force it through — decline the PR with a comment explaining why (see PRs #1 and #3), and treat raising the project's own Python floor as its own deliberate decision, not a side effect of a routine dependency bump.

**Update (Day 87):** The floor was deliberately raised to Python 3.10+ — see `ISA.md`'s 2026-09-12 Decisions entry for the full reasoning (production VPS is a stock Ubuntu 24.04 image, ships 3.12; CI already runs 3.11; verified the full suite green under a real 3.11 install before committing). `feedparser` is back to its originally-proposed `>=6.0.14` bound. The `pytest` 9.x and `anthropic` 1.x PRs are still closed, not merged — the floor no longer blocks them, but they're major-version bumps that need their own review pass under points 1-2 above, not a same-day bundle with the floor change itself.

### Concrete actions
```bash
# 1. Install dev tooling (pip-audit lives here, Day 122 — never on the VPS)
pip install -r requirements-dev.txt

# 2. Audit current requirements (both files — a CVE in a dev-only tool still
#    runs in CI and in every contributor's venv)
pip-audit -r requirements.txt -r requirements-dev.txt
# expected: "No known vulnerabilities found" or a list of CVEs with fix versions.

# 3. Inspect installed package names before installing
pip install --dry-run -r requirements.txt -r requirements-dev.txt
# Read the resolver output. Reject any package whose name does not match what you expect.

# 4. Upgrade workflow (single dep at a time) — see "Upper-bound pins" above for the full procedure
pip-audit -r requirements.txt -r requirements-dev.txt   # baseline
# edit requirements.txt (or requirements-dev.txt) to bump one version
pip install -r requirements.txt -r requirements-dev.txt
make test                               # full suite must stay green
git diff requirements.txt requirements-dev.txt          # commit the diff

# 5. Cron a monthly audit of what the VPS actually has installed (or run
#    before every deploy). Day 122: pip-audit itself is never installed on
#    the VPS (it's a requirements-dev.txt tool), so pull the VPS venv's
#    frozen package list over SSH and audit it from a dev machine instead
#    of installing audit tooling onto the production box.
ssh root@204.168.204.221 '/root/kraken-bot/venv/bin/pip freeze' > /tmp/vps-freeze.txt
pip-audit -r /tmp/vps-freeze.txt
```

---

## 6. Incident response

### Threat
- Realizing in the middle of a market move that something is wrong, and not knowing the first command to run.
- Forgetting which evidence to capture before changing state, making postmortem impossible.

### Posture
A four-phase response: **STOP → CAPTURE → INVESTIGATE → RECOVER**. Always in that order. Never investigate before stopping if money is moving against you.

### Concrete actions

#### Phase 1 — STOP (under 60 seconds)
```bash
# Halt trading immediately
ssh root@204.168.204.221 'sed -i "s/^DRY_RUN=.*/DRY_RUN=true/" /root/kraken-bot/.env && systemctl restart kraken-bot'

# If you suspect the VPS is compromised, full stop:
ssh root@204.168.204.221 'systemctl stop kraken-bot'

# If you suspect KEYS are compromised, disable them in the Kraken dashboard
# IMMEDIATELY at https://www.kraken.com/u/security/api before doing anything else.
```

#### Phase 2 — CAPTURE (under 5 minutes)
```bash
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p ~/incident-$TS && cd ~/incident-$TS

# Snapshot everything we will need for forensics
ssh root@204.168.204.221 'journalctl -u kraken-bot --since "24 hours ago" --no-pager' > journal.log
ssh root@204.168.204.221 'cat /root/kraken-bot/bot.log'                                > bot.log
ssh root@204.168.204.221 'cat /root/kraken-bot/positions.json'                         > positions.json
ssh root@204.168.204.221 'cat /root/kraken-bot/trades.csv'                             > trades.csv
ssh root@204.168.204.221 'cat /root/kraken-bot/trades.jsonl'                           > trades.jsonl
ssh root@204.168.204.221 'cat /root/kraken-bot/status.json'                            > status.json
ssh root@204.168.204.221 'cat /root/kraken-bot/seen_listings.json'                     > seen_listings.json
ssh root@204.168.204.221 'cat /root/kraken-bot/last_run.txt'                           > last_run.txt
ssh root@204.168.204.221 'cat /root/kraken-bot/reconcile.log 2>/dev/null'              > reconcile.log
ssh root@204.168.204.221 'cat /root/kraken-bot/archive_trades.log 2>/dev/null'         > archive_trades.log
ssh root@204.168.204.221 'cd /root/kraken-bot && tar czf - trades_archive_*.csv trades_archive_*.jsonl 2>/dev/null' > trades_archive.tar.gz
ssh root@204.168.204.221 'last -n 50'                                                  > logins.log
ssh root@204.168.204.221 'ps auxf'                                                     > processes.txt
ssh root@204.168.204.221 'ss -tnlp'                                                    > listening_ports.txt
ssh root@204.168.204.221 'journalctl -u ssh --since "24 hours ago" --no-pager'         > ssh.log

# Pull a Kraken account-level audit
# Web: https://www.kraken.com/u/history/trades and /u/history/ledgers — export CSVs.
```

#### Phase 3 — INVESTIGATE
- Fast first pass: `scripts/reconcile_positions.py --no-alert` (Day 74) diffs live Kraken holdings against `positions.json` in one command instead of eyeballing a CSV export — start here, then use the full ledger export below for anything it flags.
- Compare `positions.json` to the Kraken ledger export. Any trades on Kraken that the bot did not record are evidence of a compromise (keys leaked) or a manual trade you forgot. If the incident window is older than `trades.csv`/`trades.jsonl`'s own history, check `trades_archive.tar.gz` too — the monthly `scripts/archive_trades.py` cron (`OPS_RUNBOOK.md` section 3) moves anything older than 90 days out of the live files, so pre-cutoff trade history only exists in the dated `trades_archive_*.csv`/`.jsonl` pairs.
- Search `journal.log` for unexpected coins, oversized orders, or sells you did not authorize.
- Search `logins.log` and `ssh.log` for SSH sessions from unknown IPs.
- Search `processes.txt` for anything that is not `python main.py`, `sshd`, or the standard Ubuntu services.
- Check `last_run.txt`'s timestamp against the incident window — a heartbeat that stopped advancing before the suspicious activity started points at a hung/crashed process rather than a live compromise; one that kept advancing throughout points the other way.
- Check `seen_listings.json` for entries that don't correspond to anything in the Kraken blog RSS feed — a tampered dedup file could suppress or force-replay a listing-monitor buy.

#### Phase 4 — RECOVER
- If keys were compromised: rotate (see section 2), re-deploy, then re-enable trading.
- If code was compromised: roll back to a known-good commit (see [OPS_RUNBOOK.md](OPS_RUNBOOK.md) section 5).
- If positions diverged from `positions.json`: edit the file to match Kraken reality, then confirm with `scripts/reconcile_positions.py --no-alert` before re-enabling.
- Write a postmortem in `JOURNAL.md` covering: timeline, root cause, what worked in this response, what to add to the threat model. Treat the postmortem as required, not optional.
- Re-enable trading by setting `DRY_RUN=false` and `systemctl restart kraken-bot`. Watch one full cycle before stepping away.

---

## 7. Untrusted content reaching the Claude signal pipeline

### Threat
- `market_matcher.py` interpolates fetched RSS headlines (and, per `STRATEGY.md`, tracked X/Twitter accounts) directly into the prompt sent to Claude, unescaped. Anyone who can get text into one of those feeds — a compromised RSS source, a crafted post from a tracked account — controls part of that prompt. A prompt-injection attempt could try to get Claude to return a bogus high-confidence signal regardless of what the real news says.
- Separately, whether by injection or ordinary hallucination, Claude can return a `"coin"` value that isn't a real Kraken-tradable symbol. `analyze_news_for_trades` does not check `coin` against the `available_coins` list it was given — by design, per `tests/test_market_matcher.py::test_unknown_coin_handled_gracefully`, which pins "no exception" as the contract and documents that validation is deferred to the trader layer.

### Posture
- Nothing sanitizes the prompt input itself — this bot has no LLM output-validation layer distinct from the risk gates every signal (pump, listing, and news) already passes through in `trader.py`'s main loop, regardless of source:
  - `MIN_CONFIDENCE` floor (news signals; pump signals use their own formula floored at 0.65) — a low-effort injection asking for a merely plausible signal still needs to clear this bar.
  - Price resolution is the hard backstop for a bogus or hallucinated `coin`: `get_price()` resolves it against Kraken's real asset-pair list and returns `0.0` for anything that isn't a real tradable pair (`kraken_client.py`, tested directly in `tests/test_kraken_client.py` against `"TOTALLYFAKECOIN"`); `trader.py`'s signal loop then skips the signal outright (`"Could not get price for {coin}"`) rather than ever reaching `place_order`. Locked end-to-end by `tests/test_trader_coverage_gaps.py::test_unresolvable_coin_signal_is_skipped` (Day 138), which runs a hallucinated-coin signal through the real `run_trading_cycle()` path, not just the two underlying units in isolation.
  - `blacklist.py`, the per-coin trade cap, the cooldown window, `MAX_OPEN_POSITIONS`, and the `MIN_TRADE_AMOUNT` trade-size floor all still apply to a Claude-sourced signal exactly as they do to any other.
  - Even a signal that clears every gate above is bounded by `MAX_TRADE_AMOUNT`/confidence-scaled sizing, `DAILY_LOSS_LIMIT`, and `MAX_DRAWDOWN_PCT` — the same per-trade and daily-loss caps this document's opening paragraph already names as the blast-radius bound for a compromise, which apply here regardless of *why* a signal fired.
- What's genuinely unmitigated: a successful injection naming a **real, already-tradable** coin with a plausible-sounding reason can still trigger one capped, confidence-gated trade on it, same as a real but wrong headline-driven signal would. There's no cross-check of a headline's claim against an independent source before trading on it — mitigating that would mean verifying news claims out-of-band, not just bounding the trade's size, and nothing like that exists today.

### Concrete actions
- No VPS-side action needed; this is a code-level posture, not an operational one. If a specific feed source is ever found to be the origin of a bad signal, add it to the blacklist review in `STRATEGY.md`'s source list rather than trying to filter prompt content after the fact.
- When adding any new signal source (another RSS feed, a new tracked account, a new API), route it through the same `trader.py` signal loop rather than a separate order path, so it inherits every gate above for free.

---

## Hardening backlog

Everything originally listed here has shipped: retry/rate-limiter (Days 18-19), the `KILL` switch (Day 24), drawdown circuit breaker (Day 27), JSONL trade log (Day 20), status file (Day 45), trade notifications (Day 26, extended by shutdown alerts Day 52, stale-heartbeat alerts Day 61, and reconciliation-mismatch alerts Day 74). See `DAILY_ITERATIONS.md` and `JOURNAL.md` for the day-by-day record. One item remains open:

- **Systemd unit committed to repo** (`deploy/kraken-bot.service`) — blocked on VPS SSH access, tracked as Day 56 in `DAILY_ITERATIONS.md`.

Once that lands, this file's threat model will be fully backed by shipped controls rather than planned ones.
