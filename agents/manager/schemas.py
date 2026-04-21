"""Schemas specific to the manager."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from a_share_intraday_system.shared.base_models import RunReport


class RunMetadata(BaseModel):
    """Metadata for one orchestrated run."""

    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    environment: str
    storage_mode: str
    warnings: list[str] = Field(default_factory=list)


class PipelineArtifacts(BaseModel):
    """Paths produced by one run."""

    report_json: str | None = None
    report_md: str | None = None
    data_storage: str | None = None


class ManagerRunReport(RunReport):
    """Run report with metadata attached."""

    metadata: RunMetadata
    artifacts: PipelineArtifacts = Field(default_factory=PipelineArtifacts)

