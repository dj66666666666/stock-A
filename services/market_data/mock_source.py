"""Mock market data source for local runs."""

from __future__ import annotations

from datetime import datetime, timedelta

from a_share_intraday_system.shared.base_models import MarketSnapshot, SentimentInput


def _bars_for_symbol(
    symbol: str,
    base_price: float,
    increments: list[float],
    volumes: list[float],
    version: str,
) -> list[dict]:
    base_time = datetime(2026, 4, 21, 9, 30)
    rows: list[dict] = []
    prev_close = base_price
    price = base_price
    for index, move in enumerate(increments):
        timestamp = base_time + timedelta(minutes=index)
        open_price = price
        close_price = round(price * (1 + move), 2)
        high_price = max(open_price, close_price) + 0.03
        low_price = min(open_price, close_price) - 0.03
        volume = volumes[index]
        turnover = round(((open_price + close_price) / 2) * volume, 2)
        rows.append(
            {
                "symbol": symbol,
                "timestamp": timestamp,
                "open": round(open_price, 2),
                "high": round(high_price, 2),
                "low": round(low_price, 2),
                "close": close_price,
                "volume": volume,
                "turnover": turnover,
                "source": "mock_market",
                "version": version,
                "quality_status": "raw",
            }
        )
        price = close_price
        prev_close = close_price
    return rows


def get_mock_market_data(version: str) -> list[dict]:
    """Return raw mock minute bars."""
    rows: list[dict] = []
    rows.extend(
        _bars_for_symbol(
            "000001.SZ",
            12.00,
            [0.002, 0.004, 0.003, 0.001, 0.004, 0.005],
            [90000, 110000, 130000, 150000, 180000, 240000],
            version,
        )
    )
    rows.extend(
        _bars_for_symbol(
            "600519.SH",
            1600.00,
            [0.0005, 0.0002, -0.0003, 0.0004, 0.0001, 0.0003],
            [22000, 20000, 18000, 21000, 20000, 20500],
            version,
        )
    )
    rows.extend(
        _bars_for_symbol(
            "300750.SZ",
            220.00,
            [0.001, 0.002, 0.004, 0.003, -0.001, 0.006],
            [70000, 85000, 95000, 110000, 100000, 145000],
            version,
        )
    )
    return rows


def get_mock_sentiment_inputs() -> list[SentimentInput]:
    """Return mock sentiment placeholders."""
    now = datetime(2026, 4, 21, 13, 30)
    return [
        SentimentInput(
            symbol="000001.SZ",
            buzz_score=72.0,
            sentiment_score=68.0,
            credibility_penalty=8.0,
            source="mock_sentiment",
            timestamp=now,
        ),
        SentimentInput(
            symbol="600519.SH",
            buzz_score=48.0,
            sentiment_score=55.0,
            credibility_penalty=6.0,
            source="mock_sentiment",
            timestamp=now,
        ),
        SentimentInput(
            symbol="300750.SZ",
            buzz_score=82.0,
            sentiment_score=76.0,
            credibility_penalty=10.0,
            source="mock_sentiment",
            timestamp=now,
        ),
    ]


def get_mock_metadata() -> dict[str, MarketSnapshot]:
    """Return lightweight metadata used by the quant layer."""
    return {
        "000001.SZ": MarketSnapshot(
            symbol="000001.SZ",
            prev_close=12.00,
            recent_high=12.25,
            turnover_rate=4.8,
            float_market_cap=95.0,
            benchmark_intraday_return=0.006,
            open_gap_rate=0.004,
            rolling_turnover_mid_3d=4.4,
            rolling_turnover_mid_5d=4.1,
            prior_high_zone_gap=0.012,
            trapped_volume_pressure=0.18,
            abnormal_volatility_level=0.12,
            sector_tags=["金融"],
            theme_tags=["中字头修复", "高股息防御"],
            extreme_valuation_flag=False,
            earnings_risk_flag=False,
            basic_financial_risk=0.2,
            forward_return=0.021,
        ),
        "600519.SH": MarketSnapshot(
            symbol="600519.SH",
            prev_close=1600.00,
            recent_high=1625.00,
            turnover_rate=0.8,
            float_market_cap=2100.0,
            benchmark_intraday_return=0.006,
            open_gap_rate=0.003,
            rolling_turnover_mid_3d=0.9,
            rolling_turnover_mid_5d=0.95,
            prior_high_zone_gap=0.018,
            trapped_volume_pressure=0.42,
            abnormal_volatility_level=0.08,
            sector_tags=["白酒", "消费"],
            theme_tags=["核心资产", "机构抱团"],
            extreme_valuation_flag=False,
            earnings_risk_flag=False,
            basic_financial_risk=0.1,
            forward_return=0.004,
        ),
        "300750.SZ": MarketSnapshot(
            symbol="300750.SZ",
            prev_close=220.00,
            recent_high=225.50,
            turnover_rate=6.2,
            float_market_cap=160.0,
            benchmark_intraday_return=0.006,
            open_gap_rate=0.008,
            rolling_turnover_mid_3d=5.7,
            rolling_turnover_mid_5d=5.2,
            prior_high_zone_gap=0.021,
            trapped_volume_pressure=0.24,
            abnormal_volatility_level=0.19,
            sector_tags=["新能源", "电池"],
            theme_tags=["新能源车", "高景气成长"],
            extreme_valuation_flag=False,
            earnings_risk_flag=True,
            basic_financial_risk=0.35,
            forward_return=0.028,
        ),
    }
