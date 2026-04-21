from __future__ import annotations

from datetime import datetime

from a_share_intraday_system.agents.manager.orchestrator import SystemOrchestrator
from a_share_intraday_system.agents.manager.reporter import ReportWriter
from a_share_intraday_system.agents.data_agent.schemas import DataQualityIssue
from a_share_intraday_system.shared.config import load_app_config
from a_share_intraday_system.shared.base_models import MarketBar


def test_manager_blocks_when_data_quality_fails(monkeypatch) -> None:
    config = load_app_config("dev")
    orchestrator = SystemOrchestrator(config)

    def broken_rows_with_routing(**_kwargs):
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


def test_source_acceptance_aggregates_fallback_and_gap_statistics(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "akshare"})})
    orchestrator = SystemOrchestrator(config)

    bars = [
        MarketBar(
            symbol="000001.SZ",
            timestamp=datetime(2026, 4, 21, 9, 31),
            open=10.0,
            high=10.1,
            low=9.9,
            close=10.0,
            volume=1000.0,
            turnover=10000.0,
            source="akshare",
            version="0.2.0",
            quality_status="raw",
        )
    ]
    run_queue = [
        (
            bars,
            type(
                "Quality",
                (),
                {
                    "status": "passed",
                    "summary": "ok",
                    "issues": [],
                    "risk_flags": [],
                    "next_action": "proceed",
                    "payload": {"gap_issue_breakdown": {}},
                },
            )(),
            {
                "source_selected": "akshare",
                "fallback_triggered": False,
                "fallback_reason": None,
                "data_quality_issue_count": 0,
                "gap_issue_breakdown": {},
                "symbol_bar_counts": {"000001.SZ": 5},
                "suspected_fetch_incomplete_symbols": [],
                "blocked_scoring": False,
            },
        ),
        (
            bars,
            type(
                "Quality",
                (),
                {
                    "status": "passed",
                    "summary": "compare ok",
                    "issues": [],
                    "risk_flags": [],
                    "next_action": "compare",
                    "payload": {"gap_issue_breakdown": {}},
                },
            )(),
            {
                "source_selected": "baostock",
                "fallback_triggered": False,
                "fallback_reason": None,
                "data_quality_issue_count": 0,
                "gap_issue_breakdown": {},
                "symbol_bar_counts": {"000001.SZ": 4},
                "suspected_fetch_incomplete_symbols": [],
                "blocked_scoring": False,
            },
        ),
        (
            bars,
            type(
                "Quality",
                (),
                {
                    "status": "failed",
                    "summary": "gap",
                    "issues": [
                        DataQualityIssue(
                            symbol="000001.SZ",
                            issue_type="missing_minute_bar_real_gap",
                            message="gap",
                        )
                    ],
                    "risk_flags": ["missing_minute_bar_real_gap"],
                    "next_action": "fix",
                    "payload": {"gap_issue_breakdown": {"missing_minute_bar_real_gap": 1}},
                },
            )(),
            {
                "source_selected": "tushare",
                "fallback_triggered": True,
                "fallback_reason": "ProxyError",
                "data_quality_issue_count": 1,
                "gap_issue_breakdown": {"missing_minute_bar_real_gap": 1},
                "symbol_bar_counts": {"000001.SZ": 3},
                "suspected_fetch_incomplete_symbols": ["000001.SZ"],
                "blocked_scoring": True,
            },
        ),
        (
            bars,
            type(
                "Quality",
                (),
                {
                    "status": "passed",
                    "summary": "compare ok",
                    "issues": [],
                    "risk_flags": [],
                    "next_action": "compare",
                    "payload": {"gap_issue_breakdown": {}},
                },
            )(),
            {
                "source_selected": "baostock",
                "fallback_triggered": False,
                "fallback_reason": None,
                "data_quality_issue_count": 0,
                "gap_issue_breakdown": {},
                "symbol_bar_counts": {"000001.SZ": 4},
                "suspected_fetch_incomplete_symbols": [],
                "blocked_scoring": False,
            },
        ),
    ]

    def fake_run_data_quality_check(source_name=None, trade_date=None, bar_frequency=None):
        return run_queue.pop(0)

    monkeypatch.setattr(orchestrator, "_run_data_quality_check", fake_run_data_quality_check)

    report = orchestrator.run_source_acceptance(run_count=2, compare_source="baostock")
    payload = report.payload if isinstance(report.payload, dict) else {}
    stability = payload["stability_summary"]
    comparison = payload["source_comparison_summary"]

    assert report.status == "warning"
    assert payload["iterations"][1]["fallback_triggered"] is True
    assert payload["iterations"][1]["fallback_reason"] == "ProxyError"
    assert stability["blocked_run_count"] == 1
    assert stability["gap_issue_counts"]["missing_minute_bar_real_gap"] == 1
    assert stability["selected_source_counts"]["tushare"] == 1
    assert stability["suspected_fetch_incomplete_counts"]["000001.SZ"] == 1
    assert comparison["comparison_enabled"] is True
    assert comparison["compare_source"] == "baostock"
    assert comparison["iterations_compared"] == 2


