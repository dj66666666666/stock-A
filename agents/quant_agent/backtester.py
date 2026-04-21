"""Minimal ranking evaluation prototype."""

from __future__ import annotations

from a_share_intraday_system.agents.quant_agent.schemas import BacktestResult
from a_share_intraday_system.shared.base_models import CandidateScore, MarketSnapshot
from a_share_intraday_system.shared.config import AppConfig


class RankingBacktester:
    """Very small ranking effectiveness prototype."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def evaluate(
        self,
        ranked_candidates: list[CandidateScore],
        metadata: dict[str, MarketSnapshot],
    ) -> BacktestResult:
        """Evaluate whether top-ranked names outperform the universe average."""
        if not ranked_candidates:
            return BacktestResult(
                status="empty",
                summary="No candidates available for evaluation.",
                payload={"top_n": 0, "top_avg_forward_return": 0.0, "universe_avg_forward_return": 0.0},
                risk_flags=["no_candidates"],
                next_action="inspect_filters",
            )

        top_n = min(self.config.scoring.backtest_top_n, len(ranked_candidates))
        top_symbols = [candidate.symbol for candidate in ranked_candidates[:top_n]]
        top_avg = sum(metadata[symbol].forward_return for symbol in top_symbols) / top_n
        universe_avg = (
            sum(snapshot.forward_return for snapshot in metadata.values()) / len(metadata)
            if metadata
            else 0.0
        )
        spread = top_avg - universe_avg
        return BacktestResult(
            status="success",
            summary="Minimal backtest prototype computed top-vs-universe forward return spread.",
            payload={
                "top_n": top_n,
                "top_avg_forward_return": round(top_avg, 4),
                "universe_avg_forward_return": round(universe_avg, 4),
                "alpha_spread": round(spread, 4),
            },
            risk_flags=[],
            next_action="compare_multiple_runs",
        )

