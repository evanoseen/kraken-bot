"""Day 183 contract: `scripts/daily.sh` actually wires to `next_day.py`'s
real "highest-numbered header, advance past a Result" semantics end to
end, not the "lowest-numbered entry without a Result" semantics its own
usage comment claimed before today -- which, if actually implemented,
would resolve to one of the decades-old Day 1-31/56-83 gaps that never
got a Result paragraph backfilled (see `next_day.py`'s own docstring and
`DAILY_ITERATIONS.md`'s own "Status note" near the top of the file).
`tests/test_next_day.py` already proves `find_next_day()` correct as an
isolated unit; nothing before today ever ran the real bash script and
checked it actually reaches that function with the real backlog file.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DAILY_SH = REPO_ROOT / "scripts" / "daily.sh"
BACKLOG = REPO_ROOT / "DAILY_ITERATIONS.md"

_MODULE_PATH = REPO_ROOT / "scripts" / "next_day.py"
_spec = importlib.util.spec_from_file_location("next_day", _MODULE_PATH)
next_day = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(next_day)


def _run_daily_sh(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(DAILY_SH), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_daily_sh_default_matches_next_day_against_the_real_backlog():
    """The real, unmocked `scripts/daily.sh`, with no argument, must print
    the exact day `next_day.find_next_day()` computes from the real
    `DAILY_ITERATIONS.md` -- the actual bash -> python -> awk pipeline,
    not just the python function called directly. Mirrors
    `test_next_day.py`'s own `test_find_next_day_against_the_real_backlog_file`
    in not requiring a block to already exist for that day: in the normal
    steady state, the day right after the file's current last entry has no
    header yet, and `daily.sh` should say so rather than silently printing
    something else."""
    text = BACKLOG.read_text(encoding="utf-8")
    expected_day = next_day.find_next_day(text)
    day_exists = any(
        int(m.group(1)) == expected_day for m in next_day._DAY_HEADER.finditer(text)
    )

    result = _run_daily_sh()

    assert f"Day {expected_day} of kraken-bot iteration." in result.stdout
    if day_exists:
        assert result.returncode == 0, result.stderr
        assert f"## Day {expected_day}:" in result.stdout
    else:
        assert result.returncode == 1
        assert f"No '## Day {expected_day}:' entry found" in result.stdout


def test_daily_sh_does_not_resolve_to_an_earlier_unbackfilled_gap():
    """Regression guard for the exact bug the comment fix addresses: Days
    1-31 and 56-83 in the real backlog have no "**Result (" paragraph
    (never backfilled), so a script that actually implemented
    "lowest-numbered entry without a Result" would print one of those
    instead of the real current day. The first line prints unconditionally
    regardless of whether that day's block exists yet, so this doesn't
    need to care about the exit code."""
    result = _run_daily_sh()

    first_line = result.stdout.splitlines()[0]
    match = re.search(r"Day (\d+) of kraken-bot iteration\.", first_line)
    assert match, first_line
    printed_day = int(match.group(1))
    assert printed_day >= 84, (
        f"scripts/daily.sh printed Day {printed_day}, inside the "
        "never-backfilled Day 1-31/56-83 range -- the exact wrong answer "
        "a literal 'lowest-numbered entry without a Result' reading of "
        "the old comment would produce"
    )


def test_daily_sh_comment_describes_highest_numbered_not_lowest_numbered():
    """Lock `scripts/daily.sh`'s own usage comment against drifting back
    to the stale wording this day fixed: it used to claim "the
    lowest-numbered '## Day N' entry that has no Result paragraph yet,"
    which contradicts `next_day.py`'s own docstring (highest-numbered
    header, advance past a Result) and would, if actually implemented,
    resolve to Day 1."""
    header_comment = "\n".join(DAILY_SH.read_text(encoding="utf-8").splitlines()[1:8])

    assert "highest-numbered" in header_comment
    assert "lowest-numbered \"## Day N\" entry that has no" not in header_comment


def test_daily_sh_day_override_still_prints_the_requested_block():
    """Sanity check on the other branch of `scripts/daily.sh`: passing an
    explicit day number must bypass `next_day.py` entirely and print that
    day's own block regardless of whether it's done, against the real
    backlog file."""
    result = _run_daily_sh("1")

    assert result.returncode == 0, result.stderr
    assert "Day 1 of kraken-bot iteration." in result.stdout
    assert "## Day 1:" in result.stdout


def test_daily_sh_missing_day_override_reports_not_found():
    """The not-found branch (an explicit day number with no matching
    header) exits 1 with a clear message, exercised against a day number
    nowhere in the real backlog rather than a mocked file."""
    result = _run_daily_sh("999999")

    assert result.returncode == 1
    assert "No '## Day 999999:' entry found" in result.stdout
