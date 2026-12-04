"""Day 167: lock SECURITY.md's "Currently ignored" advisory table against
the real `--ignore-vuln` flags on the pip-audit CI step.

Day 162's own closing note flagged that `ISA.md`'s frontmatter `updated:`
date going stale for 81 days (fixed that same day, locked by
`tests/test_isa_frontmatter_updated.py`) was the second time this project
had shipped a "declared freshness" claim with nothing watching it, and
suggested checking whether any of the other live docs carry a similar
claim. SECURITY.md's "### Currently ignored (none, as of Day 104 ...)"
line is exactly that shape: Day 104 removed all 8 `--ignore-vuln` flags
from `.github/workflows/test.yml` and wrote "none" as of that day, but
nothing derives that claim from the workflow file itself, so a future
`--ignore-vuln` addition (per SECURITY.md's own remediation step 4) could
land without anyone updating this table, the same silent-drift shape
Days 102/103/125/126/127/129/134/146/147/159 each already found in a
different doc claim.

Derives the real set of ignored advisory IDs from the workflow file's own
pip-audit invocation line, so this can't itself go stale the way the
table it watches already did once.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"
SECURITY = REPO_ROOT / "SECURITY.md"

_PIP_AUDIT_RUN_LINE = re.compile(r"^\s*run: pip-audit .*$", re.MULTILINE)
_IGNORE_VULN_ID = re.compile(r"--ignore-vuln[= ]([A-Za-z0-9-]+)")
_CURRENTLY_IGNORED_HEADER = re.compile(
    r"^### Currently ignored \(([^)]*)\)", re.MULTILINE
)


def _real_ignore_vuln_ids() -> set[str]:
    match = _PIP_AUDIT_RUN_LINE.search(WORKFLOW.read_text())
    assert match, (
        "Expected a 'run: pip-audit ...' line in "
        ".github/workflows/test.yml's pip-audit step"
    )
    return set(_IGNORE_VULN_ID.findall(match.group(0)))


def _security_md_currently_ignored_header() -> str:
    match = _CURRENTLY_IGNORED_HEADER.search(SECURITY.read_text())
    assert match, (
        "Expected a '### Currently ignored (...)' header in SECURITY.md's "
        "dependency vulnerability section"
    )
    return match.group(1)


def test_zero_ignore_vuln_flags_means_security_md_says_none():
    """If CI's pip-audit step carries no --ignore-vuln flags, SECURITY.md's
    header must say so (not a stale 'as of Day N' claim left over from
    before a flag was quietly added back)."""
    real_ids = _real_ignore_vuln_ids()
    header = _security_md_currently_ignored_header()
    if not real_ids:
        assert "none" in header.lower(), (
            "CI's pip-audit step has zero --ignore-vuln flags, but "
            f"SECURITY.md's 'Currently ignored' header reads {header!r} "
            "instead of naming it empty"
        )


def test_every_real_ignore_vuln_id_is_named_in_security_md():
    """Every --ignore-vuln ID actually on the CI step must appear
    somewhere in SECURITY.md's dependency-vulnerability section, so a
    future ignore added per the doc's own remediation step 4 can't land
    without this table being updated to match."""
    real_ids = _real_ignore_vuln_ids()
    security_text = SECURITY.read_text()
    missing = {vuln_id for vuln_id in real_ids if vuln_id not in security_text}
    assert not missing, (
        f"--ignore-vuln ID(s) {sorted(missing)} are on the CI pip-audit "
        "step but not documented anywhere in SECURITY.md"
    )
