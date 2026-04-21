"""Schemas specific to the data agent."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from a_share_intraday_system.shared.base_models import MarketBar


class DataQualityIssue(BaseModel):
    """Single data quality issue."""

    symbol: str
    issue_type: str
    message: str
    severity: str = "error"


class DataQualityReport(BaseModel):
    """Quality report produced after validation."""

    status: str
    summary: str
    payload: dict[str, object]
    risk_flags: list[str] = Field(default_factory=list)
    next_action: str
    issues: list[DataQualityIssue] = Field(default_factory=list)
    checked_at: datetime


class DataBundle(BaseModel):
    """Validated dataset passed to downstream modules."""

    market_bars: list[MarketBar]
    quality_report: DataQualityReport
    storage_path: str | None = None
