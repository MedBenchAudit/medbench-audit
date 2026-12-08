"""Pydantic v2 schema_version: 2 contracts for MedBench Audit (aligned with docs/rfc-v2.md)."""

from __future__ import annotations

import datetime
import warnings
from typing import Literal

from pydantic import Field, field_validator, model_validator

from engine.schemas import (
    _SLUG_RE,
    Benchmark,
    ModelCohort,
    RunType,
    ScoreHarness,
    StrictModel,
    VerificationStatus,
    _coerce_date,
    _validate_date_str,
    _validate_url_or_todo,
)

ClinicalModality = Literal[
    "single_turn_mcq",
    "multi_turn_dialogue",
    "ehr_tool_agent",
    "multimodal_imaging",
    "clinical_documentation",
]

ClinicalRiskTier = Literal[
    "administrative",
    "documentation",
    "triage",
    "clinical_decision_support",
]

FailureMode = Literal[
    "omission",
    "hallucination",
    "sycophancy",
    "demographic_equity",
    "over_treatment",
]

EvidenceType = Literal[
    "leak_proof",
    "verbatim_overlap",
    "judge_drift",
    "harness_variant",
    "saturation_milestone",
]

VerificationSource = Literal[
    "independent_replication",
    "primary_paper_author",
    "self_reported_blog",
]

DisputeVerdict = Literal[
    "accepted_updated",
    "partially_accepted",
    "rejected_with_evidence",
    "under_review",
]


class ConstructTaxonomy(StrictModel):
    """Controlled clinical construct taxonomy for schema_version: 2 benchmarks."""

    modality: ClinicalModality
    risk_tier: ClinicalRiskTier
    failure_modes: list[FailureMode] = Field(min_length=1)

    @field_validator("failure_modes")
    @classmethod
    def _check_unique_failure_modes(cls, modes: list[FailureMode]) -> list[FailureMode]:
        if len(modes) != len(set(modes)):
            raise ValueError("failure_modes must not contain duplicates")
        return modes


class EvidenceRecord(StrictModel):
    """Typed contamination, harness variance, or saturation evidence entry."""

    evidence_type: EvidenceType
    source_url: str
    observed_date: str
    delta_pp: float | None = None
    summary: str = Field(min_length=15)

    @field_validator("source_url")
    @classmethod
    def _check_ev_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @field_validator("observed_date", mode="before")
    @classmethod
    def _coerce_ev_date(cls, v: object) -> object:
        return _coerce_date(v)

    @field_validator("observed_date")
    @classmethod
    def _check_ev_date(cls, v: str) -> str:
        return _validate_date_str(v)


class SaturationPoint(StrictModel):
    """Canonical SOTA trajectory datapoint tied to a model_id slug."""

    date: str
    model_id: str = Field(min_length=1)
    score_pct: float = Field(ge=0.0, le=100.0)
    source_url: str

    @field_validator("date", mode="before")
    @classmethod
    def _coerce_sat_date(cls, v: object) -> object:
        return _coerce_date(v)

    @field_validator("date")
    @classmethod
    def _check_sat_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("source_url")
    @classmethod
    def _check_sat_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)


with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r'Field name "construct" in "BenchmarkV2" shadows an attribute in parent.*',
        category=UserWarning,
    )

    class BenchmarkV2(Benchmark):
        """Schema version 2 benchmark audit record retaining v1 axes, citations, and veto rules."""

        schema_version: Literal[2]
        construct: ConstructTaxonomy
        evidence: list[EvidenceRecord] = Field(default_factory=list)
        saturation_history: list[SaturationPoint] = Field(default_factory=list)


