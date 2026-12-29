"""Day 192: `.env.example`'s `MAX_TRADE_AMOUNT` comment described the
pre-Day-62 sizing formula (`MAX_TRADE_AMOUNT * confidence`) years after Day
62 replaced it with `size_position()`'s linear map over
`[MIN_CONFIDENCE, 1.0]` (see `STRATEGY.md`'s "Position sizing" section and
`ISA.md`'s ISC-13) -- `tests/test_env_example.py` only checks that var
*names* match between `.env.example` and the code, never that a comment's
*prose* still describes the real formula, so this drift had no lock at all
until now. Found via the cross-doc "does a doc's command/formula block
still mirror the real thing" lens Day 190's rsync-excludes fix introduced.

Mirrors Day 190's parity-test shape: derive the "real" side from the actual
source (here, that `trader.py` still defines `size_position`) rather than
hardcoding it, and assert the stale formula string can't silently creep
back into the comment.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_EXAMPLE = REPO_ROOT / ".env.example"
TRADER_PY = REPO_ROOT / "trader.py"

STALE_FORMULA = "MAX_TRADE_AMOUNT * confidence"


def _max_trade_amount_comment() -> str:
    """The contiguous comment block directly above the `MAX_TRADE_AMOUNT=`
    line in .env.example."""
    text = ENV_EXAMPLE.read_text()
    match = re.search(r"((?:^#.*\n)+)^MAX_TRADE_AMOUNT=", text, re.MULTILINE)
    assert match, "Expected a comment block directly above MAX_TRADE_AMOUNT= in .env.example"
    return match.group(1)


def test_trader_still_defines_size_position():
    # Sanity check the extraction method's premise: the real sizing function
    # this comment is supposed to describe still exists under this name.
    assert re.search(r"^def size_position\(", TRADER_PY.read_text(), re.MULTILINE), (
        "trader.py no longer defines size_position() -- update both it and "
        ".env.example's MAX_TRADE_AMOUNT comment together if it was renamed"
    )


def test_max_trade_amount_comment_names_the_real_sizing_function():
    comment = _max_trade_amount_comment()
    assert "size_position" in comment, (
        ".env.example's MAX_TRADE_AMOUNT comment doesn't name size_position() -- "
        "it should point at the real Day 62 sizing mechanism, not describe it blind"
    )


def test_max_trade_amount_comment_does_not_describe_the_pre_day_62_formula():
    comment = _max_trade_amount_comment()
    assert STALE_FORMULA not in comment, (
        f".env.example's MAX_TRADE_AMOUNT comment still describes the pre-Day-62 "
        f"{STALE_FORMULA!r} multiplier that size_position() replaced"
    )
