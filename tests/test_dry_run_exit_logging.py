"""Day 173: STRATEGY.md claimed "Exits log structured PnL even in dry-run
mode" (stage-3 "Holdings and exit checks"), but every call to `log_trade`
and `csv_log` (the structured `trades.jsonl`/`trades.csv` writers) in
`trader.py` lives inside an `if not cfg.dry_run:` branch — in dry-run mode,
an exit only ever produces a plain `logger.info`/`logger.warning` line
mentioning P&L, nothing written to either trade log. The claim was false
for every exit path: stale (max-age), trailing-stop, stop-loss,
take-profit, and signal-reversal.

This locks three things so the fix (and the gap) can't silently drift
again:

1. A direct behavioral check: a stop-loss exit fired with `DRY_RUN=true`
   calls neither `log_trade` nor `csv_log`.
2. A structural, AST-derived check over the *real* `trader.py` source:
   every call to `log_trade(` or `csv_log(` anywhere in the file is
   nested inside a branch guarded by `if not cfg.dry_run:` — covering all
   five exit paths (and the two buy/sell paths) at once, not just the one
   exercised behaviorally above. The guard-detector itself is proven to
   actually catch an unguarded call via a synthetic snippet, so this test
   can't pass vacuously.
3. STRATEGY.md no longer makes the false claim, and says what dry-run
   exits actually produce instead.
"""
from __future__ import annotations

import ast
from pathlib import Path

import trader

REPO_ROOT = Path(__file__).resolve().parent.parent
TRADER_PY = REPO_ROOT / "trader.py"
STRATEGY_MD = REPO_ROOT / "STRATEGY.md"


def _is_not_dry_run_test(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.UnaryOp)
        and isinstance(test.op, ast.Not)
        and isinstance(test.operand, ast.Attribute)
        and test.operand.attr == "dry_run"
    )


class _UnguardedStructuredLogCallFinder(ast.NodeVisitor):
    """Walks a module and records every `log_trade(`/`csv_log(` call that
    is not nested inside an `if not cfg.dry_run:` branch's body."""

    STRUCTURED_LOG_FUNCS = {"log_trade", "csv_log"}

    def __init__(self) -> None:
        self.dry_run_guard_depth = 0
        self.unguarded_calls: list[int] = []

    def visit_If(self, node: ast.If) -> None:
        if _is_not_dry_run_test(node.test):
            self.dry_run_guard_depth += 1
            for child in node.body:
                self.visit(child)
            self.dry_run_guard_depth -= 1
            for child in node.orelse:
                self.visit(child)
        else:
            self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in self.STRUCTURED_LOG_FUNCS:
            if self.dry_run_guard_depth == 0:
                self.unguarded_calls.append(node.lineno)
        self.generic_visit(node)


def _find_unguarded_structured_log_calls(source: str) -> list[int]:
    finder = _UnguardedStructuredLogCallFinder()
    finder.visit(ast.parse(source))
    return finder.unguarded_calls


def test_guard_detector_catches_an_unguarded_call():
    """Prove the AST walker above can actually fail, so the real-source
    test below isn't passing vacuously."""
    unguarded_snippet = """
if not cfg.dry_run:
    pass
else:
    log_trade(coin, "sell_stoploss", price, amount)
"""
    assert _find_unguarded_structured_log_calls(unguarded_snippet) != []

    guarded_snippet = """
if not cfg.dry_run:
    log_trade(coin, "sell_stoploss", price, amount)
"""
    assert _find_unguarded_structured_log_calls(guarded_snippet) == []


def test_every_structured_log_call_in_trader_py_is_dry_run_guarded():
    unguarded = _find_unguarded_structured_log_calls(TRADER_PY.read_text())
    assert not unguarded, (
        f"trader.py calls log_trade()/csv_log() outside an 'if not "
        f"cfg.dry_run:' branch at line(s) {unguarded} -- either a real "
        "behavior change (structured trade logging now happens in "
        "dry-run mode, which STRATEGY.md must then document accurately) "
        "or a regression that should be reverted."
    )


def test_strategy_md_does_not_claim_structured_logging_in_dry_run():
    text = STRATEGY_MD.read_text()
    assert "log structured PnL even in dry-run mode" not in text, (
        "STRATEGY.md still claims exits log structured PnL in dry-run "
        "mode, but trader.py only ever calls log_trade()/csv_log() "
        "inside 'if not cfg.dry_run:' branches."
    )
    assert "DRY_RUN=false" in text and "log_trade" in text, (
        "STRATEGY.md's exit-checks stage should describe what dry-run "
        "mode actually produces (a plain log line, not a structured "
        "trades.jsonl/trades.csv entry)."
    )


def test_dry_run_stop_loss_exit_does_not_call_structured_loggers(mocker, monkeypatch, tmp_path):
    from datetime import datetime, timezone

    monkeypatch.setenv("DRY_RUN", "true")
    monkeypatch.chdir(tmp_path)
    import config, importlib
    importlib.reload(config)
    mocker.patch("trader.cfg", config.Config.from_env())
    mocker.patch("trader.get_price", return_value=0.03)  # -40% off entry -> stop-loss
    mocker.patch("trader.place_order", return_value={"txid": "x"})
    log_trade_mock = mocker.patch("trader.log_trade")
    csv_log_mock = mocker.patch("trader.csv_log")
    mocker.patch("trader.remove_position")
    mocker.patch("trader.notify_trade")
    mocker.patch("trader.mark_traded")
    mocker.patch("trader.get_position", return_value={
        "entry_price": 0.05, "amount_cad": 10.0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    trader.check_exit_conditions(mocker.Mock(), {"DOGE": 200.0})

    trader.place_order.assert_not_called()
    log_trade_mock.assert_not_called()
    csv_log_mock.assert_not_called()
    assert not (tmp_path / "trades.csv").exists()
    assert not (tmp_path / "trades.jsonl").exists()
