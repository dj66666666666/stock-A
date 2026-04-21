"""Configuration loading and typed config models."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parents[1]


class PathConfig(BaseModel):
    """Project runtime paths."""

    base_dir: Path
    runtime_dir: Path
    data_dir: Path
    logs_dir: Path
    reports_dir: Path


class DataConfig(BaseModel):
    """Data settings."""

    source_name: str
    validation_enabled: bool = True


class StorageConfig(BaseModel):
    """Storage settings."""

    mode: str = "sqlite"


class LoggingConfig(BaseModel):
    """Logging settings."""

    level: str = "INFO"


class ScoringConfig(BaseModel):
    """Scoring thresholds and weights."""

    weights: dict[str, float]
    intraday_components: dict[str, float]
    chip_components: dict[str, float]
    early_window_bars: int = 3
    hard_filter_extreme_valuation: bool = True
    minimum_turnover_rate: float = 1.0
    large_float_cap_threshold: float = 600.0
    backtest_top_n: int = 2
    report_top_n: int = 10
    divergence_score_gap_threshold: float = 12.0
    divergence_weak_sentiment_threshold: float = 55.0
    divergence_risk_flag_alert_count: int = 2
    theme_dispersion_threshold: float = 8.0
    theme_risk_flag_ratio_threshold: float = 0.5
    theme_chip_strength_floor: float = 72.0
    primary_theme_selection_mode: str = "priority_then_first"
    theme_priority_order: list[str] = []
    overlap_watchlist_min_theme_count: int = 2
    strong_theme_score_threshold: float = 78.0
    strong_theme_intraday_threshold: float = 80.0
    weakening_theme_dispersion_threshold: float = 8.0
    weakening_theme_risk_ratio_threshold: float = 0.5
    observing_theme_candidate_floor: int = 1
    rotation_label_priority: dict[str, int] = {}
    rotation_priority_score_weights: dict[str, float] = {}
    focus_action_rank_cutoff: dict[str, int] = {}
    action_card_templates: dict[str, str] = {}
    action_risk_thresholds: dict[str, float] = {}
    leader_only_warning_threshold: float = 10.0
    known_session_breaks: list[dict[str, str]] = []
    known_source_conventions: list[dict[str, str]] = []
    allowed_edge_gaps: list[dict[str, str]] = []
    fetch_incomplete_symbol_shortfall: int = 2
    source_priority_order: list[str] = []
    fallback_enabled: bool = False
    fallback_on_errors: list[str] = []
    fallback_exclude_sources: list[str] = []


class AppConfig(BaseModel):
    """Full application configuration."""

    environment: str
    app_version: str
    data: DataConfig
    storage: StorageConfig
    logging: LoggingConfig
    scoring: ScoringConfig
    paths: PathConfig


def _load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_app_config(environment: str = "dev") -> AppConfig:
    """Load environment config merged with scoring config."""
    env_path = BASE_DIR / "configs" / f"{environment}.yaml"
    scoring_path = BASE_DIR / "configs" / "scoring.yaml"
    env_data = _load_yaml(env_path)
    scoring_data = _load_yaml(scoring_path)

    runtime_dir = BASE_DIR / "runtime"
    paths = PathConfig(
        base_dir=BASE_DIR,
        runtime_dir=runtime_dir,
        data_dir=runtime_dir / "data",
        logs_dir=runtime_dir / "logs",
        reports_dir=runtime_dir / "reports",
    )
    return AppConfig(
        environment=environment,
        app_version=env_data.get("app_version", "0.1.0"),
        data=DataConfig(**env_data.get("data", {})),
        storage=StorageConfig(**env_data.get("storage", {})),
        logging=LoggingConfig(**env_data.get("logging", {})),
        scoring=ScoringConfig(**scoring_data),
        paths=paths,
    )
