from __future__ import annotations

from datetime import datetime, timedelta

from a_share_intraday_system.agents.data_agent.cleaner import MarketDataCleaner
from a_share_intraday_system.agents.data_agent.fetcher import MarketDataFetcher
from a_share_intraday_system.agents.data_agent.validator import MarketDataValidator
from a_share_intraday_system.services.market_data.akshare_adapter import _normalize_hist_min_df
from a_share_intraday_system.shared.config import load_app_config


def test_validator_flags_invalid_rows() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 10.0,
                "high": 9.8,
                "low": 9.9,
                "close": 10.1,
                "volume": -1.0,
                "turnover": 1000.0,
                "source": "mock",
                "version": "0.1.0",
                "quality_status": "raw",
            }
        ]
    )
    report = validator.validate(bars)
    assert report.status == "failed"
    assert "invalid_ohlc" in report.risk_flags
    assert "negative_volume" in report.risk_flags


def test_market_bar_schema_cleaning() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 10,
                "high": 10.2,
                "low": 9.9,
                "close": 10.1,
                "volume": 1000,
                "turnover": 10100,
                "source": "mock",
                "version": "0.1.0",
                "quality_status": "raw",
            }
        ]
    )
    assert bars[0].symbol == "000001.SZ"
    assert bars[0].close == 10.1


def test_fetcher_can_switch_to_akshare_compatible_source(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "akshare"})})
    config = config.model_copy(update={"scoring": config.scoring.model_copy(update={"fallback_enabled": False})})
    fetcher = MarketDataFetcher(config)

    def fake_fetch_minute_bars(version: str, symbols=None, trade_date=None):
        return [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.05,
                "volume": 100000.0,
                "turnover": 1005000.0,
                "source": "akshare",
                "version": version,
                "quality_status": "raw",
            }
        ]

    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_akshare_bars",
        fake_fetch_minute_bars,
    )
    rows = fetcher.fetch_market_bars()

    assert rows
    assert rows[0]["source"] == "akshare"
    assert rows[0]["symbol"] == "000001.SZ"


def test_fetcher_fallbacks_from_akshare_to_tushare_on_proxy_error(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "akshare"})})
    config = config.model_copy(
        update={
            "scoring": config.scoring.model_copy(
                update={
                    "source_priority_order": ["akshare", "tushare", "baostock"],
                }
            )
        }
    )
    fetcher = MarketDataFetcher(config)

    class ProxyError(Exception):
        pass

    def failing_fetch(version: str, symbols=None, trade_date=None):
        raise ProxyError("proxy unavailable")

    def fallback_fetch(version: str, symbols=None, trade_date=None):
        return [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.05,
                "volume": 1200.0,
                "turnover": 12060.0,
                "source": "tushare",
                "version": version,
                "quality_status": "raw_backup",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 1500.0,
                "high": 1501.0,
                "low": 1499.0,
                "close": 1500.5,
                "volume": 500.0,
                "turnover": 750250.0,
                "source": "tushare",
                "version": version,
                "quality_status": "raw_backup",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 220.0,
                "high": 221.0,
                "low": 219.0,
                "close": 220.5,
                "volume": 800.0,
                "turnover": 176400.0,
                "source": "tushare",
                "version": version,
                "quality_status": "raw_backup",
            },
        ]

    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_akshare_bars",
        failing_fetch,
    )
    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_tushare_bars",
        fallback_fetch,
    )

    rows, routing = fetcher.fetch_market_bars_with_routing()

    assert rows
    assert rows[0]["source"] == "tushare"
    assert routing["requested_source"] == "akshare"
    assert routing["source_selected"] == "tushare"
    assert routing["fallback_triggered"] is True
    assert routing["fallback_reason"] == "ProxyError"
    assert routing["attempt_details"][0]["source"] == "akshare"
    assert routing["attempt_details"][0]["status"] == "exception"
    assert routing["attempt_details"][1]["source"] == "tushare"
    assert routing["attempt_details"][1]["status"] == "success"


