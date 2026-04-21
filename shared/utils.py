"""Small shared utility functions."""

from __future__ import annotations

from pathlib import Path


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    """Clamp a numeric value into a closed interval."""
    return max(lower, min(upper, value))


def ensure_directory(path: Path) -> None:
    """Create a directory if it does not exist."""
    path.mkdir(parents=True, exist_ok=True)

