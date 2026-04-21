"""Shared schemas used across agents."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class MarketBar(BaseModel):
    """Standardized minute-level market bar."""

    symbol: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    turnover: float
    source: str
    version: str
    quality_status: str


class SentimentInput(BaseModel):
    """Mock sentiment input placeholder."""

    symbol: str
    buzz_score: float
    sentiment_score: float
    credibility_penalty: float
    source: str
    timestamp: datetime


class CandidateScore(BaseModel):
    """Explainable candidate output."""

    symbol: str
    total_score: float
    sub_scores: dict[str, float]
    sector_tags: list[str] = Field(default_factory=list)
    theme_tags: list[str] = Field(default_factory=list)
    primary_theme: str = "未归因主线"
    reasons: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)


class RunReport(BaseModel):
    """Shared run report format."""

    status: str
    summary: str
    payload: dict | list | str
    risk_flags: list[str] = Field(default_factory=list)
    next_action: str


class MarketSnapshot(BaseModel):
    """Lightweight metadata used by quant scoring."""

    symbol: str
    prev_close: float
    recent_high: float
    turnover_rate: float
    float_market_cap: float
    benchmark_intraday_return: float = 0.0
    open_gap_rate: float = 0.0
    rolling_turnover_mid_3d: float = 0.0
    rolling_turnover_mid_5d: float = 0.0
    prior_high_zone_gap: float = 0.0
    trapped_volume_pressure: float = 0.0
    abnormal_volatility_level: float = 0.0
    sector_tags: list[str] = Field(default_factory=list)
    theme_tags: list[str] = Field(default_factory=list)
    extreme_valuation_flag: bool = False
    earnings_risk_flag: bool = False
    basic_financial_risk: float = 0.0
    forward_return: float = 0.0
