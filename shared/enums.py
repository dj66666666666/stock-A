"""Common enums and constants."""

from __future__ import annotations

from enum import StrEnum


class QualityStatus(StrEnum):
    """Possible quality statuses for market data."""

    RAW = "raw"
    PASSED = "passed"
    FAILED = "failed"


class RunStatus(StrEnum):
    """Common run statuses."""

    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"

