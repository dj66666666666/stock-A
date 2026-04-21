"""Fetch market data with a lightweight source-routing fallback."""

from __future__ import annotations

from a_share_intraday_system.services.market_data.akshare_adapter import (
    DEFAULT_SYMBOLS,
    fetch_minute_bars as fetch_akshare_bars,
)
from a_share_intraday_system.services.market_data.baostock_adapter import (
    DEFAULT_SYMBOLS as BAOSTOCK_DEFAULT_SYMBOLS,
    fetch_minute_bars as fetch_baostock_bars,
)
from a_share_intraday_system.services.market_data.mock_source import (
    get_mock_market_data,
    get_mock_metadata,
    get_mock_sentiment_inputs,
)
from a_share_intraday_system.services.market_data.tushare_adapter import (
    DEFAULT_SYMBOLS as TUSHARE_DEFAULT_SYMBOLS,
    fetch_minute_bars as fetch_tushare_bars,
)
from a_share_intraday_system.shared.base_models import MarketSnapshot, SentimentInput
from a_share_intraday_system.shared.config import AppConfig


RoutingSummary = dict[str, object]


class SourceRoutingError(RuntimeError):
    """Raised when all configured sources fail before validation."""

    def __init__(self, message: str, routing_summary: RoutingSummary) -> None:
        super().__init__(message)
        self.routing_summary = routing_summary


