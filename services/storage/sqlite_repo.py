"""SQLite persistence for validated market data."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from a_share_intraday_system.shared.base_models import MarketBar


class SQLiteRepository:
    """Persist validated market bars into sqlite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _initialize(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS market_bars (
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL NOT NULL,
                    turnover REAL NOT NULL,
                    source TEXT NOT NULL,
                    version TEXT NOT NULL,
                    quality_status TEXT NOT NULL
                )
                """
            )
            connection.commit()

    def save_market_bars(self, bars: list[MarketBar]) -> None:
        """Overwrite the sqlite table with the latest validated bars."""
        with sqlite3.connect(self.db_path) as connection:
            connection.execute("DELETE FROM market_bars")
            connection.executemany(
                """
                INSERT INTO market_bars (
                    symbol, timestamp, open, high, low, close,
                    volume, turnover, source, version, quality_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        bar.symbol,
                        bar.timestamp.isoformat(),
                        bar.open,
                        bar.high,
                        bar.low,
                        bar.close,
                        bar.volume,
                        bar.turnover,
                        bar.source,
                        bar.version,
                        bar.quality_status,
                    )
                    for bar in bars
                ],
            )
            connection.commit()

