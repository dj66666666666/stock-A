from __future__ import annotations

from a_share_intraday_system.agents.data_agent.cleaner import MarketDataCleaner
from a_share_intraday_system.agents.data_agent.fetcher import MarketDataFetcher
from a_share_intraday_system.agents.quant_agent.scoring_engine import ScoringEngine
from a_share_intraday_system.shared.config import load_app_config


def test_scoring_engine_returns_ranked_candidates() -> None:
    config = load_app_config("dev")
    fetcher = MarketDataFetcher(config)
    cleaner = MarketDataCleaner(config)
    scoring_engine = ScoringEngine(config)

    bars = cleaner.clean_rows(fetcher.fetch_market_bars())
    sentiments = fetcher.fetch_sentiment()
    metadata = fetcher.fetch_metadata()
    ranked, backtest = scoring_engine.score(bars, sentiments, metadata)

    assert ranked.status == "success"
    assert len(ranked.payload) >= 1
    assert ranked.payload[0].total_score >= ranked.payload[-1].total_score
    assert ranked.payload[0].reasons
    assert "alpha_spread" in backtest.payload
    assert any("开盘前15分钟强弱代理" in reason for reason in ranked.payload[0].reasons)
    assert any("近3-5日换手中枢代理" in reason for reason in ranked.payload[0].reasons)
    assert ranked.payload[0].theme_tags
    assert ranked.payload[0].primary_theme
