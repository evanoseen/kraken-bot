"""Day 174: OPS_RUNBOOK.md section 3's "bot.log — the file logger"
subsection never once mentioned the Day 54 rotation policy (`LOG_MAX_BYTES`
/ `LOG_BACKUP_COUNT` in `main.py`) — the exact cap on how big `bot.log` can
get before it rotates, and the number of backups kept, which is squarely
operational information (the runbook's whole stated job is being "the
first place to look" when something looks wrong on the server). README.md
already states "5MB x 5 backups" in its own Tech Stack bullet; OPS_RUNBOOK
never had.

Modeled on tests/test_ops_runbook_server_files.py's derive-don't-hardcode
approach: pulls the real `LOG_MAX_BYTES`/`LOG_BACKUP_COUNT` values straight
out of main.py via AST rather than hardcoding "5" and "5" as literals that
could themselves drift unnoticed the way README's own number could.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OPS_RUNBOOK = REPO_ROOT / "OPS_RUNBOOK.md"
MAIN = REPO_ROOT / "main.py"


def _eval_int_literal_or_product(node: ast.expr) -> int:
    """Evaluates an int literal or a Mult chain of int literals (e.g. `5 * 1024 *
    1024`) -- ast.literal_eval doesn't support BinOp, and main.py's own
    LOG_MAX_BYTES is written as exactly that kind of expression, not a bare
    literal."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        return _eval_int_literal_or_product(node.left) * _eval_int_literal_or_product(node.right)
    raise AssertionError(f"unsupported constant expression: {ast.dump(node)}")


def _main_log_rotation_constants() -> tuple[int, int]:
    """Real (LOG_MAX_BYTES, LOG_BACKUP_COUNT) module-level constants from main.py."""
    tree = ast.parse(MAIN.read_text())
    values: dict[str, int] = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ("LOG_MAX_BYTES", "LOG_BACKUP_COUNT")
        ):
            values[node.targets[0].id] = _eval_int_literal_or_product(node.value)
    assert values.keys() == {"LOG_MAX_BYTES", "LOG_BACKUP_COUNT"}, (
        f"expected both LOG_MAX_BYTES and LOG_BACKUP_COUNT in main.py, found {values}"
    )
    return values["LOG_MAX_BYTES"], values["LOG_BACKUP_COUNT"]


def _bot_log_subsection() -> str:
    text = OPS_RUNBOOK.read_text()
    match = re.search(r"### bot\.log — the file logger\n(.*?)\n###", text, re.DOTALL)
    assert match, "OPS_RUNBOOK.md's 'bot.log — the file logger' subsection not found"
    return match.group(1)


def test_main_log_rotation_constants_are_5mb_and_5_backups():
    # sanity check the extraction method against the known-current values,
    # so a change to main.py's own constants is what should drive this
    # test's expectations, not a silent extraction bug.
    max_bytes, backup_count = _main_log_rotation_constants()
    assert max_bytes == 5 * 1024 * 1024
    assert backup_count == 5


def test_ops_runbook_bot_log_section_states_the_real_rotation_policy():
    max_bytes, backup_count = _main_log_rotation_constants()
    max_mb = max_bytes // (1024 * 1024)
    section = _bot_log_subsection()
    assert f"{max_mb}MB" in section, (
        f"OPS_RUNBOOK.md's bot.log subsection doesn't state the real rotation cap "
        f"({max_mb}MB, derived from main.py's LOG_MAX_BYTES)"
    )
    assert str(backup_count) in section, (
        f"OPS_RUNBOOK.md's bot.log subsection doesn't state the real backup count "
        f"({backup_count}, derived from main.py's LOG_BACKUP_COUNT)"
    )
