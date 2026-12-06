"""Day 169: lock the repo's own source files against `datetime.utcnow()` /
`datetime.utcfromtimestamp()`, the deprecated-since-3.12 naive-UTC
constructors Python warns on at every call.

Nothing in the standard survey's `pytest -q --cov=...` run ever printed
these warnings loudly enough to notice day to day — they only show up in
pytest's end-of-run "warnings summary", a section none of the prior 168
days' lenses (all aimed at the five live docs) ever read. `positions.py`'s
`record_buy` and `log_trade` were both still calling `datetime.utcnow()`
directly, firing a `DeprecationWarning` on literally every recorded trade
and tracked position; fixed by routing both through a new `_timestamp()`
helper that calls the non-deprecated `datetime.now(timezone.utc)` and then
strips the tzinfo back off, so the stored string is byte-for-byte the same
naive-UTC ISO format `trader.py`'s `fromisoformat(...).replace(tzinfo=...)`
and `scripts/archive_trades.py`'s `_parse_timestamp` already expect — this
is a deprecation fix, not a timestamp-format change.

This test derives the "no deprecated calls" claim directly from each
source file's text (not from capturing warnings at import time, which
would only prove today's fix and say nothing about a future regression)
so a future `datetime.utcnow()`/`datetime.utcfromtimestamp()` call added
anywhere in the bot's own source fails here immediately instead of
silently reappearing in the warnings summary where nobody's looking.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Every first-party module this bot ships, excluding tests/ and any venv.
# Mirrors the module list `mypy --ignore-missing-imports *.py scripts/*.py`
# (and the standard survey's own coverage run) checks.
SOURCE_FILES = sorted(REPO_ROOT.glob("*.py")) + sorted(
    (REPO_ROOT / "scripts").glob("*.py")
)

_DEPRECATED_CALL = re.compile(r"\butcnow\s*\(|\butcfromtimestamp\s*\(")


def test_no_source_file_calls_deprecated_utcnow_apis():
    offenders = {}
    for path in SOURCE_FILES:
        text = path.read_text()
        hits = _DEPRECATED_CALL.findall(text)
        if hits:
            offenders[str(path.relative_to(REPO_ROOT))] = hits
    assert not offenders, (
        f"deprecated datetime.utcnow()/utcfromtimestamp() call(s) found: {offenders} "
        "— use datetime.now(timezone.utc) instead"
    )


def test_positions_timestamp_is_naive_utc_like_the_old_utcnow_call():
    """Behavior-preservation check: the new helper must still produce a
    naive (no tzinfo/offset suffix) ISO string, the exact shape
    `trader.py` and `scripts/archive_trades.py` already parse."""
    import positions

    stamp = positions._timestamp()
    from datetime import datetime

    parsed = datetime.fromisoformat(stamp)
    assert parsed.tzinfo is None


def test_record_buy_and_log_trade_raise_no_deprecation_warning(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import positions

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        positions.record_buy("DOGE", 0.08, 12.50)
        positions.log_trade("DOGE", "sell_signal", 0.09, 12.50, pnl=1.0)
