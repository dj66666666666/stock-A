"""Simple local file persistence fallback for validated market data."""

from __future__ import annotations

import json
from pathlib import Path

from a_share_intraday_system.shared.base_models import MarketBar


class ParquetRepository:
    """Persist bars into a line-delimited json file with a parquet-oriented path."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.output_file = self.output_dir / "market_bars.parquet.json"

    def save_market_bars(self, bars: list[MarketBar]) -> None:
        """Save bars as JSON lines for a lightweight local prototype."""
        lines = [json.dumps(bar.model_dump(mode="json"), ensure_ascii=False) for bar in bars]
        self.output_file.write_text("\n".join(lines), encoding="utf-8")