class MarketDataFetcher:
    """Fetch raw minute bars and expose source-routing metadata."""

    NETWORK_ERROR_TYPE_MAP = {
        "ProxyError": "ProxyError",
        "ConnectTimeout": "Timeout",
        "ReadTimeout": "Timeout",
        "Timeout": "Timeout",
        "TimeoutError": "Timeout",
        "ConnectionError": "ConnectionError",
        "ConnectionRefusedError": "ConnectionError",
        "ConnectionResetError": "ConnectionError",
    }

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def fetch_market_bars(
        self,
        trade_date: str | None = None,
        bar_frequency: str | None = None,
    ) -> list[dict]:
        """Return market bars only, keeping the old caller contract intact."""
        rows, _ = self.fetch_market_bars_with_routing(trade_date=trade_date, bar_frequency=bar_frequency)
        return rows

    def fetch_market_bars_with_routing(
        self,
        trade_date: str | None = None,
        bar_frequency: str | None = None,
    ) -> tuple[list[dict], RoutingSummary]:
        """Fetch bars with a lightweight pre-validation fallback strategy."""
        requested_source = self.config.data.source_name
        attempt_order = self._resolve_attempt_order(requested_source)
        fallback_enabled = self._is_fallback_enabled(requested_source)
        attempt_errors: list[dict[str, str]] = []
        attempt_details: list[dict[str, object]] = []

        for index, source_name in enumerate(attempt_order):
            try:
                rows = self._fetch_from_source(source_name, trade_date=trade_date, bar_frequency=bar_frequency)
                issue = self._detect_prevalidation_incomplete(rows)
                attempt_details.append(
                    self._build_attempt_detail(
                        source_name=source_name,
                        rows=rows,
                        status="success" if issue is None else "prevalidation_incomplete",
                        classified_reason=issue,
                        trade_date=trade_date,
                        bar_frequency=bar_frequency,
                    )
                )
                if issue is None:
                    return rows, self._build_routing_summary(
                        requested_source=requested_source,
                        attempt_order=attempt_order[: index + 1],
                        selected_source=source_name,
                        fallback_triggered=index > 0,
                        fallback_reason=attempt_errors[-1]["reason"] if attempt_errors else None,
                        fallback_from=requested_source if index > 0 else None,
                        fallback_to=source_name if index > 0 else None,
                        attempt_details=attempt_details,
                        trade_date=trade_date,
                        bar_frequency=bar_frequency,
                    )

                attempt_errors.append({"source": source_name, "reason": issue})
                if not fallback_enabled or not self._is_fallback_issue(issue):
                    return rows, self._build_routing_summary(
                        requested_source=requested_source,
                        attempt_order=attempt_order[: index + 1],
                        selected_source=source_name,
                        fallback_triggered=index > 0,
                        fallback_reason=issue,
                        fallback_from=requested_source if index > 0 else None,
                        fallback_to=source_name if index > 0 else None,
                        attempt_details=attempt_details,
                        trade_date=trade_date,
                        bar_frequency=bar_frequency,
                    )
            except Exception as exc:  # pragma: no cover - branch behavior covered by monkeypatch tests
                issue = self._classify_exception(exc)
                attempt_errors.append({"source": source_name, "reason": issue})
                attempt_details.append(
                    self._build_attempt_detail(
                        source_name=source_name,
                        rows=[],
                        status="exception",
                        classified_reason=issue,
                        error_message=str(exc),
                        error_type=type(exc).__name__,
                        trade_date=trade_date,
                        bar_frequency=bar_frequency,
                    )
                )
                if issue == "SourceUnavailable" and index < len(attempt_order) - 1:
                    continue
                if not fallback_enabled or not self._is_fallback_issue(issue):
                    raise SourceRoutingError(
                        f"{source_name} failed before validation: {issue}",
                        routing_summary={
                            "requested_source": requested_source,
                            "source_attempt_order": attempt_order[: index + 1],
                            "source_selected": None,
                            "fallback_triggered": len(attempt_details) > 1,
                            "fallback_reason": issue,
                            "fallback_from": requested_source if len(attempt_details) > 1 else None,
                            "fallback_to": None,
                            "attempt_details": attempt_details,
                            "trade_date": trade_date,
                            "bar_frequency": bar_frequency,
                        },
                    ) from exc

        last_issue = attempt_errors[-1] if attempt_errors else {"source": requested_source, "reason": "unknown"}
        raise SourceRoutingError(
            "all configured sources failed before validation: "
            f"{last_issue['source']} -> {last_issue['reason']}",
            routing_summary={
                "requested_source": requested_source,
                "source_attempt_order": attempt_order,
                "source_selected": None,
                "fallback_triggered": len(attempt_details) > 1,
                "fallback_reason": last_issue["reason"],
                "fallback_from": requested_source if len(attempt_details) > 1 else None,
                "fallback_to": None,
                "attempt_details": attempt_details,
                "trade_date": trade_date,
                "bar_frequency": bar_frequency,
            },
        )

    def _build_attempt_detail(
        self,
        source_name: str,
        rows: list[dict],
        status: str,
        classified_reason: str | None,
        error_message: str | None = None,
        error_type: str | None = None,
        trade_date: str | None = None,
        bar_frequency: str | None = None,
    ) -> dict[str, object]:
        """Build one structured source-attempt detail for diagnostics."""
        returned_symbols = sorted({str(row.get("symbol")) for row in rows if row.get("symbol")})
        quality_status_counts: dict[str, int] = {}
        for row in rows:
            quality_status = str(row.get("quality_status", "unknown"))
            quality_status_counts[quality_status] = quality_status_counts.get(quality_status, 0) + 1
        return {
            "source": source_name,
            "status": status,
            "classified_reason": classified_reason,
            "row_count": len(rows),
            "returned_symbol_count": len(returned_symbols),
            "returned_symbols": returned_symbols,
            "quality_status_counts": quality_status_counts,
            "error_type": error_type,
            "error_message": error_message,
            "trade_date": trade_date,
            "bar_frequency": bar_frequency,
        }

    def fetch_sentiment(self) -> list[SentimentInput]:
        """Return mock sentiment inputs."""
        return get_mock_sentiment_inputs()

    def fetch_metadata(self) -> dict[str, MarketSnapshot]:
        """Return mock metadata used by scoring."""
        return get_mock_metadata()

    def _resolve_attempt_order(self, requested_source: str) -> list[str]:
        """Build the source attempt order from config without adding mock fallback."""
        priority = [item for item in self.config.scoring.source_priority_order if item]
        exclude = set(self.config.scoring.fallback_exclude_sources)
        if requested_source in exclude:
            return [requested_source]
        ordered = [requested_source]
        for source_name in priority:
            if source_name != requested_source and source_name not in exclude:
                ordered.append(source_name)
        return ordered

    def _is_fallback_enabled(self, requested_source: str) -> bool:
        """Return whether fallback should be used for the requested source."""
        return self.config.scoring.fallback_enabled and requested_source not in set(
            self.config.scoring.fallback_exclude_sources
        )

    def _fetch_from_source(
        self,
        source_name: str,
        trade_date: str | None = None,
        bar_frequency: str | None = None,
    ) -> list[dict]:
        """Dispatch one source fetch without any validator involvement."""
        symbols = list(get_mock_metadata().keys())
        if source_name == "akshare":
            return fetch_akshare_bars(
                symbols=symbols or DEFAULT_SYMBOLS,
                version=self.config.app_version,
                trade_date=trade_date,
            )
        if source_name == "baostock":
            return fetch_baostock_bars(
                symbols=symbols or BAOSTOCK_DEFAULT_SYMBOLS,
                version=self.config.app_version,
                trade_date=trade_date,
                frequency=bar_frequency or "5",
            )
        if source_name == "tushare":
            return fetch_tushare_bars(
                symbols=symbols or TUSHARE_DEFAULT_SYMBOLS,
                version=self.config.app_version,
                trade_date=trade_date,
            )
        return get_mock_market_data(version=self.config.app_version)

    def _detect_prevalidation_incomplete(self, rows: list[dict]) -> str | None:
        """Detect empty or obviously incomplete fetches before formal validation."""
        if not rows:
            return "EmptyData"

        symbols = {str(row.get("symbol", "")) for row in rows if row.get("symbol")}
        if not symbols:
            return "SourceIncomplete"

        expected_symbols = len(get_mock_metadata())
        if expected_symbols and len(symbols) < expected_symbols:
            return "SourceIncomplete"

        return None

    def _classify_exception(self, exc: Exception) -> str:
        """Map adapter/network exceptions into a config-driven fallback reason."""
        for exc_type in type(exc).mro():
            reason = self.NETWORK_ERROR_TYPE_MAP.get(exc_type.__name__)
            if reason:
                return reason

        lowered = str(exc).lower()
        if "proxy" in lowered:
            return "ProxyError"
        if "timeout" in lowered:
            return "Timeout"
        if "connection" in lowered or "disconnected" in lowered:
            return "ConnectionError"
        if "not installed" in lowered or "token is not set" in lowered:
            return "SourceUnavailable"
        return type(exc).__name__

    def _is_fallback_issue(self, issue: str) -> bool:
        """Return whether one pre-validation issue should trigger fallback."""
        return issue in set(self.config.scoring.fallback_on_errors)

    def _build_routing_summary(
        self,
        requested_source: str,
        attempt_order: list[str],
        selected_source: str,
        fallback_triggered: bool,
        fallback_reason: str | None,
        fallback_from: str | None,
        fallback_to: str | None,
        attempt_details: list[dict[str, object]],
        trade_date: str | None,
        bar_frequency: str | None,
    ) -> RoutingSummary:
        """Build a compact routing summary for reporting."""
        return {
            "requested_source": requested_source,
            "source_attempt_order": attempt_order,
            "source_selected": selected_source,
            "fallback_triggered": fallback_triggered,
            "fallback_reason": fallback_reason,
            "fallback_from": fallback_from,
            "fallback_to": fallback_to,
            "attempt_details": attempt_details,
            "trade_date": trade_date,
            "bar_frequency": bar_frequency,
        }
