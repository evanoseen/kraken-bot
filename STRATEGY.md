# Trading Strategy

This document explains what the kraken-bot actually does on each cycle, what it measures, how it decides, and what it deliberately ignores. Everything here is grounded in the code that ships in this repo; file and function references point at the source of truth.

---

## TL;DR

Every `RUN_INTERVAL_MINUTES` (default 15) the bot runs one trading cycle. A cycle has six stages: free funds, gate checks, exit checks on holdings, three signal sources, signal merge, and order placement. Three independent signal generators feed a single decision loop: a Kraken blog listing watch (`listing_monitor.py`), an obscure-volume pump detector (`pump_detector.py`), and an LLM-driven news and Twitter analyzer (`news_fetcher.py` plus `market_matcher.py`). Exits are governed by fixed stop-loss and take-profit percentages off the recorded entry price. Position sizing is a function of signal confidence, configured per-trade caps, and available balance.

---

## Signal sources

The bot does not try to predict markets from price data alone. It listens for catalysts: new Kraken listings, anomalous volume on obscure tickers, and high-signal social or news mentions. Three modules generate signals; the trader merges them.

### 1. New-listing signal — `listing_monitor.py`

**What it watches.** The Kraken blog RSS feed (`https://blog.kraken.com/feed`), entries titled with `NOW AVAILABLE`, `LISTING`, `LAUNCHES`, or `TRADING NOW`.

**What it measures.** Whether a coin in the curated `WATCHLIST` set (currently `DOGS, GOAT, FWOG, PNUT, MOODENG, NEIRO, COW, HYPER`) appears in a fresh listing announcement.

**What it emits.** A list of coin tickers to buy immediately on this cycle.

**Why it works.** New Kraken listings reliably produce a 24-hour pump as the coin becomes accessible to Canadian and US retail traders. Being on the listing day's first cycle, not the day after, captures most of that move.

**State.** Seen listings are persisted to `seen_listings.json` so the same announcement does not fire twice.

**Limits.** The watchlist is hand-curated; coins outside it are logged but not bought. Generic listing announcements without a watchlist match log a notice and continue.

### 2. Obscure-pump signal — `pump_detector.py`

**What it watches.** Every CAD-quoted Kraken pair (full `Ticker` and `AssetPairs` snapshot per cycle).

**What it measures.** Volume spike ratio (`volume_today / (volume_24h / 24)`) and price move off the 24-hour low. A pair qualifies when:
- Average daily USD volume is **below $5,000,000** (`pump_detector.py:77`) — the bot deliberately hunts unknown coins, not already-discovered ones
- Volume spike ratio ≥ `min_volume_multiplier` (default `3.0` in `trader.py:393`, fallback `2.0` in the function default)
- Price is up `>1.0%` off the 24h low
- The coin is not in `IGNORE_COINS` — majors, stablecoins, known memes, and Ontario-geo-blocked tokens are excluded

**What it emits.** Up to `top_n=5` candidates sorted by spike size, each with `coin, pair, price, volume_spike, price_change_24h, daily_volume_usd, trades_today`.

**Confidence math (in `trader.py:398`).**
```
confidence = min(0.65 + (volume_spike / 50), 0.95)
```
A 5x spike maps to 0.75 confidence. A 25x spike maps to 0.95 (the ceiling). The 0.65 floor is below `MIN_CONFIDENCE` default of 0.80, which means small spikes get logged but filtered out downstream unless the user lowers `MIN_CONFIDENCE`.

**Why it works.** A 3x intraday volume surge on a coin that normally does less than $5M a day is hard to fake organically and usually precedes a coordinated pump in retail Telegram and Discord groups. By the time the move shows on Twitter or in financial news, the bot has already entered.

**Limits.** The strategy is asymmetric on entry (looks for breakouts) but symmetric on exit (uses the same fixed percentages as every other signal). The detector does not measure liquidity depth, only daily volume, so thin order books can produce false positives.

### 3. News and social signal — `news_fetcher.py` + `market_matcher.py`