class ModelV2(StrictModel):
    """Schema version 2 model metadata record with unified vram_gb and parameter_count_b."""

    schema_version: Literal[2]
    id: str
    name: str = Field(min_length=1)
    developer: str = Field(min_length=1)
    open_weight: bool
    license: str = Field(min_length=1)
    parameter_count_b: float | None = Field(default=None, gt=0)
    vram_gb: float | None = Field(default=None, gt=0)
    vram_basis: str | None = None
    input_modalities: list[Literal["text", "image"]] = Field(min_length=1)
    release_date: str
    homepage_url: str
    cohort: ModelCohort = "2025-baseline"
    verification_status: VerificationStatus
    source_url: str
    notes: str | None = None

    @field_validator("id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        if not _SLUG_RE.match(v):
            raise ValueError(f"Invalid model id '{v}'; expected ^[a-z0-9-]+$")
        return v

    @field_validator("release_date", mode="before")
    @classmethod
    def _coerce_rel_date(cls, v: object) -> object:
        return _coerce_date(v)

    @field_validator("release_date")
    @classmethod
    def _check_rel_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("homepage_url", "source_url")
    @classmethod
    def _check_model_urls(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @model_validator(mode="after")
    def _check_closed_vram(self) -> ModelV2:
        if not self.open_weight and self.vram_gb is not None:
            raise ValueError("Closed models must have vram_gb = None")
        return self

    @property
    def params_b(self) -> float | None:
        return self.parameter_count_b

    @property
    def min_vram_gb(self) -> int | float | None:
        if self.vram_gb is None:
            return None
        val = float(self.vram_gb)
        return int(val) if val.is_integer() else val


class ScoreRecordV2(StrictModel):
    """Schema version 2 score measurement separating raw and length-adjusted scores."""

    benchmark_slug: str
    raw_score: float = Field(ge=0.0, le=100.0)
    length_adjusted_score: float | None = Field(default=None, ge=0.0, le=100.0)
    harness_range_pp: float | None = Field(default=None, ge=0.0)
    metric: str = Field(min_length=1)
    run_type: RunType
    verification_source: VerificationSource
    harness: ScoreHarness
    evaluated_at: datetime.date
    n_runs: int = Field(default=1, ge=1)
    ci_low: float | None = Field(default=None, ge=0.0, le=100.0)
    ci_high: float | None = Field(default=None, ge=0.0, le=100.0)
    stderr: float | None = Field(default=None, ge=0.0)
    provenance_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    verification_status: VerificationStatus
    source_url: str
    notes: str | None = None

    @field_validator("source_url")
    @classmethod
    def _check_score_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @property
    def score(self) -> float:
        """Preserve engine/scoring.py primary metric compatibility (e.g. HealthBench Pro)."""
        if self.length_adjusted_score is not None and "length-adjusted" in self.metric.lower():
            return float(self.length_adjusted_score)
        return float(self.raw_score)

    @property
    def date(self) -> str:
        return self.evaluated_at.isoformat()

    @model_validator(mode="after")
    def _check_score_ci_bounds(self) -> ScoreRecordV2:
        if self.ci_low is not None and self.ci_high is not None and self.ci_low > self.ci_high:
            raise ValueError("ci_low must be <= ci_high")
        primary = self.score
        if self.ci_low is not None and self.ci_low > primary:
            raise ValueError("ci_low must be <= primary score")
        if self.ci_high is not None and primary > self.ci_high:
            raise ValueError("primary score must be <= ci_high")
        return self


class ScoreFileV2(StrictModel):
    """Schema version 2 per-model score file."""

    schema_version: Literal[2]
    model_id: str
    records: list[ScoreRecordV2]


class DisputeRecord(StrictModel):
    """Public Dispute Ledger YAML entry under registry/disputes/*.yaml."""

    schema_version: Literal[2] = 2
    dispute_id: str
    target_slug: str
    raised_by: str = Field(min_length=1)
    raised_date: str
    claim: str = Field(min_length=15)
    primary_evidence_urls: list[str] = Field(min_length=1)
    verdict: DisputeVerdict
    resolution_summary: str = Field(min_length=15)
    commit_sha: str | None = None
    verification_status: VerificationStatus = "verified"

    @field_validator("dispute_id", "target_slug")
    @classmethod
    def _check_slugs(cls, v: str) -> str:
        if not _SLUG_RE.match(v):
            raise ValueError(f"Invalid slug '{v}'; expected ^[a-z0-9-]+$")
        return v

    @field_validator("raised_date", mode="before")
    @classmethod
    def _coerce_raised_date(cls, v: object) -> object:
        return _coerce_date(v)

    @field_validator("raised_date")
    @classmethod
    def _check_raised_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("primary_evidence_urls")
    @classmethod
    def _check_evidence_urls(cls, urls: list[str]) -> list[str]:
        return [_validate_url_or_todo(u) for u in urls]
