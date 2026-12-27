"""Day 190: README.md's "First-time setup" deploy instructions and
scripts/deploy.sh's own, repeated rsync both sync this exact repo to this
exact VPS path, excluding whatever shouldn't make the trip — but nothing
ever checked that the two `--exclude` lists actually agreed. They'd
drifted: deploy.sh has excluded `__pycache__` since the lint-gates block
was first added (Day 119/120, confirmed still present via `git log`), but
README's manual first-time rsync command never picked up the same
exclude, so following it literally would copy a local dev `__pycache__/`
straight onto the VPS on initial setup — something every later `make
deploy` run has quietly avoided since. The same "doc command exists
alongside the real one it mirrors, and only one of them gets updated"
shape as Day 174's deploy.sh/Makefile yamllint-binary drift, just between
README and deploy.sh instead of two scripts.

Derives both exclude sets from the real `--exclude=` flags in each file
rather than hardcoding either, so a future exclude added to one and not
the other fails here instead of silently reaching (or missing) the VPS.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
README = REPO_ROOT / "README.md"
DEPLOY_SH = REPO_ROOT / "scripts" / "deploy.sh"

EXCLUDE_PATTERN = re.compile(r"--exclude='([^']+)'")


def _readme_first_time_excludes() -> set[str]:
    text = README.read_text()
    match = re.search(r"rsync -av (--exclude='[^\n]+?/root/kraken-bot/)", text)
    assert match, "Expected a first-time-setup rsync command in README.md"
    return set(EXCLUDE_PATTERN.findall(match.group(1)))


def _deploy_sh_excludes() -> set[str]:
    text = DEPLOY_SH.read_text()
    match = re.search(r"rsync -av (--exclude='.+?REMOTE_DIR/\"\n)", text, re.DOTALL)
    assert match, "Expected the real rsync command in scripts/deploy.sh"
    return set(EXCLUDE_PATTERN.findall(match.group(1)))


def test_extraction_actually_finds_excludes():
    # sanity check against a vacuous pass (e.g. a regex that never matches)
    assert _readme_first_time_excludes()
    assert _deploy_sh_excludes()


def test_readme_first_time_rsync_matches_deploy_sh_excludes():
    readme_excludes = _readme_first_time_excludes()
    deploy_excludes = _deploy_sh_excludes()
    assert readme_excludes == deploy_excludes, (
        "README.md's first-time-setup rsync command excludes "
        f"{readme_excludes}, but scripts/deploy.sh's rsync excludes "
        f"{deploy_excludes} — the two should match, since both sync the "
        "same repo to the same VPS path and neither should ship local-only "
        "artifacts the other one already knows to leave behind."
    )
