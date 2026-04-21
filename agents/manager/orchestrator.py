"""Orchestrate the end-to-end pipeline."""

from __future__ import annotations
from collections import Counter
from datetime import datetime
from uuid import uuid4

from a_share_intraday_system.agents.data_agent.cleaner import MarketDataCleaner
from a_share_intraday_system.agents.data_agent.fetcher import MarketDataFetcher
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
        raw_rows, routing_summary = self.fetcher.fetch_market_bars_with_routing()
        bars = self.cleaner.clean_rows(raw_rows)
        quality_report = self.validator.validate(bars)
        data_run_summary = self._build_data_run_summary(
            bars,
            quality_report,
            blocked_scoring=quality_report.status != "passed",
            routing_summary=routing_summary,
        )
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

        raw_rows, routing_summary = self.fetcher.fetch_market_bars_with_routing()
        sentiments = self.fetcher.fetch_sentiment()
        snapshot_map = self.fetcher.fetch_metadata()
        bars = self.cleaner.clean_rows(raw_rows)
        quality_report = self.validator.validate(bars)
        data_run_summary = self._build_data_run_summary(
            bars,
            quality_report,
            blocked_scoring=quality_report.status != "passed",
            routing_summary=routing_summary,
        )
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
            "fetched_symbol_count": len(symbol_bar_counts),
            "symbol_bar_counts": dict(symbol_bar_counts),
            "data_quality_issue_count": len(getattr(quality_report, "issues", [])),
            "data_quality_issue_counts": dict(issue_counts),
            "gap_issue_breakdown": getattr(quality_report, "payload", {}).get("gap_issue_breakdown", {}),
            "gap_positions_by_symbol": getattr(quality_report, "payload", {}).get("gap_positions_by_symbol", {}),
            "suspected_fetch_incomplete_symbols": getattr(quality_report, "payload", {}).get("suspected_fetch_incomplete_symbols", []),
            "blocked_scoring": blocked_scoring,
        }
