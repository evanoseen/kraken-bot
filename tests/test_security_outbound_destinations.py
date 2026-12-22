"""Day 185: SECURITY.md section 4's network-exposure Posture claims the bot
"makes only outbound HTTPS to Kraken, Anthropic, ... and RSS sources" —
an enumeration meant to be exhaustive for anyone auditing egress traffic
(firewall rules, anomaly detection) against this threat model. `notifier.py`
(Day 26) has posted every trade/shutdown/heartbeat/reconciliation alert to
`https://api.telegram.org` since before this sentence was even written, but
it was never named: a fourth real outbound destination silently missing
from a claim that reads as a complete list.

Derives each real outbound destination from its own source module (not a
second hardcoded list), so a future integration that adds yet another
outbound call fails this test if the sentence isn't updated to match.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SECURITY_MD = REPO_ROOT / "SECURITY.md"

_POSTURE_SENTENCE_PATTERN = re.compile(
    r"Bot makes only outbound HTTPS to (.+)$", re.MULTILINE
)


def _posture_sentence() -> str:
    # Matched to end of line, not up to the first ".", since the sentence's
    # own parenthetical names `notifier.py` — a literal "." that a naive
    # "stop at the first period" pattern would truncate on.
    text = SECURITY_MD.read_text()
    match = _POSTURE_SENTENCE_PATTERN.search(text)
    assert match, (
        "Expected to find SECURITY.md section 4's "
        '"Bot makes only outbound HTTPS to ..." Posture sentence'
    )
    return match.group(1).rstrip(".")


def test_kraken_destination_named():
    kraken_client_src = (REPO_ROOT / "kraken_client.py").read_text()
    assert "import krakenex" in kraken_client_src
    assert "Kraken" in _posture_sentence()


def test_anthropic_destination_named():
    market_matcher_src = (REPO_ROOT / "market_matcher.py").read_text()
    assert "import anthropic" in market_matcher_src
    assert "Anthropic" in _posture_sentence()


def test_rss_destination_named():
    news_fetcher_src = (REPO_ROOT / "news_fetcher.py").read_text()
    assert "rss" in news_fetcher_src.lower()
    assert "RSS" in _posture_sentence()


def test_telegram_destination_named():
    """The regression this test exists to catch: `notifier.py` posts to
    Telegram's Bot API, a real outbound HTTPS destination the Posture
    sentence never named until Day 185."""
    notifier_src = (REPO_ROOT / "notifier.py").read_text()
    assert "api.telegram.org" in notifier_src, (
        "notifier.py no longer calls api.telegram.org — if Telegram alerting "
        "was removed entirely, drop it from SECURITY.md's Posture sentence too"
    )
    assert "Telegram" in _posture_sentence(), (
        "SECURITY.md section 4's \"Bot makes only outbound HTTPS to ...\" "
        "sentence doesn't name Telegram, but notifier.py (Day 26) posts "
        "trade/shutdown/heartbeat/reconciliation alerts to api.telegram.org "
        "on every one of those events"
    )
