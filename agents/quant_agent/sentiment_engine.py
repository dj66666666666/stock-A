"""Mock sentiment adjustment."""

from __future__ import annotations

from a_share_intraday_system.agents.quant_agent.schemas import FactorScore
from a_share_intraday_system.shared.base_models import SentimentInput
from a_share_intraday_system.shared.config import AppConfig
from a_share_intraday_system.shared.utils import clamp


class SentimentEngine:
    """Use mock sentiment fields as a bounded auxiliary score."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def score_symbol(self, sentiment_input: SentimentInput | None) -> FactorScore:
        """Score sentiment with a credibility penalty."""
        if sentiment_input is None:
            return FactorScore(value=50.0, reasons=["缺少情绪数据，使用中性分。"])

        raw_score = (
            sentiment_input.buzz_score * 0.45
            + sentiment_input.sentiment_score * 0.55
            - sentiment_input.credibility_penalty
        )
        bounded = clamp(raw_score / 100.0) * 100.0
        reasons = [
            f"热度分={sentiment_input.buzz_score:.1f}",
            f"情绪分={sentiment_input.sentiment_score:.1f}",
            f"可信度惩罚={sentiment_input.credibility_penalty:.1f}",
        ]
        return FactorScore(value=round(bounded, 2), reasons=reasons)