def test_fetcher_fallbacks_on_empty_data_before_validation(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "akshare"})})
    fetcher = MarketDataFetcher(config)

    def empty_fetch(version: str, symbols=None, trade_date=None):
        return []

    def fallback_fetch(version: str, symbols=None, trade_date=None, frequency="5", adjustflag="3"):
        return [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 10.0,
                "high": 10.2,
                "low": 9.9,
                "close": 10.1,
                "volume": 5000.0,
                "turnover": 50500.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 1500.0,
                "high": 1502.0,
                "low": 1498.0,
                "close": 1501.0,
                "volume": 600.0,
                "turnover": 900600.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 220.0,
                "high": 221.5,
                "low": 219.5,
                "close": 220.8,
                "volume": 900.0,
                "turnover": 198720.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            },
        ]

    config = config.model_copy(
        update={
            "scoring": config.scoring.model_copy(
                update={
                    "source_priority_order": ["akshare", "baostock"],
                }
            )
        }
    )
    fetcher = MarketDataFetcher(config)
    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_akshare_bars",
        empty_fetch,
    )
    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_baostock_bars",
        fallback_fetch,
    )

    rows, routing = fetcher.fetch_market_bars_with_routing()

    assert rows
    assert rows[0]["source"] == "baostock"
    assert routing["source_selected"] == "baostock"
    assert routing["fallback_triggered"] is True
    assert routing["fallback_reason"] == "EmptyData"


def test_fetcher_skips_unavailable_backup_and_uses_next_source(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "akshare"})})
    config = config.model_copy(
        update={
            "scoring": config.scoring.model_copy(
                update={
                    "source_priority_order": ["akshare", "tushare", "baostock"],
                }
            )
        }
    )
    fetcher = MarketDataFetcher(config)

    class ProxyError(Exception):
        pass

    def failing_fetch(version: str, symbols=None, trade_date=None):
        raise ProxyError("proxy unavailable")

    def unavailable_fetch(version: str, symbols=None, trade_date=None):
        raise RuntimeError("tushare is not installed. Keep using mock source or install tushare first.")

    def baostock_fetch(version: str, symbols=None, trade_date=None, frequency="5", adjustflag="3"):
        return [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 10.0,
                "high": 10.2,
                "low": 9.9,
                "close": 10.1,
                "volume": 5000.0,
                "turnover": 50500.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 1500.0,
                "high": 1502.0,
                "low": 1498.0,
                "close": 1501.0,
                "volume": 600.0,
                "turnover": 900600.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 220.0,
                "high": 221.5,
                "low": 219.5,
                "close": 220.8,
                "volume": 900.0,
                "turnover": 198720.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            },
        ]

    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_akshare_bars",
        failing_fetch,
    )
    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_tushare_bars",
        unavailable_fetch,
    )
    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_baostock_bars",
        baostock_fetch,
    )

    rows, routing = fetcher.fetch_market_bars_with_routing()

    assert rows[0]["source"] == "baostock"
    assert routing["source_selected"] == "baostock"
    assert routing["fallback_triggered"] is True
    assert routing["fallback_reason"] == "SourceUnavailable"
    assert [item["source"] for item in routing["attempt_details"]] == ["akshare", "tushare", "baostock"]


def test_fetcher_can_switch_to_baostock_compatible_source(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "baostock"})})
    config = config.model_copy(update={"scoring": config.scoring.model_copy(update={"fallback_enabled": False})})
    fetcher = MarketDataFetcher(config)

    def fake_fetch_minute_bars(version: str, symbols=None, trade_date=None, frequency="5", adjustflag="3"):
        return [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 35),
                "open": 10.0,
                "high": 10.2,
                "low": 9.9,
                "close": 10.1,
                "volume": 5000.0,
                "turnover": 50500.0,
                "source": "baostock",
                "version": version,
                "quality_status": "raw_5m_backup",
            }
        ]

    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_baostock_bars",
        fake_fetch_minute_bars,
    )
    rows = fetcher.fetch_market_bars()

    assert rows
    assert rows[0]["source"] == "baostock"
    assert rows[0]["quality_status"] == "raw_5m_backup"


