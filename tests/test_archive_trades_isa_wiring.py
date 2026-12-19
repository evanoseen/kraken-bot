"""Day 182: `scripts/archive_trades.py` had no ISA-level tracking at all --
the last of the two modules Day 180/181's closing notes left queued
(`scripts/archive_trades.py`, `scripts/next_day.py`), picked here because
it carries two specific, checkable claims that `tests/test_archive_trades.py`
never actually exercises through `main()` twice in a row:

  - `OPS_RUNBOOK.md`'s own cron section: "The script is idempotent and
    network-free -- a missed or double-run month is harmless."
  - The module's own docstring: "repeated runs accumulate into the same
    archive pair for a given day rather than overwriting older archives on
    a different day."

Every existing test calls `archive_csv`/`archive_jsonl`/`main` exactly
once. Nothing proves that running the script a second time -- the literal
"double-run" scenario the runbook names as harmless -- doesn't duplicate
already-archived rows, corrupt the live files, or silently overwrite the
archive pair instead of appending to it.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"
RUNBOOK = REPO_ROOT / "OPS_RUNBOOK.md"

_MODULE_PATH = REPO_ROOT / "scripts" / "archive_trades.py"
_spec = importlib.util.spec_from_file_location("archive_trades", _MODULE_PATH)
archive_trades = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(archive_trades)


NOW = datetime(2026, 8, 5, tzinfo=timezone.utc)
OLD = (NOW - timedelta(days=120)).isoformat()
RECENT = (NOW - timedelta(days=1)).isoformat()


def _write_csv(path: Path, rows: list[list[str]]) -> Path:
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "coin", "action", "price", "amount_cad", "pnl_cad"])
        writer.writerows(rows)
    return path


def _write_jsonl(path: Path, events: list[dict]) -> Path:
    path.write_text("".join(json.dumps(e) + "\n" for e in events))
    return path


def test_double_run_same_day_is_a_true_noop(tmp_path, capsys):
    """Running `main()` twice back to back, with nothing new added in
    between, must report 0 archived on the second run and leave both the
    live files and the archive pair byte-identical to how the first run
    left them -- the "double-run month is harmless" half of the runbook's
    claim."""
    csv_path = _write_csv(tmp_path / "trades.csv", [
        [OLD, "DOGE", "buy_signal", "0.1", "10.00", ""],
        [RECENT, "SHIB", "sell_takeprofit", "0.00001", "12.00", "2.00"],
    ])
    jsonl_path = _write_jsonl(tmp_path / "trades.jsonl", [
        {"timestamp": OLD, "coin": "DOGE"},
        {"timestamp": RECENT, "coin": "SHIB"},
    ])

    argv = ["--csv", str(csv_path), "--jsonl", str(jsonl_path), "--days", "90"]
    rc1 = archive_trades.main(argv, now=NOW)
    out1 = capsys.readouterr().out
    assert rc1 == 0
    assert "trades.csv:   1 archived, 1 kept" in out1

    csv_after_first = csv_path.read_text()
    jsonl_after_first = jsonl_path.read_text()
    archive_csv_path = tmp_path / f"trades_archive_{(NOW - timedelta(days=90)).strftime('%Y%m%d')}.csv"
    archive_jsonl_path = tmp_path / f"trades_archive_{(NOW - timedelta(days=90)).strftime('%Y%m%d')}.jsonl"
    archive_csv_after_first = archive_csv_path.read_text()
    archive_jsonl_after_first = archive_jsonl_path.read_text()

    rc2 = archive_trades.main(argv, now=NOW)
    out2 = capsys.readouterr().out

    assert rc2 == 0
    assert "trades.csv:   0 archived, 1 kept" in out2
    assert "trades.jsonl: 0 archived, 1 kept" in out2
    # Nothing changed on disk the second time -- not the live files, and
    # critically not the archive pair either (no duplicated rows, no
    # rewritten header).
    assert csv_path.read_text() == csv_after_first
    assert jsonl_path.read_text() == jsonl_after_first
    assert archive_csv_path.read_text() == archive_csv_after_first
    assert archive_jsonl_path.read_text() == archive_jsonl_after_first


def test_double_run_same_day_with_new_old_rows_accumulates_not_overwrites(tmp_path, capsys):
    """If a second old row shows up before the second run (the "missed
    month" shape -- more stale entries waiting than a single run expected),
    the archive pair must gain a second row appended to the *same* dated
    file, not overwrite the first run's archived row. This is the module's
    own docstring claim: "repeated runs accumulate into the same archive
    pair for a given day rather than overwriting older archives.\""""
    csv_path = _write_csv(tmp_path / "trades.csv", [
        [OLD, "DOGE", "buy_signal", "0.1", "10.00", ""],
        [RECENT, "SHIB", "sell_takeprofit", "0.00001", "12.00", "2.00"],
    ])
    argv = ["--csv", str(csv_path), "--jsonl", str(tmp_path / "missing.jsonl"), "--days", "90"]
    archive_trades.main(argv, now=NOW)
    capsys.readouterr()

    # A second trade that's also old by the same cutoff lands in the live
    # file between the two runs (e.g. a late write, or a backfilled row).
    with csv_path.open("a", newline="") as f:
        csv.writer(f).writerow([OLD, "PEPE", "buy_signal", "0.0002", "5.00", ""])

    rc2 = archive_trades.main(argv, now=NOW)
    out2 = capsys.readouterr().out
    assert rc2 == 0
    assert "trades.csv:   1 archived, 1 kept" in out2

    archive_csv_path = tmp_path / f"trades_archive_{(NOW - timedelta(days=90)).strftime('%Y%m%d')}.csv"
    with archive_csv_path.open() as f:
        rows = list(csv.reader(f))
    # Header appears exactly once; both old rows (DOGE from the first run,
    # PEPE from the second) are present in the one accumulated archive file.
    assert rows[0] == ["timestamp", "coin", "action", "price", "amount_cad", "pnl_cad"]
    assert len(rows) == 3
    assert [row[1] for row in rows[1:]] == ["DOGE", "PEPE"]


def test_ops_runbook_idempotent_claim_text_unchanged():
    text = RUNBOOK.read_text()
    assert "The script is idempotent and network-free" in text
    assert "a missed or double-run month is harmless" in text


def test_module_docstring_accumulate_claim_text_unchanged():
    normalized = " ".join(_MODULE_PATH.read_text().split())
    assert (
        "repeated runs accumulate into the same archive pair for a given "
        "day rather than overwriting older archives on a different day" in normalized
    )


def test_isa_isc56_claim_matches_reality():
    isa_text = ISA.read_text()
    isc56_row = re.search(r"^- ISC-56: .*$", isa_text, re.MULTILINE)
    assert isc56_row, "Expected an ISC-56 row in ISA.md's Verification section"
    assert "archive_trades" in isc56_row.group(0), (
        "ISA.md's ISC-56 row should name scripts/archive_trades.py as the module it describes"
    )
