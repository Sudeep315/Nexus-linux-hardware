"""Hardware Upgrade Advisor and Workload Assessment schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class UpgradeRecommendation(BaseModel):
    category: Literal["memory", "storage", "gpu", "thermal", "general"]
    title: str
    current_configuration: str
    potential_upgrade: str
    supporting_evidence: list[str] = Field(default_factory=list)
    compatibility_confidence: Literal["high", "moderate", "low", "unknown"]
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class WorkloadAssessment(BaseModel):
    workload: str
    suitability: Literal["suitable", "limited", "not_recommended", "insufficient_data"]
    summary: str
    evidence: list[str] = Field(default_factory=list)
    bottlenecks: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)


class HardwareAdvisorReport(BaseModel):
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    primary_bottleneck: str
    bottleneck_evidence: list[str] = Field(default_factory=list)
    upgrades: list[UpgradeRecommendation] = Field(default_factory=list)
    workloads: list[WorkloadAssessment] = Field(default_factory=list)
    disclaimer: str = (
        "All assessments are strictly grounded in inspected local system evidence. "
        "Unverified platform limits (e.g., locked DMI tables or manufacturer-specific wiring) "
        "must be checked against your hardware vendor's official datasheet before purchasing parts."
    )
