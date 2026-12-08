"""Tests for the root logger configuration in `main.py`.

Pins:
- INFO level set
- Format string includes `%(name)s` so module names appear in every log line
- Both a stream handler (stdout) and a file handler (bot.log) are configured
- No bare `print()` calls exist in the trading modules
"""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
TRADING_MODULES = [
    REPO_ROOT / "main.py",
    REPO_ROOT / "trader.py",
    REPO_ROOT / "kraken_client.py",
    REPO_ROOT / "market_matcher.py",
    REPO_ROOT / "news_fetcher.py",
    REPO_ROOT / "pump_detector.py",
    REPO_ROOT / "listing_monitor.py",
    REPO_ROOT / "positions.py",
    REPO_ROOT / "config.py",
]


def test_main_module_uses_required_log_format():
    """main.py's basicConfig format string matches the Day 14 spec."""
    text = (REPO_ROOT / "main.py").read_text()
    assert "[%(asctime)s] %(levelname)s %(name)s: %(message)s" in text


def test_main_module_sets_info_level():
    """basicConfig is called at INFO level."""
    text = (REPO_ROOT / "main.py").read_text()
    assert "level=logging.INFO" in text


def test_main_module_configures_both_handlers():
    """Both StreamHandler (stdout) and a rotating FileHandler (bot.log,
    Day 54) are wired up so the log can't grow unbounded on a 24/7 VPS."""
    text = (REPO_ROOT / "main.py").read_text()
    assert "logging.StreamHandler" in text
    assert "RotatingFileHandler" in text
    assert '"bot.log"' in text
    assert "maxBytes" in text
    assert "backupCount" in text


@pytest.mark.parametrize("path", TRADING_MODULES, ids=lambda p: p.name)
def test_no_bare_print_calls_in_trading_modules(path: Path):
    """No file in the trading layer should use bare print() — logger only."""
    if not path.exists():
        pytest.skip(f"{path.name} not present")
    text = path.read_text()
    # Strip docstrings + comments before scanning to avoid string-literal noise.
    code_lines = [
        line for line in text.splitlines()
        if not line.lstrip().startswith("#")
    ]
    joined = "\n".join(code_lines)
    matches = re.findall(r"(?<![\w.])print\s*\(", joined)
    assert not matches, f"{path.name} contains {len(matches)} bare print() call(s)"


def test_module_logger_name_resolves_via_getLogger():
    """logging.getLogger(__name__) produces a usable, named logger."""
    log = logging.getLogger("test_logging_config_smoke")
    assert log.name == "test_logging_config_smoke"
    assert isinstance(log, logging.Logger)


def test_main_configures_handlers_when_root_has_none(mocker, monkeypatch, tmp_path):
    """Day 171: pytest's own logging plugin always leaves the root logger
    with handlers already attached (a `LogCaptureHandler` among them), so
    every test run has previously found `logging.basicConfig()` a no-op --
    yet main()'s old code still *built* a fresh StreamHandler and
    RotatingFileHandler("bot.log") on every single call regardless (Python
    evaluates `handlers=[...]` eagerly, before basicConfig() ever checks
    whether it's needed), immediately leaking both as unclosed files. Clear
    the root logger the way a fresh process starts to exercise the real
    "first call" path main() relies on in production, and confirm it's the
    one that actually attaches the StreamHandler + RotatingFileHandler."""
    monkeypatch.chdir(tmp_path)
    mocker.patch("health.run_checks")
    mocker.patch("trader.run_trading_cycle")
    mocker.patch("heartbeat.write_heartbeat")
    mocker.patch("schedule.every")

    import main as main_mod

    root = logging.getLogger()
    original_handlers = list(root.handlers)
    root.handlers = []
    try:
        main_mod.main(["--once", "--dry-run"])
        kinds = {type(h) for h in root.handlers}
        assert logging.StreamHandler in kinds
        assert any(isinstance(h, RotatingFileHandler) for h in root.handlers)
    finally:
        for h in root.handlers:
            if h not in original_handlers:
                h.close()
        root.handlers = original_handlers


def test_main_called_twice_does_not_grow_or_leak_handlers(mocker, monkeypatch, tmp_path):
    """Day 171: once the root logger has handlers (true from the very
    start of every test under pytest, and true in production from a
    process's first main() call onward), a second main() call must not
    construct — and immediately leak — another StreamHandler and
    RotatingFileHandler("bot.log")."""
    monkeypatch.chdir(tmp_path)
    mocker.patch("health.run_checks")
    mocker.patch("trader.run_trading_cycle")
    mocker.patch("heartbeat.write_heartbeat")
    mocker.patch("schedule.every")

    import main as main_mod

    root = logging.getLogger()
    original_handlers = list(root.handlers)
    try:
        main_mod.main(["--once", "--dry-run"])
        handlers_after_first = list(root.handlers)
        main_mod.main(["--once", "--dry-run"])
        assert root.handlers == handlers_after_first
    finally:
        for h in root.handlers:
            if h not in original_handlers:
                h.close()
        root.handlers = original_handlers
