"""Open-position state and trade logging.

`positions.json` tracks currently-held buys (entry price, amount, timestamp)
so the bot can recover state across restarts and check stop-loss/take-profit
against the recorded entry. `log_trade` (Day 20) appends every executed
trade to both `trades.csv` (legacy) and `trades.jsonl` (structured, one JSON
object per line, queryable with jq).
"""
from __future__ import annotations

import json
import os
import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

POSITIONS_FILE = "positions.json"


def _timestamp() -> str:
    """Naive UTC ISO timestamp, matching the prior (now-deprecated) naive-UTC
    `datetime` constructor's output exactly so trader.py's
    `fromisoformat(...).replace(tzinfo=...)` and archive_trades.py's
    `_parse_timestamp` keep parsing it the same way."""
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


def load_positions() -> dict:
    """Load tracked buy positions from disk."""
    if not os.path.exists(POSITIONS_FILE):
        return {}
    try:
        with open(POSITIONS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def save_positions(positions: dict) -> None:
    try:
        with open(POSITIONS_FILE, "w") as f:
            json.dump(positions, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to save positions: {e}")


def record_buy(coin: str, price: float, amount_cad: float) -> None:
    """Record a new buy position."""
    positions = load_positions()
    positions[coin] = {
        "entry_price": price,
        "amount_cad": amount_cad,
        "timestamp": _timestamp(),
    }
    save_positions(positions)
    logger.info(f"Position recorded: {coin} @ ${price:.8f} (${amount_cad:.2f} CAD)")


def remove_position(coin: str) -> None:
    """Remove a position after selling."""
    positions = load_positions()
    positions.pop(coin, None)
    save_positions(positions)


def update_peak_price(coin: str, peak_price: float) -> None:
    """Persist the highest price observed since entry (Day 69 trailing stop).

    Only written when `TRAILING_STOP_PCT` is set — positions opened while
    the feature is disabled simply have no `peak_price` key, and callers
    fall back to `entry_price` in that case. No-op if the position no
    longer exists (e.g. sold on a concurrent-ish path).
    """
    positions = load_positions()
    if coin in positions:
        positions[coin]["peak_price"] = peak_price
        save_positions(positions)


def get_position(coin: str) -> dict | None:
    return load_positions().get(coin)


TRADES_CSV = "trades.csv"
TRADES_JSONL = "trades.jsonl"


def log_trade(
    coin: str,
    action: str,
    price: float,
    amount_cad: float,
    pnl: Optional[float] = None,
    *,
    pair: Optional[str] = None,
    order_id: Optional[str] = None,
) -> None:
    """Append a trade event to both `trades.csv` (legacy) and `trades.jsonl` (Day 20 structured).

    `action` is decomposed into `side` (`buy`/`sell`) and `signal_source`
    (`newlisting`, `signal`, `stoploss`, `takeprofit`) so the JSONL is queryable
    by either axis. `pair` and `order_id` are optional kwargs — callers that
    have them should pass them through; trader.py's existing call sites pass
    `None` and downstream JSONL queries will see `null`.
    """
    timestamp = _timestamp()

    # Legacy CSV — keep writing so existing tooling (daily_pnl.py once Day 23
    # lands, etc.) doesn't break.
    try:
        write_header = not os.path.exists(TRADES_CSV)
        with open(TRADES_CSV, "a") as f:
            if write_header:
                f.write("timestamp,coin,action,price,amount_cad,pnl_cad\n")
            pnl_str = f"{pnl:.2f}" if pnl is not None else ""
            f.write(
                f"{timestamp},"
                f"{coin},{action},{price:.8f},"
                f"{amount_cad:.2f},{pnl_str}\n"
            )
    except Exception as e:
        logger.error(f"Failed to log trade CSV: {e}")

    # Day 20 structured JSONL — one JSON object per line, queryable with jq.
    try:
        if "_" in action:
            side, signal_source = action.split("_", 1)
        else:
            side, signal_source = action, "unknown"
        volume = round(amount_cad / price, 8) if price > 0 else 0.0
        event = {
            "timestamp": timestamp,
            "coin": coin,
            "pair": pair,
            "side": side,
            "signal_source": signal_source,
            "volume": volume,
            "price": price,
            "amount_cad": amount_cad,
            "pnl_cad": pnl,
            "order_id": order_id,
        }
        with open(TRADES_JSONL, "a") as f:
            f.write(json.dumps(event) + "\n")
    except Exception as e:
        logger.error(f"Failed to log trade JSONL: {e}")
