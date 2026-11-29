"""Day 162: ISA.md's own frontmatter `updated:` field is the exact bug Day
79 found and fixed once already — a "living document" date that doesn't
move even while the file keeps changing underneath it. Day 79's finding was
`updated: 2026-05-20` sitting unchanged through 76 days of shipped work;
Day 85 bumped it to 2026-09-09 when ISC-39..44 were added, and nothing has
touched it since, even though `git log --follow -- ISA.md` shows real edits
on Days 122, 137, 141, 146, 147, 150, 151, 152, and 155 (most recently
2026-11-22) — 74 days of the identical recurrence, unnoticed because every
subsequent ISA re-audit checked the file's *content* against the codebase,
never the frontmatter date against the file's own edit history.

Can't derive the real "last touched" date from `git log` (CI's checkout is
shallow, and no existing test shells out to git), so instead derives it from
the one place ISA.md already records its own edit dates in plain text: the
leading `YYYY-MM-DD` on every Decisions-log and Changelog bullet. Asserts
`updated:` is never older than the most recent one, so the next entry that
forgets to bump it fails loudly instead of waiting for another manual sweep.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"

FRONTMATTER_UPDATED_PATTERN = re.compile(r"^updated: (\d{4}-\d{2}-\d{2})$", re.MULTILINE)
DATED_BULLET_PATTERN = re.compile(r"^- (\d{4}-\d{2}-\d{2}) \*\*", re.MULTILINE)


def _frontmatter_updated() -> date:
    match = FRONTMATTER_UPDATED_PATTERN.search(ISA.read_text())
    assert match, "Expected an 'updated: YYYY-MM-DD' line in ISA.md's frontmatter"
    return date.fromisoformat(match.group(1))


def _latest_dated_bullet() -> date:
    dates = DATED_BULLET_PATTERN.findall(ISA.read_text())
    assert dates, "Expected at least one '- YYYY-MM-DD **...' bullet in ISA.md's Decisions or Changelog sections"
    return max(date.fromisoformat(d) for d in dates)


def test_isa_has_multiple_dated_bullets():
    # sanity check that the extraction method is actually finding bullets,
    # not just the one most-recent one
    assert len(DATED_BULLET_PATTERN.findall(ISA.read_text())) > 10


def test_isa_frontmatter_updated_is_not_older_than_its_own_latest_entry():
    frontmatter_updated = _frontmatter_updated()
    latest_entry = _latest_dated_bullet()
    assert frontmatter_updated >= latest_entry, (
        f"ISA.md's frontmatter says updated: {frontmatter_updated}, but its own Decisions/Changelog "
        f"log has a dated entry from {latest_entry} — the frontmatter date wasn't bumped when that "
        "entry was added (the exact Day 79 finding, recurring)"
    )
