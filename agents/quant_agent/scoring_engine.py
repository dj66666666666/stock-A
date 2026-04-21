"""Combine factor scores into candidate rankings."""

from __future__ import annotations

from collections import defaultdict

from a_share_intraday_system.agents.quant_agent.backtester import RankingBacktester
from a_share_intraday_system.agents.quant_agent.chip_engine import ChipStructureEngine
from a_share_intraday_system.agents.quant_agent.factor_engine import IntradayFactorEngine
from a_share_intraday_system.agents.quant_agent.schemas import BacktestResult, RankedCandidates
from a_share_intraday_system.agents.quant_agent.sentiment_engine import SentimentEngine
from a_share_intraday_system.agents.quant_agent.valuation_filter import ValuationRiskEngine
from a_share_intraday_system.agents.quant_agent.risk_filter import RiskFilter
from a_share_intraday_system.shared.base_models import CandidateScore, MarketBar, MarketSnapshot, SentimentInput
from a_share_intraday_system.shared.config import AppConfig


class ScoringEngine:
    """Generate explainable candidate rankings from trusted inputs."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.intraday_engine = IntradayFactorEngine(config)
        self.chip_engine = ChipStructureEngine(config)
        self.sentiment_engine = SentimentEngine(config)
        self.valuation_engine = ValuationRiskEngine(config)
        self.risk_filter = RiskFilter(config)
        self.backtester = RankingBacktester(config)

    def score(
        self,
        bars: list[MarketBar],
        sentiments: list[SentimentInput],
        metadata: dict[str, MarketSnapshot],
    ) -> tuple[RankedCandidates, BacktestResult]:
        """Score all symbols and return ranking plus evaluation."""
        by_symbol: dict[str, list[MarketBar]] = defaultdict(list)
        for bar in bars:
            by_symbol[bar.symbol].append(bar)

        sentiment_map = {item.symbol: item for item in sentiments}
        candidates: list[CandidateScore] = []
        filtered_out: list[str] = []

        for symbol, symbol_bars in by_symbol.items():
            snapshot = metadata[symbol]
            if self.valuation_engine.should_filter(snapshot):
                filtered_out.append(symbol)
                continue

            intraday = self.intraday_engine.score_symbol(symbol_bars, snapshot)
            chip = self.chip_engine.score_symbol(symbol_bars, snapshot)
            sentiment = self.sentiment_engine.score_symbol(sentiment_map.get(symbol))
            valuation = self.valuation_engine.score_symbol(snapshot)

            total = (
                intraday.value * self.config.scoring.weights["intraday_strength"]
                + chip.value * self.config.scoring.weights["chip_structure"]
                + sentiment.value * self.config.scoring.weights["sentiment"]
                + valuation.value * self.config.scoring.weights["valuation_risk"]
            )
            candidate = CandidateScore(
                symbol=symbol,
                total_score=round(total, 2),
                sub_scores={
                    "intraday_strength": intraday.value,
                    "chip_structure": chip.value,
                    "sentiment": sentiment.value,
                    "valuation_risk": valuation.value,
                },
                sector_tags=snapshot.sector_tags,
                theme_tags=snapshot.theme_tags,
                primary_theme=self._select_primary_theme(snapshot.theme_tags),
                reasons=intraday.reasons + chip.reasons + sentiment.reasons + valuation.reasons,
                risk_flags=[],
            )
            candidates.append(self.risk_filter.apply(candidate, snapshot))

        ranked = sorted(candidates, key=lambda item: item.total_score, reverse=True)
        ranked_result = RankedCandidates(
            status="success",
            summary=f"Scored {len(ranked)} candidate(s); filtered out {len(filtered_out)} symbol(s).",
            payload=ranked,
            risk_flags=(["symbols_filtered"] if filtered_out else []),
            next_action="review_top_candidates",
        )
        backtest = self.backtester.evaluate(ranked, metadata)
        return ranked_result, backtest

    def _select_primary_theme(self, theme_tags: list[str]) -> str:
        """Assign a lightweight and explainable primary theme."""
        if not theme_tags:
            return "未归因主线"

        mode = self.config.scoring.primary_theme_selection_mode
        if mode == "first_tag":
            return theme_tags[0]

        priority_order = self.config.scoring.theme_priority_order
        for theme in priority_order:
            if theme in theme_tags:
                return theme
        return theme_tags[0]
