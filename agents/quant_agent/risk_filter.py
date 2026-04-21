"""Additional pragmatic risk filters."""

from __future__ import annotations

from a_share_intraday_system.shared.base_models import CandidateScore, MarketSnapshot
from a_share_intraday_system.shared.config import AppConfig


class RiskFilter:
    """Append warning flags or remove symbols with obvious tradeability issues."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def apply(self, candidate: CandidateScore, snapshot: MarketSnapshot) -> CandidateScore:
        """Enrich candidate with risk flags."""
        if snapshot.turnover_rate < self.config.scoring.minimum_turnover_rate:
            candidate.risk_flags.append("low_turnover_rate")
            candidate.reasons.append("换手率偏低，日内承接可能不足。")
        if snapshot.float_market_cap > self.config.scoring.large_float_cap_threshold:
            candidate.risk_flags.append("large_float_cap")
            candidate.reasons.append("流通盘较大，短线弹性可能受限。")
        if snapshot.basic_financial_risk >= 0.7:
            candidate.risk_flags.append("financial_risk")
            candidate.reasons.append("基础财务风险占位偏高。")
        return candidate