def test_fetcher_can_switch_to_tushare_compatible_source(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "tushare"})})
    config = config.model_copy(update={"scoring": config.scoring.model_copy(update={"fallback_enabled": False})})
    fetcher = MarketDataFetcher(config)

    def fake_fetch_minute_bars(version: str, symbols=None, trade_date=None):
        return [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.05,
                "volume": 1200.0,
                "turnover": 12060.0,
                "source": "tushare",
                "version": version,
                "quality_status": "raw_backup",
            }
        ]

    monkeypatch.setattr(
        "a_share_intraday_system.agents.data_agent.fetcher.fetch_tushare_bars",
        fake_fetch_minute_bars,
    )
    rows = fetcher.fetch_market_bars()

    assert rows
    assert rows[0]["source"] == "tushare"
    assert rows[0]["symbol"] == "000001.SZ"


def test_akshare_adapter_maps_realistic_columns() -> None:
    import pandas as pd

    rows = _normalize_hist_min_df(
        raw_symbol="000001",
        version="0.1.0",
        df=pd.DataFrame(
            [
                {
                    "时间": "2026-04-21 09:30:00",
                    "开盘": 10.38,
                    "收盘": 10.40,
                    "最高": 10.41,
                    "最低": 10.37,
                    "成交量": 7174,
                    "成交额": 7446612.0,
                    "均价": 10.38,
                },
                {
                    "时间": "2026-04-21 09:31:00",
                    "开盘": 0.0,
                    "收盘": 10.42,
                    "最高": 10.42,
                    "最低": 10.40,
                    "成交量": 1000,
                    "成交额": 0.0,
                    "均价": 10.41,
                },
            ]
        ),
    )

    assert rows[0]["symbol"] == "000001.SZ"
    assert rows[0]["volume"] == 717400.0
    assert rows[0]["turnover"] == 7446612.0
    assert rows[1]["open"] == rows[0]["close"]
    assert rows[1]["quality_status"] == "degraded_open_fallback"
    assert rows[1]["turnover"] > 0


def test_validator_flags_intraday_gaps_non_trading_and_turnover_anomalies() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 0.0,
                "turnover": 100.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 33),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 220.0,
                "high": 221.0,
                "low": 219.5,
                "close": 220.5,
                "volume": 1000.0,
                "turnover": 220500.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 220.5,
                "high": 221.0,
                "low": 220.0,
                "close": 220.6,
                "volume": 500.0,
                "turnover": 110300.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 12, 0),
                "open": 220.5,
                "high": 221.0,
                "low": 220.0,
                "close": 220.8,
                "volume": 500.0,
                "turnover": 110400.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "300750.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 220.0,
                "high": 221.0,
                "low": 219.5,
                "close": 220.5,
                "volume": 1000.0,
                "turnover": 220500.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
        ]
    )
    report = validator.validate(bars)

    assert report.status == "failed"
    assert "missing_minute_bar_real_gap" in report.risk_flags
    assert "non_trading_bar" in report.risk_flags
    assert "abnormal_turnover" in report.risk_flags
    assert "duplicate_row" in report.risk_flags


def test_baostock_timestamp_parser_uses_hhmmss_segment() -> None:
    from a_share_intraday_system.services.market_data.baostock_adapter import _parse_baostock_timestamp

    timestamp = _parse_baostock_timestamp("2025-04-18", "20250418093500000", "5")

    assert timestamp.hour == 9
    assert timestamp.minute == 35
    assert timestamp.second == 0


