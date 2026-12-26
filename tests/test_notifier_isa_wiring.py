"""Day 189: `notifier.py` had no ISA-level tracking at all, despite every
other long-lived module in the Day 151/155/176/178-183 backlog having
closed this same gap for itself already. It is also the one module that
most of that backlog's own wiring tests (ISC-54/ISC-58/ISC-59, plus every
`check_exit_conditions`/`run_trading_cycle` test in
`tests/test_trader_coverage_gaps.py` and its siblings) silently route
around via `mocker.patch("trader.notify_trade")` rather than exercise.

`notifier.py`'s own module docstring makes one specific, checkable claim:
"Fail-soft: if the token is unset or the request fails, the bot continues
normally -- a notification outage must never halt trading." `tests/test_
notifier.py`'s 23 existing tests prove this at the unit level, calling
`notify_trade`/`notify_shutdown`/`notify_heartbeat_stale`/`notify_
reconciliation_mismatch` directly. But every test anywhere that exercises
`trader.py`'s own eight real call sites patches `trader.notify_trade` out
entirely (`grep -rl 'mocker.patch("trader.notify_trade")' tests/` returns
eleven files) -- so the claim has never been proven true through the real
code path it exists to protect: a live (non-dry-run) stop-loss sell inside
`check_exit_conditions`, where `notify_trade(...)` sits *between*
`remove_position(coin)` and `mark_traded(coin)` in the same `if result:`
block, with no try/except of its own at the call site. If a Telegram
outage ever raised past `notify_trade`'s internal handling, `mark_traded`
and the loss counter would silently never run, even though the sell itself
already went through -- exactly the kind of fail-soft promise unit tests
on the notifier in isolation cannot catch.

This closes that gap: a real, unmocked `trader.check_exit_conditions` stop
-loss sell, with `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` set so the real
notifier code path is reached, and `notifier.requests.post` forced to fail
two different ways (a raised exception simulating a network outage, and a
non-ok HTTP response simulating a Telegram-side error) -- asserting the
sell completes, `mark_traded` still fires, and the loss counter still
increments either way, matching the docstring's claim rather than
restating it.
"""
from __future__ import annotations

import importlib
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import config
import notifier
import trader

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"
NOTIFIER_SRC = REPO_ROOT / "notifier.py"


def _iso(hours_ago: float = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()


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
def live_stoploss_setup(monkeypatch, mocker, tmp_path):
    """Mirrors `test_trader_coverage_gaps.py`'s `exit_setup`, but
    deliberately does NOT patch `trader.notify_trade` -- the whole point
    here is to run the real notifier code, not skip it."""
    monkeypatch.setenv("DRY_RUN", "false")
    monkeypatch.setenv("STOP_LOSS_PCT", "0.10")
    monkeypatch.setenv("TAKE_PROFIT_PCT", "0.25")
    monkeypatch.setenv("MAX_POSITION_AGE_HOURS", "999")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    monkeypatch.chdir(tmp_path)

    importlib.reload(config)
    mocker.patch("trader.cfg", config.Config.from_env())

    mocker.patch("trader.place_order", return_value={"txid": "x"})
    mocker.patch("trader.log_trade")
    mocker.patch("trader.csv_log")
    mocker.patch("trader.remove_position")
    mocker.patch("trader.mark_traded")
    mocker.patch("trader.get_price", return_value=0.04)  # -20% off entry -> stop-loss
    mocker.patch("trader.get_position", return_value={
        "entry_price": 0.05, "amount_cad": 10.0, "timestamp": _iso(1),
    })
    client = mocker.Mock()
    return mocker, client


def test_network_outage_during_live_stoploss_still_marks_traded_and_counts_loss(
    live_stoploss_setup, caplog,
):
    mocker, client = live_stoploss_setup
    post = mocker.patch("notifier.requests.post", side_effect=ConnectionError("no route to host"))

    with caplog.at_level(logging.WARNING, logger="notifier"):
        trader.check_exit_conditions(client, {"DOGE": 200.0})

    post.assert_called_once()  # the real notifier code path was actually reached
    trader.mark_traded.assert_called_once_with("DOGE")
    assert trader._losses == 1
    assert "non-fatal" in caplog.text.lower()


def test_bad_telegram_response_during_live_stoploss_still_marks_traded_and_counts_loss(
    live_stoploss_setup, caplog,
):
    mocker, client = live_stoploss_setup
    bad_response = mocker.Mock(ok=False, status_code=500, text="Internal Server Error")
    post = mocker.patch("notifier.requests.post", return_value=bad_response)

    with caplog.at_level(logging.WARNING, logger="notifier"):
        trader.check_exit_conditions(client, {"DOGE": 200.0})

    post.assert_called_once()
    trader.mark_traded.assert_called_once_with("DOGE")
    assert trader._losses == 1
    assert "telegram alert failed" in caplog.text.lower()


def test_notifier_module_docstring_claim_text_unchanged():
    """Locks the specific sentence this test file exists to verify, so a
    future edit to that wording gets noticed rather than silently drifting
    out of sync with what the tests above actually prove."""
    text = NOTIFIER_SRC.read_text()
    assert (
        "Fail-soft: if the token is unset or the request fails, the bot continues\n"
        "normally" in text
    )


def test_isa_isc60_claim_matches_reality():
    isa_text = ISA.read_text()
    isc60_row = re.search(r"^- ISC-60: .*$", isa_text, re.MULTILINE)
    assert isc60_row, "Expected an ISC-60 row in ISA.md's Verification section"
    assert "notifier" in isc60_row.group(0), (
        "ISA.md's ISC-60 row should name notifier.py as the module it describes"
    )
