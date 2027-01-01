"""Day 195: STRATEGY.md's "Gate checks" section claimed the non-halting
`BALANCE_ALERT_THRESHOLD` check "sits between the floor and the reserve
guard." The real order in `trader.run_trading_cycle` has it earlier: right
after the max-trades-per-day cap and *before* the balance floor, which
itself comes before the reserve guard. A doc describing gate order wrong
is exactly the kind of "which halting/non-halting check runs when" drift
Day 193's `OPS_RUNBOOK.md` triage-gate fix and Day 186's `STRATEGY.md`
cycle-gate fix both caught in sibling docs.

Derives the real order directly from `trader.py`'s source (each check's
own distinctive substring), so a future reordering of these checks fails
this test instead of leaving the doc's claim silently wrong again.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRADER_SRC = (REPO_ROOT / "trader.py").read_text()
STRATEGY_MD = (REPO_ROOT / "STRATEGY.md").read_text()


def _index_of(substring: str) -> int:
    idx = TRADER_SRC.index(substring)  # raises ValueError (test failure) if missing
    return idx


def test_balance_alert_check_runs_before_balance_floor():
    """The real source order: max-trades-per-day -> balance alert -> floor -> reserve."""
    trades_cap_idx = _index_of("_trades_today >= cfg.max_trades_per_day")
    alert_idx = _index_of("cfg.balance_alert_threshold and balance < cfg.balance_alert_threshold")
    floor_idx = _index_of("if balance < 5:")
    reserve_idx = _index_of("balance - cfg.min_balance_reserve")

    assert trades_cap_idx < alert_idx < floor_idx < reserve_idx, (
        "Gate-check order in trader.py changed — STRATEGY.md's description "
        "of where the non-halting balance-alert check sits needs a matching update"
    )


def test_strategy_no_longer_claims_alert_sits_between_floor_and_reserve():
    """The Day 195 regression: this exact stale claim must not reappear.

    Checks the precise old phrasing ("sits between the floor and the
    reserve guard") rather than the substring "between the floor and the
    reserve guard" alone, since the fixed text's own clarifying aside
    ("not between the floor and the reserve guard") legitimately contains
    that shorter substring.
    """
    assert "sits between the floor and the reserve guard" not in STRATEGY_MD, (
        "STRATEGY.md claims the balance-alert check sits between the floor "
        "and the reserve guard — it actually runs earlier, between the "
        "max-trades-per-day cap and the floor (trader.py:341 vs. :346)"
    )


def test_strategy_describes_real_alert_position():
    assert "max-trades-per-day cap and before the balance floor" in STRATEGY_MD, (
        "STRATEGY.md should describe the balance-alert check as running "
        "right after the max-trades-per-day cap and before the balance "
        "floor, matching trader.py's real check order"
    )
