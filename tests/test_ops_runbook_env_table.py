"""Day 161: OPS_RUNBOOK.md section 8's "Live default" env-var table had two
wrong values that an individually-unverified-claim read-through caught:
`MIN_CONFIDENCE` was listed as `0.65` and `RUN_INTERVAL_MINUTES` as `5`.

Neither matches anything else in the repo. `config.py`'s real
`os.getenv("MIN_CONFIDENCE", "0.80")` and
`os.getenv("RUN_INTERVAL_MINUTES", "15")` defaults are `0.80` and `15`;
`README.md:41` independently states "Every `RUN_INTERVAL_MINUTES` (default
15)"; and OPS_RUNBOOK.md's own section 5 ("After any rollback") already
says "about 30 min at default `RUN_INTERVAL_MINUTES=15`" two sections
above the table that claimed `5` — a self-contradiction inside the same
file. `0.65` looks like a mixup with SECURITY.md:322's unrelated "pump
signals use their own formula floored at 0.65" sentence, which is a
different threshold on a different code path, not `MIN_CONFIDENCE` itself.

`MAX_TRADE_AMOUNT` and `DAILY_LOSS_LIMIT` are not part of this bug: their
table values (`40.0`, `100.0`) are genuine deployed overrides, already
cross-documented in `STRATEGY.md`'s own "How to change strategy" table as
`25.0 (code) / 40.0 (deployed)` and `50.0 (code) / 100.0 (deployed)`. This
test derives config.py's real defaults via AST (not a hardcoded mirror of
the strings) and, for the two real code/deployed splits, cross-checks
OPS_RUNBOOK.md's value against STRATEGY.md's own recorded "(deployed)"
value rather than against config.py — so it can't be satisfied by
reverting both docs to the same wrong number.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OPS_RUNBOOK = REPO_ROOT / "OPS_RUNBOOK.md"
STRATEGY = REPO_ROOT / "STRATEGY.md"
CONFIG = REPO_ROOT / "config.py"

# Variables documented in OPS_RUNBOOK.md section 8 whose "Live default"
# should equal config.py's own default (no deployed override is recorded
# anywhere else in the repo for these).
_NO_OVERRIDE_VARS = {
    "MIN_CONFIDENCE",
    "RUN_INTERVAL_MINUTES",
    "STOP_LOSS_PCT",
    "TAKE_PROFIT_PCT",
}

# Variables with a genuine, cross-documented code/deployed split.
_DEPLOYED_OVERRIDE_VARS = {"MAX_TRADE_AMOUNT", "DAILY_LOSS_LIMIT"}


def _config_defaults() -> dict[str, str]:
    """Real os.getenv(VAR, "default") string defaults from config.py, by var name."""
    tree = ast.parse(CONFIG.read_text())
    defaults: dict[str, str] = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "getenv"
            and len(node.args) == 2
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[1], ast.Constant)
        ):
            defaults[node.args[0].value] = str(node.args[1].value)
    return defaults


def _ops_runbook_table() -> dict[str, str]:
    """Variable -> Live-default-column value, from OPS_RUNBOOK.md section 8's table."""
    text = OPS_RUNBOOK.read_text()
    match = re.search(r"## 8\. Environment variables\n(.*?)\n### Inspect live env", text, re.DOTALL)
    assert match, "OPS_RUNBOOK.md's section 8 env-var table not found"
    table: dict[str, str] = {}
    for line in match.group(1).splitlines():
        row = re.match(r"\|\s*`(\w+)`\s*\|.*\|\s*`([^`]+)`\s*\|$", line)
        if row:
            table[row.group(1)] = row.group(2)
    return table


def _strategy_deployed_values() -> dict[str, str]:
    """Variable -> the "(deployed)" value from STRATEGY.md's own tunables table."""
    text = STRATEGY.read_text()
    match = re.search(r"## How to change strategy\n(.*)", text, re.DOTALL)
    assert match, "STRATEGY.md's 'How to change strategy' table not found"
    values: dict[str, str] = {}
    for line in match.group(1).splitlines():
        row = re.match(r"\|\s*`(\w+)`\s*\|(.*?)\|.*\|$", line)
        if not row:
            continue
        deployed = re.search(r"`([^`]+)`\s*\(deployed\)", row.group(2))
        if deployed:
            values[row.group(1)] = deployed.group(1)
    return values


def test_ops_runbook_table_has_the_expected_variables():
    table = _ops_runbook_table()
    assert _NO_OVERRIDE_VARS | _DEPLOYED_OVERRIDE_VARS <= table.keys()


def test_no_override_vars_match_config_defaults():
    defaults = _config_defaults()
    table = _ops_runbook_table()
    mismatches = {
        var: (table[var], defaults[var])
        for var in _NO_OVERRIDE_VARS
        if table[var] != defaults[var]
    }
    assert not mismatches, (
        f"OPS_RUNBOOK.md's 'Live default' column disagrees with config.py's real default "
        f"for variables with no recorded deployed override (table, config.py): {mismatches}"
    )


def test_deployed_override_vars_match_strategy_md():
    strategy_deployed = _strategy_deployed_values()
    table = _ops_runbook_table()
    assert _DEPLOYED_OVERRIDE_VARS <= strategy_deployed.keys(), (
        "STRATEGY.md no longer records a '(deployed)' value for one of "
        f"{_DEPLOYED_OVERRIDE_VARS} — re-check which OPS_RUNBOOK.md variables still have "
        "a real code/deployed split"
    )
    mismatches = {
        var: (table[var], strategy_deployed[var])
        for var in _DEPLOYED_OVERRIDE_VARS
        if table[var] != strategy_deployed[var]
    }
    assert not mismatches, (
        f"OPS_RUNBOOK.md's deployed override disagrees with STRATEGY.md's own recorded "
        f"deployed value (table, STRATEGY.md): {mismatches}"
    )
