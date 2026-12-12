"""Day 153: Day 150 locked ISA.md's ISC-22/ISC-44 claims about
`.github/workflows/test.yml`'s real CI gate list against the workflow file
itself (`tests/test_isa_ci_gates_claim_matches_reality.py`) — but four other
places make the identical "four non-pytest gates" claim and none of them
were covered by that lock test or any other: the `Makefile`'s own `lint`
target comment, `scripts/deploy.sh`'s lint-gates comment/echo, README.md's
"CI on every push" bullet, and OPS_RUNBOOK.md's deploy-flow description.
All four currently list the real four tools correctly (pip-audit, bandit,
shellcheck, yamllint) with no drift found — this is a missing-lock gap, not
a stale-claim one, the same shape Day 151/152 found in ISA.md's own Extended
section and Decisions log.

Derives the real non-pytest gate list from test.yml's own `run:` steps
(same method as the Day 150 test) so a future CI gate addition or removal
fails here immediately, across all four surfaces at once, instead of
leaving three of them to silently drift the next time only one place gets
updated.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "test.yml"
MAKEFILE = REPO_ROOT / "Makefile"
DEPLOY_SH = REPO_ROOT / "scripts" / "deploy.sh"
README = REPO_ROOT / "README.md"
OPS_RUNBOOK = REPO_ROOT / "OPS_RUNBOOK.md"

# Each real gate step's `run:` line is single-line ("run: <command>"); the
# one multi-line step ("Install dependencies", `run: |`) is deliberately not
# matched by requiring a command on the same line. Mirrors the extraction
# in tests/test_isa_ci_gates_claim_matches_reality.py.
RUN_COMMAND_PATTERN = re.compile(r"^\s+run: (\S+)", re.MULTILINE)

# `pip-audit` runs as a CLI command in test.yml and deploy.sh/README/
# OPS_RUNBOOK, but as `python -m pip_audit` in the Makefile — both names
# refer to the same real gate.
ALIASES = {"pip-audit": ("pip-audit", "pip_audit")}


def _real_non_pytest_gates() -> set[str]:
    commands = RUN_COMMAND_PATTERN.findall(WORKFLOW.read_text())
    tools = {command.split("/")[-1] for command in commands if command != "|"}
    tools.discard("pytest")
    return tools


def _assert_text_names_every_gate(label: str, text: str, gates: set[str]) -> None:
    for gate in gates:
        names = ALIASES.get(gate, (gate,))
        assert any(name in text for name in names), (
            f"{label} is missing the real CI gate {gate!r} (checked for "
            f"{names!r}) — a gate was added to test.yml without updating {label}"
        )


def test_workflow_has_four_non_pytest_gates():
    # sanity check that the extraction method is actually finding steps
    assert len(_real_non_pytest_gates()) == 4


def test_makefile_lint_target_matches_reality():
    gates = _real_non_pytest_gates()
    text = MAKEFILE.read_text()
    match = re.search(r"\nlint:\n((?:\t.*\n?)+)", text)
    assert match, "Expected a 'lint:' target with an indented recipe in the Makefile"
    _assert_text_names_every_gate("Makefile's lint: target", match.group(1), gates)


def test_deploy_sh_lint_gates_match_reality():
    # Day 154: Day 153's own version of this test anchored on the whole
    # "Running lint gates" block, echo line included — the echo line
    # ("...pip-audit, bandit, shellcheck, yamllint...") duplicates all four
    # names, so deleting the *real* invocation of any one of them still left
    # the echo's mention behind and the test kept passing. Anchoring on just
    # the invocation lines that follow the echo (excluding it) means a
    # removed real command is actually caught, not just a removed mention.
    gates = _real_non_pytest_gates()
    text = DEPLOY_SH.read_text()
    echo_match = re.search(r'echo "==> Running lint gates[^"]*"\n', text)
    assert echo_match, "Expected a 'Running lint gates' echo line in scripts/deploy.sh"
    next_blank = text.index("\n\n", echo_match.end())
    commands_block = text[echo_match.end():next_blank]
    _assert_text_names_every_gate("scripts/deploy.sh's lint-gate invocation lines", commands_block, gates)


def test_readme_ci_bullet_matches_reality():
    gates = _real_non_pytest_gates()
    match = re.search(r"- \*\*CI on every push\*\*.*", README.read_text())
    assert match, "Expected a 'CI on every push' bullet in README.md"
    _assert_text_names_every_gate("README.md's 'CI on every push' bullet", match.group(0), gates)


def test_ops_runbook_deploy_description_matches_reality():
    gates = _real_non_pytest_gates()
    match = re.search(r"This runs the test suite, then the Day \d+ lint gates \([^)]*\)", OPS_RUNBOOK.read_text())
    assert match, "Expected a 'This runs the test suite, then the Day N lint gates (...)' sentence in OPS_RUNBOOK.md"
    _assert_text_names_every_gate("OPS_RUNBOOK.md's deploy-flow description", match.group(0), gates)


def test_makefile_lint_target_all_use_venv_local_binaries():
    """Day 175: Day 174's closing note asked whether the Makefile's own
    `lint:` target has the same "name mentioned, but which binary actually
    backs it is never checked" gap that let scripts/deploy.sh's bare
    `yamllint` call hide for 8 days. A manual read shows all four of the
    Makefile's lint-gate lines already call `$(VENV)/`-rooted binaries
    (`$(VENV)/python3 -m pip_audit`, `$(VENV)/python3 -m bandit`,
    `$(VENV)/shellcheck`, `$(VENV)/yamllint`) -- no stale-claim bug here,
    unlike deploy.sh's. But nothing locked that property the way
    test_deploy_sh_lint_gates_all_use_venv_local_binaries now does for
    deploy.sh: test_makefile_lint_target_matches_reality (above) only
    checks that each gate's *name* appears as a substring in the recipe,
    which a bare `shellcheck` or `yamllint` would satisfy just as well as
    the real `$(VENV)/`-rooted calls do. This closes that same
    missing-lock gap for the Makefile before it can silently regress the
    way deploy.sh's did.
    """
    text = MAKEFILE.read_text()
    match = re.search(r"\nlint:\n((?:\t.*\n?)+)", text)
    assert match, "Expected a 'lint:' target with an indented recipe in the Makefile"
    lines = [line.strip() for line in match.group(1).splitlines() if line.strip()]
    assert len(lines) == 4, f"expected 4 lint-gate invocation lines, found {len(lines)}: {lines}"
    not_venv_local = [line for line in lines if not line.startswith("$(VENV)/")]
    assert not not_venv_local, (
        f"Makefile's lint: target invocation line(s) call a binary not rooted at "
        f"$(VENV)/, so they depend on $PATH instead of this project's own pinned "
        f"dev-tooling install: {not_venv_local}"
    )


def test_deploy_sh_lint_gates_all_use_venv_local_binaries():
    """Day 174: every one of the four lint-gate invocation lines in
    scripts/deploy.sh's own lint-gates block must call a venv-local binary
    (`venv/bin/<tool>` or `venv/bin/python3 -m <module>`), not a bare
    command that depends on whatever happens to be on $PATH.

    This is the property test_deploy_sh_lint_gates_match_reality (above)
    does not check -- it only confirms each gate's *name* appears as a
    substring anywhere in the block, so `venv/bin/shellcheck` and a bare
    `yamllint` both satisfied it equally. That gap is exactly how Day 174
    found deploy.sh's own lint-gates block still invoking a bare
    `yamllint` -- unlike the other three gates, which all already called an
    explicit `venv/bin/` path -- despite Day 166 pinning yamllint into
    requirements-dev.txt specifically so this project's tooling would stop
    depending on whatever lint binaries happened to be installed outside
    the venv. On a machine with no system-wide yamllint (the state Day 166
    was written to make possible), that line failed with "command not
    found" before deploy.sh ever reached rsync -- unnoticed for 8 days
    because nothing checked which binary backed the invocation, only that
    the gate's name was mentioned somewhere in the block.
    """
    echo_match = re.search(r'echo "==> Running lint gates[^"]*"\n', DEPLOY_SH.read_text())
    assert echo_match, "Expected a 'Running lint gates' echo line in scripts/deploy.sh"
    text = DEPLOY_SH.read_text()
    next_blank = text.index("\n\n", echo_match.end())
    lines = [
        line for line in text[echo_match.end():next_blank].splitlines() if line.strip()
    ]
    assert len(lines) == 4, f"expected 4 lint-gate invocation lines, found {len(lines)}: {lines}"
    not_venv_local = [line for line in lines if not line.startswith("venv/bin/")]
    assert not not_venv_local, (
        f"scripts/deploy.sh's lint-gate invocation line(s) call a binary not rooted at "
        f"venv/bin/, so they depend on $PATH instead of this project's own pinned "
        f"dev-tooling install: {not_venv_local}"
    )
