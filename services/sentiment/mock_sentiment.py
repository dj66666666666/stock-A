"""Mock sentiment service wrapper."""

from __future__ import annotations

from a_share_intraday_system.services.market_data.mock_source import get_mock_sentiment_inputs


def fetch_sentiment_inputs():
    """Return mock sentiment inputs."""
    return get_mock_sentiment_inputs()

