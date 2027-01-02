"""Day 146: ISA.md's ISC-7 Verification-section row claimed `OPS_RUNBOOK.md`
had "9 numbered sections as of Day 74", a count
written during the Day 79 re-verification pass. Section 10 ("Maintenance
cadence") was added on Day 88 to document the weekly Dependabot review
cadence, but nothing ever came back to bump ISC-7's count or day reference
to match — the same "doc claim nothing derives from source" shape Days
102/103/125/126/127/129/134 each found once already, just living in a
different ISC row.

Derives the real top-level section count from OPS_RUNBOOK.md's own `## N.`
headers instead of hardcoding it, so a future section addition or removal
fails this test immediately rather than waiting for another manual sweep.

Day 196: this same stale-count shape was sitting in a *second* ISC-7 row in
the same file — the Test Strategy table's "exists with 6 sections | ≥6
sections" cell, a leftover from the Day-2 seed that Day 146's fix and its
lock test never touched, since that test's regex only matches the
Verification section's own sentence. The table row had drifted four
sections behind the Verification row it sits a few dozen lines above in the
same document. Added a second lock below so the two rows can't silently
diverge from each other or from reality again.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"
OPS_RUNBOOK = REPO_ROOT / "OPS_RUNBOOK.md"

ISC_7_LINE_PATTERN = re.compile(
    r"ISC-7: `OPS_RUNBOOK\.md` — (\d+) numbered sections as of Day \d+"
)

ISC_7_TABLE_ROW_PATTERN = re.compile(
    r"ISC-7 \| file \| `OPS_RUNBOOK\.md` exists with (\d+) sections \| ≥(\d+) sections \|"
)


def _real_section_count() -> int:
    headers = re.findall(r"^## \d+\. ", OPS_RUNBOOK.read_text(), re.MULTILINE)
    return len(headers)


def test_ops_runbook_has_more_than_six_sections():
    # sanity check that the extraction method is actually finding headers
    assert _real_section_count() >= 6


def test_isa_isc7_section_count_claim_matches_reality():
    match = ISC_7_LINE_PATTERN.search(ISA.read_text())
    assert match, "Expected an ISC-7 '... numbered sections as of Day N' line in ISA.md's Verification section"
    claimed_count = int(match.group(1))
    real_count = _real_section_count()
    assert claimed_count == real_count, (
        f"ISA.md's ISC-7 line claims OPS_RUNBOOK.md has {claimed_count} numbered sections, "
        f"but it actually has {real_count} — a section was added or removed without the claim being updated"
    )


def test_isa_test_strategy_table_isc7_row_matches_reality():
    match = ISC_7_TABLE_ROW_PATTERN.search(ISA.read_text())
    assert match, "Expected the Test Strategy table's ISC-7 row naming an exact section count in ISA.md"
    claimed_count, threshold = int(match.group(1)), int(match.group(2))
    real_count = _real_section_count()
    assert claimed_count == threshold == real_count, (
        f"ISA.md's Test Strategy table ISC-7 row claims {claimed_count} sections "
        f"(threshold >={threshold}), but OPS_RUNBOOK.md actually has {real_count} — "
        "this row drifted independently of the Verification section's own ISC-7 row"
    )
