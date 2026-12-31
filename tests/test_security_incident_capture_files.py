"""Day 194: SECURITY.md section 6's Phase 2 CAPTURE block says it snapshots
"everything we will need for forensics," an enumeration meant to be
exhaustive the same way section 4's outbound-destinations sentence was
(Day 185). It names `reconcile.log` individually, a VPS file that exists
only because `OPS_RUNBOOK.md`'s crontab (section 3) redirects
`scripts/reconcile_positions.py`'s cron output there — but the exact same
crontab, two lines earlier, redirects `scripts/archive_trades.py`'s monthly
cron output to `archive_trades.log`, a VPS file the CAPTURE block never
pulled. Worse, `archive_trades.py` itself (Day 59) moves any trade older
than 90 days out of `trades.csv`/`trades.jsonl` into dated
`trades_archive_<cutoff>.csv`/`.jsonl` pairs — real trade history that an
incident investigation comparing Kraken's ledger against "everything the
bot recorded" would silently miss for any incident window older than the
archive cutoff, since Phase 2 only ever `cat`s the two live files.

Derives both expectations from the real crontab lines in `OPS_RUNBOOK.md`
and the real archive-file naming convention in `scripts/archive_trades.py`,
not a second hardcoded list, so a future cron addition or a renamed
archive pattern fails this test if SECURITY.md's capture block isn't
updated to match.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SECURITY_MD = REPO_ROOT / "SECURITY.md"
OPS_RUNBOOK_MD = REPO_ROOT / "OPS_RUNBOOK.md"
ARCHIVE_TRADES_PY = REPO_ROOT / "scripts" / "archive_trades.py"

_CRON_LOG_PATTERN = re.compile(
    r"cd /root/kraken-bot.*>>\s*/root/kraken-bot/(\S+\.log)\s+2>&1"
)


def _vps_cron_log_files() -> list[str]:
    """Every VPS-side (`cd /root/kraken-bot`, not Evan's local machine)
    cron job in OPS_RUNBOOK.md's crontab that redirects its own output to
    a log file on the box — each one is forensic evidence Phase 2 should
    be able to pull over the same SSH connection it already uses."""
    text = OPS_RUNBOOK_MD.read_text()
    return _CRON_LOG_PATTERN.findall(text)


def _capture_block() -> str:
    text = SECURITY_MD.read_text()
    match = re.search(
        r"#### Phase 2 — CAPTURE.*?```bash(.*?)```", text, re.DOTALL
    )
    assert match, "Expected to find SECURITY.md section 6's Phase 2 — CAPTURE code block"
    return match.group(1)


def test_ops_runbook_has_at_least_two_vps_cron_logs():
    # Sanity check on the derivation itself: if OPS_RUNBOOK.md's crontab
    # format changes and the regex above stops matching anything, this
    # test fails loudly instead of the real tests below silently passing
    # on an empty list.
    logs = _vps_cron_log_files()
    assert "reconcile.log" in logs
    assert "archive_trades.log" in logs


def test_every_vps_cron_log_is_captured():
    capture_block = _capture_block()
    for log_name in _vps_cron_log_files():
        assert log_name in capture_block, (
            f"OPS_RUNBOOK.md's crontab redirects a VPS cron job's output to "
            f"{log_name}, but SECURITY.md's Phase 2 CAPTURE block never "
            f"pulls it over SSH"
        )


def test_archived_trade_files_are_captured():
    """The regression this test exists to catch: `archive_trades.py` (Day
    59) splits trade history older than its cutoff out of the live
    `trades.csv`/`trades.jsonl` into `trades_archive_<cutoff>.csv`/`.jsonl`
    pairs next to them, but Phase 2 only ever `cat`s the two live files."""
    archive_trades_src = ARCHIVE_TRADES_PY.read_text()
    assert "trades_archive_" in archive_trades_src, (
        "scripts/archive_trades.py no longer names its archive files "
        "trades_archive_<cutoff> — if the naming convention changed, "
        "update SECURITY.md's capture command to match"
    )
    capture_block = _capture_block()
    assert "trades_archive" in capture_block, (
        "SECURITY.md section 6's Phase 2 CAPTURE block never pulls "
        "trades_archive_*.csv/.jsonl — real trade history archive_trades.py's "
        "monthly cron (OPS_RUNBOOK.md section 3) moved out of the live "
        "trades.csv/trades.jsonl files, invisible to an incident "
        "investigation whose window predates the 90-day archive cutoff"
    )
