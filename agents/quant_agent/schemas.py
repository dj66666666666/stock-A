"""Schemas specific to the quant agent."""

from __future__ import annotations

from pydantic import BaseModel, Field

from a_share_intraday_system.shared.base_models import CandidateScore


class FactorScore(BaseModel):
    """A normalized factor score with explanation."""

    value: float
    reasons: list[str] = Field(default_factory=list)


class RankedCandidates(BaseModel):
    """Collection of ranked candidates."""

    status: str
    summary: str
    payload: list[CandidateScore]
    risk_flags: list[str] = Field(default_factory=list)
    next_action: str


class BacktestResult(BaseModel):
    """Minimal ranking evaluation output."""

    status: str
    summary: str
    payload: dict[str, float | int]
    risk_flags: list[str] = Field(default_factory=list)
    next_action: str

