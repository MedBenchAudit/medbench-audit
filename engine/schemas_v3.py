"""Pydantic v2 schema_version: 3 contracts for MedBench Audit (aligned with docs/rfc-v3.md)."""

from __future__ import annotations

from engine._v3_types import (
    BenchmarkV3Extension,
    ClaimVsReplicationRecord,
    ClinicalDomain,
    ClinicalFailureClass,
    ClinicianBaselineType,
    ContaminationWindow,
    DecisionPrimitive,
    DeploymentProfile,
    EvalProtocol,
    EvidenceTier,
    FailureModeBreakdown,
    GeographicRegion,
    HardwareSizingProfile,
    LifecycleStatus,
    MetricFamily,
    ModelParadigm,
    ModelV3Extension,
    RegulatoryRiskTier,
    RubricV3Axes,
    ScaffoldType,
    SnapshotPinning,
    VarianceClass,
)
from engine.schemas_v2 import ScoreRecordV2


class ScoreRecordV3(ScoreRecordV2):
    """Schema version 3 score measurement requiring an explicit evidence tier (A-D)."""

    evidence_tier: EvidenceTier
    n_runs: int | None = 1  # type: ignore[assignment]


__all__ = [
    "BenchmarkV3Extension",
    "ClaimVsReplicationRecord",
    "ClinicalDomain",
    "ClinicalFailureClass",
    "ClinicianBaselineType",
    "ContaminationWindow",
    "DecisionPrimitive",
    "DeploymentProfile",
    "EvalProtocol",
    "EvidenceTier",
    "FailureModeBreakdown",
    "GeographicRegion",
    "HardwareSizingProfile",
    "LifecycleStatus",
    "MetricFamily",
    "ModelParadigm",
    "ModelV3Extension",
    "RegulatoryRiskTier",
    "RubricV3Axes",
    "ScaffoldType",
    "ScoreRecordV3",
    "SnapshotPinning",
    "VarianceClass",
]
