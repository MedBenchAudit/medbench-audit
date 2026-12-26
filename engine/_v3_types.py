"""Shared schema_version: 3 leaf types for MedBench Audit (import-safe across v2 and v3)."""

from __future__ import annotations

import datetime
import re
from typing import Literal

from pydantic import Field, field_validator, model_validator

from engine.schemas import (
    _SLUG_RE,
    MetricFamily,
    StrictModel,
    VarianceClass,
    VerificationStatus,
    _coerce_date,
    _validate_date_str,
    _validate_url_or_todo,
)

EvidenceTier = Literal["A", "B", "C", "D"]
ContaminationWindow = Literal["prospective", "retrospective", "unknown"]
DeploymentProfile = Literal[
    "edge_local",
    "single_gpu_hospital",
    "cluster_self_host",
    "api_baa",
    "api_non_baa",
]
ClinicalFailureClass = Literal[
    "commission_harm",
    "critical_omission",
    "execution_tool_gap",
    "calibration_hedging",
    "grounding_fabrication",
]
ScaffoldType = Literal[
    "single_turn",
    "multi_turn",
    "tool_loop",
    "python_sandbox",
    "fhir_agent",
]
ModelParadigm = Literal["generative_llm", "decision_classifier", "hybrid_router"]
DecisionPrimitive = Literal["choice", "score", "noul", "bbox", "number", "span"]
ClinicalDomain = Literal[
    "clinical_reasoning_diagnosis",
    "documentation_billing_ops",
    "agentic_ehr_fhir",
    "safety_ethics_hallucination",
    "multimodal_specialty",
    "static_exam_baseline",
]
GeographicRegion = Literal[
    "us_centric",
    "europe",
    "east_asia",
    "global_multiregion",
    "low_resource_global_south",
    "synthetic_unspecified",
]
RegulatoryRiskTier = Literal[
    "admin_low_risk",
    "clinical_decision_support",
    "autonomous_order_high_risk",
]
ClinicianBaselineType = Literal[
    "unassisted_specialist",
    "unassisted_generalist",
    "clinician_plus_ai",
    "consensus_panel",
    "none",
]
SnapshotPinning = Literal[
    "immutable_weights",
    "pinned_api_snapshot",
    "mutable_alias",
    "unknown",
]
LifecycleStatus = Literal["active", "preview", "deprecated"]

_ISO_639_1_RE = re.compile(r"^[a-z]{2}$")


class EvalProtocol(StrictModel):
    """Structured inference & harness protocol attached to a v3 evaluation record."""

    reasoning_effort: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, gt=0.0, le=1.0)
    thinking_enabled: bool | None = None
    quantization: str | None = None
    scaffold_type: ScaffoldType | None = None
    max_turns: int | None = Field(default=None, ge=1)
    judge_model_id: str | None = None


class FailureModeBreakdown(StrictModel):
    """Structured failure rates or counts across the 5 clinical failure classes."""

    rates: dict[ClinicalFailureClass, float] = Field(default_factory=dict)
    counts: dict[ClinicalFailureClass, int] = Field(default_factory=dict)
    sample_size_n: int = Field(ge=1)
    source_url: str

    @field_validator("source_url")
    @classmethod
    def _check_source_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @field_validator("rates")
    @classmethod
    def _check_rates_bounds(
        cls, rates: dict[ClinicalFailureClass, float]
    ) -> dict[ClinicalFailureClass, float]:
        for key, val in rates.items():
            if not (0.0 <= float(val) <= 1.0):
                raise ValueError(f"Failure rate for '{key}' must be within [0.0, 1.0]")
        return rates

    @field_validator("counts")
    @classmethod
    def _check_non_negative_counts(
        cls, counts: dict[ClinicalFailureClass, int]
    ) -> dict[ClinicalFailureClass, int]:
        for key, val in counts.items():
            if int(val) < 0:
                raise ValueError(f"Failure count for '{key}' must be >= 0")
        return counts

    @model_validator(mode="after")
    def _check_breakdown_consistency(self) -> FailureModeBreakdown:
        if not self.rates and not self.counts:
            raise ValueError("FailureModeBreakdown requires at least one entry in rates or counts")
        for key, cnt in self.counts.items():
            if cnt > self.sample_size_n:
                raise ValueError(
                    f"Failure count for '{key}' ({cnt}) exceeds "
                    f"sample_size_n ({self.sample_size_n})"
                )
        return self


class RubricV3Axes(StrictModel):
    """Axes 7 and 8 extending the 6-axis integrity rubric for v3 workflows."""

    execution_fidelity: float = Field(ge=0.0, le=10.0)
    replication_integrity: float = Field(ge=0.0, le=10.0)
    execution_rationale: str = Field(min_length=15)
    replication_rationale: str = Field(min_length=15)


