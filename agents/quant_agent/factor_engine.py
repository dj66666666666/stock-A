"""Intraday factor engine."""

from __future__ import annotations

from statistics import mean

from a_share_intraday_system.agents.quant_agent.schemas import FactorScore
from a_share_intraday_system.shared.base_models import MarketBar, MarketSnapshot
from a_share_intraday_system.shared.config import AppConfig
from a_share_intraday_system.shared.utils import clamp


class IntradayFactorEngine:
    """Compute pragmatic intraday strength proxies."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def score_symbol(self, bars: list[MarketBar], snapshot: MarketSnapshot) -> FactorScore:
        """Score a symbol using simple intraday proxies."""
        closes = [bar.close for bar in bars]
        opens = [bar.open for bar in bars]
        highs = [bar.high for bar in bars]
        turnovers = [bar.turnover for bar in bars]
        volumes = [bar.volume for bar in bars]
        last_close = closes[-1]
        prev_close = snapshot.prev_close
        avg_volume = mean(volumes[:-1]) if len(volumes) > 1 else volumes[-1]
        avg_turnover = mean(turnovers[:-1]) if len(turnovers) > 1 else turnovers[-1]
        early_15_bars = bars[: min(3, len(bars))]
        early_30_bars = bars[: min(5, len(bars))]

        volume_ratio = volumes[-1] / max(avg_volume, 1.0)
        price_speed = (last_close - closes[0]) / max(closes[0], 0.01)
        vwap = sum(bar.close * bar.volume for bar in bars) / max(sum(volumes), 1.0)
        above_vwap = 1.0 if last_close >= vwap else 0.0
        morning_high = max(bar.high for bar in bars[: self.config.scoring.early_window_bars])
        breakout = 1.0 if last_close > morning_high else 0.0
        turnover_ratio = turnovers[-1] / max(avg_turnover, 1.0)
        day_return = (last_close - prev_close) / max(prev_close, 0.01)
        opening_strength_15m = (
            (early_15_bars[-1].close - prev_close) / max(prev_close, 0.01) if early_15_bars else 0.0
        )
        opening_strength_30m = (
            (early_30_bars[-1].close - prev_close) / max(prev_close, 0.01) if early_30_bars else 0.0
        )
        relative_strength = day_return - snapshot.benchmark_intraday_return
        session_high = max(highs)
        intraday_drawdown = (session_high - last_close) / max(session_high, 0.01)
        turnover_persistence = sum(1 for turnover in turnovers[1:] if turnover >= avg_turnover) / max(len(turnovers[1:]), 1)
        fade_from_open = max(opens[0] - last_close, 0.0) / max(opens[0], 0.01)

        score = (
            clamp(volume_ratio / 2.5) * self.config.scoring.intraday_components["volume_ratio"]
            + clamp((price_speed + 0.03) / 0.06)
            * self.config.scoring.intraday_components["price_speed"]
            + above_vwap * self.config.scoring.intraday_components["vwap_relationship"]
            + breakout * self.config.scoring.intraday_components["early_high_breakout"]
            + clamp(turnover_ratio / 2.0)
            * self.config.scoring.intraday_components["turnover_expansion"]
            + clamp((opening_strength_15m + 0.02) / 0.04)
            * self.config.scoring.intraday_components["opening_strength_15m"]
            + clamp((opening_strength_30m + 0.03) / 0.06)
            * self.config.scoring.intraday_components["opening_strength_30m"]
            + clamp((relative_strength + 0.03) / 0.06)
            * self.config.scoring.intraday_components["relative_strength"]
            + (1.0 - clamp(intraday_drawdown / 0.04))
            * self.config.scoring.intraday_components["drawdown_penalty"]
            + clamp(turnover_persistence)
            * self.config.scoring.intraday_components["turnover_persistence"]
            + (1.0 - clamp(fade_from_open / 0.04))
            * self.config.scoring.intraday_components["fade_penalty"]
        )

        reasons = [
            f"量比代理={volume_ratio:.2f}",
            f"日内涨速={price_speed:.2%}",
            f"VWAP关系={'站上' if above_vwap else '跌破'}",
            f"早盘高点突破={'是' if breakout else '否'}",
            f"近期分时成交额放大={turnover_ratio:.2f}",
            f"相对昨收收益={day_return:.2%}",
            f"开盘前15分钟强弱代理={opening_strength_15m:.2%}",
            f"开盘前30分钟强弱代理={opening_strength_30m:.2%}",
            f"相对强度代理={relative_strength:.2%}",
            f"分时回撤惩罚={intraday_drawdown:.2%}",
            f"成交额持续性代理={turnover_persistence:.2f}",
            f"高开低走惩罚={fade_from_open:.2%}",
        ]
        return FactorScore(value=round(score * 100, 2), reasons=reasons)
