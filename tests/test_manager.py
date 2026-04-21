from __future__ import annotations

from datetime import datetime

from a_share_intraday_system.agents.manager.orchestrator import SystemOrchestrator
from a_share_intraday_system.agents.manager.reporter import ReportWriter
from a_share_intraday_system.shared.config import load_app_config


def test_manager_blocks_when_data_quality_fails(monkeypatch) -> None:
    config = load_app_config("dev")
    orchestrator = SystemOrchestrator(config)

    def broken_rows_with_routing():
        return (
            [
                {
                    "symbol": "000001.SZ",
                    "timestamp": datetime(2026, 4, 21, 9, 31),
                    "open": 10.0,
                    "high": 9.0,
                    "low": 10.2,
                    "close": 10.1,
                    "volume": 1000.0,
                    "turnover": 10000.0,
                    "source": "mock",
                    "version": "0.1.0",
                    "quality_status": "raw",
                }
            ],
            {
                "requested_source": "mock_market",
                "source_attempt_order": ["mock_market"],
                "source_selected": "mock_market",
                "fallback_triggered": False,
                "fallback_reason": None,
                "fallback_from": None,
                "fallback_to": None,
            },
        )

    monkeypatch.setattr(orchestrator.fetcher, "fetch_market_bars_with_routing", broken_rows_with_routing)
    report = orchestrator.run_full_pipeline()

    assert report.status == "blocked"
    assert report.next_action == "fix_data_quality"
    assert "data_quality_blocked_scoring" in report.metadata.warnings


def test_report_writer_renders_top_candidates_table() -> None:
    config = load_app_config("dev")
    orchestrator = SystemOrchestrator(config)
    report = orchestrator.run_full_pipeline()
    markdown = ReportWriter(config).render_markdown_lines(report)

    assert any("## Top Candidates" in line for line in markdown)
    assert any("| symbol | total_score |" in line for line in markdown)
    assert any("## Data Quality Summary" in line for line in markdown)
    assert any("source:" in line for line in markdown)
    assert any("source_mode:" in line for line in markdown)
    assert any("### Source Routing Summary" in line for line in markdown)
    assert any("requested_source:" in line for line in markdown)
    assert any("source_selected:" in line for line in markdown)
    assert any("fallback_triggered:" in line for line in markdown)
    assert any("fallback_reason:" in line for line in markdown)
    assert any("fetched_symbol_count:" in line for line in markdown)
    assert any("gap_issue_breakdown:" in line for line in markdown)
    assert any("suspected_fetch_incomplete_symbols:" in line for line in markdown)
    assert any("blocked_scoring:" in line for line in markdown)
    assert any("## Backtest Summary" in line for line in markdown)
    assert any("### Total Score Top N" in line for line in markdown)
    assert any("### Intraday Strength Top N" in line for line in markdown)
    assert any("### Chip Structure Top N" in line for line in markdown)
    assert any("### Sentiment Top N" in line for line in markdown)
    assert any("## Divergence Watchlist" in line for line in markdown)
    assert any("## Sector / Theme Research Views" in line for line in markdown)
    assert any("### Theme Top N by Average Total Score" in line for line in markdown)
    assert any("## Theme Divergence Watchlist" in line for line in markdown)
    assert any("## Main Theme Research View" in line for line in markdown)
    assert any("## Main Theme Rotation Summary" in line for line in markdown)
    assert any("## Intraday Action Cards" in line for line in markdown)
    assert any("## Multi-Theme Overlap Watchlist" in line for line in markdown)
    assert any("rotation_rank" in line for line in markdown)
    assert any("rotation_priority_score" in line for line in markdown)
    assert any("focus_action" in line for line in markdown)
    assert any("action_focus" in line for line in markdown)
    assert any("action_risk" in line for line in markdown)
    assert any("action_note" in line for line in markdown)


def test_report_writer_builds_structured_research_views() -> None:
    config = load_app_config("dev")
    orchestrator = SystemOrchestrator(config)
    report = orchestrator.run_full_pipeline()
    payload = report.payload if isinstance(report.payload, dict) else {}
    research_views = ReportWriter(config)._build_research_views(payload)

    assert "total_score_top_n" in research_views
    assert "intraday_strength_top_n" in research_views
    assert "chip_structure_top_n" in research_views
    assert "sentiment_top_n" in research_views
    assert "divergence_watchlist" in research_views
    assert "theme_top_n_by_average_total_score" in research_views
    assert "theme_top_n_by_candidate_count" in research_views
    assert "theme_leaders" in research_views
    assert "theme_average_sub_scores" in research_views
    assert "theme_divergence_watchlist" in research_views
    assert "main_theme_research_view" in research_views
    assert "main_theme_rotation_summary" in research_views
    assert "intraday_action_cards" in research_views
    assert "multi_theme_overlap_watchlist" in research_views
    assert research_views["total_score_top_n"]
    assert all("rotation_rank" in row for row in research_views["main_theme_rotation_summary"])
    assert all("rotation_priority_score" in row for row in research_views["main_theme_rotation_summary"])
    assert all("focus_action" in row for row in research_views["main_theme_rotation_summary"])
    assert research_views["intraday_action_cards"]
    assert all("action_focus" in row for row in research_views["intraday_action_cards"])
    assert all("action_risk" in row for row in research_views["intraday_action_cards"])
    assert all("action_note" in row for row in research_views["intraday_action_cards"])


def test_manager_includes_data_run_summary_in_payload() -> None:
    config = load_app_config("dev")
    orchestrator = SystemOrchestrator(config)
    report = orchestrator.run_full_pipeline()
    payload = report.payload if isinstance(report.payload, dict) else {}

    assert "data_run_summary" in payload
    assert payload["data_run_summary"]["source"] == config.data.source_name
    assert payload["data_run_summary"]["requested_source"] == config.data.source_name
    assert payload["data_run_summary"]["source_selected"] == config.data.source_name
    assert payload["data_run_summary"]["source_mode"] == "development_baseline"
    assert payload["data_run_summary"]["fallback_triggered"] is False
    assert payload["data_run_summary"]["source_attempt_order"] == [config.data.source_name]
    assert payload["data_run_summary"]["fetched_symbol_count"] >= 1
    assert isinstance(payload["data_run_summary"]["symbol_bar_counts"], dict)
    assert "gap_issue_breakdown" in payload["data_run_summary"]
    assert "suspected_fetch_incomplete_symbols" in payload["data_run_summary"]
