"""Lightweight valuation and financial risk filter."""

from __future__ import annotations

from a_share_intraday_system.agents.quant_agent.schemas import FactorScore
from a_share_intraday_system.shared.base_models import MarketSnapshot
from a_share_intraday_system.shared.config import AppConfig


class ValuationRiskEngine:
    """Apply light penalties or hard blocks for obvious risk cases."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def score_symbol(self, snapshot: MarketSnapshot) -> FactorScore:
        """Return a valuation-risk factor score."""
        penalty = 0.0
        reasons: list[str] = []
        if snapshot.extreme_valuation_flag:
            penalty += 35.0
            reasons.append("极端估值标记触发惩罚。")
        if snapshot.earnings_risk_flag:
            penalty += 25.0
            reasons.append("财报窗口风险触发惩罚。")
        if snapshot.basic_financial_risk > 0:
            penalty += snapshot.basic_financial_risk * 20.0
            reasons.append(f"基础财务风险占位={snapshot.basic_financial_risk:.2f}")
        score = max(0.0, 100.0 - penalty)
        if not reasons:
            reasons.append("估值与财务风险未见明显异常。")
        return FactorScore(value=round(score, 2), reasons=reasons)

    def should_filter(self, snapshot: MarketSnapshot) -> bool:
        """Hard filter symbols that cross configured risk limits."""
        return bool(
            snapshot.extreme_valuation_flag
            and self.config.scoring.hard_filter_extreme_valuation
        )