class ClaimVsReplicationRecord(StrictModel):
    """Vendor self-reported claim vs. independent replication pair."""

    model_id: str
    benchmark_slug: str
    self_reported_score: float = Field(ge=0.0, le=100.0)
    independent_score: float = Field(ge=0.0, le=100.0)
    self_report_url: str
    independent_url: str
    self_report_protocol: EvalProtocol | None = None
    independent_protocol: EvalProtocol | None = None
    variance_class: VarianceClass | None = None
    verification_status: VerificationStatus = "verified"
    notes: str | None = None

    @field_validator("model_id", "benchmark_slug")
    @classmethod
    def _check_slug_ids(cls, v: str) -> str:
        if not _SLUG_RE.match(v):
            raise ValueError(f"Invalid slug '{v}'; expected ^[a-z0-9-]+$")
        return v

    @field_validator("self_report_url", "independent_url")
    @classmethod
    def _check_claim_urls(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @property
    def replication_gap_pp(self) -> float:
        return round(self.independent_score - self.self_reported_score, 2)

    @property
    def severe_divergence_flag(self) -> bool:
        return abs(self.replication_gap_pp) >= 10.0


class HardwareSizingProfile(StrictModel):
    """Compute footprint and inference throughput metadata for v3 procurement sizing."""

    params_total_b: float | None = Field(default=None, gt=0.0)
    params_active_b: float | None = Field(default=None, gt=0.0)
    min_ram_gb_quantized: float | None = Field(default=None, gt=0.0)
    min_vram_gb_bf16: float | None = Field(default=None, gt=0.0)
    recommended_gpu_count: int | None = Field(default=None, ge=1)
    throughput_tok_per_sec: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _check_active_vs_total_params(self) -> HardwareSizingProfile:
        if (
            self.params_active_b is not None
            and self.params_total_b is not None
            and self.params_active_b > self.params_total_b
        ):
            raise ValueError("params_active_b must be <= params_total_b")
        return self


class ModelV3Extension(HardwareSizingProfile):
    """Additive v3 model capabilities, deployment profile, and effective validity window."""

    vision_capable: bool = False
    tool_calling_capable: bool = False
    deployment_profile: DeploymentProfile
    effective_from: datetime.date | None = None
    effective_to: datetime.date | None = None
    model_paradigm: ModelParadigm = "generative_llm"
    decision_primitives: list[DecisionPrimitive] | None = None
    output_tokens_free: bool = False
    aa_decision_index_v2_1: float | None = Field(default=None, ge=0.0, le=100.0)
    model_family: str | None = None
    supersedes_model_id: str | None = None
    zdr_available: bool | None = None
    snapshot_pinning: SnapshotPinning = "unknown"
    lifecycle_status: LifecycleStatus = "active"
    cost_per_1m_tasks_usd: float | None = Field(default=None, ge=0.0)
    latency_ms_median: float | None = Field(default=None, gt=0.0)
    aa_symmetry_score: float | None = Field(default=None, ge=0.0, le=100.0)

    @field_validator("supersedes_model_id")
    @classmethod
    def _check_supersedes_slug(cls, v: str | None) -> str | None:
        if v is not None and not _SLUG_RE.match(v):
            raise ValueError(f"Invalid supersedes_model_id '{v}'; expected ^[a-z0-9-]+$")
        return v

    @field_validator("decision_primitives")
    @classmethod
    def _check_unique_decision_primitives(
        cls, primitives: list[DecisionPrimitive] | None
    ) -> list[DecisionPrimitive] | None:
        if primitives is not None and len(primitives) != len(set(primitives)):
            raise ValueError("decision_primitives must not contain duplicates")
        return primitives

    @field_validator("effective_from", "effective_to", mode="before")
    @classmethod
    def _coerce_opt_date(cls, v: object) -> object:
        if v is None:
            return None
        coerced = _coerce_date(v)
        if isinstance(coerced, str):
            _validate_date_str(coerced)
        return coerced

    @model_validator(mode="after")
    def _check_effective_window(self) -> ModelV3Extension:
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError("effective_to must be >= effective_from")
        return self


class BenchmarkV3Extension(StrictModel):
    """Additive v3 benchmark metadata capturing release date, tool execution, and axes 7-8."""

    sample_size_n: int | None = Field(default=None, ge=1)
    public_release_date: datetime.date | None = None
    fhir_native: bool = False
    sql_execution: bool = False
    metric_family: MetricFamily | None = None
    rubric_v3: RubricV3Axes | None = None
    clinical_domain: ClinicalDomain | None = None
    languages: list[str] | None = None
    geographic_region: GeographicRegion | None = None
    regulatory_risk_tier: RegulatoryRiskTier | None = None
    clinician_baseline_type: ClinicianBaselineType = "none"
    has_demographic_subgroups: bool = False
    has_adversarial_sycophancy: bool = False
    pediatric_included: bool = False

    @field_validator("languages")
    @classmethod
    def _check_languages(cls, langs: list[str] | None) -> list[str] | None:
        if langs is None:
            return None
        if not langs:
            raise ValueError("languages must not be empty when provided")
        for code in langs:
            if not _ISO_639_1_RE.match(code):
                raise ValueError(f"Invalid ISO-639-1 language code '{code}'; expected ^[a-z]{{2}}$")
        if len(langs) != len(set(langs)):
            raise ValueError("languages must not contain duplicates")
        return langs

    @field_validator("public_release_date", mode="before")
    @classmethod
    def _coerce_pub_date(cls, v: object) -> object:
        if v is None:
            return None
        coerced = _coerce_date(v)
        if isinstance(coerced, str):
            _validate_date_str(coerced)
        return coerced
