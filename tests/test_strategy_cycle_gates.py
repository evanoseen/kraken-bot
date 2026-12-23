"""Day 186: STRATEGY.md's "Gate checks" stage must list every early-halt
check `trader.run_trading_cycle` actually has.

STRATEGY.md's "The trading cycle" section — the doc's own stage-by-stage
walk through `run_trading_cycle`, which says "the order is fixed and
matters" — only ever documented two of the function's real pre-signal halt
conditions: the daily loss limit and the balance-under-$5 floor. Reading
the function top to bottom turned up five more `if ...: return` gates that
were never mentioned in this section at all: the kill switch
(`kill_switch_active()`, checked before anything else, including the
"Cancel open orders" stage the mermaid diagram starts at), the opt-in
profit-target halt, the drawdown circuit breaker, the max-trades-per-day
cap, and the balance-reserve guard — a reader trying to understand why a
cycle did nothing was missing most of the real answer, even though three
of these five (kill switch, drawdown, balance reserve) were already
individually documented in other live docs (SECURITY.md, README.md,
ISA.md) and simply never made it into the one doc whose job is to describe
the cycle itself.

This locks two things so the gap (and its fix) can't silently drift again:

1. The *count* of top-level `if ...: return` gates that run in
   `run_trading_cycle` before it ever reaches `get_tradable_coins` (i.e.
   before holdings/signals are touched), derived from `trader.py`'s own
   AST rather than hardcoded, must match the number of gates this test
   knows about below. If a future day adds or removes one of these early
   gates without updating both this file and STRATEGY.md, the count
   mismatches and the test names the drift directly instead of passing
   vacuously.
2. Each known gate's real source substring must still be present in
   `trader.py`, and a plain-English description of it must still be
   present in STRATEGY.md's "The trading cycle" section — so a rename on
   either side fails loudly instead of the doc quietly going stale the way
   it already had.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRADER_PY = REPO_ROOT / "trader.py"
STRATEGY_MD = REPO_ROOT / "STRATEGY.md"

# (real source substring of the gate's condition in trader.py, plain-English
# phrase that must appear in STRATEGY.md's "The trading cycle" section),
# one pair per real pre-signal `if ...: return` gate, in the order they run.
GATES = [
    ("kill_switch_active()", "kill switch"),
    ("daily_loss >= cfg.daily_loss_limit", "Daily loss limit"),
    ("cfg.profit_target and session_profit >= cfg.profit_target", "Profit target"),
    ("drawdown >= cfg.max_drawdown_pct", "Drawdown circuit breaker"),
    ("_trades_today >= cfg.max_trades_per_day", "Max trades per day"),
    ("if balance < 5:", "Balance floor"),
    ("available < 5", "Balance reserve guard"),
]


def _cycle_section_text() -> str:
    text = STRATEGY_MD.read_text()
    start = text.index("## The trading cycle")
    end = text.index("\n---", start)
    return text[start:end]


def _count_pre_signal_return_gates() -> int:
    tree = ast.parse(TRADER_PY.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_trading_cycle":
            count = 0
            for stmt in node.body:
                if "get_tradable_coins" in ast.dump(stmt):
                    break
                if (
                    isinstance(stmt, ast.If)
                    and stmt.body
                    and isinstance(stmt.body[-1], ast.Return)
                ):
                    count += 1
            return count
    raise AssertionError("could not find 'def run_trading_cycle' in trader.py")


def test_every_known_gate_still_exists_in_both_files():
    trader_src = TRADER_PY.read_text()
    cycle_section = _cycle_section_text()
    missing = []
    for code_substring, doc_phrase in GATES:
        if code_substring not in trader_src:
            missing.append(f"trader.py no longer contains {code_substring!r}")
        if doc_phrase not in cycle_section:
            missing.append(
                f"STRATEGY.md's 'The trading cycle' section no longer "
                f"contains {doc_phrase!r}"
            )
    assert not missing, "\n".join(missing)


def test_gate_count_matches_the_real_pre_signal_checks():
    real_count = _count_pre_signal_return_gates()
    assert real_count == len(GATES), (
        f"trader.py's run_trading_cycle has {real_count} top-level "
        f"'if ...: return' gates before it reaches get_tradable_coins, but "
        f"this test (and STRATEGY.md's 'Gate checks' stage) only account "
        f"for {len(GATES)} -- a gate was added or removed without updating "
        "both."
    )
