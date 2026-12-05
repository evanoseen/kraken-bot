"""Day 168: SECURITY.md section 7's "all still apply to a Claude-sourced
signal" bullet must name every real `trader.py` signal-loop skip gate that
isn't already covered by a different bullet in that same section.

`tests/test_strategy_placement_gates.py` (Day 160) already locks that
`trader.py`'s `for signal in signals:` loop has exactly 7 `if ...: continue`
skip gates, and that STRATEGY.md's Placement section names all 7. SECURITY.md
section 7 restates a security-relevant subset of that same gate list to
argue a malicious or hallucinated Claude signal still has to clear it: two
of the 7 gates are already covered by other bullets in that section (the
`MIN_CONFIDENCE` floor's own bullet, and the price-resolution "hard
backstop" bullet for the missing-price gate) and one (the sells-on-unheld-
coins skip) isn't a mitigation against a malicious signal at all. The
remaining 5 — blacklist, per-coin cap, cooldown, `MAX_OPEN_POSITIONS`, and
the `MIN_TRADE_AMOUNT` trade-size floor — were enumerated in one bullet,
but that bullet only ever named 4 of them: the `MIN_TRADE_AMOUNT` floor
(Day 46) was missing, even though it applies to every signal exactly like
the other four and STRATEGY.md's own Placement section (Day 160) already
documents it as the same shape of gate.

This locks the fix the way Day 160 locked STRATEGY.md's version: derive
the real gate count from `trader.py`'s AST rather than hardcoding it, so a
future gate added or removed without updating SECURITY.md's bullet fails
loudly instead of drifting silently again.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRADER_PY = REPO_ROOT / "trader.py"
SECURITY_MD = REPO_ROOT / "SECURITY.md"

# Gates already covered by a different bullet in SECURITY.md section 7, or
# not relevant to the "malicious/hallucinated signal" threat model at all.
ELSEWHERE_COVERED_OR_IRRELEVANT = 2

# (real source substring in trader.py's signal loop, plain-English phrase
# that must appear in SECURITY.md's "all still apply" bullet), one pair per
# gate that bullet is responsible for naming.
OTHER_GATES = [
    ("is_blacklisted(coin)", "`blacklist.py`"),
    ("coin_at_cap(coin, cfg.max_trades_per_coin)", "per-coin trade cap"),
    ("is_on_cooldown(coin, cfg.trade_cooldown_minutes)", "cooldown window"),
    ("len(holdings) >= cfg.max_open_positions", "`MAX_OPEN_POSITIONS`"),
    ("trade_amount < cfg.min_trade_amount", "`MIN_TRADE_AMOUNT` trade-size floor"),
]


def _section_7_text() -> str:
    text = SECURITY_MD.read_text()
    start = text.index("## 7. Untrusted content reaching the Claude signal pipeline")
    end = text.index("\n---", start)
    return text[start:end]


def _count_signal_loop_skip_gates() -> int:
    tree = ast.parse(TRADER_PY.read_text())
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.For)
            and isinstance(node.target, ast.Name)
            and node.target.id == "signal"
        ):
            return sum(
                1
                for sub in ast.walk(node)
                if isinstance(sub, ast.If) and sub.body and isinstance(sub.body[-1], ast.Continue)
            )
    raise AssertionError("could not find 'for signal in signals:' loop in trader.py")


def test_every_other_gate_named_in_security_md_section_7():
    trader_src = TRADER_PY.read_text()
    section = _section_7_text()
    missing = []
    for code_substring, doc_phrase in OTHER_GATES:
        if code_substring not in trader_src:
            missing.append(f"trader.py no longer contains {code_substring!r}")
        if doc_phrase not in section:
            missing.append(f"SECURITY.md section 7 no longer contains {doc_phrase!r}")
    assert not missing, "\n".join(missing)


def test_other_gate_count_matches_the_real_signal_loop_minus_elsewhere_covered():
    real_count = _count_signal_loop_skip_gates()
    expected = real_count - ELSEWHERE_COVERED_OR_IRRELEVANT
    assert expected == len(OTHER_GATES), (
        f"trader.py's 'for signal in signals:' loop has {real_count} "
        f"'if ...: continue' skip gates; after the "
        f"{ELSEWHERE_COVERED_OR_IRRELEVANT} covered elsewhere in SECURITY.md "
        f"section 7, {expected} should be named in the 'all still apply' "
        f"bullet, but this test (and that bullet) only account for "
        f"{len(OTHER_GATES)} -- a gate was added or removed without "
        "updating both."
    )
