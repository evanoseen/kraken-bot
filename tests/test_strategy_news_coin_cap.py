"""Day 195: STRATEGY.md's news-signal section claimed Claude receives "the
full list of Kraken-tradable coins" each cycle. `market_matcher.py:20`
actually slices `available_coins[:80]` ("Limit to avoid token overflow"
per its own comment) before building the prompt, and `get_tradable_coins`
(`kraken_client.py`) returns that set alphabetically sorted — so any real
Kraken CAD/USD pair whose ticker sorts after the 80th one is silently
never considered by this signal, regardless of relevance. The same
"doc's enumeration claim doesn't match the real cutoff" shape Day 185
(outbound destinations), Day 186/193 (cycle/triage gate counts), and
Day 194 (incident-capture file list) each found in a different doc.

Derives the real cap from `market_matcher.py`'s own source slice rather
than hardcoding 80 twice, and exercises the actual truncation behavior
against a mocked Claude call so a future change to the cap (or its
removal) fails this test instead of leaving the doc wrong again.
"""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock

import anthropic
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
MARKET_MATCHER_SRC = (REPO_ROOT / "market_matcher.py").read_text()
KRAKEN_CLIENT_SRC = (REPO_ROOT / "kraken_client.py").read_text()
STRATEGY_MD = (REPO_ROOT / "STRATEGY.md").read_text()

_CAP_PATTERN = re.compile(r"available_coins\[:(\d+)\]")


def _real_coin_cap() -> int:
    match = _CAP_PATTERN.search(MARKET_MATCHER_SRC)
    assert match, "Expected market_matcher.py to slice available_coins[:N]"
    return int(match.group(1))


def _fake_claude_response(text: str) -> MagicMock:
    block = anthropic.types.TextBlock(type="text", text=text)
    msg = MagicMock()
    msg.content = [block]
    return msg


@pytest.fixture
def patched_market_matcher(mocker):
    import market_matcher

    mocker.patch.object(market_matcher.client, "messages", MagicMock())
    return market_matcher


def test_real_cap_is_80():
    """Sanity check the number this test (and the doc) depend on."""
    assert _real_coin_cap() == 80


def test_get_tradable_coins_returns_alphabetically_sorted_list():
    assert "sorted(list(coins))" in KRAKEN_CLIENT_SRC, (
        "get_tradable_coins no longer sorts its output — STRATEGY.md's "
        "claim that the 80-coin cut is alphabetical (not random) depends "
        "on this"
    )


def test_prompt_truncates_coins_beyond_the_cap(patched_market_matcher):
    """Feed more coins than the cap and confirm the prompt sent to Claude
    only names coins up to the real cap, not the full input list."""
    mm = patched_market_matcher
    cap = _real_coin_cap()
    many_coins = [f"COIN{i:04d}" for i in range(cap + 50)]
    mm.client.messages.create.return_value = _fake_claude_response("[]")

    mm.analyze_news_for_trades(headlines="1. Some headline", available_coins=many_coins)

    prompt = mm.client.messages.create.call_args.kwargs["messages"][0]["content"]
    assert many_coins[0] in prompt
    assert many_coins[cap - 1] in prompt
    assert many_coins[cap] not in prompt, (
        "A coin past the real cap appeared in the prompt sent to Claude — "
        "the available_coins[:N] slice no longer truncates as STRATEGY.md describes"
    )


def test_strategy_no_longer_claims_full_coin_list():
    assert "full list of Kraken-tradable coins" not in STRATEGY_MD, (
        'STRATEGY.md still claims Claude gets "the full list of '
        'Kraken-tradable coins" — market_matcher.py actually caps it at '
        f"{_real_coin_cap()} coins (available_coins[:{_real_coin_cap()}])"
    )


def test_strategy_names_real_cap_number():
    cap = _real_coin_cap()
    assert f"first {cap}" in STRATEGY_MD, (
        f"STRATEGY.md should name the real {cap}-coin cap explicitly, "
        "not describe the list as complete"
    )
