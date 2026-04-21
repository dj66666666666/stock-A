"""Minimal baostock adapter with a shared-schema output contract."""

from __future__ import annotations

from datetime import datetime
from typing import Any


DEFAULT_SYMBOLS = ["sz.000001", "sh.600519", "sz.300750"]


def is_available() -> bool:
    """Return whether baostock is importable in the current environment."""
    try:
        import baostock  # noqa: F401
    except ImportError:
        return False
    return True


def fetch_minute_bars(
    symbols: list[str] | None = None,
    version: str = "0.1.0",
    trade_date: str | None = None,
    frequency: str = "5",
    adjustflag: str = "3",
) -> list[dict]:
    """Fetch baostock bars and normalize them into the shared schema.

    Notes:
    - baostock is treated as a free historical backup source
    - minute support is more practical on 5-minute data than 1-minute intraday flows
    - output still matches the same schema used by the mock path

    TODO:
    - add smarter frequency selection by use case
    - add fallback date range logic for multi-day historical backfill
    - add source-specific validator hints for 5-minute backup mode
    """
    if not is_available():
        raise RuntimeError("baostock is not installed. Keep using mock source or install baostock first.")

    import baostock as bs

    login_result = bs.login()
    if login_result.error_code != "0":
        raise RuntimeError(f"baostock login failed: {login_result.error_msg}")

    try:
        rows: list[dict] = []
        requested_symbols = symbols or DEFAULT_SYMBOLS
        end_date = trade_date or datetime.now().strftime("%Y-%m-%d")
        for symbol in requested_symbols:
            normalized_symbol = _normalize_symbol(symbol)
            result = bs.query_history_k_data_plus(
                code=_to_baostock_symbol(normalized_symbol),
                fields="date,time,open,high,low,close,volume,amount",
                start_date=end_date,
                end_date=end_date,
                frequency=frequency,
                adjustflag=adjustflag,
            )
            rows.extend(_collect_rows(result, normalized_symbol, version, frequency))
        return rows
    finally:
        bs.logout()


def _collect_rows(result: Any, normalized_symbol: str, version: str, frequency: str) -> list[dict]:
    """Convert baostock query results into the shared row format."""
    rows: list[dict] = []
    while result.error_code == "0" and result.next():
        raw = result.get_row_data()
        timestamp = _parse_baostock_timestamp(raw[0], raw[1], frequency)
        rows.append(
            {
                "symbol": normalized_symbol,
                "timestamp": timestamp,
                "open": float(raw[2]),
                "high": float(raw[3]),
                "low": float(raw[4]),
                "close": float(raw[5]),
                "volume": float(raw[6]),
                "turnover": float(raw[7]),
                "source": "baostock",
                "version": version,
                "quality_status": f"raw_{frequency}m_backup",
            }
        )
    return rows


def _parse_baostock_timestamp(date_value: str, time_value: str, frequency: str) -> datetime:
    """Parse baostock date/time values into a Python datetime."""
    time_digits = "".join(char for char in time_value if char.isdigit())
    if len(time_digits) >= 14:
        hhmmss = time_digits[8:14]
    elif len(time_digits) >= 6:
        hhmmss = time_digits[:6]
    else:
        padded = time_digits.rjust(6, "0")
        hhmmss = padded[-6:]
    combined = f"{date_value} {hhmmss[0:2]}:{hhmmss[2:4]}:{hhmmss[4:6]}"
    timestamp = datetime.strptime(combined, "%Y-%m-%d %H:%M:%S")
    if frequency == "5" and timestamp.second != 0:
        return timestamp.replace(second=0)
    return timestamp


def _normalize_symbol(symbol: str) -> str:
    """Convert different source symbol formats into the shared suffix format."""
    if "." in symbol:
        if symbol.startswith(("sh.", "sz.", "bj.")):
            exchange, code = symbol.split(".", maxsplit=1)
            return f"{code}.{exchange.upper()}"
        return symbol
    if symbol.startswith(("6", "9")):
        return f"{symbol}.SH"
    if symbol.startswith(("4", "8")):
        return f"{symbol}.BJ"
    return f"{symbol}.SZ"


def _to_baostock_symbol(symbol: str) -> str:
    """Convert shared symbol format into baostock code format."""
    code, exchange = symbol.split(".", maxsplit=1)
    return f"{exchange.lower()}.{code}"
