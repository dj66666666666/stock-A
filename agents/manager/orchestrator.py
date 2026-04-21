"""Orchestrate the end-to-end pipeline."""

from __future__ import annotations
from collections import Counter
from datetime import datetime
from statistics import mean
from uuid import uuid4

from a_share_intraday_system.agents.data_agent.cleaner import MarketDataCleaner
from a_share_intraday_system.agents.data_agent.fetcher import MarketDataFetcher, SourceRoutingError
from a_share_intraday_system.agents.data_agent.storage import MarketDataStorage
from a_share_intraday_system.agents.data_agent.validator import MarketDataValidator
from a_share_intraday_system.agents.manager.reporter import ReportWriter
from a_share_intraday_system.agents.manager.schemas import ManagerRunReport, PipelineArtifacts, RunMetadata
from a_share_intraday_system.agents.quant_agent.scoring_engine import ScoringEngine
from a_share_intraday_system.shared.base_models import RunReport
from a_share_intraday_system.shared.config import AppConfig
from a_share_intraday_system.shared.logger import get_logger
from a_share_intraday_system.shared.utils import ensure_directory


LOGGER = get_logger(__name__)


SOURCE_MODE_MAP = {
    "mock_market": "development_baseline",
    "akshare": "primary_free_minute_validation",
    "baostock": "historical_backup_source",
    "tushare": "backup_validation_source",
}


