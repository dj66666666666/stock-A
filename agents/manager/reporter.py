"""Render and persist pipeline reports."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from statistics import mean, pstdev

from a_share_intraday_system.agents.manager.schemas import ManagerRunReport
from a_share_intraday_system.shared.base_models import RunReport
from a_share_intraday_system.shared.config import AppConfig
from a_share_intraday_system.shared.utils import ensure_directory


class ReportWriter:
    """Persist reports to json and markdown."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        ensure_directory(self.config.paths.reports_dir)

    def write_json(self, report: ManagerRunReport) -> Path:
        """Write report as json."""
        path = self.config.paths.reports_dir / f"{report.metadata.run_id}.json"
        serialized = report.model_dump(mode="json", exclude_none=True)
        if isinstance(serialized.get("payload"), dict):
            serialized["payload"]["research_views"] = self._build_research_views(serialized["payload"])
        path.write_text(json.dumps(serialized, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_markdown(self, report: ManagerRunReport) -> Path:
        """Write report as markdown."""
        path = self.config.paths.reports_dir / f"{report.metadata.run_id}.md"
        path.write_text("\n".join(self.render_markdown_lines(report)), encoding="utf-8")
        return path

    def write_source_acceptance_json(self, report: RunReport) -> Path:
        """Write a source acceptance report as json."""
        path = self.config.paths.reports_dir / self._source_acceptance_filename("json", report)
        path.write_text(report.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")
        return path

    def write_source_acceptance_markdown(self, report: RunReport) -> Path:
        """Write a source acceptance report as markdown."""
        path = self.config.paths.reports_dir / self._source_acceptance_filename("md", report)
        path.write_text("\n".join(self.render_source_acceptance_lines(report)), encoding="utf-8")
        return path

    def latest_json_report(self) -> Path | None:
        """Return the latest json report if present."""
        latest_pointer = self.config.paths.runtime_dir / "latest_run.json"
        if latest_pointer.exists():
            return latest_pointer
        candidates = sorted(
            self.config.paths.reports_dir.glob("*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
        return candidates[0] if candidates else None

    def render_latest_markdown(self) -> str | None:
        """Return the latest report rendered as markdown text."""
        latest = self.latest_json_report()
        if latest is None:
            return None
        report = ManagerRunReport.model_validate_json(latest.read_text(encoding="utf-8"))
        return "\n".join(self.render_markdown_lines(report))

    def render_markdown_lines(self, report: ManagerRunReport) -> list[str]:
        """Build a human-readable markdown report."""
        payload = report.payload if isinstance(report.payload, dict) else {}
        ranked_watchlist = payload.get("ranked_watchlist", [])
        quality_report = payload.get("quality_report", {})
        data_run_summary = payload.get("data_run_summary", {})
        backtest = payload.get("backtest", {})
        research_views = self._build_research_views(payload)

        lines = [
            "# Run Report",
            "",
            "## Overview",
            "",
            f"- status: {report.status}",
            f"- summary: {report.summary}",
            f"- next_action: {report.next_action}",
            f"- run_id: {report.metadata.run_id}",
            f"- environment: {report.metadata.environment}",
            f"- storage_mode: {report.metadata.storage_mode}",
            f"- warnings: {', '.join(report.metadata.warnings) if report.metadata.warnings else 'none'}",
            "",
            "## Configuration Summary",
            "",
            f"- source_name: {self.config.data.source_name}",
            f"- storage_mode: {self.config.storage.mode}",
            (
                "- factor_weights: "
                f"intraday={self.config.scoring.weights.get('intraday_strength', 0.0):.0%}, "
                f"chip={self.config.scoring.weights.get('chip_structure', 0.0):.0%}, "
                f"sentiment={self.config.scoring.weights.get('sentiment', 0.0):.0%}, "
                f"valuation={self.config.scoring.weights.get('valuation_risk', 0.0):.0%}"
            ),
            f"- report_top_n: {self.config.scoring.report_top_n}",
            f"- primary_theme_selection_mode: {self.config.scoring.primary_theme_selection_mode}",
            f"- overlap_watchlist_min_theme_count: {self.config.scoring.overlap_watchlist_min_theme_count}",
            f"- strong_theme_score_threshold: {self.config.scoring.strong_theme_score_threshold}",
            f"- strong_theme_intraday_threshold: {self.config.scoring.strong_theme_intraday_threshold}",
            "",
            "## Data Quality Summary",
            "",
            f"- status: {quality_report.get('status', 'n/a')}",
            f"- summary: {quality_report.get('summary', 'n/a')}",
            f"- source: {data_run_summary.get('source', quality_report.get('payload', {}).get('source', 'n/a'))}",
            f"- source_mode: {data_run_summary.get('source_mode', 'n/a')}",
            f"- fetched_symbol_count: {data_run_summary.get('fetched_symbol_count', quality_report.get('payload', {}).get('symbol_count', 'n/a'))}",
            f"- symbol_bar_counts: {data_run_summary.get('symbol_bar_counts', quality_report.get('payload', {}).get('symbol_bar_counts', {}))}",
            f"- issue_count: {quality_report.get('payload', {}).get('issue_count', 'n/a')}",
            f"- issue_counts_by_type: {data_run_summary.get('data_quality_issue_counts', quality_report.get('payload', {}).get('issue_counts_by_type', {}))}",
            f"- gap_issue_breakdown: {data_run_summary.get('gap_issue_breakdown', quality_report.get('payload', {}).get('gap_issue_breakdown', {}))}",
            f"- suspected_fetch_incomplete_symbols: {data_run_summary.get('suspected_fetch_incomplete_symbols', quality_report.get('payload', {}).get('suspected_fetch_incomplete_symbols', []))}",
            f"- blocked_scoring: {data_run_summary.get('blocked_scoring', quality_report.get('status') != 'passed')}",
            "",
            "### Source Routing Summary",
            "",
            f"- requested_source: {data_run_summary.get('requested_source', self.config.data.source_name)}",
            f"- source_selected: {data_run_summary.get('source_selected', data_run_summary.get('source', 'n/a'))}",
            f"- source_mode: {data_run_summary.get('source_mode', 'n/a')}",
            f"- fallback_triggered: {data_run_summary.get('fallback_triggered', False)}",
            f"- fallback_reason: {data_run_summary.get('fallback_reason', 'none')}",
            f"- source_attempt_order: {data_run_summary.get('source_attempt_order', [self.config.data.source_name])}",
            "",
            "## Backtest Summary",
            "",
            f"- status: {backtest.get('status', 'n/a')}",
            f"- summary: {backtest.get('summary', 'n/a')}",
        ]
        if isinstance(backtest.get("payload"), dict):
            lines.extend(
                [
                    f"- top_n: {backtest['payload'].get('top_n', 'n/a')}",
                    f"- top_avg_forward_return: {backtest['payload'].get('top_avg_forward_return', 'n/a')}",
                    f"- universe_avg_forward_return: {backtest['payload'].get('universe_avg_forward_return', 'n/a')}",
                    f"- alpha_spread: {backtest['payload'].get('alpha_spread', 'n/a')}",
                ]
            )

        lines.extend(["", "## Top Candidates", ""])
        if ranked_watchlist:
            lines.extend(self._render_candidates_table(ranked_watchlist[: self.config.scoring.report_top_n]))
            lines.extend(["", "## Research Views", ""])
            lines.extend(self._render_factor_views(research_views))
            lines.extend(["", "## Divergence Watchlist", ""])
            lines.extend(self._render_divergence_watchlist(research_views))
            lines.extend(["", "## Sector / Theme Research Views", ""])
            lines.extend(self._render_theme_views(research_views))
            lines.extend(["", "## Theme Divergence Watchlist", ""])
            lines.extend(self._render_theme_divergence_watchlist(research_views))
            lines.extend(["", "## Main Theme Research View", ""])
            lines.extend(self._render_main_theme_view(research_views))
            lines.extend(["", "## Main Theme Rotation Summary", ""])
            lines.extend(self._render_main_theme_rotation_summary(research_views))
            lines.extend(["", "## Intraday Action Cards", ""])
            lines.extend(self._render_intraday_action_cards(research_views))
            lines.extend(["", "## Multi-Theme Overlap Watchlist", ""])
            lines.extend(self._render_overlap_watchlist(research_views))
            lines.extend(["", "## Detailed Candidate Blocks", ""])
            for candidate in ranked_watchlist[: self.config.scoring.report_top_n]:
                lines.extend(self._render_candidate_detail(candidate))
        else:
            lines.append("No ranked candidates available.")

        lines.extend(["", "## Risk Flags", ""])
        lines.extend([f"- {flag}" for flag in report.risk_flags] or ["- none"])
        return lines

    def render_source_acceptance_lines(self, report: RunReport) -> list[str]:
        """Render a repeated-run source acceptance summary in markdown."""
        payload = report.payload if isinstance(report.payload, dict) else {}
        stability = payload.get("stability_summary", {})
        comparison = payload.get("source_comparison_summary", {})
        iterations = payload.get("iterations", [])

        lines = [
            "# Source Acceptance Report",
            "",
            "## Overview",
            "",
            f"- status: {report.status}",
            f"- summary: {report.summary}",
            f"- requested_source: {payload.get('requested_source', 'n/a')}",
            f"- compare_source: {payload.get('compare_source', 'n/a')}",
            f"- run_count: {payload.get('run_count', 'n/a')}",
            f"- acceptance_mode: {payload.get('acceptance_mode', 'n/a')}",
            f"- trade_date: {payload.get('trade_date', 'n/a')}",
            f"- bar_frequency: {payload.get('bar_frequency', 'n/a')}",
            f"- next_action: {report.next_action}",
            "",
            "## Stability Summary",
            "",
            f"- pass_run_count: {stability.get('pass_run_count', 0)}",
            f"- blocked_run_count: {stability.get('blocked_run_count', 0)}",
            f"- fallback_run_count: {stability.get('fallback_run_count', 0)}",
            f"- fallback_rate: {stability.get('fallback_rate', 0.0)}",
            f"- selected_source_counts: {stability.get('selected_source_counts', {})}",
            f"- fallback_reason_counts: {stability.get('fallback_reason_counts', {})}",
            f"- run_error_counts: {stability.get('run_error_counts', {})}",
            f"- attempt_status_counts: {stability.get('attempt_status_counts', {})}",
            f"- attempt_reason_counts: {stability.get('attempt_reason_counts', {})}",
            f"- attempt_status_by_source: {stability.get('attempt_status_by_source', {})}",
            f"- issue_type_counts: {stability.get('issue_type_counts', {})}",
            f"- gap_issue_counts: {stability.get('gap_issue_counts', {})}",
            "",
            "## Gap Hotspots",
            "",
        ]
        lines.extend(self._render_source_acceptance_rank_table(stability.get("symbols_most_gap_prone", []), "gap"))
        lines.extend(["", "## Symbol Stability", ""])
        lines.extend(self._render_symbol_stability_table(stability.get("symbol_stability", [])))
        lines.extend(["", "## Source Comparison", ""])
        lines.extend(self._render_source_comparison_table(comparison))
        lines.extend(["", "## Iteration Details", ""])
        lines.extend(self._render_acceptance_iteration_table(iterations))
        lines.extend(["", "## Attempt Diagnostics", ""])
        lines.extend(self._render_acceptance_attempt_details(iterations))
        lines.extend(["", "## Risk Flags", ""])
        lines.extend([f"- {flag}" for flag in report.risk_flags] or ["- none"])
        return lines

    def _source_acceptance_filename(self, extension: str, report: RunReport) -> str:
        """Build a stable filename for source acceptance artifacts."""
        payload = report.payload if isinstance(report.payload, dict) else {}
        source_name = str(payload.get("requested_source", "unknown_source"))
        timestamp = str(payload.get("acceptance_report_id", datetime.now().strftime("%Y%m%d_%H%M%S")))
        return f"source_acceptance_{source_name}_{timestamp}.{extension}"

    def _render_source_acceptance_rank_table(self, rows: list[dict], label: str) -> list[str]:
        """Render one compact hotspot table for source acceptance."""
        if not rows:
            return ["No hotspot symbols detected."]
        lines = [
            f"| symbol | {label}_count | avg_bar_count | min_bar_count | max_bar_count |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('symbol', 'n/a')} | {row.get('count', 'n/a')} | "
                f"{row.get('avg_bar_count', 'n/a')} | {row.get('min_bar_count', 'n/a')} | "
                f"{row.get('max_bar_count', 'n/a')} |"
            )
        return lines

    def _render_symbol_stability_table(self, rows: list[dict]) -> list[str]:
        """Render per-symbol repeated-run stability statistics."""
        if not rows:
            return ["No symbol stability samples available."]
        lines = [
            "| symbol | sample_count | avg_bar_count | min_bar_count | max_bar_count | gap_issue_count | issue_count | suspected_fetch_incomplete_hits |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('symbol', 'n/a')} | {row.get('sample_count', 'n/a')} | "
                f"{row.get('avg_bar_count', 'n/a')} | {row.get('min_bar_count', 'n/a')} | "
                f"{row.get('max_bar_count', 'n/a')} | {row.get('gap_issue_count', 'n/a')} | "
                f"{row.get('issue_count', 'n/a')} | {row.get('suspected_fetch_incomplete_hits', 'n/a')} |"
            )
        return lines

    def _render_source_comparison_table(self, comparison: dict) -> list[str]:
        """Render source comparison summary for acceptance review."""
        if not comparison.get("comparison_enabled"):
            lines = ["Source comparison was not enabled for this acceptance run."]
            errors = comparison.get("comparison_errors", [])
            if errors:
                lines.append("")
                lines.append(f"- comparison_errors: {errors}")
            return lines
        lines = [
            f"- compare_source: {comparison.get('compare_source', 'n/a')}",
            f"- iterations_compared: {comparison.get('iterations_compared', 0)}",
            f"- primary_selected_source_counts: {comparison.get('primary_selected_source_counts', {})}",
            f"- compare_selected_source_counts: {comparison.get('compare_selected_source_counts', {})}",
            f"- avg_total_bar_delta: {comparison.get('avg_total_bar_delta', 0.0)}",
            f"- max_abs_total_bar_delta: {comparison.get('max_abs_total_bar_delta', 0)}",
            f"- comparison_errors: {comparison.get('comparison_errors', [])}",
            "",
        ]
        rows = comparison.get("symbol_bar_delta_summary", [])
        if not rows:
            lines.append("No symbol-level bar deltas detected.")
            return lines
        lines.extend(
            [
                "| symbol | avg_bar_delta | max_abs_bar_delta |",
                "| --- | ---: | ---: |",
            ]
        )
        for row in rows:
            lines.append(
                f"| {row.get('symbol', 'n/a')} | {row.get('avg_bar_delta', 'n/a')} | "
                f"{row.get('max_abs_bar_delta', 'n/a')} |"
            )
        return lines

    def _render_acceptance_iteration_table(self, rows: list[dict]) -> list[str]:
        """Render repeated-run iteration details."""
        if not rows:
            return ["No acceptance iterations recorded."]
        lines = [
            "| iteration | status | source_selected | fallback_triggered | fallback_reason | data_quality_issue_count | blocked_scoring |",
            "| ---: | --- | --- | --- | --- | ---: | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('iteration', 'n/a')} | {row.get('status', 'n/a')} | "
                f"{row.get('source_selected', 'n/a')} | {row.get('fallback_triggered', 'n/a')} | "
                f"{row.get('fallback_reason', 'none') or 'none'} | {row.get('data_quality_issue_count', 'n/a')} | "
                f"{row.get('blocked_scoring', 'n/a')} |"
            )
        return lines

    def _render_acceptance_attempt_details(self, rows: list[dict]) -> list[str]:
        """Render per-iteration source-attempt diagnostics."""
        if not rows:
            return ["No attempt diagnostics recorded."]
        lines: list[str] = []
        for row in rows:
            lines.extend([f"### Iteration {row.get('iteration', 'n/a')}", ""])
            attempts = row.get("attempt_details", [])
            if not attempts:
                lines.append("No source attempts captured.")
                lines.append("")
                continue
            lines.extend(
                [
                    "| source | status | classified_reason | row_count | returned_symbol_count | quality_status_counts | error_type | error_message |",
                    "| --- | --- | --- | ---: | ---: | --- | --- | --- |",
                ]
            )
            for attempt in attempts:
                lines.append(
                    f"| {attempt.get('source', 'n/a')} | {attempt.get('status', 'n/a')} | "
                    f"{attempt.get('classified_reason', 'none') or 'none'} | {attempt.get('row_count', 0)} | "
                    f"{attempt.get('returned_symbol_count', 0)} | {attempt.get('quality_status_counts', {})} | "
                    f"{attempt.get('error_type', 'none') or 'none'} | {attempt.get('error_message', 'none') or 'none'} |"
                )
            lines.append("")
        return lines[:-1] if lines else lines

    def _render_candidates_table(self, candidates: list[dict]) -> list[str]:
        """Render a compact table for top candidates."""
        lines = [
            "| symbol | total_score | intraday_strength | chip_structure | sentiment | valuation_risk | primary_theme | themes | risk_flags |",
            "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
        ]
        for item in candidates:
            sub_scores = item.get("sub_scores", {})
            risk_flags = ", ".join(item.get("risk_flags", [])) or "none"
            themes = ", ".join(item.get("theme_tags", [])) or "none"
            lines.append(
                f"| {item.get('symbol', 'n/a')} | {item.get('total_score', 'n/a')} | "
                f"{sub_scores.get('intraday_strength', 'n/a')} | {sub_scores.get('chip_structure', 'n/a')} | "
                f"{sub_scores.get('sentiment', 'n/a')} | {sub_scores.get('valuation_risk', 'n/a')} | "
                f"{item.get('primary_theme', 'n/a')} | {themes} | {risk_flags} |"
            )
        return lines

    def _render_candidate_detail(self, candidate: dict) -> list[str]:
        """Render detailed candidate sections for manual review."""
        sub_scores = candidate.get("sub_scores", {})
        reasons = candidate.get("reasons", [])
        risk_flags = candidate.get("risk_flags", [])
        return [
            "",
            f"### {candidate.get('symbol', 'n/a')}",
            "",
            f"- total_score: {candidate.get('total_score', 'n/a')}",
            f"- intraday_strength: {sub_scores.get('intraday_strength', 'n/a')}",
            f"- chip_structure: {sub_scores.get('chip_structure', 'n/a')}",
            f"- sentiment: {sub_scores.get('sentiment', 'n/a')}",
            f"- valuation_risk: {sub_scores.get('valuation_risk', 'n/a')}",
            f"- sector_tags: {', '.join(candidate.get('sector_tags', [])) or 'none'}",
            f"- theme_tags: {', '.join(candidate.get('theme_tags', [])) or 'none'}",
            f"- primary_theme: {candidate.get('primary_theme', '未归因主线')}",
            f"- reasons: {'；'.join(reasons) if reasons else 'none'}",
            f"- risk_flags: {', '.join(risk_flags) if risk_flags else 'none'}",
        ]

    def _build_research_views(self, payload: dict) -> dict[str, list[dict]]:
        """Build structured ranking and aggregation views for research use."""
        ranked_watchlist = payload.get("ranked_watchlist", [])
        top_n = self.config.scoring.report_top_n
        theme_views = self._build_theme_views(ranked_watchlist)
        main_theme_views = self._build_main_theme_views(ranked_watchlist)
        rotation_summary = self._build_main_theme_rotation_summary(main_theme_views)
        overlap_watchlist = self._build_overlap_watchlist(ranked_watchlist)
        action_cards = self._build_intraday_action_cards(rotation_summary)
        return {
            "total_score_top_n": self._rank_candidates(
                ranked_watchlist,
                "total_score",
                "总分领先，适合作为盘中和盘后优先查看列表。",
                top_n,
            ),
            "intraday_strength_top_n": self._rank_candidates(
                ranked_watchlist,
                "intraday_strength",
                "分时强度占优，更适合盘中临场扫盘。",
                top_n,
            ),
            "chip_structure_top_n": self._rank_candidates(
                ranked_watchlist,
                "chip_structure",
                "筹码结构更稳，更适合观察承接与持续性。",
                top_n,
            ),
            "sentiment_top_n": self._rank_candidates(
                ranked_watchlist,
                "sentiment",
                "情绪热度更高，用于辅助确认题材热度。",
                top_n,
            ),
            "divergence_watchlist": self._build_divergence_candidates(ranked_watchlist),
            "theme_top_n_by_average_total_score": theme_views["theme_top_n_by_average_total_score"],
            "theme_top_n_by_candidate_count": theme_views["theme_top_n_by_candidate_count"],
            "theme_leaders": theme_views["theme_leaders"],
            "theme_average_sub_scores": theme_views["theme_average_sub_scores"],
            "theme_divergence_watchlist": theme_views["theme_divergence_watchlist"],
            "main_theme_research_view": main_theme_views,
            "main_theme_rotation_summary": rotation_summary,
            "intraday_action_cards": action_cards,
            "multi_theme_overlap_watchlist": overlap_watchlist,
        }

    def _rank_candidates(self, candidates: list[dict], key_name: str, description: str, limit: int) -> list[dict]:
        """Return a compact ranking view for one metric."""

        def metric_value(candidate: dict) -> float:
            if key_name == "total_score":
                return float(candidate.get("total_score", 0.0))
            return float(candidate.get("sub_scores", {}).get(key_name, 0.0))

        ranked = sorted(candidates, key=metric_value, reverse=True)[:limit]
        rows: list[dict] = []
        for candidate in ranked:
            sub_scores = candidate.get("sub_scores", {})
            rows.append(
                {
                    "symbol": candidate.get("symbol", "n/a"),
                    "total_score": candidate.get("total_score", 0.0),
                    "intraday_strength": sub_scores.get("intraday_strength", 0.0),
                    "chip_structure": sub_scores.get("chip_structure", 0.0),
                    "sentiment": sub_scores.get("sentiment", 0.0),
                    "valuation_risk": sub_scores.get("valuation_risk", 0.0),
                    "risk_flags": candidate.get("risk_flags", []),
                    "note": self._build_view_note(key_name, description, sub_scores),
                }
            )
        return rows

    def _build_view_note(self, key_name: str, description: str, sub_scores: dict) -> str:
        """Build a short explanation for one ranking row."""
        if key_name == "total_score":
            return description
        score = sub_scores.get(key_name, 0.0)
        return f"{description} 当前该维度分数为 {score}。"

    def _build_divergence_candidates(self, candidates: list[dict]) -> list[dict]:
        """Build candidate-level divergence watchlist."""
        output: list[dict] = []
        threshold = self.config.scoring.divergence_score_gap_threshold
        weak_sentiment = self.config.scoring.divergence_weak_sentiment_threshold
        risk_flag_alert_count = self.config.scoring.divergence_risk_flag_alert_count

        for candidate in candidates:
            sub_scores = candidate.get("sub_scores", {})
            intraday = float(sub_scores.get("intraday_strength", 0.0))
            chip = float(sub_scores.get("chip_structure", 0.0))
            sentiment = float(sub_scores.get("sentiment", 0.0))
            total = float(candidate.get("total_score", 0.0))
            risk_flags = candidate.get("risk_flags", [])
            tags: list[str] = []
            notes: list[str] = []

            if intraday - chip >= threshold:
                tags.append("intraday_high_chip_weak")
                notes.append("分时强度明显强于筹码结构，适合观察冲高后的承接。")
            if chip >= intraday and chip >= 75 and sentiment <= weak_sentiment:
                tags.append("chip_high_sentiment_weak")
                notes.append("筹码结构较稳但情绪偏弱，适合观察是否存在预期差。")
            if total >= 70 and len(risk_flags) >= risk_flag_alert_count:
                tags.append("high_total_many_risks")
                notes.append("总分不低但风险标记偏多，需要更谨慎复核。")

            if tags:
                output.append(
                    {
                        "symbol": candidate.get("symbol", "n/a"),
                        "total_score": total,
                        "intraday_strength": intraday,
                        "chip_structure": chip,
                        "sentiment": sentiment,
                        "valuation_risk": float(sub_scores.get("valuation_risk", 0.0)),
                        "risk_flags": risk_flags,
                        "divergence_tags": tags,
                        "note": "；".join(notes),
                    }
                )
        return output

    def _build_theme_views(self, candidates: list[dict]) -> dict[str, list[dict]]:
        """Aggregate candidates by theme tags."""
        grouped: dict[str, list[dict]] = {}
        for candidate in candidates:
            tags = candidate.get("theme_tags", []) or ["未分类题材"]
            for theme in tags:
                grouped.setdefault(theme, []).append(candidate)

        summaries = [self._summarize_theme(theme_name, theme_candidates) for theme_name, theme_candidates in grouped.items()]
        by_avg_score = sorted(summaries, key=lambda item: item["avg_total_score"], reverse=True)
        by_count = sorted(summaries, key=lambda item: (item["candidate_count"], item["avg_total_score"]), reverse=True)
        leaders = [self._extract_theme_leader(item) for item in by_avg_score[: self.config.scoring.report_top_n]]
        avg_sub_scores = [
            {
                "theme_name": item["theme_name"],
                "candidate_count": item["candidate_count"],
                "avg_total_score": item["avg_total_score"],
                "top_symbol": item["top_symbol"],
                "top_symbol_score": item["top_symbol_score"],
                "avg_intraday_strength": item["avg_intraday_strength"],
                "avg_chip_structure": item["avg_chip_structure"],
                "note": item["note"],
            }
            for item in by_avg_score[: self.config.scoring.report_top_n]
        ]
        return {
            "theme_top_n_by_average_total_score": by_avg_score[: self.config.scoring.report_top_n],
            "theme_top_n_by_candidate_count": by_count[: self.config.scoring.report_top_n],
            "theme_leaders": leaders,
            "theme_average_sub_scores": avg_sub_scores,
            "theme_divergence_watchlist": self._build_theme_divergence_watchlist(summaries),
        }

    def _summarize_theme(self, theme_name: str, candidates: list[dict]) -> dict:
        """Summarize one theme group."""
        total_scores = [float(candidate.get("total_score", 0.0)) for candidate in candidates]
        intraday_scores = [float(candidate.get("sub_scores", {}).get("intraday_strength", 0.0)) for candidate in candidates]
        chip_scores = [float(candidate.get("sub_scores", {}).get("chip_structure", 0.0)) for candidate in candidates]
        top_candidate = max(candidates, key=lambda item: float(item.get("total_score", 0.0)))
        risk_flag_count = sum(len(candidate.get("risk_flags", [])) for candidate in candidates)
        score_dispersion = pstdev(total_scores) if len(total_scores) > 1 else 0.0
        return {
            "theme_name": theme_name,
            "candidate_count": len(candidates),
            "avg_total_score": round(mean(total_scores), 2),
            "top_symbol": top_candidate.get("symbol", "n/a"),
            "top_symbol_score": round(float(top_candidate.get("total_score", 0.0)), 2),
            "avg_intraday_strength": round(mean(intraday_scores), 2),
            "avg_chip_structure": round(mean(chip_scores), 2),
            "risk_flag_ratio": round(risk_flag_count / max(len(candidates), 1), 2),
            "score_dispersion": round(score_dispersion, 2),
            "note": self._build_theme_note(theme_name, top_candidate.get("symbol", "n/a")),
        }

    def _build_theme_note(self, theme_name: str, leader: str) -> str:
        """Build a short note for one theme."""
        return f"{theme_name} 当前由 {leader} 领涨，适合结合分时强度和承接持续跟踪。"

    def _extract_theme_leader(self, summary: dict) -> dict:
        """Return leader-focused theme row."""
        return {
            "theme_name": summary["theme_name"],
            "candidate_count": summary["candidate_count"],
            "avg_total_score": summary["avg_total_score"],
            "top_symbol": summary["top_symbol"],
            "top_symbol_score": summary["top_symbol_score"],
            "avg_intraday_strength": summary["avg_intraday_strength"],
            "avg_chip_structure": summary["avg_chip_structure"],
            "note": f"{summary['theme_name']} 的领涨股是 {summary['top_symbol']}，值得优先跟踪扩散与承接。",
        }

    def _build_theme_divergence_watchlist(self, summaries: list[dict]) -> list[dict]:
        """Build theme-level divergence watchlist."""
        output: list[dict] = []
        for summary in summaries:
            tags: list[str] = []
            notes: list[str] = []
            if summary["avg_total_score"] >= 70 and summary["score_dispersion"] >= self.config.scoring.theme_dispersion_threshold:
                tags.append("high_theme_score_high_dispersion")
                notes.append("板块平均总分较高，但内部离散度偏大。")
            if summary["candidate_count"] >= 2 and summary["risk_flag_ratio"] >= self.config.scoring.theme_risk_flag_ratio_threshold:
                tags.append("many_candidates_many_risks")
                notes.append("板块候选较多，但风险标记偏多。")
            if summary["avg_intraday_strength"] >= 78 and summary["avg_chip_structure"] <= self.config.scoring.theme_chip_strength_floor:
                tags.append("intraday_strong_chip_average")
                notes.append("板块分时偏强，但筹码结构整体一般。")
            if tags:
                output.append(
                    {
                        "theme_name": summary["theme_name"],
                        "candidate_count": summary["candidate_count"],
                        "avg_total_score": summary["avg_total_score"],
                        "top_symbol": summary["top_symbol"],
                        "top_symbol_score": summary["top_symbol_score"],
                        "avg_intraday_strength": summary["avg_intraday_strength"],
                        "avg_chip_structure": summary["avg_chip_structure"],
                        "note": "；".join(notes),
                        "divergence_tags": tags,
                    }
                )
        return output

    def _build_main_theme_views(self, candidates: list[dict]) -> list[dict]:
        """Aggregate candidates by primary theme to create the de-duplicated mainline view."""
        grouped: dict[str, list[dict]] = {}
        for candidate in candidates:
            grouped.setdefault(candidate.get("primary_theme", "未归因主线"), []).append(candidate)

        rows: list[dict] = []
        for theme_name, theme_candidates in grouped.items():
            total_scores = [float(candidate.get("total_score", 0.0)) for candidate in theme_candidates]
            intraday_scores = [float(candidate.get("sub_scores", {}).get("intraday_strength", 0.0)) for candidate in theme_candidates]
            chip_scores = [float(candidate.get("sub_scores", {}).get("chip_structure", 0.0)) for candidate in theme_candidates]
            leader = max(theme_candidates, key=lambda item: float(item.get("total_score", 0.0)))
            risk_flag_count = sum(len(candidate.get("risk_flags", [])) for candidate in theme_candidates)
            score_dispersion = pstdev(total_scores) if len(total_scores) > 1 else 0.0
            risk_flag_ratio = risk_flag_count / max(len(theme_candidates), 1)
            rows.append(
                {
                    "theme_name": theme_name,
                    "unique_candidate_count": len(theme_candidates),
                    "avg_total_score": round(mean(total_scores), 2),
                    "theme_leader": leader.get("symbol", "n/a"),
                    "leader_score": round(float(leader.get("total_score", 0.0)), 2),
                    "avg_intraday_strength": round(mean(intraday_scores), 2),
                    "avg_chip_structure": round(mean(chip_scores), 2),
                    "score_dispersion": round(score_dispersion, 2),
                    "risk_flag_ratio": round(risk_flag_ratio, 2),
                    "theme_note": f"{theme_name} 是去重后的主线归因结果，适合用于主线级别复盘。",
                }
            )
        return sorted(rows, key=lambda item: item["avg_total_score"], reverse=True)[: self.config.scoring.report_top_n]

    def _build_main_theme_rotation_summary(self, main_theme_rows: list[dict]) -> list[dict]:
        """Assign labels, rank, and focus priority for each primary theme."""
        rows: list[dict] = []
        for row in main_theme_rows:
            label, note = self._label_main_theme_rotation(row)
            priority_score = self._compute_rotation_priority_score(row, label)
            rows.append(
                {
                    **row,
                    "rotation_label": label,
                    "rotation_note": note,
                    "rotation_priority_score": round(priority_score, 2),
                }
            )

        label_priority = self.config.scoring.rotation_label_priority
        ranked = sorted(
            rows,
            key=lambda item: (
                label_priority.get(item["rotation_label"], 0),
                item["rotation_priority_score"],
            ),
            reverse=True,
        )

        focus_cutoff = self.config.scoring.focus_action_rank_cutoff
        output: list[dict] = []
        for index, row in enumerate(ranked, start=1):
            output.append(
                {
                    **row,
                    "rotation_rank": index,
                    "focus_action": self._select_focus_action(index, focus_cutoff),
                }
            )
        return output

    def _label_main_theme_rotation(self, row: dict) -> tuple[str, str]:
        """Label one primary theme as strong, observe, or weakening."""
        avg_total = float(row["avg_total_score"])
        leader_score = float(row["leader_score"])
        avg_intraday = float(row["avg_intraday_strength"])
        candidate_count = int(row["unique_candidate_count"])
        dispersion = float(row["score_dispersion"])
        risk_ratio = float(row["risk_flag_ratio"])

        if (
            avg_total >= self.config.scoring.strong_theme_score_threshold
            and avg_intraday >= self.config.scoring.strong_theme_intraday_threshold
            and risk_ratio < self.config.scoring.weakening_theme_risk_ratio_threshold
        ):
            return (
                "强主线",
                f"平均总分 {avg_total:.2f}、龙头分数 {leader_score:.2f}、盘中强度 {avg_intraday:.2f} 同时偏强。",
            )

        if (
            dispersion >= self.config.scoring.weakening_theme_dispersion_threshold
            or risk_ratio >= self.config.scoring.weakening_theme_risk_ratio_threshold
        ):
            return (
                "弱化主线",
                f"离散度 {dispersion:.2f} 或风险占比 {risk_ratio:.2f} 偏高，主线一致性正在走弱。",
            )

        if candidate_count >= self.config.scoring.observing_theme_candidate_floor:
            return (
                "观察主线",
                f"主线仍有关注度，但平均总分 {avg_total:.2f} 和盘中强度 {avg_intraday:.2f} 仍需继续确认。",
            )

        return ("观察主线", "当前样本偏少，先列入观察。")

    def _compute_rotation_priority_score(self, row: dict, rotation_label: str) -> float:
        """Compute a lightweight priority score inside the same rotation layer."""
        weights = self.config.scoring.rotation_priority_score_weights
        label_priority = self.config.scoring.rotation_label_priority.get(rotation_label, 0)
        return (
            label_priority * 100.0
            + float(row["avg_total_score"]) * weights.get("avg_total_score", 0.0)
            + float(row["leader_score"]) * weights.get("leader_score", 0.0)
            + float(row["avg_intraday_strength"]) * weights.get("avg_intraday_strength", 0.0)
            + float(row["unique_candidate_count"]) * weights.get("unique_candidate_count", 0.0)
            + float(row["risk_flag_ratio"]) * weights.get("risk_flag_ratio", 0.0)
            + float(row["score_dispersion"]) * weights.get("score_dispersion", 0.0)
        )

    def _select_focus_action(self, rank: int, focus_cutoff: dict[str, int]) -> str:
        """Map rank to a simple focus action."""
        if rank <= focus_cutoff.get("重点盯", 1):
            return "重点盯"
        if rank <= focus_cutoff.get("观察跟踪", 2):
            return "观察跟踪"
        return "降低优先级"

    def _build_intraday_action_cards(self, rotation_rows: list[dict]) -> list[dict]:
        """Build intraday action cards from main theme rotation rows."""
        cards: list[dict] = []
        for row in rotation_rows:
            action_focus = self._select_action_focus(row)
            action_risk = self._select_action_risk(row)
            cards.append(
                {
                    "theme_name": row.get("theme_name", "n/a"),
                    "rotation_rank": row.get("rotation_rank", "n/a"),
                    "rotation_label": row.get("rotation_label", "n/a"),
                    "focus_action": row.get("focus_action", "n/a"),
                    "action_focus": action_focus,
                    "action_risk": action_risk,
                    "action_note": self._build_action_note(row, action_focus, action_risk),
                }
            )
        return cards

    def _select_action_focus(self, row: dict) -> str:
        """Generate a lightweight intraday focus action from existing fields."""
        rotation_label = row.get("rotation_label", "")
        focus_action = row.get("focus_action", "")
        avg_intraday = float(row.get("avg_intraday_strength", 0.0))
        score_dispersion = float(row.get("score_dispersion", 0.0))
        leader_gap = float(row.get("leader_score", 0.0)) - float(row.get("avg_total_score", 0.0))
        thresholds = self.config.scoring.action_risk_thresholds

        if rotation_label == "弱化主线":
            return "看风险回避"
        if rotation_label == "强主线" and avg_intraday >= thresholds.get("high_intraday_strength", 82.0):
            return "看突破确认"
        if rotation_label == "强主线" and leader_gap >= self.config.scoring.leader_only_warning_threshold:
            return "看承接"
        if focus_action == "重点盯":
            return "看回封"
        if rotation_label == "观察主线" and score_dispersion >= thresholds.get("high_dispersion", 8.0):
            return "看分歧转一致"
        if focus_action == "观察跟踪":
            return "看扩散跟随"
        return "看承接"

    def _select_action_risk(self, row: dict) -> str:
        """Generate a lightweight intraday risk reminder from existing fields."""
        avg_intraday = float(row.get("avg_intraday_strength", 0.0))
        score_dispersion = float(row.get("score_dispersion", 0.0))
        risk_ratio = float(row.get("risk_flag_ratio", 0.0))
        leader_gap = float(row.get("leader_score", 0.0)) - float(row.get("avg_total_score", 0.0))
        thresholds = self.config.scoring.action_risk_thresholds

        if risk_ratio >= thresholds.get("high_risk_flag_ratio", 0.5):
            return "防风险继续累积"
        if score_dispersion >= thresholds.get("high_dispersion", 8.0):
            return "防分歧扩大"
        if leader_gap >= self.config.scoring.leader_only_warning_threshold:
            return "防龙头独强"
        if avg_intraday >= thresholds.get("high_intraday_strength", 82.0):
            return "防冲高回落"
        return "防高开低走"

    def _build_action_note(self, row: dict, action_focus: str, action_risk: str) -> str:
        """Build a concise action note for manual intraday research."""
        template_key = f"{row.get('rotation_label', '')}_{row.get('focus_action', '')}"
        template = self.config.scoring.action_card_templates.get(
            template_key,
            self.config.scoring.action_card_templates.get("default", "围绕主线强弱和风险变化做轻量跟踪。"),
        )
        return f"{template} 盘中先{action_focus}，同时{action_risk}。"

    def _build_overlap_watchlist(self, candidates: list[dict]) -> list[dict]:
        """Find candidates that hit multiple themes."""
        output: list[dict] = []
        min_theme_count = self.config.scoring.overlap_watchlist_min_theme_count
        for candidate in candidates:
            theme_tags = candidate.get("theme_tags", [])
            if len(theme_tags) < min_theme_count:
                continue
            primary_theme = candidate.get("primary_theme", "未归因主线")
            secondary_themes = [theme for theme in theme_tags if theme != primary_theme]
            output.append(
                {
                    "symbol": candidate.get("symbol", "n/a"),
                    "primary_theme": primary_theme,
                    "secondary_themes": secondary_themes,
                    "total_score": candidate.get("total_score", 0.0),
                    "risk_flags": candidate.get("risk_flags", []),
                    "note": f"同时命中多个题材，当前主线归因到 {primary_theme}，其余题材保留作辅助观察。",
                }
            )
        return sorted(output, key=lambda item: item["total_score"], reverse=True)

    def _render_factor_views(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render multiple ranking views for quick human scanning."""
        sections = [
            ("### Total Score Top N", research_views.get("total_score_top_n", [])),
            ("### Intraday Strength Top N", research_views.get("intraday_strength_top_n", [])),
            ("### Chip Structure Top N", research_views.get("chip_structure_top_n", [])),
            ("### Sentiment Top N", research_views.get("sentiment_top_n", [])),
        ]
        lines: list[str] = []
        for title, rows in sections:
            lines.extend([title, ""])
            if rows:
                lines.extend(self._render_research_table(rows))
            else:
                lines.append("No candidates available.")
            lines.append("")
        return lines[:-1] if lines else lines

    def _render_research_table(self, rows: list[dict]) -> list[str]:
        """Render one compact research table."""
        lines = [
            "| symbol | total_score | intraday | chip | sentiment | valuation | note |",
            "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('symbol', 'n/a')} | {row.get('total_score', 'n/a')} | "
                f"{row.get('intraday_strength', 'n/a')} | {row.get('chip_structure', 'n/a')} | "
                f"{row.get('sentiment', 'n/a')} | {row.get('valuation_risk', 'n/a')} | {row.get('note', 'n/a')} |"
            )
        return lines

    def _render_divergence_watchlist(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render candidate-level divergence watchlist table."""
        rows = research_views.get("divergence_watchlist", [])
        if not rows:
            return ["No divergence candidates triggered."]
        lines = [
            "| symbol | divergence_tags | total_score | intraday | chip | sentiment | risk_flags | note |",
            "| --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('symbol', 'n/a')} | {', '.join(row.get('divergence_tags', []))} | "
                f"{row.get('total_score', 'n/a')} | {row.get('intraday_strength', 'n/a')} | "
                f"{row.get('chip_structure', 'n/a')} | {row.get('sentiment', 'n/a')} | "
                f"{', '.join(row.get('risk_flags', [])) or 'none'} | {row.get('note', 'n/a')} |"
            )
        return lines

    def _render_theme_views(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render theme-level research views."""
        sections = [
            ("### Theme Top N by Average Total Score", research_views.get("theme_top_n_by_average_total_score", [])),
            ("### Theme Top N by Candidate Count", research_views.get("theme_top_n_by_candidate_count", [])),
            ("### Theme Leaders", research_views.get("theme_leaders", [])),
            ("### Theme Average Sub Scores", research_views.get("theme_average_sub_scores", [])),
        ]
        lines: list[str] = []
        for title, rows in sections:
            lines.extend([title, ""])
            if rows:
                lines.extend(self._render_theme_table(rows))
            else:
                lines.append("No theme aggregates available.")
            lines.append("")
        return lines[:-1] if lines else lines

    def _render_theme_table(self, rows: list[dict]) -> list[str]:
        """Render one theme aggregation table."""
        lines = [
            "| theme_name | candidate_count | avg_total_score | top_symbol | top_symbol_score | avg_intraday_strength | avg_chip_structure | note |",
            "| --- | ---: | ---: | --- | ---: | ---: | ---: | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('theme_name', 'n/a')} | {row.get('candidate_count', 'n/a')} | "
                f"{row.get('avg_total_score', 'n/a')} | {row.get('top_symbol', 'n/a')} | "
                f"{row.get('top_symbol_score', 'n/a')} | {row.get('avg_intraday_strength', 'n/a')} | "
                f"{row.get('avg_chip_structure', 'n/a')} | {row.get('note', 'n/a')} |"
            )
        return lines

    def _render_theme_divergence_watchlist(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render theme-level divergence watchlist."""
        rows = research_views.get("theme_divergence_watchlist", [])
        if not rows:
            return ["No theme divergence signals triggered."]
        lines = [
            "| theme_name | divergence_tags | candidate_count | avg_total_score | top_symbol | avg_intraday_strength | avg_chip_structure | note |",
            "| --- | --- | ---: | ---: | --- | ---: | ---: | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('theme_name', 'n/a')} | {', '.join(row.get('divergence_tags', []))} | "
                f"{row.get('candidate_count', 'n/a')} | {row.get('avg_total_score', 'n/a')} | "
                f"{row.get('top_symbol', 'n/a')} | {row.get('avg_intraday_strength', 'n/a')} | "
                f"{row.get('avg_chip_structure', 'n/a')} | {row.get('note', 'n/a')} |"
            )
        return lines

    def _render_main_theme_view(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render the de-duplicated primary-theme view."""
        rows = research_views.get("main_theme_research_view", [])
        if not rows:
            return ["No main theme aggregates available."]
        lines = [
            "| theme_name | unique_candidate_count | avg_total_score | theme_leader | leader_score | avg_intraday_strength | avg_chip_structure | theme_note |",
            "| --- | ---: | ---: | --- | ---: | ---: | ---: | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('theme_name', 'n/a')} | {row.get('unique_candidate_count', 'n/a')} | "
                f"{row.get('avg_total_score', 'n/a')} | {row.get('theme_leader', 'n/a')} | "
                f"{row.get('leader_score', 'n/a')} | {row.get('avg_intraday_strength', 'n/a')} | "
                f"{row.get('avg_chip_structure', 'n/a')} | {row.get('theme_note', 'n/a')} |"
            )
        return lines

    def _render_main_theme_rotation_summary(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render main theme rotation summary."""
        rows = research_views.get("main_theme_rotation_summary", [])
        if not rows:
            return ["No main theme rotation summary available."]
        lines = [
            "| theme_name | rotation_rank | rotation_priority_score | rotation_label | focus_action | avg_total_score | leader_score | avg_intraday_strength | unique_candidate_count | score_dispersion | risk_flag_ratio | rotation_note |",
            "| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('theme_name', 'n/a')} | {row.get('rotation_rank', 'n/a')} | "
                f"{row.get('rotation_priority_score', 'n/a')} | {row.get('rotation_label', 'n/a')} | "
                f"{row.get('focus_action', 'n/a')} | {row.get('avg_total_score', 'n/a')} | "
                f"{row.get('leader_score', 'n/a')} | {row.get('avg_intraday_strength', 'n/a')} | "
                f"{row.get('unique_candidate_count', 'n/a')} | {row.get('score_dispersion', 'n/a')} | "
                f"{row.get('risk_flag_ratio', 'n/a')} | {row.get('rotation_note', 'n/a')} |"
            )
        return lines

    def _render_intraday_action_cards(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render intraday action card view."""
        rows = research_views.get("intraday_action_cards", [])
        if not rows:
            return ["No intraday action cards available."]
        lines = [
            "| theme_name | rotation_rank | rotation_label | focus_action | action_focus | action_risk | action_note |",
            "| --- | ---: | --- | --- | --- | --- | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('theme_name', 'n/a')} | {row.get('rotation_rank', 'n/a')} | "
                f"{row.get('rotation_label', 'n/a')} | {row.get('focus_action', 'n/a')} | "
                f"{row.get('action_focus', 'n/a')} | {row.get('action_risk', 'n/a')} | "
                f"{row.get('action_note', 'n/a')} |"
            )
        return lines

    def _render_overlap_watchlist(self, research_views: dict[str, list[dict]]) -> list[str]:
        """Render multi-theme overlap watchlist."""
        rows = research_views.get("multi_theme_overlap_watchlist", [])
        if not rows:
            return ["No multi-theme overlap candidates triggered."]
        lines = [
            "| symbol | primary_theme | secondary_themes | total_score | risk_flags | note |",
            "| --- | --- | --- | ---: | --- | --- |",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('symbol', 'n/a')} | {row.get('primary_theme', 'n/a')} | "
                f"{', '.join(row.get('secondary_themes', [])) or 'none'} | {row.get('total_score', 'n/a')} | "
                f"{', '.join(row.get('risk_flags', [])) or 'none'} | {row.get('note', 'n/a')} |"
            )
        return lines
