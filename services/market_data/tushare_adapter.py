"""Minimal tushare adapter with a shared-schema output contract."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any


DEFAULT_SYMBOLS = ["000001.SZ", "600519.SH", "300750.SZ"]


def is_available() -> bool:
    """Return whether tushare is importable in the current environment."""
    try:
        import tushare  # noqa: F401
    except ImportError:
        return False
    return True


def fetch_minute_bars(
    symbols: list[str] | None = None,
    version: str = "0.1.0",
    trade_date: str | None = None,
) -> list[dict]:
    """Fetch tushare minute bars and normalize them into the shared schema.

    Notes:
    - this adapter targets the free/backup path first
    - it prefers `rt_min` style minute snapshots when token and package are available
    - if fields are incomplete, it uses conservative fallbacks for compatibility

    TODO:
    - support historical minute endpoints when minute permissions are available
    - add request chunking and backoff for larger symbol lists
    - add source-specific completeness validation for backup use
    """
    if not is_available():
        raise RuntimeError("tushare is not installed. Keep using mock source or install tushare first.")

    token = os.getenv("TUSHARE_TOKEN")
    if not token:
        raise RuntimeError("TUSHARE_TOKEN is not set. Keep using mock source or provide a tushare token first.")

    import tushare as ts

    ts.set_token(token)
    pro = ts.pro_api(token)
    requested_symbols = symbols or DEFAULT_SYMBOLS
    rows: list[dict] = []

    for symbol in requested_symbols:
        normalized_symbol = _normalize_symbol(symbol)
        try:
            df = pro.rt_min(ts_code=normalized_symbol, start_time=trade_date) if trade_date else pro.rt_min(ts_code=normalized_symbol)
        except Exception as exc:  # pragma: no cover - exact SDK exception types vary by version
            raise RuntimeError(f"tushare rt_min fetch failed for {normalized_symbol}: {exc}") from exc
        rows.extend(_normalize_rt_min_df(df, normalized_symbol, version))
    return rows


def _normalize_rt_min_df(df: Any, normalized_symbol: str, version: str) -> list[dict]:
    """Normalize tushare minute data into the shared row format."""
    if df is None or getattr(df, "empty", True):
        return []

    rows: list[dict] = []
    previous_close: float | None = None
    for record in df.to_dict(orient="records"):
        timestamp = _coerce_timestamp(record)
        close_price = _to_float(record.get("close"))
        open_price = _to_float(record.get("open"), default=previous_close or close_price)
        high_price = _to_float(record.get("high"), default=max(open_price, close_price))
        low_price = _to_float(record.get("low"), default=min(open_price, close_price))
        volume = _to_float(record.get("vol") or record.get("volume"))
        turnover = _to_float(record.get("amount") or record.get("turnover"))
        if turnover <= 0 and volume > 0:
            turnover = round(close_price * volume, 2)
        rows.append(
            {
                "symbol": normalized_symbol,
                "timestamp": timestamp,
                "open": round(open_price, 4),
                "high": round(max(high_price, open_price, close_price), 4),
                "low": round(min(low_price, open_price, close_price), 4),
                "close": round(close_price, 4),
                "volume": volume,
                "turnover": round(turnover, 2),
                "source": "tushare",
                "version": version,
                "quality_status": "raw_backup",
            }
        )
        previous_close = close_price
    return rows


def _coerce_timestamp(record: dict[str, Any]) -> datetime:
    """Extract and normalize the minute timestamp from a tushare row."""
    for key in ("trade_time", "time"):
        value = record.get(key)
        if value:
            text = str(value).replace("/", "-")
            try:
                return datetime.fromisoformat(text)
            except ValueError:
                pass
            return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    raise ValueError("tushare row does not contain a usable minute timestamp")


def _normalize_symbol(symbol: str) -> str:
    """Convert different source symbol formats into the shared suffix format."""
    if "." in symbol:
        return symbol
    if symbol.startswith(("6", "9")):
        return f"{symbol}.SH"
    if symbol.startswith(("4", "8")):
        return f"{symbol}.BJ"
    return f"{symbol}.SZ"


def _to_float(value: Any, default: float = 0.0) -> float:
    """Safely convert values into float."""
    if value is None:
        return default
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    if numeric != numeric:
        return default
    return numeric
