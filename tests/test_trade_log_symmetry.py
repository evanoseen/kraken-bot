"""Day 176: `trader.py` logs every real trade twice — once to `trades.jsonl`
via `log_trade()`, once to `trades.csv` via `csv_log()` (Day 42's addition).
Every call site paired the two except one: the new-listing buy path
(`action="buy_newlisting"`) called `log_trade()` but never `csv_log()`,
so a bot buying into a fresh Kraken listing — the strategy's highest-
confidence, highest-budget signal (STRATEGY.md stage 4, 30% of balance) —
never left a trace in `trades.csv`, contradicting README's "Every trade
appended to both `trades.csv` and `trades.jsonl`" and STRATEGY.md's
"Trade history is appended to `trades.csv` and `trades.jsonl`." claims.
Found while reading ISA.md for Day 176 and noticing `trade_logger.py`
(Day 42) had no ISA-level tracking at all, unlike `positions.log_trade`'s
Day 20 (see ISC-16).

This locks the fix structurally rather than one call site at a time: the
set of trade actions ever passed to `log_trade(` must equal the set ever
passed to `csv_log(` anywhere in `trader.py`, so a future call site that
logs to one and forgets the other fails immediately instead of silently
shipping an incomplete `trades.csv`.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRADER_PY = REPO_ROOT / "trader.py"

STRUCTURED_LOG_FUNCS = {"log_trade", "csv_log"}


def _actions_by_func(source: str) -> dict[str, set[str]]:
    """Map each structured-log function name to the set of string-literal
    action values (its second positional argument) passed to it anywhere
    in `source`."""
    actions: dict[str, set[str]] = {name: set() for name in STRUCTURED_LOG_FUNCS}
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in STRUCTURED_LOG_FUNCS
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
        ):
            actions[node.func.id].add(node.args[1].value)
    return actions


def test_detector_catches_an_asymmetric_action():
    """Prove the AST walker above can actually fail, so the real-source
    test below isn't passing vacuously."""
    asymmetric_snippet = """
log_trade(coin, "buy_newlisting", price, amount)
log_trade(coin, "sell_stoploss", price, amount, pnl)
csv_log(coin, "sell_stoploss", amount, price, pnl=pnl)
"""
    actions = _actions_by_func(asymmetric_snippet)
    assert actions["log_trade"] != actions["csv_log"]
    assert "buy_newlisting" in actions["log_trade"] - actions["csv_log"]

    symmetric_snippet = """
log_trade(coin, "buy_newlisting", price, amount)
csv_log(coin, "buy_newlisting", amount, price)
"""
    symmetric_actions = _actions_by_func(symmetric_snippet)
    assert symmetric_actions["log_trade"] == symmetric_actions["csv_log"]


def test_every_log_trade_action_in_trader_py_also_reaches_csv_log():
    actions = _actions_by_func(TRADER_PY.read_text())
    jsonl_only = actions["log_trade"] - actions["csv_log"]
    csv_only = actions["csv_log"] - actions["log_trade"]
    assert not jsonl_only, (
        f"trader.py logs action(s) {jsonl_only} to trades.jsonl (log_trade) "
        "but never to trades.csv (csv_log) -- trades.csv would be missing "
        "this trade type entirely, contradicting README.md's and "
        "STRATEGY.md's 'appended to both trades.csv and trades.jsonl' claim."
    )
    assert not csv_only, (
        f"trader.py logs action(s) {csv_only} to trades.csv (csv_log) but "
        "never to trades.jsonl (log_trade) -- the same asymmetry in the "
        "other direction."
    )
    # Sanity: the detector actually found real actions on the real file,
    # not an empty set from a parsing mismatch.
    assert actions["log_trade"] and actions["csv_log"]
