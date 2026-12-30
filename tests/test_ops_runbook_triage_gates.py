"""Day 193: OPS_RUNBOOK.md's "Symptom: no trades for hours" triage must name
every early-halt gate `trader.run_trading_cycle` actually has.

Mirrors the exact gap Day 186 found and fixed in STRATEGY.md's "Gate checks"
stage, one doc over: the triage section whose whole job is "why aren't
trades happening" only ever checked two of the function's seven real
pre-signal `if ...: return` gates (the daily loss limit and the
balance-under-$5 floor). The other five — the kill switch, the opt-in
profit-target halt, the drawdown circuit breaker, the max-trades-per-day
cap, and the balance-reserve guard — were never in the triage list at all,
even though the kill switch is checked *before* anything else in the
function, including the "Starting trading cycle" log line step 2 of the
old triage list greps for — so a killed bot looked, under the old triage
steps, indistinguishable from "cycles aren't running."

Locks two things so the gap (and its fix) can't silently drift again:

1. The real gate *count*, derived from `trader.py`'s own AST rather than
   hardcoded (reusing Day 186's `test_strategy_cycle_gates.py` approach),
   must match the number of gates this test knows about.
2. Each known gate's real log-message substring must still appear both in
   `trader.py` and inside OPS_RUNBOOK.md's "Symptom: no trades for hours"
   triage block.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRADER_PY = REPO_ROOT / "trader.py"
OPS_RUNBOOK_MD = REPO_ROOT / "OPS_RUNBOOK.md"

# (real log-message substring in trader.py, same substring the triage
# block's grep must use), one pair per real pre-signal `if ...: return`
# gate, in the order they run.
GATES = [
    ("KILL switch active", "KILL switch active"),
    ("Daily loss limit hit", "Daily loss limit"),
    ("PROFIT TARGET reached", "PROFIT TARGET reached"),
    ("Drawdown circuit breaker triggered", "Drawdown circuit breaker triggered"),
    ("Daily trade cap reached", "Daily trade cap reached"),
    ("Insufficient balance", "Insufficient balance"),
    ("Available balance", "Available balance"),
]


def _triage_section_text() -> str:
    text = OPS_RUNBOOK_MD.read_text()
    start = text.index('### Symptom: no trades for hours')
    end = text.index("### Symptom: bot is in failed state", start)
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
    triage_section = _triage_section_text()
    missing = []
    for code_substring, doc_substring in GATES:
        if code_substring not in trader_src:
            missing.append(f"trader.py no longer contains {code_substring!r}")
        if doc_substring not in triage_section:
            missing.append(
                "OPS_RUNBOOK.md's 'Symptom: no trades for hours' triage no "
                f"longer contains {doc_substring!r}"
            )
    assert not missing, "\n".join(missing)


def test_gate_count_matches_the_real_pre_signal_checks():
    real_count = _count_pre_signal_return_gates()
    assert real_count == len(GATES), (
        f"trader.py's run_trading_cycle has {real_count} top-level "
        f"'if ...: return' gates before it reaches get_tradable_coins, but "
        f"this test (and OPS_RUNBOOK.md's triage list) only account for "
        f"{len(GATES)} -- a gate was added or removed without updating both."
    )
