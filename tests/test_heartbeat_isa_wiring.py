"""Day 180: `check_heartbeat.py` had no ISA-level tracking at all -- the next
module on the queue Day 176/178/179's closing notes left (`cycle_timer.py`,
`scripts/archive_trades.py`, `scripts/check_heartbeat.py`,
`scripts/next_day.py`), picked here for its direct tie to
`OPS_RUNBOOK.md`'s "Heartbeat monitoring" section (Day 61).

That section makes a specific, checkable claim about what happens when the
*SSH pull itself* fails, not just when the bot's heartbeat goes stale:

    "If the SSH pull itself fails (VPS unreachable, not just the bot hung),
    `--timestamp` receives an empty string, which `check_heartbeat.py`
    treats the same as a missing heartbeat -- you still get alerted, just
    with 'MISSING' instead of 'STALE'."

`tests/test_check_heartbeat.py`'s existing suite never exercises `--timestamp`
with an empty string -- `test_main_timestamp_flag_bypasses_file` only checks
a *fresh* ISO timestamp passed via `--timestamp`, and the missing-heartbeat
alert test (`test_main_missing_file_triggers_telegram_call_with_none_age`)
only covers the `--file`-not-found path, not the `--timestamp ""` path the
runbook's own cron line actually produces when `$(ssh ... 2>/dev/null)`
returns nothing. This closes that specific gap: it runs the real,
unmocked `main()` with `--timestamp ""` (the exact value a failed
`$(ssh ...)` command substitution yields in bash) and asserts it alerts
with `age=None`, the "MISSING" behavior, not a crash or a silent "fresh"
pass.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"
RUNBOOK = REPO_ROOT / "OPS_RUNBOOK.md"

_MODULE_PATH = REPO_ROOT / "scripts" / "check_heartbeat.py"
_spec = importlib.util.spec_from_file_location("check_heartbeat", _MODULE_PATH)
check_heartbeat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_heartbeat)


def test_empty_timestamp_from_failed_ssh_pull_alerts_as_missing(mocker):
    """`--timestamp ""` -- what `$(ssh ... 2>/dev/null)` yields when the SSH
    pull itself fails, per OPS_RUNBOOK.md's own cron line -- must be treated
    the same as a missing heartbeat file, not as a fresh or malformed one."""
    alert = mocker.patch("notifier.notify_heartbeat_stale")

    rc = check_heartbeat.main(["--timestamp", "", "--threshold-minutes", "30"])

    alert.assert_called_once_with(None, 30)
    assert rc == 1


def test_whitespace_only_timestamp_also_alerts_as_missing(mocker):
    """Belt-and-suspenders: a value that's present but blank after stripping
    (e.g. an SSH pull that returns only a trailing newline) hits the same
    `_parse_timestamp` blank-check path as a true empty string."""
    alert = mocker.patch("notifier.notify_heartbeat_stale")

    rc = check_heartbeat.main(["--timestamp", "   \n", "--threshold-minutes", "30"])

    alert.assert_called_once_with(None, 30)
    assert rc == 1


def test_ops_runbook_claim_text_unchanged():
    """Locks the specific sentence this test file exists to verify, so a
    future edit to that wording gets noticed rather than silently drifting
    out of sync with what the code above actually proves."""
    text = RUNBOOK.read_text()
    assert (
        "`--timestamp` receives an empty string, which `check_heartbeat.py`"
        " treats the same as a missing heartbeat" in text
    )


def test_isa_isc54_claim_matches_reality():
    isa_text = ISA.read_text()
    isc54_row = re.search(r"^- ISC-54: .*$", isa_text, re.MULTILINE)
    assert isc54_row, "Expected an ISC-54 row in ISA.md's Verification section"
    assert "check_heartbeat" in isc54_row.group(0), (
        "ISA.md's ISC-54 row should name scripts/check_heartbeat.py as the module it describes"
    )
