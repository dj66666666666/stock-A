"""Minimal real akshare adapter with a mock-compatible interface."""

from __future__ import annotations

from datetime import datetime
from typing import Any


DEFAULT_SYMBOLS = ["000001.SZ", "600519.SH", "300750.SZ"]


def is_available() -> bool:
    """Return whether akshare is importable in the current environment."""
    try:
        import akshare  # noqa: F401
    except ImportError:
        return False
    return True


def fetch_minute_bars(
    symbols: list[str] | None = None,
    version: str = "0.1.0",
    trade_date: str | None = None,
) -> list[dict]:
    """Fetch real minute bars and normalize them into the shared schema.

    Mapping notes:
    - use `stock_zh_a_hist_min_em` as the minimal real-data entry
    - keep the output contract identical to `mock_source.get_mock_market_data`
    - convert `成交量` from hand lots to shares for better compatibility with the mock path
    - keep `成交额` in CNY
    - fill missing or zero open values with a clear fallback

    TODO:
    - support user-defined symbol universes from config or CLI
    - add retries, per-symbol timeout handling, and rate-limit protection
    - add richer exchange-aware suffix handling for BJ / index / ETF cases when needed
    """
    if not is_available():
        raise RuntimeError("akshare is not installed. Keep using mock source or install akshare first.")

    import akshare as ak

    rows: list[dict] = []
    requested_symbols = symbols or DEFAULT_SYMBOLS

    for raw_symbol in requested_symbols:
        code = _strip_exchange_suffix(raw_symbol)
        df = ak.stock_zh_a_hist_min_em(
            symbol=code,
            start_date=f"{trade_date} 09:30:00" if trade_date else "1979-09-01 09:30:00",
            end_date=f"{trade_date} 15:00:00" if trade_date else "2222-01-01 15:00:00",
            period="1",
            adjust="",
        )
        rows.extend(_normalize_hist_min_df(raw_symbol=raw_symbol, df=df, version=version))
    return rows


def _normalize_hist_min_df(raw_symbol: str, df: Any, version: str) -> list[dict]:
    """Normalize an akshare dataframe into shared minute-bar rows."""
    if df is None or getattr(df, "empty", True):
        return []

    normalized_symbol = _normalize_symbol(raw_symbol)
    rows: list[dict] = []
    previous_close: float | None = None

    for record in df.to_dict(orient="records"):
        timestamp = _coerce_timestamp(record.get("时间") or record.get("day"))
        close_price = _to_float(record.get("收盘") or record.get("close"))
        open_price_raw = _to_float(record.get("开盘") or record.get("open"))
        open_price = _fallback_open_price(open_price_raw, close_price, previous_close)
        high_price = _to_float(record.get("最高") or record.get("high"), default=max(open_price, close_price))
        low_price = _to_float(record.get("最低") or record.get("low"), default=min(open_price, close_price))
        volume_in_hands = _to_float(record.get("成交量") or record.get("volume"))
        volume = round(volume_in_hands * 100.0, 2)
        turnover = _to_float(record.get("成交额") or record.get("amount"))

        if turnover <= 0 and volume > 0:
            reference_price = _to_float(record.get("均价"), default=close_price)
            turnover = round(reference_price * volume, 2)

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
                "source": "akshare",
                "version": version,
                "quality_status": "raw" if open_price_raw > 0 else "degraded_open_fallback",
            }
        )
        previous_close = close_price
    return rows


def _fallback_open_price(open_price: float, close_price: float, previous_close: float | None) -> float:
    """Fill missing or zero open values with a conservative fallback."""
    if open_price > 0:
        return open_price
    if previous_close is not None and previous_close > 0:
        return previous_close
    return close_price


def _coerce_timestamp(value: Any) -> datetime:
    """Convert an akshare timestamp field into datetime."""
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _to_float(value: Any, default: float = 0.0) -> float:
    """Safely convert input values into float."""
    if value is None:
        return default
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    if numeric != numeric:
        return default
    return numeric


def _strip_exchange_suffix(symbol: str) -> str:
    """Convert shared symbol format into the bare code used by akshare."""
    return symbol.split(".", maxsplit=1)[0]


def _normalize_symbol(symbol: str) -> str:
    """Ensure the output symbol follows the shared market suffix format."""
    if "." in symbol:
        return symbol
    if symbol.startswith(("6", "9")):
        return f"{symbol}.SH"
    if symbol.startswith(("4", "8")):
        return f"{symbol}.BJ"
    return f"{symbol}.SZ"
