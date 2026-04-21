"""Normalize and clean raw market data."""

from __future__ import annotations

from a_share_intraday_system.shared.base_models import MarketBar
from a_share_intraday_system.shared.config import AppConfig


class MarketDataCleaner:
    """Convert raw input rows into the shared market bar schema."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def clean_rows(self, rows: list[dict]) -> list[MarketBar]:
        """Normalize raw rows into typed market bars."""
        cleaned: list[MarketBar] = []
        for row in rows:
            cleaned.append(
                MarketBar(
                    symbol=str(row["symbol"]),
                    timestamp=row["timestamp"],
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                    turnover=float(row["turnover"]),
                    source=row.get("source", self.config.data.source_name),
                    version=row.get("version", self.config.app_version),
                    quality_status=row.get("quality_status", "raw"),
                )
            )
        return cleaned