def test_validator_accepts_complete_baostock_5m_day() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)

    timestamps: list[datetime] = []
    pointer = datetime(2025, 4, 18, 9, 35)
    while pointer <= datetime(2025, 4, 18, 11, 30):
        timestamps.append(pointer)
        pointer += timedelta(minutes=5)
    pointer = datetime(2025, 4, 18, 13, 5)
    while pointer <= datetime(2025, 4, 18, 15, 0):
        timestamps.append(pointer)
        pointer += timedelta(minutes=5)

    rows = []
    for index, timestamp in enumerate(timestamps):
        price = 10.0 + index * 0.01
        rows.append(
            {
                "symbol": "000001.SZ",
                "timestamp": timestamp,
                "open": price,
                "high": price + 0.02,
                "low": price - 0.02,
                "close": price + 0.01,
                "volume": 1000.0 + index,
                "turnover": (price + 0.01) * (1000.0 + index),
                "source": "baostock",
                "version": "0.2.0",
                "quality_status": "raw_5m_backup",
            }
        )

    bars = cleaner.clean_rows(rows)
    report = validator.validate(bars)

    assert report.status == "passed"
    assert report.payload["bar_count"] == 48
    assert "missing_minute_bar_real_gap" not in report.risk_flags


def test_validator_accepts_akshare_lunch_break_transition() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 11, 30),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 13, 1),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1200.0,
                "turnover": 12000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
        ]
    )
    report = validator.validate(bars)

    assert "missing_minute_bar_source_convention" not in report.risk_flags


def test_validator_marks_known_source_convention_as_warning_only() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 11, 29),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 11, 30),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 13, 1),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1200.0,
                "turnover": 12000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
        ]
    )
    report = validator.validate(bars)

    assert report.status == "passed"
    assert "missing_minute_bar_source_convention" not in report.risk_flags
    assert report.payload["gap_issue_breakdown"].get("missing_minute_bar_source_convention", 0) == 0


def test_validator_marks_configured_source_convention_gap_as_warning() -> None:
    config = load_app_config("dev")
    config = config.model_copy(
        update={
            "scoring": config.scoring.model_copy(
                update={
                    "known_source_conventions": [
                        {
                            "name": "test_source_convention",
                            "previous_time": "09:30",
                            "current_time": "09:32",
                        }
                    ],
                    "known_session_breaks": [],
                    "allowed_edge_gaps": [],
                }
            )
        }
    )
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 32),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
        ]
    )
    report = validator.validate(bars)

    assert report.status == "passed"
    assert "missing_minute_bar_source_convention" in report.risk_flags
    assert report.payload["gap_issue_breakdown"]["missing_minute_bar_source_convention"] == 1


def test_validator_marks_fetch_incomplete_separately() -> None:
    config = load_app_config("dev")
    cleaner = MarketDataCleaner(config)
    validator = MarketDataValidator(config)
    bars = cleaner.clean_rows(
        [
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "000001.SZ",
                "timestamp": datetime(2026, 4, 21, 9, 32),
                "open": 10.0,
                "high": 10.1,
                "low": 9.9,
                "close": 10.0,
                "volume": 1000.0,
                "turnover": 10000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 30),
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.5,
                "volume": 1000.0,
                "turnover": 100500.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 31),
                "open": 100.5,
                "high": 101.0,
                "low": 100.0,
                "close": 100.8,
                "volume": 1000.0,
                "turnover": 100800.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 32),
                "open": 100.8,
                "high": 101.0,
                "low": 100.5,
                "close": 100.9,
                "volume": 1000.0,
                "turnover": 100900.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
            {
                "symbol": "600519.SH",
                "timestamp": datetime(2026, 4, 21, 9, 33),
                "open": 100.9,
                "high": 101.2,
                "low": 100.8,
                "close": 101.0,
                "volume": 1000.0,
                "turnover": 101000.0,
                "source": "akshare",
                "version": "0.2.0",
                "quality_status": "raw",
            },
        ]
    )
    report = validator.validate(bars)

    assert report.status == "failed"
    assert "missing_minute_bar_fetch_incomplete" in report.risk_flags
    assert "000001.SZ" in report.payload["suspected_fetch_incomplete_symbols"]