**What it watches.** A blended feed of:
- Six general crypto and meme RSS feeds (Cointelegraph, Decrypt, CoinDesk, Google News crypto query, Google News meme-coin query, Google News Elon-and-Doge query)
- Up to ~50 high-signal accounts on X via Nitter RSS, including market movers (Elon Musk, Trump, Saylor, Kiyosaki), exchange announcement accounts (CoinbaseAssets, Binance, Kraken), exchange CEOs (CZ, Brian Armstrong, Jesse Powell), protocol founders (Vitalik, Justin Sun, Charlie Lee), top callers (APompliano, CryptoCobain, CryptoWendyO, others), and threat-intel handles (PeckShieldAlert, zachxbt)
- Three Nitter instances with automatic failover (`nitter.poast.org`, `nitter.privacydev.net`, `nitter.1d4.us`)

**What it measures.** The fetched titles are concatenated and sent to Claude (`claude-opus-4-6` per `market_matcher.py:50`) along with up to the first 80 of Kraken's CAD/USD-tradable coins — not the full list. `market_matcher.py:20` slices `available_coins[:80]` ("Limit to avoid token overflow" per its own comment), and `get_tradable_coins` (`kraken_client.py:192-213`) returns that set `sorted()` alphabetically, so the cut isn't random: a real tradable coin whose ticker sorts after the 80th one is structurally invisible to this signal every cycle, no matter how relevant that cycle's headlines are to it. Claude is prompted to find headlines that will cause "significant short-term price moves" and return a JSON array of `{coin, action, confidence, reasoning}` objects.

**What it emits.** Only items where `confidence >= MIN_CONFIDENCE` (default `0.80`) survive the local filter.

**Why it works.** A celebrity tweet, an exchange listing announcement, or a credible exploit alert moves markets faster than any technical pattern can react. Delegating recognition to a frontier LLM means the bot does not need to maintain its own NER model, sentiment classifier, or relevance scorer.

**Limits.** Claude is single-shot per cycle, so signals are at best `RUN_INTERVAL_MINUTES` stale. The JSON parser strips a single fenced code block but does not handle malformed output beyond that. Cost per cycle scales with article count (currently capped at 60 in `fetch_top_headlines`). The 80-coin alphabetical cap above is a second, independent truncation on top of that — coins late in Kraken's tradable-coin alphabet only ever get considered if the list shrinks below 80 on a given cycle.

---

## The trading cycle

The full cycle lives in `trader.py:run_trading_cycle`. The order is fixed and matters. The very first check, before even the free-funds stage below, is the kill switch: `kill_switch_active()` returns immediately if a `KILL` file exists in the repo root, before any network call is made.

```mermaid
flowchart TD
    A[Cycle start] --> KS{Kill switch active?}
    KS -->|yes| Z[Skip cycle]
    KS -->|no| B[Cancel open orders]
    B --> C[Gate checks: daily loss, profit target, drawdown, trade cap, balance floor + reserve]
    C -->|any breached| Z
    C -->|ok| D[List tradable coins + holdings]
    D --> E[Check exit conditions on holdings]
    E --> F[Listing monitor — Kraken blog RSS]
    F --> G[Pump detector — obscure volume spikes]
    G --> H[News + Twitter — RSS + Nitter + Claude]
    H --> I[Merge pump + news signals]
    I --> I2[Signal-reversal exit check on holdings]
    I2 --> J{For each signal}
    J -->|sell on coin not held| K[Skip]
    J -->|valid| L[Compute trade_amount]
    L --> M{DRY_RUN?}
    M -->|true| N[Log only]
    M -->|false| O[place_order on Kraken]
    O --> P[Record buy / remove position + log_trade]
    P --> Q[Next signal]
    Q --> J
    J -->|done| Z[Cycle end]
```

### Stage details

**1. Free funds.** Open orders left from previous cycles are cancelled to free CAD that might otherwise be locked.

