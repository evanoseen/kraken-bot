"""Day 181: `cycle_timer.py` had no ISA-level tracking at all -- the last of
the three modules Day 176/178/179/180's closing notes left queued
(`cycle_timer.py`, `scripts/archive_trades.py`, `scripts/next_day.py`),
picked here as the smallest/simplest per Day 180's own suggestion.

`cycle_timer.py`'s own module docstring makes a specific, checkable claim:
"Applied to run_trading_cycle() so every log shows how long the cycle
took." `tests/test_cycle_timer.py`'s eight tests prove the `@timed`
decorator correct in isolation (wraps an arbitrary function, preserves
return value/args/name, logs on both the success and exception paths) --
but none of them, nor any other test in the suite, ever runs the real
`trader.run_trading_cycle()` and checks that `cycle_timer`'s own logger
actually fires, the same "unit-tested in isolation, never proven wired to
the thing the docstring names" shape Day 178 (`news_fetcher.py`), Day 179
(`signals.py`), and Day 180 (`check_heartbeat.py`) each found and closed
for their own module's doc claim.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pytest

import trader

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"
TRADER = REPO_ROOT / "trader.py"


def test_timed_decorator_applied_to_run_trading_cycle_exactly_once():
    """Structural lock: `@timed` must sit directly above `run_trading_cycle`'s
    own `def`, not just appear somewhere in the file, and there must be
    exactly one such pairing so a future refactor can't silently drop it or
    apply it to a second function instead."""
    source = TRADER.read_text()
    assert re.search(r"@timed\ndef run_trading_cycle\(", source), (
        "Expected `@timed` immediately above `def run_trading_cycle(` in trader.py"
    )
    assert len(re.findall(r"@timed\n", source)) == 1


@pytest.fixture(autouse=True)
def reset_globals():
    trader._starting_balance = None
    trader._peak_balance = None
    trader._trades_today = 0
    trader._wins = 0
    trader._losses = 0
    trader._balance_alert_sent = False
    yield
    trader._starting_balance = None
    trader._peak_balance = None
    trader._trades_today = 0
    trader._wins = 0
    trader._losses = 0
    trader._balance_alert_sent = False


@pytest.fixture()
def cycle_setup(mocker, monkeypatch, tmp_path):
    monkeypatch.setenv("DRY_RUN", "true")
    monkeypatch.setenv("DAILY_LOSS_LIMIT", "9999")
    monkeypatch.setenv("MAX_DRAWDOWN_PCT", "0.99")
    monkeypatch.setenv("MAX_TRADES_PER_DAY", "100")
    monkeypatch.setenv("MIN_BALANCE_RESERVE", "0")
    monkeypatch.setenv("MIN_TRADE_AMOUNT", "1.0")
    monkeypatch.setenv("MAX_TRADE_AMOUNT", "25.0")
    monkeypatch.setenv("MIN_CONFIDENCE", "0.80")
    monkeypatch.delenv("BALANCE_ALERT_THRESHOLD", raising=False)
    monkeypatch.delenv("PROFIT_TARGET", raising=False)
    monkeypatch.chdir(tmp_path)

    import config
    import importlib
    importlib.reload(config)
    mocker.patch("trader.cfg", config.Config.from_env())

    mocker.patch("trader.kill_switch_active", return_value=False)
    mock_client = mocker.patch("trader.get_client").return_value
    mock_client.query_private.return_value = {"result": {"open": {}}}
    mocker.patch("trader.get_balance", return_value=1000.0)
    mocker.patch("trader.get_holdings", return_value={})
    mocker.patch("trader.get_tradable_coins", return_value=["DOGE", "SHIB"])
    mocker.patch("trader.check_new_listings", return_value=[])
    mocker.patch("trader.find_pumping_coins", return_value=[])
    mocker.patch("trader.fetch_top_headlines", return_value=[
        {"title": "test headline (cycle timer wiring)", "url": "http://test/cycle-timer"},
    ])
    mocker.patch("trader.format_headlines_for_prompt", return_value="")
    mocker.patch("trader.analyze_news_for_trades", return_value=[])
    mocker.patch("trader.get_price", return_value=0.10)
    mocker.patch("trader.place_order", return_value={"txid": "x"})
    mocker.patch("trader.log_trade")
    mocker.patch("trader.record_buy")
    mocker.patch("trader.remove_position")
    mocker.patch("trader.get_position", return_value=None)
    mocker.patch("trader.notify_trade")
    mocker.patch("trader.mark_traded")
    mocker.patch("trader.coin_increment")
    return mocker, mock_client


def test_real_run_trading_cycle_logs_cycle_duration(cycle_setup, caplog):
    """The real wiring check `tests/test_cycle_timer.py` never performs: run
    the actual, unmocked `trader.run_trading_cycle()` -- only its I/O is
    mocked, `cycle_timer.timed` itself is untouched -- and confirm
    `cycle_timer`'s own logger fires the exact line the module's docstring
    promises, proving the decorator really is wired to this entry point and
    not just correct as an isolated unit."""
    with caplog.at_level(logging.INFO, logger="cycle_timer"):
        trader.run_trading_cycle()

    cycle_timer_records = [r for r in caplog.records if r.name == "cycle_timer"]
    assert len(cycle_timer_records) == 1
    assert "cycle duration" in cycle_timer_records[0].getMessage().lower()


def test_real_run_trading_cycle_logs_cycle_duration_even_on_exception(cycle_setup, caplog):
    """Mirrors `test_elapsed_logged_on_exception` in `tests/test_cycle_timer.py`,
    but through the real entry point: a cycle that blows up partway through
    must still log its duration (the decorator's own `finally` block), the
    exact property that makes the metric trustworthy even for the cycles
    most worth timing -- the ones that failed."""
    mocker, _ = cycle_setup
    mocker.patch("trader.get_balance", side_effect=RuntimeError("boom"))
    mocker.patch("retry.time.sleep")  # get_balance goes through with_retry; skip its real backoff delays

    with caplog.at_level(logging.INFO, logger="cycle_timer"):
        with pytest.raises(RuntimeError, match="boom"):
            trader.run_trading_cycle()

    cycle_timer_records = [r for r in caplog.records if r.name == "cycle_timer"]
    assert len(cycle_timer_records) == 1
    assert "cycle duration" in cycle_timer_records[0].getMessage().lower()


def test_isa_isc55_claim_matches_reality():
    isa_text = ISA.read_text()
    isc55_row = re.search(r"^- ISC-55: .*$", isa_text, re.MULTILINE)
    assert isc55_row, "Expected an ISC-55 row in ISA.md's Verification section"
    assert "cycle_timer" in isc55_row.group(0), (
        "ISA.md's ISC-55 row should name cycle_timer.py as the module it describes"
    )
