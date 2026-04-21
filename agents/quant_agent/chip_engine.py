"""Chip structure proxy engine."""

from __future__ import annotations

from statistics import mean, pstdev

from a_share_intraday_system.agents.quant_agent.schemas import FactorScore
from a_share_intraday_system.shared.base_models import MarketBar, MarketSnapshot
from a_share_intraday_system.shared.config import AppConfig
from a_share_intraday_system.shared.utils import clamp


class ChipStructureEngine:
    """Compute lightweight chip structure proxies."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def score_symbol(self, bars: list[MarketBar], snapshot: MarketSnapshot) -> FactorScore:
        """Score chip structure based on concentration and pressure proxies."""
        closes = [bar.close for bar in bars]
        returns = [(closes[i] - closes[i - 1]) / max(closes[i - 1], 0.01) for i in range(1, len(closes))]
        turnover_rate = snapshot.turnover_rate
        concentration_proxy = 1.0 - clamp((pstdev(returns) if len(returns) > 1 else 0.0) / 0.03)
        overhead_supply_proxy = 1.0 - clamp(max(snapshot.recent_high - closes[-1], 0.0) / max(snapshot.recent_high, 0.01) / 0.08)
        turnover_efficiency_proxy = clamp((closes[-1] - closes[0]) / max(turnover_rate, 0.5) / 0.08)
        float_suitability_proxy = 1.0 - min(abs(snapshot.float_market_cap / 120.0 - 1.0), 1.0)
        intraday_stability = 1.0 - clamp((mean(abs(r) for r in returns) if returns else 0.0) / 0.03)
        turnover_midpoint = mean(
            value for value in [snapshot.rolling_turnover_mid_3d, snapshot.rolling_turnover_mid_5d] if value > 0
        ) if snapshot.rolling_turnover_mid_3d > 0 or snapshot.rolling_turnover_mid_5d > 0 else turnover_rate
        turnover_midpoint_proxy = 1.0 - min(abs(turnover_rate - turnover_midpoint) / max(turnover_midpoint, 1.0), 1.0)
        prior_high_pressure_proxy = 1.0 - clamp(snapshot.prior_high_zone_gap / 0.06)
        trapped_volume_penalty = 1.0 - clamp(snapshot.trapped_volume_pressure / 1.0)
        refined_float_suitability_proxy = 1.0 - min(abs(snapshot.float_market_cap - 150.0) / 180.0, 1.0)
        abnormal_volatility_penalty = 1.0 - clamp(snapshot.abnormal_volatility_level / 0.35)

        score = (
            concentration_proxy * self.config.scoring.chip_components["concentration_proxy"]
            + overhead_supply_proxy * self.config.scoring.chip_components["overhead_supply_proxy"]
            + turnover_efficiency_proxy * self.config.scoring.chip_components["turnover_efficiency_proxy"]
            + float_suitability_proxy * self.config.scoring.chip_components["float_suitability_proxy"]
            + intraday_stability * self.config.scoring.chip_components["intraday_stability_proxy"]
            + turnover_midpoint_proxy * self.config.scoring.chip_components["turnover_midpoint_proxy"]
            + prior_high_pressure_proxy * self.config.scoring.chip_components["prior_high_pressure_proxy"]
            + trapped_volume_penalty * self.config.scoring.chip_components["trapped_volume_penalty"]
            + refined_float_suitability_proxy * self.config.scoring.chip_components["refined_float_suitability_proxy"]
            + abnormal_volatility_penalty * self.config.scoring.chip_components["abnormal_volatility_penalty"]
        )

        reasons = [
            f"筹码集中度代理={concentration_proxy:.2f}",
            f"上方压力代理={overhead_supply_proxy:.2f}",
            f"换手效率代理={turnover_efficiency_proxy:.2f}",
            f"流通盘适配度代理={float_suitability_proxy:.2f}",
            f"分时稳定度代理={intraday_stability:.2f}",
            f"近3-5日换手中枢代理={turnover_midpoint_proxy:.2f}",
            f"前高压力区代理={prior_high_pressure_proxy:.2f}",
            f"巨量套牢区惩罚={1.0 - trapped_volume_penalty:.2f}",
            f"流通市值适配度优化={refined_float_suitability_proxy:.2f}",
            f"异常波动惩罚={1.0 - abnormal_volatility_penalty:.2f}",
        ]
        return FactorScore(value=round(score * 100, 2), reasons=reasons)
