"""Validate cleaned market data before scoring."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from a_share_intraday_system.agents.data_agent.schemas import DataQualityIssue, DataQualityReport
from a_share_intraday_system.shared.base_models import MarketBar
from a_share_intraday_system.shared.config import AppConfig


class MarketDataValidator:
    """Runs a conservative set of data quality checks."""

    REQUIRED_FIELDS = (
        "symbol",
        "timestamp",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "turnover",
        "source",
        "version",
        "quality_status",
    )
    SYMBOL_GAP_RATIO_THRESHOLD = 0.8
    MIN_BARS_FOR_SYMBOL_GAP_CHECK = 5

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def validate(self, bars: list[MarketBar]) -> DataQualityReport:
        """Validate bars and return a quality report."""
        issues: list[DataQualityIssue] = []
        grouped: dict[str, list[MarketBar]] = defaultdict(list)
        gap_issue_breakdown: dict[str, int] = {}
        gap_positions_by_symbol: dict[str, list[dict[str, object]]] = defaultdict(list)

        for bar in bars:
            grouped[bar.symbol].append(bar)
            self._check_missing_fields(bar, issues)
            self._check_price_logic(bar, issues)
            self._check_volume_turnover(bar, issues)
            self._check_trading_session(bar, issues)

        suspected_fetch_incomplete_symbols = self._detect_suspected_fetch_incomplete_symbols(grouped)
        for symbol, symbol_bars in grouped.items():
            self._check_duplicates(symbol, symbol_bars, issues)
            self._check_timestamp_order(symbol, symbol_bars, issues)
            self._check_missing_intraday_bars(
                symbol=symbol,
                bars=symbol_bars,
                issues=issues,
                suspected_fetch_incomplete_symbols=suspected_fetch_incomplete_symbols,
                gap_issue_breakdown=gap_issue_breakdown,
                gap_positions_by_symbol=gap_positions_by_symbol,
            )

        self._check_symbol_level_data_gap(grouped, issues)

        issue_counts_by_type: dict[str, int] = {}
        for issue in issues:
            issue_counts_by_type[issue.issue_type] = issue_counts_by_type.get(issue.issue_type, 0) + 1

        has_blocking_issue = any(issue.severity == "error" for issue in issues)
        status = "failed" if has_blocking_issue else "passed"
        next_action = "proceed_to_scoring" if status == "passed" else "fix_data_quality"
        summary = (
            f"Validated {len(bars)} bars across {len(grouped)} symbols; "
            f"found {len(issues)} issue(s)."
        )
        payload = {
            "bar_count": len(bars),
            "symbol_count": len(grouped),
            "issue_count": len(issues),
            "source": bars[0].source if bars else self.config.data.source_name,
            "symbol_bar_counts": {symbol: len(symbol_bars) for symbol, symbol_bars in grouped.items()},
            "issue_counts_by_type": issue_counts_by_type,
            "gap_issue_breakdown": gap_issue_breakdown,
            "gap_positions_by_symbol": dict(gap_positions_by_symbol),
            "suspected_fetch_incomplete_symbols": suspected_fetch_incomplete_symbols,
            "issues": [issue.model_dump() for issue in issues],
        }
        risk_flags = sorted({issue.issue_type for issue in issues})
        return DataQualityReport(
            status=status,
            summary=summary,
            payload=payload,
            risk_flags=risk_flags,
            next_action=next_action,
            issues=issues,
            checked_at=datetime.now(),
        )

    def _check_missing_fields(
        self,
        bar: MarketBar,
        issues: list[DataQualityIssue],
    ) -> None:
        for field in self.REQUIRED_FIELDS:
            if getattr(bar, field, None) is None:
                issues.append(
                    DataQualityIssue(
                        symbol=bar.symbol,
                        issue_type="missing_field",
                        message=f"Field `{field}` is missing.",
                    )
                )

    def _check_duplicates(
        self,
        symbol: str,
        bars: list[MarketBar],
        issues: list[DataQualityIssue],
    ) -> None:
        seen: set[tuple[str, datetime]] = set()
        for bar in bars:
            key = (bar.symbol, bar.timestamp)
            if key in seen:
                issues.append(
                    DataQualityIssue(
                        symbol=symbol,
                        issue_type="duplicate_row",
                        message=f"Duplicate row at {bar.timestamp.isoformat()}",
                    )
                )
            seen.add(key)

    def _check_timestamp_order(
        self,
        symbol: str,
        bars: list[MarketBar],
        issues: list[DataQualityIssue],
    ) -> None:
        timestamps = [bar.timestamp for bar in bars]
        if timestamps != sorted(timestamps):
            issues.append(
                DataQualityIssue(
                    symbol=symbol,
                    issue_type="timestamp_disorder",
                    message="Timestamps are not strictly ordered.",
                )
            )

    def _check_missing_intraday_bars(
        self,
        symbol: str,
        bars: list[MarketBar],
        issues: list[DataQualityIssue],
        suspected_fetch_incomplete_symbols: list[str],
        gap_issue_breakdown: dict[str, int],
        gap_positions_by_symbol: dict[str, list[dict[str, object]]],
    ) -> None:
        interval_minutes = self._infer_bar_interval_minutes(bars)
        by_date: dict[date, list[datetime]] = defaultdict(list)
        for bar in bars:
            if self._is_trading_bar(bar.timestamp, interval_minutes):
                by_date[bar.timestamp.date()].append(bar.timestamp)

        for trade_date, timestamps in by_date.items():
            ordered = sorted(set(timestamps))
            for previous, current in zip(ordered, ordered[1:]):
                expected = self._next_trading_bar(previous, interval_minutes)
                if expected is None:
                    continue
                if current > expected:
                    missing_count = self._count_missing_bars(previous, current, interval_minutes)
                    if missing_count > 0:
                        issue_type, severity = self._classify_gap_issue(
                            symbol=symbol,
                            previous=previous,
                            current=current,
                            missing_count=missing_count,
                            ordered_timestamps=ordered,
                            suspected_fetch_incomplete_symbols=suspected_fetch_incomplete_symbols,
                        )
                        issues.append(
                            DataQualityIssue(
                                symbol=symbol,
                                issue_type=issue_type,
                                message=(
                                    f"Missing {missing_count} trading {interval_minutes}-minute bar(s) "
                                    f"between {previous.isoformat()} and {current.isoformat()} on {trade_date.isoformat()}."
                                ),
                                severity=severity,
                            )
                        )
                        gap_issue_breakdown[issue_type] = gap_issue_breakdown.get(issue_type, 0) + 1
                        gap_positions_by_symbol[symbol].append(
                            {
                                "issue_type": issue_type,
                                "severity": severity,
                                "trade_date": trade_date.isoformat(),
                                "previous_timestamp": previous.isoformat(),
                                "current_timestamp": current.isoformat(),
                                "missing_count": missing_count,
                            }
                        )

    def _check_trading_session(
        self,
        bar: MarketBar,
        issues: list[DataQualityIssue],
    ) -> None:
        if not self._is_trading_bar(bar.timestamp, self._infer_bar_interval_minutes([bar])):
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="non_trading_bar",
                    message=f"Bar at {bar.timestamp.isoformat()} is outside the trading session.",
                )
            )

    def _check_price_logic(
        self,
        bar: MarketBar,
        issues: list[DataQualityIssue],
    ) -> None:
        if bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close):
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="invalid_ohlc",
                    message="OHLC relationship is invalid.",
                )
            )
        if bar.high < bar.low:
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="invalid_ohlc",
                    message="High is lower than low.",
                )
            )
        if min(bar.open, bar.high, bar.low, bar.close) <= 0:
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="invalid_ohlc",
                    message="OHLC values must be positive.",
                )
            )

    def _check_volume_turnover(
        self,
        bar: MarketBar,
        issues: list[DataQualityIssue],
    ) -> None:
        if bar.volume < 0:
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="negative_volume",
                    message="Volume must be non-negative.",
                )
            )
        if bar.turnover < 0:
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="negative_turnover",
                    message="Turnover must be non-negative.",
                )
            )
        if bar.volume == 0 and bar.turnover > 0:
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="abnormal_turnover",
                    message="Turnover is positive while volume is zero.",
                )
            )
        if bar.volume > 0 and bar.turnover <= 0:
            issues.append(
                DataQualityIssue(
                    symbol=bar.symbol,
                    issue_type="abnormal_turnover",
                    message="Turnover must be positive when volume is positive.",
                )
            )

    def _check_symbol_level_data_gap(
        self,
        grouped: dict[str, list[MarketBar]],
        issues: list[DataQualityIssue],
    ) -> None:
        if len(grouped) <= 1:
            return
        symbol_counts = {symbol: len(bars) for symbol, bars in grouped.items()}
        max_count = max(symbol_counts.values(), default=0)
        if max_count < self.MIN_BARS_FOR_SYMBOL_GAP_CHECK:
            return

        for symbol, count in symbol_counts.items():
            if count / max_count < self.SYMBOL_GAP_RATIO_THRESHOLD:
                issues.append(
                    DataQualityIssue(
                        symbol=symbol,
                        issue_type="symbol_data_gap",
                        message=f"Symbol only has {count} bars while the fullest symbol has {max_count}.",
                    )
                )

    def _detect_suspected_fetch_incomplete_symbols(self, grouped: dict[str, list[MarketBar]]) -> list[str]:
        """Flag symbols whose total fetched bars are materially behind peers."""
        if len(grouped) <= 1:
            return []
        symbol_counts = {symbol: len(bars) for symbol, bars in grouped.items()}
        max_count = max(symbol_counts.values(), default=0)
        if max_count <= 0:
            return []
        shortfall = self.config.scoring.fetch_incomplete_symbol_shortfall
        return sorted(
            [
                symbol
                for symbol, count in symbol_counts.items()
                if max_count - count >= shortfall
            ]
        )

    def _classify_gap_issue(
        self,
        symbol: str,
        previous: datetime,
        current: datetime,
        missing_count: int,
        ordered_timestamps: list[datetime],
        suspected_fetch_incomplete_symbols: list[str],
    ) -> tuple[str, str]:
        """Classify a missing-minute gap into source convention, real gap, or fetch incomplete."""
        if self._is_known_source_convention(previous, current):
            return "missing_minute_bar_source_convention", "warning"
        if symbol in suspected_fetch_incomplete_symbols or self._is_allowed_edge_gap(previous, current, ordered_timestamps):
            return "missing_minute_bar_fetch_incomplete", "error"
        return "missing_minute_bar_real_gap", "error"

    def _is_known_source_convention(self, previous: datetime, current: datetime) -> bool:
        """Return whether the gap matches a configured source convention."""
        previous_time = previous.strftime("%H:%M")
        current_time = current.strftime("%H:%M")
        for convention in self.config.scoring.known_source_conventions:
            if (
                convention.get("previous_time") == previous_time
                and convention.get("current_time") == current_time
            ):
                return True
        for session_break in self.config.scoring.known_session_breaks:
            if (
                session_break.get("start") == previous_time
                and session_break.get("resume") == current_time
            ):
                return True
        return False

    def _is_allowed_edge_gap(
        self,
        previous: datetime,
        current: datetime,
        ordered_timestamps: list[datetime],
    ) -> bool:
        """Return whether the gap is near a configured edge and more likely fetch-incomplete."""
        if not ordered_timestamps:
            return False
        previous_time = previous.strftime("%H:%M")
        current_time = current.strftime("%H:%M")
        is_first_transition = previous == ordered_timestamps[0]
        is_last_transition = current == ordered_timestamps[-1]
        for edge in self.config.scoring.allowed_edge_gaps:
            if edge.get("start") == previous_time and edge.get("end") == current_time:
                return True
            if (
                edge.get("position") == "open_edge"
                and is_first_transition
                and edge.get("start") == previous_time
                and edge.get("end") == current_time
            ):
                return True
            if (
                edge.get("position") == "close_edge"
                and is_last_transition
                and edge.get("start") == previous_time
                and edge.get("end") == current_time
            ):
                return True
        return False

    def _is_trading_bar(self, timestamp: datetime, interval_minutes: int) -> bool:
        """Return whether the timestamp is inside the A-share trading session for one bar interval."""
        if timestamp.weekday() >= 5:
            return False
        current_time = timestamp.time()
        morning_start = self._session_start_time(interval_minutes, is_afternoon=False)
        afternoon_start = self._session_start_time(interval_minutes, is_afternoon=True)
        in_morning = morning_start <= current_time <= time(11, 30)
        in_afternoon = afternoon_start <= current_time <= time(15, 0)
        return in_morning or in_afternoon

    def _next_trading_bar(self, timestamp: datetime, interval_minutes: int) -> datetime | None:
        """Return the next valid trading bar within the same trading day."""
        next_bar = timestamp + timedelta(minutes=interval_minutes)
        for session_break in self.config.scoring.known_session_breaks:
            break_start = self._parse_hhmm(session_break.get("start", "11:30"))
            break_resume = self._parse_hhmm(session_break.get("resume", "13:01"))
            if timestamp.time() == break_start:
                aligned_resume = self._session_start_time(interval_minutes, is_afternoon=True)
                return datetime.combine(timestamp.date(), aligned_resume)
            if break_start < next_bar.time() < break_resume:
                aligned_resume = self._session_start_time(interval_minutes, is_afternoon=True)
                return datetime.combine(timestamp.date(), aligned_resume)
        if next_bar.time() > time(15, 0):
            return None
        return next_bar

    def _count_missing_bars(self, previous: datetime, current: datetime, interval_minutes: int) -> int:
        """Count missing trading bars between two observed timestamps."""
        missing = 0
        pointer = self._next_trading_bar(previous, interval_minutes)
        while pointer is not None and pointer < current:
            missing += 1
            pointer = self._next_trading_bar(pointer, interval_minutes)
        return missing

    def _infer_bar_interval_minutes(self, bars: list[MarketBar]) -> int:
        """Infer bar interval from quality status or observed timestamps."""
        quality_statuses = {bar.quality_status for bar in bars}
        if any(status.startswith("raw_5m") for status in quality_statuses):
            return 5
        ordered = sorted({bar.timestamp for bar in bars})
        deltas = [
            int((current - previous).total_seconds() // 60)
            for previous, current in zip(ordered, ordered[1:])
            if 0 < int((current - previous).total_seconds() // 60) <= 30
        ]
        if deltas and min(deltas) >= 5:
            return 5
        return 1

    def _session_start_time(self, interval_minutes: int, is_afternoon: bool) -> time:
        """Return the first valid bar timestamp for one session and interval."""
        if interval_minutes <= 1:
            return time(13, 1) if is_afternoon else time(9, 30)
        start_hour, start_minute = (13, 0) if is_afternoon else (9, 30)
        start_dt = datetime(2000, 1, 1, start_hour, start_minute) + timedelta(minutes=interval_minutes)
        return start_dt.time()

    def _parse_hhmm(self, value: str) -> time:
        """Parse HH:MM strings from config."""
        hour, minute = value.split(":")
        return time(int(hour), int(minute))
