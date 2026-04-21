"""CLI entrypoint for the A-share intraday system."""

from __future__ import annotations

import argparse
import json

from a_share_intraday_system.agents.manager.orchestrator import SystemOrchestrator
from a_share_intraday_system.shared.config import AppConfig, load_app_config
from a_share_intraday_system.shared.logger import get_logger


LOGGER = get_logger(__name__)


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(description="A-share intraday discovery system")
    parser.add_argument(
        "--env",
        default="dev",
        choices=["dev", "prod"],
        help="Configuration profile name.",
    )
    parser.add_argument(
        "--source",
        default="mock",
        choices=["mock", "akshare", "baostock", "tushare"],
        help="Data source override. Default keeps the stable mock pipeline.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init", help="Initialize local runtime directories.")
    subparsers.add_parser("fetch-data", help="Run mock data pipeline only.")
    subparsers.add_parser("score", help="Run end-to-end scoring pipeline.")
    subparsers.add_parser("report", help="Render the latest report to markdown.")
    return parser


def handle_init(config: AppConfig) -> None:
    """Initialize runtime directories."""
    orchestrator = SystemOrchestrator(config=config)
    paths = orchestrator.initialize()
    print(json.dumps({"status": "ok", "paths": paths}, ensure_ascii=False, indent=2))


def handle_fetch_data(config: AppConfig) -> None:
    """Run only the data pipeline."""
    orchestrator = SystemOrchestrator(config=config)
    report = orchestrator.run_data_pipeline()
    print(report.model_dump_json(indent=2, exclude_none=True))


def handle_score(config: AppConfig) -> None:
    """Run the full scoring pipeline."""
    orchestrator = SystemOrchestrator(config=config)
    report = orchestrator.run_full_pipeline()
    print(report.model_dump_json(indent=2, exclude_none=True))


def handle_report(config: AppConfig) -> None:
    """Render and display the latest stored report."""
    orchestrator = SystemOrchestrator(config=config)
    report_path = orchestrator.render_latest_report()
    markdown = orchestrator.get_latest_report_markdown()
    if markdown is None:
        print(json.dumps({"status": "empty", "report_path": None}, ensure_ascii=False, indent=2))
        return
    print(markdown)
    print("")
    print(json.dumps({"status": "ok", "report_path": str(report_path) if report_path else None}, ensure_ascii=False, indent=2))


def main() -> None:
    """CLI main function."""
    parser = build_parser()
    args = parser.parse_args()
    config = load_app_config(args.env)
    source_mapping = {
        "mock": "mock_market",
        "akshare": "akshare",
        "baostock": "baostock",
        "tushare": "tushare",
    }
    source_name = source_mapping[args.source]
    config = config.model_copy(update={"data": config.data.model_copy(update={"source_name": source_name})})
    LOGGER.info(
        "cli_command_received",
        extra={"command": args.command, "env": args.env, "source": args.source},
    )

    handlers = {
        "init": handle_init,
        "fetch-data": handle_fetch_data,
        "score": handle_score,
        "report": handle_report,
    }
    handler = handlers[args.command]
    handler(config)


if __name__ == "__main__":
    main()
