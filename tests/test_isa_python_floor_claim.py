"""Day 196: ISA.md's Constraints section cited the Python 3.10+ floor as
"(per requirements.txt; raised from 3.8+ Day 87 ...)" — but requirements.txt
has never stated a Python version anywhere, and a full repo sweep
(`sys.version_info`, `python_requires`, a `.python-version` file, a
`python-version:` key outside the CI workflow) found no file that actually
pins or enforces this floor. The only place it is written down at all is
README.md's Setup prerequisites bullet, which ISA.md's own claim doesn't
name. Same "doc claim nothing derives from source" shape this file's
Verification section and Test Strategy table have each hit before (Days
102/103/125/126/127/129/134/146), just in the Constraints section this
time, and inverted: the doc cited a source that doesn't exist rather than
going stale against one that does.

Fixed ISA.md to name the real source (README.md) and state the real gap
(no enforcement anywhere) instead. Locks three things against drifting
back: README.md and ISA.md still state the same floor number; requirements
.txt still states none (so the "no file pins this" half of the claim stays
true); and CI's own python-version never drops below the documented floor,
since a CI downgrade below it would make the floor claim actively
misleading rather than just unenforced.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ISA = REPO_ROOT / "ISA.md"
README = REPO_ROOT / "README.md"
REQUIREMENTS = REPO_ROOT / "requirements.txt"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"

PY_FLOOR_PATTERN = re.compile(r"Python (\d+)\.(\d+)\+")


def _readme_floor() -> tuple[int, int]:
    match = PY_FLOOR_PATTERN.search(README.read_text())
    assert match, "Expected a 'Python X.Y+' floor bullet in README.md's Setup prerequisites"
    return int(match.group(1)), int(match.group(2))


def _isa_floor() -> tuple[int, int]:
    match = PY_FLOOR_PATTERN.search(ISA.read_text())
    assert match, "Expected a 'Python X.Y+' floor claim in ISA.md's Constraints section"
    return int(match.group(1)), int(match.group(2))


def test_readme_and_isa_state_the_same_python_floor():
    readme_floor = _readme_floor()
    isa_floor = _isa_floor()
    assert readme_floor == isa_floor, (
        f"README.md states Python {readme_floor[0]}.{readme_floor[1]}+ but "
        f"ISA.md states Python {isa_floor[0]}.{isa_floor[1]}+ — the two floors drifted apart"
    )


def test_requirements_txt_still_states_no_python_floor():
    assert not PY_FLOOR_PATTERN.search(REQUIREMENTS.read_text()), (
        "requirements.txt now states a Python floor — ISA.md's Constraints section claims "
        "'requirements.txt has never stated a Python version'; update that claim if this changed"
    )


def test_ci_python_version_meets_the_documented_floor():
    versions = re.findall(r'python-version:\s*"([\d.]+)"', WORKFLOW.read_text())
    assert versions, 'Expected at least one python-version: "X.Y" entry in test.yml'
    floor = _readme_floor()
    for raw_version in versions:
        major, minor = (int(part) for part in raw_version.split(".")[:2])
        assert (major, minor) >= floor, (
            f"CI runs Python {raw_version}, below the documented floor {floor[0]}.{floor[1]}+"
        )
