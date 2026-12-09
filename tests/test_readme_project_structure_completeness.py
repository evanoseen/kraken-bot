"""Day 172: README.md's "## Project Structure" tree never mentioned `mypy.ini`
or `.yamllint`, two root-level config files that CI-gate tools (mypy, yamllint)
auto-discover by convention — the same role `.coveragerc` plays for pytest-cov,
which the tree *did* already list. All three are real, substantive configs
(mypy.ini's per-file `follow_imports=silent` rollout, .yamllint's two deliberate
GitHub-Actions-specific rule overrides) read on every CI run without ever being
named on a command line, so they were invisible both to a reader of the tree
and to anyone trying to find them from README alone.

Modeled on tests/test_readme_architecture_completeness.py's derive-don't-
hardcode approach: rather than hardcoding "mypy.ini and .yamllint belong in the
tree", this derives the real set of root-level, git-tracked, auto-discovered
config files by their naming convention (`.*rc`, `.*lint`, or `*.ini`) — the
same convention `.coveragerc`/`.yamllint`/`mypy.ini` already follow — so a
future file of the same shape (e.g. a hypothetical `.flake8` or `pytest.ini`)
fails this test instead of silently drifting the tree the way these two did.
`.gitignore` and `.env.example` are deliberately excluded: neither matches the
naming convention, and `.env.example` is already covered by its own dedicated
mention in README's "## Setup" section, not the tree.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
README = REPO_ROOT / "README.md"


def _project_structure_section() -> str:
    text = README.read_text()
    match = re.search(r"^## Project Structure\n(.*?)(?=\n## )", text, re.DOTALL | re.MULTILINE)
    assert match, "README.md must have a '## Project Structure' section"
    return match.group(1)


def _root_level_tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [line for line in out.splitlines() if line and "/" not in line]


def _auto_discovered_config_files() -> list[str]:
    """Root-level, git-tracked files matching the naming convention CI's
    auto-discovered config tools use: coveragerc-style `.*rc`, lint-style
    `.*lint`, or `*.ini`."""
    names = []
    for name in _root_level_tracked_files():
        if name.endswith(".ini") or (name.startswith(".") and (name.endswith("rc") or name.endswith("lint"))):
            names.append(name)
    return names


def test_project_structure_mentions_every_auto_discovered_config_file():
    config_files = _auto_discovered_config_files()
    assert set(config_files) >= {".coveragerc", "mypy.ini", ".yamllint"}, (
        f"expected to find .coveragerc, mypy.ini, and .yamllint among root-level "
        f"auto-discovered configs, got: {config_files}"
    )

    section = _project_structure_section()
    missing = [name for name in config_files if name not in section]
    assert not missing, (
        f"README.md's Project Structure tree never mentions: {missing} — these are "
        "real, git-tracked, auto-discovered config files CI reads on every run, "
        "the same category .coveragerc is already listed under"
    )
