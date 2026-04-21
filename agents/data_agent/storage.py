"""Store validated market data."""

from __future__ import annotations

from pathlib import Path

from a_share_intraday_system.shared.base_models import MarketBar
from a_share_intraday_system.shared.config import AppConfig
from a_share_intraday_system.shared.utils import ensure_directory
from a_share_intraday_system.services.storage.parquet_repo import ParquetRepository
from a_share_intraday_system.services.storage.sqlite_repo import SQLiteRepository


class MarketDataStorage:
    """Persist validated bars to the configured local storage."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.sqlite_repo = SQLiteRepository(config.paths.data_dir / "market_data.db")
        self.parquet_repo = ParquetRepository(config.paths.data_dir)

    def save(self, bars: list[MarketBar]) -> str:
        """Persist bars and return the destination path."""
        ensure_directory(self.config.paths.data_dir)
        if self.config.storage.mode == "sqlite":
            self.sqlite_repo.save_market_bars(bars)
            return str(self.sqlite_repo.db_path)
        self.parquet_repo.save_market_bars(bars)
        return str(self.parquet_repo.output_file)