class SystemOrchestrator:
    """Coordinate data, scoring, and reporting modules."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.fetcher = MarketDataFetcher(config)
        self.cleaner = MarketDataCleaner(config)
        self.validator = MarketDataValidator(config)
        self.storage = MarketDataStorage(config)
        self.scoring_engine = ScoringEngine(config)
        self.report_writer = ReportWriter(config)

    def initialize(self) -> dict[str, str]:
        """Create runtime directories."""
        for path in (
            self.config.paths.runtime_dir,
            self.config.paths.data_dir,
            self.config.paths.logs_dir,
            self.config.paths.reports_dir,
        ):
            ensure_directory(path)
        return {
            "runtime_dir": str(self.config.paths.runtime_dir),
            "data_dir": str(self.config.paths.data_dir),
            "logs_dir": str(self.config.paths.logs_dir),
            "reports_dir": str(self.config.paths.reports_dir),
        }

    def run_data_pipeline(self) -> RunReport:
        """Run fetch, clean, validate and store."""
        self.initialize()
        bars, quality_report, data_run_summary = self._run_data_quality_check()
        storage_path = None
        if quality_report.status == "passed":
            storage_path = self.storage.save(bars)
        return RunReport(
            status=quality_report.status,
            summary=quality_report.summary,
            payload={
                "quality_report": quality_report.model_dump(mode="json"),
                "data_run_summary": data_run_summary,
                "storage_path": storage_path,
            },
            risk_flags=quality_report.risk_flags,
            next_action=quality_report.next_action,
        )

    def run_full_pipeline(self) -> ManagerRunReport:
        """Run the full data and quant workflow."""
        self.initialize()
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:8]
        metadata = RunMetadata(
            run_id=run_id,
            started_at=datetime.now(),
            environment=self.config.environment,
            storage_mode=self.config.storage.mode,
        )
        warnings: list[str] = []

        bars, quality_report, data_run_summary = self._run_data_quality_check()
        sentiments = self.fetcher.fetch_sentiment()
        snapshot_map = self.fetcher.fetch_metadata()
        LOGGER.info(
            "data_quality_checked",
            extra={"status": quality_report.status, "issue_count": len(quality_report.issues)},
        )

        if quality_report.status != "passed":
            warnings.append("data_quality_blocked_scoring")
            metadata.warnings = warnings
            metadata.finished_at = datetime.now()
            report = ManagerRunReport(
                status="blocked",
                summary="Data quality failed, scoring pipeline was blocked.",
                payload={
                    "quality_report": quality_report.model_dump(mode="json"),
                    "data_run_summary": data_run_summary,
                },
                risk_flags=quality_report.risk_flags,
                next_action="fix_data_quality",
                metadata=metadata,
                artifacts=PipelineArtifacts(),
            )
            json_path = self.report_writer.write_json(report)
            md_path = self.report_writer.write_markdown(report)
            report.artifacts = PipelineArtifacts(report_json=str(json_path), report_md=str(md_path))
            self._write_latest_pointer(report)
            return report

        data_storage = self.storage.save(bars)
        ranked, backtest = self.scoring_engine.score(bars, sentiments, snapshot_map)
        metadata.finished_at = datetime.now()
        report = ManagerRunReport(
            status="success",
            summary="Full pipeline completed successfully.",
            payload={
                "ranked_watchlist": [candidate.model_dump() for candidate in ranked.payload],
                "backtest": backtest.model_dump(),
                "quality_report": quality_report.model_dump(mode="json"),
                "data_run_summary": data_run_summary,
            },
            risk_flags=ranked.risk_flags + backtest.risk_flags,
            next_action="review_top_candidates_and_report",
            metadata=metadata,
            artifacts=PipelineArtifacts(data_storage=data_storage),
        )
        json_path = self.report_writer.write_json(report)
        md_path = self.report_writer.write_markdown(report)
        report.artifacts = PipelineArtifacts(
            data_storage=data_storage,
            report_json=str(json_path),
            report_md=str(md_path),
        )
        self._write_latest_pointer(report)
        return report

    def run_source_acceptance(
        self,
        run_count: int = 3,
        compare_source: str | None = None,
        trade_date: str | None = None,
        bar_frequency: str | None = None,
    ) -> RunReport:
        """Run repeated real-source validation checks and summarize stability."""
        self.initialize()
        requested_source = self.config.data.source_name
        if requested_source == "mock_market":
            return RunReport(
                status="blocked",
                summary="Source acceptance is intended for real-data sources, not the mock path.",
                payload={
                    "requested_source": requested_source,
                    "run_count": run_count,
                    "trade_date": trade_date,
                    "bar_frequency": bar_frequency,
                },
                risk_flags=["mock_source_not_supported_for_acceptance"],
                next_action="rerun_with_real_source",
            )

        compare_target = compare_source or self._resolve_compare_source(requested_source)
        acceptance_report_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        iterations: list[dict[str, object]] = []
        comparison_rows: list[dict[str, object]] = []
        comparison_errors: list[dict[str, object]] = []
        run_errors: list[dict[str, object]] = []
        selected_source_counts: Counter[str] = Counter()
        fallback_reason_counts: Counter[str] = Counter()
        run_error_counts: Counter[str] = Counter()
        issue_type_counts: Counter[str] = Counter()
        gap_issue_counts: Counter[str] = Counter()
        attempt_status_counts: Counter[str] = Counter()
        attempt_reason_counts: Counter[str] = Counter()
        attempt_status_by_source: dict[str, Counter[str]] = {}
        symbol_issue_counts: Counter[str] = Counter()
        symbol_gap_counts: Counter[str] = Counter()
        suspected_fetch_incomplete_counts: Counter[str] = Counter()
        symbol_bar_count_samples: dict[str, list[int]] = {}
        blocked_runs = 0

        for iteration in range(1, run_count + 1):
            try:
                bars, quality_report, data_run_summary = self._run_data_quality_check(
                    trade_date=trade_date,
                    bar_frequency=bar_frequency,
                )
            except Exception as exc:
                routing_summary = exc.routing_summary if isinstance(exc, SourceRoutingError) else {}
                blocked_runs += 1
                error_name = type(exc).__name__
                run_error_counts[error_name] += 1
                for attempt in routing_summary.get("attempt_details", []):
                    self._collect_attempt_diagnostics(
                        attempt=attempt,
                        attempt_status_counts=attempt_status_counts,
                        attempt_reason_counts=attempt_reason_counts,
                        attempt_status_by_source=attempt_status_by_source,
                    )
                run_errors.append(
                    {
                        "iteration": iteration,
                        "error_type": error_name,
                        "error": str(exc),
                        "attempt_details": routing_summary.get("attempt_details", []),
                    }
                )
                iterations.append(
                    {
                        "iteration": iteration,
                        "status": "fetch_failed",
                        "source_selected": None,
                        "fallback_triggered": False,
                        "fallback_reason": None,
                        "data_quality_issue_count": 0,
                        "gap_issue_breakdown": {},
                        "symbol_bar_counts": {},
                        "suspected_fetch_incomplete_symbols": [],
                        "blocked_scoring": True,
                        "error": str(exc),
                        "attempt_details": routing_summary.get("attempt_details", []),
                    }
                )
                continue

            selected_source = str(data_run_summary.get("source_selected", requested_source))
            selected_source_counts[selected_source] += 1
            if data_run_summary.get("fallback_triggered"):
                fallback_reason = str(data_run_summary.get("fallback_reason") or "unknown")
                fallback_reason_counts[fallback_reason] += 1
            if quality_report.status != "passed":
                blocked_runs += 1
            for attempt in data_run_summary.get("attempt_details", []):
                self._collect_attempt_diagnostics(
                    attempt=attempt,
                    attempt_status_counts=attempt_status_counts,
                    attempt_reason_counts=attempt_reason_counts,
                    attempt_status_by_source=attempt_status_by_source,
                )

            for issue in quality_report.issues:
                issue_type_counts[issue.issue_type] += 1
                symbol_issue_counts[issue.symbol] += 1
                if issue.issue_type.startswith("missing_minute_bar") or issue.issue_type == "symbol_data_gap":
                    symbol_gap_counts[issue.symbol] += 1
                    gap_issue_counts[issue.issue_type] += 1

            for symbol in data_run_summary.get("suspected_fetch_incomplete_symbols", []):
                suspected_fetch_incomplete_counts[str(symbol)] += 1
            for symbol, count in data_run_summary.get("symbol_bar_counts", {}).items():
                symbol_bar_count_samples.setdefault(str(symbol), []).append(int(count))

            iteration_row = {
                "iteration": iteration,
                "status": quality_report.status,
                "source_selected": selected_source,
                "fallback_triggered": bool(data_run_summary.get("fallback_triggered", False)),
                "fallback_reason": data_run_summary.get("fallback_reason"),
                "data_quality_issue_count": int(data_run_summary.get("data_quality_issue_count", 0)),
                "gap_issue_breakdown": data_run_summary.get("gap_issue_breakdown", {}),
                "symbol_bar_counts": data_run_summary.get("symbol_bar_counts", {}),
                "suspected_fetch_incomplete_symbols": data_run_summary.get("suspected_fetch_incomplete_symbols", []),
                "blocked_scoring": bool(data_run_summary.get("blocked_scoring", False)),
                "attempt_details": data_run_summary.get("attempt_details", []),
            }
            iterations.append(iteration_row)

            if compare_target:
                try:
                    _, compare_quality_report, compare_summary = self._run_data_quality_check(
                        source_name=compare_target,
                        trade_date=trade_date,
                        bar_frequency=bar_frequency,
                    )
                    comparison_rows.append(
                        self._build_source_comparison_row(
                            iteration=iteration,
                            primary_summary=data_run_summary,
                            primary_status=quality_report.status,
                            compare_summary=compare_summary,
                            compare_status=compare_quality_report.status,
                        )
                    )
                except Exception as exc:
                    comparison_errors.append(
                        {
                            "iteration": iteration,
                            "compare_source": compare_target,
                            "error": str(exc),
                        }
                    )

        stability_summary = self._build_acceptance_stability_summary(
            run_count=run_count,
            blocked_runs=blocked_runs,
            selected_source_counts=selected_source_counts,
            fallback_reason_counts=fallback_reason_counts,
            run_error_counts=run_error_counts,
            issue_type_counts=issue_type_counts,
            gap_issue_counts=gap_issue_counts,
            attempt_status_counts=attempt_status_counts,
            attempt_reason_counts=attempt_reason_counts,
            attempt_status_by_source=attempt_status_by_source,
            symbol_issue_counts=symbol_issue_counts,
            symbol_gap_counts=symbol_gap_counts,
            suspected_fetch_incomplete_counts=suspected_fetch_incomplete_counts,
            symbol_bar_count_samples=symbol_bar_count_samples,
            run_errors=run_errors,
        )
        comparison_summary = self._build_source_comparison_summary(compare_target, comparison_rows, comparison_errors)
        risk_flags = self._build_acceptance_risk_flags(stability_summary, comparison_summary)
        status = "success" if blocked_runs == 0 else "warning"
        summary = (
            f"Completed {run_count} acceptance run(s) for {requested_source}; "
            f"{blocked_runs} run(s) were blocked by data quality."
        )
        report = RunReport(
            status=status,
            summary=summary,
            payload={
                "requested_source": requested_source,
                "compare_source": compare_target,
                "run_count": run_count,
                "acceptance_report_id": acceptance_report_id,
                "trade_date": trade_date,
                "bar_frequency": bar_frequency,
                "acceptance_mode": "historical_snapshot" if trade_date else "live_realtime_probe",
                "iterations": iterations,
                "stability_summary": stability_summary,
                "source_comparison_summary": comparison_summary,
            },
            risk_flags=risk_flags,
            next_action="review_source_acceptance_summary",
        )
        self.report_writer.write_source_acceptance_json(report)
        self.report_writer.write_source_acceptance_markdown(report)
        return report

    def render_latest_report(self) -> str | None:
        """Rewrite markdown from the latest json report and return the output path."""
        latest = self.report_writer.latest_json_report()
        if latest is None:
            return None
        report = ManagerRunReport.model_validate_json(latest.read_text(encoding="utf-8"))
        path = self.report_writer.write_markdown(report)
        return str(path)

    def get_latest_report_markdown(self) -> str | None:
        """Return the latest report as markdown text for CLI display."""
        return self.report_writer.render_latest_markdown()

    def _write_latest_pointer(self, report: ManagerRunReport) -> None:
        """Store the latest report path for simple local inspection."""
        latest_path = self.config.paths.runtime_dir / "latest_run.json"
        latest_path.write_text(report.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")

    def _run_data_quality_check(
        self,
        source_name: str | None = None,
        trade_date: str | None = None,
        bar_frequency: str | None = None,
    ) -> tuple[list, RunReport, dict[str, object]]:
        """Run one fetch-clean-validate cycle and return the compact runtime summary."""
        fetcher = self.fetcher if source_name is None else MarketDataFetcher(self._build_source_config(source_name))
        raw_rows, routing_summary = fetcher.fetch_market_bars_with_routing(
            trade_date=trade_date,
            bar_frequency=bar_frequency,
        )
        bars = self.cleaner.clean_rows(raw_rows)
        quality_report = self.validator.validate(bars)
        data_run_summary = self._build_data_run_summary(
            bars,
            quality_report,
            blocked_scoring=quality_report.status != "passed",
            routing_summary=routing_summary,
        )
        return bars, quality_report, data_run_summary

    def _build_source_config(self, source_name: str) -> AppConfig:
        """Clone the current app config with a different requested source."""
        return self.config.model_copy(update={"data": self.config.data.model_copy(update={"source_name": source_name})})

    def _resolve_compare_source(self, requested_source: str) -> str | None:
        """Pick the first configured non-mock backup source for acceptance comparison."""
        for source_name in self.config.scoring.source_priority_order:
            if source_name not in {requested_source, "mock_market"}:
                return source_name
        return None

    def _build_acceptance_stability_summary(
        self,
        run_count: int,
        blocked_runs: int,
        selected_source_counts: Counter[str],
        fallback_reason_counts: Counter[str],
        run_error_counts: Counter[str],
        issue_type_counts: Counter[str],
        gap_issue_counts: Counter[str],
        attempt_status_counts: Counter[str],
        attempt_reason_counts: Counter[str],
        attempt_status_by_source: dict[str, Counter[str]],
        symbol_issue_counts: Counter[str],
        symbol_gap_counts: Counter[str],
        suspected_fetch_incomplete_counts: Counter[str],
        symbol_bar_count_samples: dict[str, list[int]],
        run_errors: list[dict[str, object]],
    ) -> dict[str, object]:
        """Aggregate repeated-run stability metrics for fast review."""
        fallback_run_count = sum(fallback_reason_counts.values())
        symbol_stability_rows = []
        for symbol, samples in sorted(symbol_bar_count_samples.items()):
            symbol_stability_rows.append(
                {
                    "symbol": symbol,
                    "sample_count": len(samples),
                    "avg_bar_count": round(mean(samples), 2),
                    "min_bar_count": min(samples),
                    "max_bar_count": max(samples),
                    "gap_issue_count": int(symbol_gap_counts.get(symbol, 0)),
                    "issue_count": int(symbol_issue_counts.get(symbol, 0)),
                    "suspected_fetch_incomplete_hits": int(suspected_fetch_incomplete_counts.get(symbol, 0)),
                }
            )

        return {
            "run_count": run_count,
            "pass_run_count": run_count - blocked_runs,
            "blocked_run_count": blocked_runs,
            "fallback_run_count": fallback_run_count,
            "fallback_rate": round(fallback_run_count / run_count, 4) if run_count else 0.0,
            "selected_source_counts": dict(selected_source_counts),
            "fallback_reason_counts": dict(fallback_reason_counts),
            "run_error_counts": dict(run_error_counts),
            "issue_type_counts": dict(issue_type_counts),
            "gap_issue_counts": dict(gap_issue_counts),
            "attempt_status_counts": dict(attempt_status_counts),
            "attempt_reason_counts": dict(attempt_reason_counts),
            "attempt_status_by_source": {
                source: dict(counter) for source, counter in attempt_status_by_source.items()
            },
            "symbols_most_gap_prone": self._build_ranked_symbol_rows(symbol_gap_counts, symbol_bar_count_samples, top_n=5),
            "symbols_most_issue_prone": self._build_ranked_symbol_rows(symbol_issue_counts, symbol_bar_count_samples, top_n=5),
            "suspected_fetch_incomplete_counts": dict(suspected_fetch_incomplete_counts),
            "run_errors": run_errors,
            "symbol_stability": sorted(
                symbol_stability_rows,
                key=lambda item: (item["gap_issue_count"], item["issue_count"], -item["avg_bar_count"]),
                reverse=True,
            ),
        }

    def _build_ranked_symbol_rows(
        self,
        counter: Counter[str],
        symbol_bar_count_samples: dict[str, list[int]],
        top_n: int,
    ) -> list[dict[str, object]]:
        """Build a compact symbol hotspot ranking for acceptance review."""
        rows: list[dict[str, object]] = []
        for symbol, count in counter.most_common(top_n):
            samples = symbol_bar_count_samples.get(symbol, [])
            rows.append(
                {
                    "symbol": symbol,
                    "count": int(count),
                    "avg_bar_count": round(mean(samples), 2) if samples else 0.0,
                    "min_bar_count": min(samples) if samples else 0,
                    "max_bar_count": max(samples) if samples else 0,
                }
            )
        return rows

    def _build_source_comparison_row(
        self,
        iteration: int,
        primary_summary: dict[str, object],
        primary_status: str,
        compare_summary: dict[str, object],
        compare_status: str,
    ) -> dict[str, object]:
        """Compare one primary-source run against one backup-source run."""
        primary_counts = {str(k): int(v) for k, v in primary_summary.get("symbol_bar_counts", {}).items()}
        compare_counts = {str(k): int(v) for k, v in compare_summary.get("symbol_bar_counts", {}).items()}
        all_symbols = sorted(set(primary_counts) | set(compare_counts))
        symbol_bar_delta = {symbol: primary_counts.get(symbol, 0) - compare_counts.get(symbol, 0) for symbol in all_symbols}
        return {
            "iteration": iteration,
            "primary_status": primary_status,
            "primary_selected_source": primary_summary.get("source_selected"),
            "compare_status": compare_status,
            "compare_selected_source": compare_summary.get("source_selected"),
            "primary_total_bars": sum(primary_counts.values()),
            "compare_total_bars": sum(compare_counts.values()),
            "total_bar_delta": sum(primary_counts.values()) - sum(compare_counts.values()),
            "symbol_bar_delta": symbol_bar_delta,
        }

    def _build_source_comparison_summary(
        self,
        compare_source: str | None,
        comparison_rows: list[dict[str, object]],
        comparison_errors: list[dict[str, object]],
    ) -> dict[str, object]:
        """Summarize primary-vs-backup source differences across acceptance runs."""
        if not compare_source or (not comparison_rows and not comparison_errors):
            return {
                "compare_source": compare_source,
                "comparison_enabled": False,
                "iterations_compared": 0,
                "comparison_errors": [],
            }

        primary_selected_counts: Counter[str] = Counter()
        compare_selected_counts: Counter[str] = Counter()
        total_bar_deltas: list[int] = []
        symbol_delta_samples: dict[str, list[int]] = {}

        for row in comparison_rows:
            primary_selected_counts[str(row.get("primary_selected_source", "unknown"))] += 1
            compare_selected_counts[str(row.get("compare_selected_source", "unknown"))] += 1
            total_bar_deltas.append(int(row.get("total_bar_delta", 0)))
            for symbol, delta in dict(row.get("symbol_bar_delta", {})).items():
                symbol_delta_samples.setdefault(str(symbol), []).append(int(delta))

        return {
            "compare_source": compare_source,
            "comparison_enabled": bool(comparison_rows),
            "iterations_compared": len(comparison_rows),
            "primary_selected_source_counts": dict(primary_selected_counts),
            "compare_selected_source_counts": dict(compare_selected_counts),
            "avg_total_bar_delta": round(mean(total_bar_deltas), 2) if total_bar_deltas else 0.0,
            "max_abs_total_bar_delta": max((abs(value) for value in total_bar_deltas), default=0),
            "symbol_bar_delta_summary": [
                {
                    "symbol": symbol,
                    "avg_bar_delta": round(mean(samples), 2),
                    "max_abs_bar_delta": max(abs(value) for value in samples),
                }
                for symbol, samples in sorted(symbol_delta_samples.items())
            ],
            "iteration_rows": comparison_rows,
            "comparison_errors": comparison_errors,
        }

    def _build_acceptance_risk_flags(
        self,
        stability_summary: dict[str, object],
        comparison_summary: dict[str, object],
    ) -> list[str]:
        """Generate lightweight risk flags for source acceptance review."""
        risk_flags: list[str] = []
        if float(stability_summary.get("fallback_rate", 0.0)) > 0:
            risk_flags.append("fallback_observed")
        if int(stability_summary.get("blocked_run_count", 0)) > 0:
            risk_flags.append("blocked_runs_detected")
        if dict(stability_summary.get("run_error_counts", {})):
            risk_flags.append("source_fetch_failed")
        if dict(stability_summary.get("gap_issue_counts", {})):
            risk_flags.append("gap_issues_detected")
        if comparison_summary.get("comparison_errors"):
            risk_flags.append("compare_source_unavailable")
        if comparison_summary.get("comparison_enabled") and int(comparison_summary.get("max_abs_total_bar_delta", 0)) > 0:
            risk_flags.append("source_bar_count_difference_detected")
        return risk_flags

    def _collect_attempt_diagnostics(
        self,
        attempt: dict[str, object],
        attempt_status_counts: Counter[str],
        attempt_reason_counts: Counter[str],
        attempt_status_by_source: dict[str, Counter[str]],
    ) -> None:
        """Aggregate one attempt-detail row into compact acceptance diagnostics."""
        source_name = str(attempt.get("source", "unknown"))
        status = str(attempt.get("status", "unknown"))
        classified_reason = str(attempt.get("classified_reason") or "none")
        attempt_status_counts[status] += 1
        if classified_reason != "none":
            attempt_reason_counts[classified_reason] += 1
        if source_name not in attempt_status_by_source:
            attempt_status_by_source[source_name] = Counter()
        attempt_status_by_source[source_name][status] += 1

    def _build_data_run_summary(
        self,
        bars: list,
        quality_report: RunReport,
        blocked_scoring: bool,
        routing_summary: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """Build a compact runtime data summary for reports and debugging."""
        symbol_bar_counts = Counter(bar.symbol for bar in bars)
        issue_counts = Counter(issue.issue_type for issue in getattr(quality_report, "issues", []))
        routing = routing_summary or {}
        selected_source = str(routing.get("source_selected", self.config.data.source_name))
        return {
            "source": selected_source,
            "requested_source": routing.get("requested_source", self.config.data.source_name),
            "source_attempt_order": routing.get("source_attempt_order", [self.config.data.source_name]),
            "source_selected": selected_source,
            "source_mode": SOURCE_MODE_MAP.get(selected_source, "custom_source"),
            "fallback_triggered": routing.get("fallback_triggered", False),
            "fallback_reason": routing.get("fallback_reason"),
            "fallback_from": routing.get("fallback_from"),
            "fallback_to": routing.get("fallback_to"),
            "attempt_details": routing.get("attempt_details", []),
            "trade_date": routing.get("trade_date"),
            "bar_frequency": routing.get("bar_frequency"),
            "fetched_symbol_count": len(symbol_bar_counts),
            "symbol_bar_counts": dict(symbol_bar_counts),
            "data_quality_issue_count": len(getattr(quality_report, "issues", [])),
            "data_quality_issue_counts": dict(issue_counts),
            "gap_issue_breakdown": getattr(quality_report, "payload", {}).get("gap_issue_breakdown", {}),
            "gap_positions_by_symbol": getattr(quality_report, "payload", {}).get("gap_positions_by_symbol", {}),
            "suspected_fetch_incomplete_symbols": getattr(quality_report, "payload", {}).get("suspected_fetch_incomplete_symbols", []),
            "blocked_scoring": blocked_scoring,
        }