def test_source_acceptance_passes_historical_context(monkeypatch) -> None:
    config = load_app_config("dev")
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": "baostock"})})
    orchestrator = SystemOrchestrator(config)
    captured_calls: list[dict[str, object]] = []

    bars = [
        MarketBar(
            symbol="000001.SZ",
            timestamp=datetime(2025, 4, 18, 9, 35),
            open=11.04,
            high=11.09,
            low=11.03,
            close=11.08,
            volume=4978000.0,
            turnover=55065608.0,
            source="baostock",
            version="0.2.0",
            quality_status="raw_5m_backup",
        )
    ]

    quality_report = type(
        "Quality",
        (),
        {
            "status": "passed",
            "summary": "ok",
            "issues": [],
            "risk_flags": [],
            "next_action": "proceed",
            "payload": {"gap_issue_breakdown": {}},
        },
    )()

    data_run_summary = {
        "source_selected": "baostock",
        "fallback_triggered": False,
        "fallback_reason": None,
        "data_quality_issue_count": 0,
        "gap_issue_breakdown": {},
        "symbol_bar_counts": {"000001.SZ": 1},
        "suspected_fetch_incomplete_symbols": [],
        "blocked_scoring": False,
        "attempt_details": [],
        "trade_date": "2025-04-18",
        "bar_frequency": "5",
    }

    def fake_run_data_quality_check(source_name=None, trade_date=None, bar_frequency=None):
        captured_calls.append(
            {
                "source_name": source_name,
                "trade_date": trade_date,
                "bar_frequency": bar_frequency,
            }
        )
        return bars, quality_report, data_run_summary

    monkeypatch.setattr(orchestrator, "_run_data_quality_check", fake_run_data_quality_check)
    report = orchestrator.run_source_acceptance(run_count=1, compare_source=None, trade_date="2025-04-18", bar_frequency="5")
    payload = report.payload if isinstance(report.payload, dict) else {}

    assert captured_calls[0] == {"source_name": None, "trade_date": "2025-04-18", "bar_frequency": "5"}
    assert all(call["trade_date"] == "2025-04-18" for call in captured_calls)
    assert all(call["bar_frequency"] == "5" for call in captured_calls)
    assert payload["trade_date"] == "2025-04-18"
    assert payload["bar_frequency"] == "5"
    assert payload["acceptance_mode"] == "historical_snapshot"


def test_report_writer_renders_source_acceptance_markdown() -> None:
    config = load_app_config("dev")
    writer = ReportWriter(config)
    from a_share_intraday_system.shared.base_models import RunReport

    report = RunReport(
        status="warning",
        summary="Completed 2 acceptance runs for akshare.",
        payload={
            "requested_source": "akshare",
            "compare_source": "tushare",
            "run_count": 2,
            "acceptance_mode": "historical_snapshot",
            "trade_date": "2025-04-18",
            "bar_frequency": "5",
            "iterations": [
                {
                    "iteration": 1,
                    "status": "passed",
                    "source_selected": "akshare",
                "fallback_triggered": False,
                "fallback_reason": None,
                "data_quality_issue_count": 0,
                "blocked_scoring": False,
                "attempt_details": [
                    {
                        "source": "akshare",
                        "status": "success",
                        "classified_reason": None,
                        "row_count": 5,
                        "returned_symbol_count": 1,
                        "quality_status_counts": {"raw": 5},
                        "error_type": None,
                        "error_message": None,
                    }
                ],
            }
        ],
        "stability_summary": {
            "pass_run_count": 1,
            "blocked_run_count": 1,
            "fallback_run_count": 1,
            "fallback_rate": 0.5,
            "selected_source_counts": {"akshare": 1, "tushare": 1},
            "fallback_reason_counts": {"ProxyError": 1},
            "attempt_status_counts": {"success": 1, "exception": 1},
            "attempt_reason_counts": {"ProxyError": 1},
            "attempt_status_by_source": {"akshare": {"success": 1}},
            "issue_type_counts": {"missing_minute_bar_real_gap": 1},
            "gap_issue_counts": {"missing_minute_bar_real_gap": 1},
            "symbols_most_gap_prone": [{"symbol": "000001.SZ", "count": 1, "avg_bar_count": 4.0, "min_bar_count": 3, "max_bar_count": 5}],
            "symbol_stability": [{"symbol": "000001.SZ", "sample_count": 2, "avg_bar_count": 4.0, "min_bar_count": 3, "max_bar_count": 5, "gap_issue_count": 1, "issue_count": 1, "suspected_fetch_incomplete_hits": 1}],
            },
            "source_comparison_summary": {
                "compare_source": "tushare",
                "comparison_enabled": True,
                "iterations_compared": 1,
                "primary_selected_source_counts": {"akshare": 1},
                "compare_selected_source_counts": {"tushare": 1},
                "avg_total_bar_delta": 1.0,
                "max_abs_total_bar_delta": 1,
                "symbol_bar_delta_summary": [{"symbol": "000001.SZ", "avg_bar_delta": 1.0, "max_abs_bar_delta": 1}],
            },
        },
        risk_flags=["fallback_observed", "gap_issues_detected"],
        next_action="review_source_acceptance_summary",
    )

    markdown = writer.render_source_acceptance_lines(report)

    assert any("# Source Acceptance Report" in line for line in markdown)
    assert any("## Stability Summary" in line for line in markdown)
    assert any("## Source Comparison" in line for line in markdown)
    assert any("| iteration | status | source_selected |" in line for line in markdown)
    assert any("## Attempt Diagnostics" in line for line in markdown)
    assert any("| source | status | classified_reason |" in line for line in markdown)