**2. Gate checks.** Balance is fetched once (with retry). On the first cycle of a session, `_starting_balance` is captured and `_peak_balance` begins tracking the session's high-water mark. Six independent conditions, checked in this order, can halt the cycle before it ever reaches holdings or signals:
- **Daily loss limit.** `_starting_balance - balance >= DAILY_LOSS_LIMIT` (default `100 CAD`).
- **Profit target** (opt-in). `PROFIT_TARGET` is unset by default; when set, the cycle halts once session profit (`balance - _starting_balance`) reaches it — locking in gains instead of giving them back chasing more.
- **Drawdown circuit breaker.** `(_peak_balance - balance) / _peak_balance >= MAX_DRAWDOWN_PCT` (default `20%`).
- **Max trades per day.** `_trades_today >= MAX_TRADES_PER_DAY` (default `10`), independent of either loss limit above.
- **Balance floor.** Balance under `$5`.
- **Balance reserve guard.** `balance - MIN_BALANCE_RESERVE < $5` (`MIN_BALANCE_RESERVE` default `0`, so this is identical to the balance floor above unless a reserve is configured).

A seventh, non-halting check sits right after the max-trades-per-day cap and before the balance floor (`trader.py:341`, ahead of the floor check at `trader.py:346` — not between the floor and the reserve guard): if `BALANCE_ALERT_THRESHOLD` is set and balance drops below it, the bot sends a one-time Telegram alert for the session and continues — informational only, it does not stop the cycle.

**3. Holdings and exit checks.** For each held coin, `check_exit_conditions` (in `trader.py:50`) compares current price against the recorded entry price. Two thresholds apply:
- **Stop loss** at `pct_change <= -STOP_LOSS_PCT` (default `-10%`). Triggers a market sell of the full position, logs the realized PnL, removes the position.
- **Take profit** at `pct_change >= TAKE_PROFIT_PCT` (default `+25%`). Same mechanics on the upside.
In dry-run mode, an exit is only ever logged as a plain `logger.info`/`logger.warning` line mentioning the computed P&L — `log_trade`/`csv_log`, the structured `trades.jsonl`/`trades.csv` writers, run only when `DRY_RUN=false`.

**4. Listing scan.** `listing_monitor.check_new_listings` returns watchlist matches. For each match, the bot computes `trade_amount = min(MAX_TRADE_AMOUNT, balance * 0.3)`, fetches the current price, and places a buy. Listing buys get the highest budget ceiling (30% of balance) because they're the most reliable signal.

**5. Pump scan.** `find_pumping_coins` returns up to five candidates. Each becomes a pump-signal record with confidence derived from the spike size formula above.

**6. News scan.** `fetch_top_headlines` returns up to 60 items (Twitter prepended, RSS appended). `analyze_news_for_trades` sends them to Claude and returns filtered signals.

**7. Signal merge and reversal check.** Pump and news signals are concatenated and deduplicated. Before the per-signal loop runs, `check_signal_reversal_exits` (Day 93) exits any currently held coin whose merged signal batch this cycle carries a fresh `action: "sell"` — see "Signal-driven exit on a stale buy thesis" below.

**8. Placement.** For each remaining signal, in order:
- Sells on coins not currently held are skipped (`trader.py:454`).
- Blacklisted coins are skipped outright, buy or sell (Day 39) — `COIN_BLACKLIST` in `.env`, a comma-separated, case-insensitive ticker list; empty or unset allows everything.
- Coins that already hit their per-coin trade cap this session are skipped (Day 41) — `MAX_TRADES_PER_COIN`, unset by default (unlimited).
- Coins still inside their post-trade cooldown window are skipped — `TRADE_COOLDOWN_MINUTES` (default `60`), tracked in-process per coin and reset whenever the bot restarts.
- Buys (not sells) are skipped once the bot already holds `MAX_OPEN_POSITIONS` (default `3`) coins.
- Price is fetched per coin; coins without a price quote are skipped.
- Position size is `min(size_position(confidence), balance * 0.25)` — see "Position sizing and confidence math" below for `size_position`. The 25% balance cap is tighter than the listing buy's 30% — listing signals are trusted more.
- Orders that size below `MIN_TRADE_AMOUNT` are skipped (Day 46) — the exchange rejects dust-sized orders, so a confidence/balance combination too small to clear the floor doesn't fire a doomed trade.
- In dry-run mode, the trade is logged only. Otherwise `place_order` is called, and on success, `record_buy` or `log_trade` (sell branch) persists the position state.

---

## Position sizing and confidence math

