"""Day 187: README.md's Features list and ISA.md's Criteria section never
named the session profit-target halt (`PROFIT_TARGET`, Day 40) or the
low-balance Telegram alert (`BALANCE_ALERT_THRESHOLD`, Day 38) at all, even
though both are real, validated `config.py` fields with dedicated,
already-passing test files (`tests/test_profit_target.py`,
`tests/test_balance_alert.py`) going back to the day each shipped. Neither
doc had ever mentioned either feature by name or description, a gap
`STRATEGY.md`'s Day 186 completeness pass surfaced directly.

Modeled on tests/test_security_outbound_destinations.py's derive-don't-
hardcode approach: each test derives a feature's existence from its own
real validation branch in config.py (not a second hardcoded list) and
asserts both docs name it, so a future removal of either field without a
matching doc update fails loudly instead of leaving a stale mention behind.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
README = REPO_ROOT / "README.md"
ISA = REPO_ROOT / "ISA.md"
CONFIG_SRC = (REPO_ROOT / "config.py").read_text()


def _readme_features_section() -> str:
    text = README.read_text()
    match = re.search(r"^## Features\n(.*?)(?=\n## )", text, re.DOTALL | re.MULTILINE)
    assert match, "README.md must have a '## Features' section"
    return match.group(1)


def _isa_criteria_section() -> str:
    text = ISA.read_text()
    match = re.search(r"^## Criteria\n(.*?)(?=\n## )", text, re.DOTALL | re.MULTILINE)
    assert match, "ISA.md must have a '## Criteria' section"
    return match.group(1)


def test_profit_target_named_in_readme_and_isa():
    assert "PROFIT_TARGET must be > 0 if set" in CONFIG_SRC, (
        "config.py no longer validates PROFIT_TARGET — if the profit-target "
        "halt was removed entirely, drop it from README/ISA.md too"
    )

    features = _readme_features_section()
    assert "profit target" in features.lower(), (
        "README.md's Features section never mentions the profit target halt, "
        "despite PROFIT_TARGET being a real, validated config.py field with "
        "its own test file (tests/test_profit_target.py) since Day 40"
    )

    criteria = _isa_criteria_section()
    assert "PROFIT_TARGET" in criteria, (
        "ISA.md's Criteria section never names PROFIT_TARGET"
    )


def test_balance_alert_named_in_readme_and_isa():
    assert "BALANCE_ALERT_THRESHOLD must be >= 0 if set" in CONFIG_SRC, (
        "config.py no longer validates BALANCE_ALERT_THRESHOLD — if the "
        "low-balance alert was removed entirely, drop it from README/ISA.md too"
    )

    features = _readme_features_section()
    assert "low-balance" in features.lower() or "low balance" in features.lower(), (
        "README.md's Features section never mentions the low-balance alert, "
        "despite BALANCE_ALERT_THRESHOLD being a real, validated config.py "
        "field with its own test file (tests/test_balance_alert.py) since Day 38"
    )

    criteria = _isa_criteria_section()
    assert "BALANCE_ALERT_THRESHOLD" in criteria, (
        "ISA.md's Criteria section never names BALANCE_ALERT_THRESHOLD"
    )