| Signal type | Per-trade size formula | Balance cap | Confidence source |
|-------------|------------------------|-------------|-------------------|
| Listing | `min(MAX_TRADE_AMOUNT, balance * 0.3)` | 30% | implicit (no filter) |
| Pump | `min(size_position(confidence), balance * 0.25)` | 25% | `min(0.65 + spike/50, 0.95)` |
| News | `min(size_position(confidence), balance * 0.25)` | 25% | Claude output ∩ `>= MIN_CONFIDENCE` |

`MAX_TRADE_AMOUNT` is read from `.env` (default `40 CAD` per the live deployment, `25 CAD` per the code's hardcoded fallback).

### `size_position` — confidence-scaled sizing (Day 62)

Before Day 62, position size was `MAX_TRADE_AMOUNT * confidence` — a multiplier with no floor tied to `MIN_TRADE_AMOUNT` and no explicit relationship to the confidence range that actually reaches the sizing code (signals below `MIN_CONFIDENCE` are already filtered out upstream, so the multiplier's effective domain was `[MIN_CONFIDENCE, 1.0]`, not `[0, 1]`, even though it was written as if it were).

`size_position` (`trader.py`) replaces it with an explicit linear map over that real domain:

```
t = clamp((confidence - MIN_CONFIDENCE) / (1.0 - MIN_CONFIDENCE), 0, 1)
size = MIN_TRADE_AMOUNT + t * (MAX_TRADE_AMOUNT - MIN_TRADE_AMOUNT)
```

A signal right at the confidence floor (`confidence == MIN_CONFIDENCE`) sizes the minimum trade. A maximum-confidence signal (`confidence == 1.0`) sizes the maximum. Confidence in between scales linearly. The clamp is defensive — nothing upstream should hand `size_position` a confidence outside `[MIN_CONFIDENCE, 1.0]`, but the function doesn't trust that silently.

Worked example at the code defaults (`MIN_CONFIDENCE=0.80`, `MIN_TRADE_AMOUNT=1.0`, `MAX_TRADE_AMOUNT=25.0`):

| Confidence | `t` | Trade size |
|------------|-----|------------|
| 0.80 (floor) | 0.00 | $1.00 |
| 0.81 | 0.05 | $2.20 |
| 0.90 | 0.50 | $13.00 |
| 0.99 | 0.95 | $23.80 |
| 1.00 | 1.00 | $25.00 |

The `balance * 0.25` cap in the table above still applies on top of `size_position` — a maxed-out confidence signal on a small account is still capped by available balance, not just by `MAX_TRADE_AMOUNT`.

---

## Exit logic

A position closes on a fixed threshold (stop-loss, take-profit, trailing stop, or max age, all in `check_exit_conditions`), on a fresh signal reversal (`check_signal_reversal_exits`, Day 93), or on an LLM sell signal reaching the generic signal-processing loop for a coin already held. There's no manual sell-on-counter-signal beyond that, and the news layer cannot emit a sell on a coin already held that gets cleared purely on its own merits. A separate guard, minimum hold time (below), can suppress the three price-threshold checks entirely for a still-young position.

| Trigger | Condition | Action |
|---------|-----------|--------|
| Trailing stop (Day 69, opt-in) | Peak price since entry has moved above entry, AND `(peak_price - price) / peak_price >= TRAILING_STOP_PCT` | Market sell full position, log `sell_trailingstop`, remove position |
| Stop loss | `(price - entry_price) / entry_price <= -STOP_LOSS_PCT` (default `-10%`) | Market sell full position, log `sell_stoploss`, remove position |
| Take profit | `(price - entry_price) / entry_price >= TAKE_PROFIT_PCT` (default `+25%`) | Market sell full position, log `sell_takeprofit`, remove position |
| Max age (Day 31) | Position held ≥ `MAX_POSITION_AGE_HOURS` (default `24h`), checked before all of the above | Market sell full position, log `sell_stale`, remove position |
| Minimum hold time (Day 44, opt-in) | Position age < `MIN_HOLD_MINUTES` (default `0`, disabled), checked right after max age and before trailing stop/stop-loss/take-profit | Not an exit itself — skips the three price-threshold rows above entirely for this cycle; the position stays open |
| Signal reversal (Day 93) | This cycle's merged pump+news signal batch carries an `action: "sell"` for a coin already held | Market sell full position, log `sell_signalreversal`, remove position |
| News-driven sell | LLM emits `action: "sell"` for a held coin, reaching the generic signal loop unclaimed by the row above | Market sell, log `sell_signal`, remove position |

### Signal-driven exit on a stale buy thesis (Day 93)

Before Day 93, a held position's original catalyst was never re-checked — only price thresholds (stop-loss/take-profit/trailing-stop/max-age) could close it, plus the incidental case where a fresh headline happened to produce a `sell` signal that survived all the way to the generic buy/sell loop at the bottom of the cycle (subject to blacklist/cooldown/per-coin-cap gating meant for new entries, not exits).

`check_signal_reversal_exits` (`trader.py`) closes that gap directly. It runs once per cycle, right after this cycle's pump and news signals are merged and deduplicated but before the generic signal loop, and it is unconditional — it does not wait for price to move and it is not subject to the entry-side risk gates:

- Build the set of coins with a fresh `action: "sell"` in this cycle's merged signal batch.
- For each currently held coin in that set, exit immediately regardless of current P&L — the point is that the reason the position was opened no longer holds, not that the price has moved.
- Log the triggering `reasoning` string alongside the exit so the record shows *why* the thesis was judged reversed, not just that it was.

This still depends on the news layer choosing to re-surface the same coin with an opposing signal in a given cycle — Claude is not re-asked "is my existing thesis on coin X still valid" directly, since that would mean querying it once per held position every cycle. See "Cost/latency" note below for why that tradeoff was made deliberately rather than by omission.

**Cost/latency tradeoff.** A held position's original catalyst is only re-evaluated when the same cycle's broad headline scan happens to surface a reversal for that specific coin — not via a dedicated per-position re-query. Querying Claude once per open position every `RUN_INTERVAL_MINUTES` would multiply LLM cost and latency by `len(holdings)` for a bot capped at `MAX_OPEN_POSITIONS` (small, but non-zero) positions, for a signal that in practice is highly correlated with the same broad scan already run for new entries. If this proves too slow to catch reversals in practice, the next step is a targeted per-holding re-query, not a broader scan.

### Minimum hold time guard (Day 44)

`MIN_HOLD_MINUTES` is `0` by default — disabled, every position is immediately eligible for its price-threshold exits from the moment it's bought, same as before Day 44. Set above `0` and `trader.check_exit_conditions` skips straight to the next held coin, before trailing stop, stop-loss, or take-profit are evaluated, whenever `(now - entry_timestamp)` is still under the floor:

- **Runs right after the stale-position (max-age) check, before all three price thresholds.** A position young enough to be skipped still gets its stale-position check first — `MIN_HOLD_MINUTES` only ever gates trailing-stop/stop-loss/take-profit, never max-age.
- **Does not gate signal reversal or the news-driven sell either.** Both of those live outside `check_exit_conditions` entirely (`check_signal_reversal_exits` runs earlier in the cycle; the news-driven sell reaches the generic signal loop), so a reversed thesis or an explicit LLM sell can still close a brand-new position — only the three *price*-threshold exits wait out the floor.
- **Exists to stop a position from round-tripping on noise seconds after entry.** A coin bought on a confident signal can wobble below its stop-loss band within the same cycle purely on bid/ask spread or a stale quote; a short floor (minutes, not hours) absorbs that without disabling stop-loss/take-profit for the position's whole life the way a much larger `MAX_POSITION_AGE_HOURS` would.

### Trailing stop vs. fixed stop-loss/take-profit (Day 69)

`TRAILING_STOP_PCT` is unset by default — with it unset, behavior is unchanged from before Day 69: only the fixed stop-loss and take-profit thresholds apply, both measured off the entry price.

When set, `trader.check_exit_conditions` tracks the highest price seen since entry (`peak_price`, persisted in `positions.json` via `positions.update_peak_price`) and checks the trailing-stop condition **before** the fixed stop-loss/take-profit check, in the same pass:

- **Only evaluated once the peak has moved above entry.** A position that has only ever gone down has `peak_price == entry_price`, so the trailing-stop check is skipped entirely and falls through to the ordinary entry-price stop-loss — this avoids the trailing stop silently becoming a second, differently-thresholded stop-loss for a position that never ran up.
- **Can fire while a position is still net profitable.** A coin that ran up 20% and has since given back 8% off that peak is still +10.4% vs. entry — well inside the default 10% stop-loss band — but the trailing stop exits it anyway, locking in the gain instead of waiting to see if the fixed stop-loss or take-profit eventually catches it.
- **Takes priority over stop-loss/take-profit when it fires.** If the trailing-stop condition is met, the cycle exits that check and moves to the next held coin — the fixed thresholds are not also evaluated that cycle for the same position.
- **Independent of take-profit.** `TAKE_PROFIT_PCT` still exits at a fixed target off entry regardless of how the trailing stop is configured; the two aren't mutually exclusive; whichever condition the price satisfies first (chronologically, across cycles) wins.

Positions are persisted in `positions.json` (`positions.py`) so the bot can recover state after a restart. Trade history is appended to `trades.csv` and `trades.jsonl`.

---

## Guardrails and what the bot deliberately does not do

- **No leverage, no margin, no futures.** Spot CAD pairs only.
- **No trading outside CAD.** `get_tradable_coins` filters to CAD-quoted pairs (with a USD fallback at the pair-resolution layer only).
- **No trades when the daily loss limit is hit.** `DAILY_LOSS_LIMIT` halts the cycle.
- **No trades past the drawdown or daily-trade ceiling.** `MAX_DRAWDOWN_PCT` (default `20%`) halts the session on a percentage pullback from its peak balance; `MAX_TRADES_PER_DAY` (default `10`) halts it on a flat trade count — both independent of the CAD-denominated daily loss limit above.
- **No trading below the configured reserve.** `MIN_BALANCE_RESERVE` (default `0`) is subtracted from balance before the available-funds check; money set aside is never sized into a trade.
- **No trading past a configured profit target.** `PROFIT_TARGET`, opt-in and unset by default — when set, the session halts once it's reached rather than risking the gain chasing more.
- **No buys under $5 balance.** The bot will not over-leverage a tiny remaining balance.
- **No trades from a single high-confidence signal in a tight loop.** Cycle cadence is fixed at `RUN_INTERVAL_MINUTES` so the same headline cannot trigger repeated buys.
- **No trades on a price the bot cannot fetch.** A missing price quote causes the signal to be skipped.
- **No automatic sell on a coin not held.** Prevents the LLM from accidentally trying to short.

## Known structural weaknesses

This list is honest, not a roadmap. It was last true around Day 13 — retry/backoff, a rate limiter, the kill switch, the drawdown breaker, JSONL trade events, latency logging, and the test suite itself all shipped since (Days 18-53) and this section never got updated to say so, which is exactly the kind of drift Day 64 found in the README and Day 63 found (and didn't find) in `.env.example`. Re-audited as of Day 66; each item below is either an open backlog task in `DAILY_ITERATIONS.md` or a candidate to be added.

- **Systemd unit not committed to the repo.** Day 56, still blocked on VPS SSH access this environment doesn't have.
- **Signal-reversal exit (Day 93) piggybacks on the broad headline scan rather than re-querying per held position.** See the "Cost/latency tradeoff" note under "Signal-driven exit on a stale buy thesis" above — a deliberate tradeoff, not an oversight, but it means a reversal only gets caught if that cycle's scan happens to re-surface the same coin.

## How to change strategy

Tunable behavior lives in `.env`:

| Variable | Default | Effect |
|----------|---------|--------|
| `MAX_TRADE_AMOUNT` | `25.0` (code) / `40.0` (deployed) | Hard ceiling on CAD per trade before confidence scaling |
| `MIN_CONFIDENCE` | `0.80` | Filters news signals; pump signals can dip below this until you change them |
| `RUN_INTERVAL_MINUTES` | `15` | Cycle cadence |
| `DAILY_LOSS_LIMIT` | `50.0` (code) / `100.0` (deployed) | Daily session stop |
| `STOP_LOSS_PCT` | `0.10` | Per-position stop loss |
| `TAKE_PROFIT_PCT` | `0.25` | Per-position take profit |
| `DRY_RUN` | `true` | Master kill switch; `false` enables live orders |

Always set `DRY_RUN=true` and watch one full cycle in logs before changing any tunable on the live deployment.
