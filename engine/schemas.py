"""Strict Pydantic v2 schemas and registry loader for MedBench Audit."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

if TYPE_CHECKING:
    from engine._v3_types import ClaimVsReplicationRecord
    from engine.schemas_v2 import BenchmarkV2, DisputeRecord, ModelV2, ScoreRecordV2

VerificationStatus = Literal["verified", "needs_verification", "quarantined"]
RiskLevel = Literal["low", "moderate", "high"]
TaskTier = Literal["Document/Communicate", "Detect/Interpret", "Act/Coordinate"]
Modality = Literal["Text", "Multimodal", "Agentic"]
AccessLevel = Literal["Private", "Gated", "Open"]
BenchmarkStatus = Literal["active", "saturated", "retired"]
HarnessId = Literal["inspect_ai", "lm_eval_harness", "helm"]
ScoreHarness = Literal[
    "inspect_ai",
    "lm_eval_harness",
    "helm",
    "official_leaderboard",
    "vendor_reported",
    "other",
]
RunType = Literal["independent", "vendor_self_report"]
VramTier = Literal[4, 8, 16, 24, 48, 80]
ModelCohort = Literal["2025-baseline", "2026-frontier"]
MetricFamily = Literal[
    "binomial_proportion",
    "rubric_score",
    "pairwise_win_rate",
    "composite_or_f1",
]
VarianceClass = Literal[
    "vendor_vs_independent_audit",
    "harness_prompt_delta",
    "metric_verbosity_adjustment",
    "cohort_pool_shift",
    "test_time_compute_delta",
    "third_party_cross_paper_delta",
]

_URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
_SLUG_RE = re.compile(r"^[a-z0-9-]+$")
_KEY_RE = re.compile(r"^[a-z0-9_]+$")
_ARXIV_RE = re.compile(r"^\d{4}\.\d{4,5}$")
_DOI_RE = re.compile(r"^10\.\S+$")


def _coerce_date(value: Any) -> Any:
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _validate_date_str(value: str) -> str:
    if not _DATE_RE.match(value):
        raise ValueError(f"Invalid date format '{value}'; expected YYYY-MM or YYYY-MM-DD")
    return value


def _validate_url_or_todo(value: str) -> str:
    if value == "TODO_VERIFY":
        return value
    if not _URL_RE.match(value):
        raise ValueError(f"Invalid URL '{value}'; expected http(s)://... or 'TODO_VERIFY'")
    return value


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AxisAssessment(StrictModel):
    score: float = Field(ge=0.0, le=10.0)
    risk_level: RiskLevel
    rationale: str = Field(min_length=20)
    evidence_urls: list[str] = Field(min_length=1)

    @field_validator("evidence_urls")
    @classmethod
    def _check_evidence_urls(cls, urls: list[str]) -> list[str]:
        return [_validate_url_or_todo(u) for u in urls]


class Axes(StrictModel):
    privacy: AxisAssessment
    originality: AxisAssessment
    freshness: AxisAssessment
    grading: AxisAssessment
    safety: AxisAssessment
    scope: AxisAssessment

    def score_dict(self) -> dict[str, float]:
        return {
            "privacy": float(self.privacy.score),
            "originality": float(self.originality.score),
            "freshness": float(self.freshness.score),
            "grading": float(self.grading.score),
            "safety": float(self.safety.score),
            "scope": float(self.scope.score),
        }


class TrajectoryPoint(StrictModel):
    date: str
    sota: float = Field(ge=0.0, le=100.0)
    model: str = Field(min_length=1)
    verification_status: VerificationStatus
    source_url: str

    @field_validator("date", mode="before")
    @classmethod
    def _coerce_pt_date(cls, v: Any) -> Any:
        return _coerce_date(v)

    @field_validator("date")
    @classmethod
    def _check_pt_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("source_url")
    @classmethod
    def _check_pt_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)


class Saturation(StrictModel):
    metric: str = Field(min_length=1)
    noise_ceiling_low: float | None = Field(default=None, ge=0.0, le=100.0)
    noise_ceiling_high: float | None = Field(default=None, ge=0.0, le=100.0)
    human_baseline: float | None = Field(default=None, ge=0.0, le=100.0)
    human_baseline_label: str | None = None
    latest_sota: float | None = Field(default=None, ge=0.0, le=100.0)
    saturated_override: bool = False
    trajectory: list[TrajectoryPoint] = Field(default_factory=list)
    verification_status: VerificationStatus

    @model_validator(mode="after")
    def _check_ceiling_order(self) -> Saturation:
        if (
            self.noise_ceiling_low is not None
            and self.noise_ceiling_high is not None
            and self.noise_ceiling_low > self.noise_ceiling_high
        ):
            raise ValueError("noise_ceiling_low must be <= noise_ceiling_high")
        return self


class TimelineEvent(StrictModel):
    date: str
    type: Literal[
        "release",
        "contamination",
        "errata",
        "guideline_update",
        "saturation",
        "retirement",
        "version",
    ]
    title: str = Field(min_length=10)
    url: str
    verification_status: VerificationStatus

    @field_validator("date", mode="before")
    @classmethod
    def _coerce_ev_date(cls, v: Any) -> Any:
        return _coerce_date(v)

    @field_validator("date")
    @classmethod
    def _check_ev_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("url")
    @classmethod
    def _check_ev_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)


class Citation(StrictModel):
    key: str
    entry_type: Literal["article", "inproceedings", "misc"]
    title: str = Field(min_length=1)
    authors: list[str] = Field(min_length=1)
    year: int = Field(ge=1990, le=2035)
    venue: str | None = None
    arxiv_id: str | None = None
    doi: str | None = None
    url: str
    verification_status: VerificationStatus

    @field_validator("key")
    @classmethod
    def _check_key(cls, v: str) -> str:
        if not _KEY_RE.match(v):
            raise ValueError(f"Invalid BibTeX key '{v}'; expected ^[a-z0-9_]+$")
        return v

    @field_validator("arxiv_id")
    @classmethod
    def _check_arxiv(cls, v: str | None) -> str | None:
        if v is not None and not _ARXIV_RE.match(v):
            raise ValueError(f"Invalid arXiv ID '{v}'; expected YYYY.NNNNN")
        return v

    @field_validator("doi")
    @classmethod
    def _check_doi(cls, v: str | None) -> str | None:
        if v is not None and not _DOI_RE.match(v):
            raise ValueError(f"Invalid DOI '{v}'; expected prefix '10.'")
        return v

    @field_validator("url")
    @classmethod
    def _check_cit_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)


class ReproduceLink(StrictModel):
    label: str = Field(min_length=1)
    url: str

    @field_validator("url")
    @classmethod
    def _check_rep_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)


class Benchmark(StrictModel):
    slug: str
    name: str = Field(min_length=1)
    full_name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    steward: str = Field(min_length=1)
    release_year: int = Field(ge=1990, le=2035)
    version: str | None = None
    license: str = Field(min_length=1)

    homepage_url: str
    paper_url: str
    repo_url: str | None = None

    clinical_task_tier: TaskTier
    modality: Modality
    specialties: list[str] = Field(min_length=1)
    access: AccessLevel
    status: BenchmarkStatus
    jurisdiction: str = Field(min_length=1)
    languages: list[str] = Field(min_length=1)

    n_items: int | None = Field(default=None, ge=1)
    grading_method: str = Field(min_length=1)
    harnesses: list[HarnessId] = Field(default_factory=list)
    reproduce: list[ReproduceLink] = Field(default_factory=list)
    parent_benchmark: str | None = None
    exclude_from_true_index_pool: bool = False

    axes: Axes
    saturation: Saturation
    timeline: list[TimelineEvent] = Field(default_factory=list)
    citation: Citation
    graveyard_note: str | None = None

    verification_status: VerificationStatus
    source_url: str
    last_audited: str
    auditors: list[str] = Field(min_length=1)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, v: str) -> str:
        if not _SLUG_RE.match(v):
            raise ValueError(f"Invalid slug '{v}'; expected ^[a-z0-9-]+$")
        return v

    @field_validator("homepage_url", "paper_url", "source_url")
    @classmethod
    def _check_urls(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @field_validator("repo_url")
    @classmethod
    def _check_repo_url(cls, v: str | None) -> str | None:
        return None if v is None else _validate_url_or_todo(v)

    @field_validator("last_audited", mode="before")
    @classmethod
    def _coerce_audit_date(cls, v: Any) -> Any:
        return _coerce_date(v)

    @field_validator("last_audited")
    @classmethod
    def _check_audit_date(cls, v: str) -> str:
        return _validate_date_str(v)


class Model(StrictModel):
    id: str
    name: str = Field(min_length=1)
    developer: str = Field(min_length=1)
    open_weight: bool
    license: str = Field(min_length=1)
    params_b: float | None = Field(default=None, gt=0)
    min_vram_gb: VramTier | None = None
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
    def _coerce_rel_date(cls, v: Any) -> Any:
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
    def _check_closed_vram(self) -> Model:
        if not self.open_weight and self.min_vram_gb is not None:
            raise ValueError("Closed models must have min_vram_gb = None")
        return self


class ScoreRecord(StrictModel):
    benchmark_slug: str
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    ci_low: float | None = Field(default=None, ge=0.0, le=100.0)
    ci_high: float | None = Field(default=None, ge=0.0, le=100.0)
    metric: str = Field(min_length=1)
    run_type: RunType
    harness: ScoreHarness
    date: str
    n_runs: int = Field(default=1, ge=1)
    n_items: int | None = Field(default=None, ge=1)
    harness_id: str | None = None
    reasoning_effort: str | None = None
    quant_precision: str | None = None
    stderr: float | None = Field(default=None, ge=0.0)
    verification_status: VerificationStatus
    source_url: str
    notes: str | None = None

    @field_validator("date", mode="before")
    @classmethod
    def _coerce_score_date(cls, v: Any) -> Any:
        return _coerce_date(v)

    @field_validator("date")
    @classmethod
    def _check_score_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("source_url")
    @classmethod
    def _check_score_url(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @model_validator(mode="after")
    def _check_score_ci_bounds(self) -> ScoreRecord:
        if self.ci_low is not None and self.ci_high is not None and self.ci_low > self.ci_high:
            raise ValueError("ci_low must be <= ci_high")
        if self.score is not None:
            if self.ci_low is not None and self.ci_low > self.score:
                raise ValueError("ci_low must be <= score")
            if self.ci_high is not None and self.score > self.ci_high:
                raise ValueError("score must be <= ci_high")
        return self


class ScoreFile(StrictModel):
    model_id: str
    records: list[ScoreRecord]


class Discrepancy(StrictModel):
    id: str = Field(min_length=1)
    benchmark_slug: str
    model_id: str
    vendor_score: float = Field(ge=0.0, le=100.0)
    independent_score: float = Field(ge=0.0, le=100.0)
    independent_harness: ScoreHarness
    scaffold_notes: str = Field(min_length=20)
    vendor_source_url: str
    independent_source_url: str
    date: str
    verification_status: VerificationStatus
    variance_class: VarianceClass | None = None

    @field_validator("date", mode="before")
    @classmethod
    def _coerce_disc_date(cls, v: Any) -> Any:
        return _coerce_date(v)

    @field_validator("date")
    @classmethod
    def _check_disc_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("vendor_source_url", "independent_source_url")
    @classmethod
    def _check_disc_urls(cls, v: str) -> str:
        return _validate_url_or_todo(v)

    @property
    def delta_pp(self) -> float:
        return round(self.vendor_score - self.independent_score, 4)


@dataclass
class Registry:
    benchmarks: dict[str, Benchmark | BenchmarkV2]
    models: dict[str, Model | ModelV2]
    scores: list[tuple[str, ScoreRecord | ScoreRecordV2]]
    discrepancies: list[Discrepancy]
    raw: dict[Path, Any]
    backlog_benchmarks: dict[str, Benchmark | BenchmarkV2] = field(default_factory=dict)
    disputes: list[DisputeRecord] = field(default_factory=list)
    claims_vs_replications: list[ClaimVsReplicationRecord] = field(default_factory=list)


class RegistryError(Exception):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("\n".join(errors))


def _load_yaml_file(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    return yaml.safe_load(text)


def _is_v2(data: Any) -> bool:
    return isinstance(data, dict) and data.get("schema_version") == 2


def load_registry(root: Path) -> Registry:
    """Load and cross-validate benchmarks, models, scores, discrepancies, disputes, and claims."""
    from engine._v3_types import ClaimVsReplicationRecord
    from engine.schemas_v2 import BenchmarkV2, DisputeRecord, ModelV2, ScoreFileV2

    errors: list[str] = []
    benchmarks: dict[str, Benchmark | BenchmarkV2] = {}
    models: dict[str, Model | ModelV2] = {}
    scores: list[tuple[str, ScoreRecord | ScoreRecordV2]] = []
    discrepancies: list[Discrepancy] = []
    disputes: list[DisputeRecord] = []
    claims_vs_replications: list[ClaimVsReplicationRecord] = []
    raw: dict[Path, Any] = {}

    bench_dir = root / "benchmarks"
    if bench_dir.exists():
        for path in sorted(bench_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                raw[path] = data
                cls_bench = BenchmarkV2 if _is_v2(data) else Benchmark
                bench = cls_bench.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            if bench.slug != path.stem:
                errors.append(f"{path}: slug '{bench.slug}' does not match filename '{path.stem}'")
            elif bench.slug in benchmarks:
                errors.append(f"{path}: duplicate benchmark slug '{bench.slug}'")
            else:
                benchmarks[bench.slug] = bench

    models_dir = root / "models"
    if models_dir.exists():
        for path in sorted(models_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                raw[path] = data
                cls_model = ModelV2 if _is_v2(data) else Model
                model = cls_model.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            if model.id != path.stem:
                errors.append(f"{path}: id '{model.id}' does not match filename '{path.stem}'")
            elif model.id in models:
                errors.append(f"{path}: duplicate model id '{model.id}'")
            else:
                models[model.id] = model

    for mid, model in sorted(models.items()):
        v3_mod = getattr(model, "v3", None)
        sup = getattr(v3_mod, "supersedes_model_id", None) if v3_mod is not None else None
        if sup is not None:
            if sup == mid:
                errors.append(f"models/{mid}.yaml: supersedes_model_id cannot reference self")
            elif sup not in models:
                errors.append(
                    f"models/{mid}.yaml: unknown supersedes_model_id '{sup}'"
                )

    scores_dir = root / "scores"
    seen_score_files: set[str] = set()
    if scores_dir.exists():
        for path in sorted(scores_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                raw[path] = data
                cls_sf = ScoreFileV2 if _is_v2(data) else ScoreFile
                sf = cls_sf.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            if sf.model_id != path.stem:
                errors.append(
                    f"{path}: model_id '{sf.model_id}' does not match filename '{path.stem}'"
                )
            if sf.model_id in seen_score_files:
                errors.append(f"{path}: duplicate score file for model '{sf.model_id}'")
            seen_score_files.add(sf.model_id)
            if sf.model_id not in models:
                errors.append(f"{path}: unknown model_id '{sf.model_id}'")
            for idx, rec in enumerate(sf.records):
                if rec.benchmark_slug not in benchmarks:
                    errors.append(
                        f"{path}: records[{idx}] references unknown benchmark "
                        f"'{rec.benchmark_slug}'"
                    )
                scores.append((sf.model_id, rec))

    disc_dir = root / "discrepancies"
    seen_disc_ids: set[str] = set()
    if disc_dir.exists():
        for path in sorted(disc_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                raw[path] = data
                disc = Discrepancy.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            if disc.id != path.stem:
                errors.append(f"{path}: id '{disc.id}' does not match filename '{path.stem}'")
            if disc.id in seen_disc_ids:
                errors.append(f"{path}: duplicate discrepancy id '{disc.id}'")
            seen_disc_ids.add(disc.id)
            if disc.benchmark_slug not in benchmarks:
                errors.append(f"{path}: unknown benchmark_slug '{disc.benchmark_slug}'")
            if disc.model_id not in models:
                errors.append(f"{path}: unknown model_id '{disc.model_id}'")
            discrepancies.append(disc)

    backlog_benchmarks: dict[str, Benchmark | BenchmarkV2] = {}
    backlog_dir = root / "backlog" / "benchmarks"
    if backlog_dir.exists():
        for path in sorted(backlog_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                cls_backlog = BenchmarkV2 if _is_v2(data) else Benchmark
                bench = cls_backlog.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            if bench.slug != path.stem:
                errors.append(
                    f"{path}: backlog slug '{bench.slug}' does not match filename '{path.stem}'"
                )
            elif bench.slug in benchmarks:
                errors.append(
                    f"{path}: backlog benchmark slug '{bench.slug}' duplicates active benchmark"
                )
            elif bench.slug in backlog_benchmarks:
                errors.append(f"{path}: duplicate backlog benchmark slug '{bench.slug}'")
            else:
                backlog_benchmarks[bench.slug] = bench

    all_known_slugs = set(benchmarks.keys()) | set(backlog_benchmarks.keys())
    for slug, bench in benchmarks.items():
        if bench.parent_benchmark is not None:
            if bench.parent_benchmark == slug:
                errors.append(f"benchmarks/{slug}.yaml: parent_benchmark cannot reference self")
            elif bench.parent_benchmark not in all_known_slugs:
                errors.append(
                    f"benchmarks/{slug}.yaml: unknown parent_benchmark '{bench.parent_benchmark}'"
                )

    disputes_dir = root / "disputes"
    seen_dispute_ids: set[str] = set()
    known_targets = all_known_slugs | set(models.keys())
    if disputes_dir.exists():
        for path in sorted(disputes_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                raw[path] = data
                dispute = DisputeRecord.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            if dispute.dispute_id != path.stem:
                errors.append(
                    f"{path}: dispute_id '{dispute.dispute_id}' "
                    f"does not match filename '{path.stem}'"
                )
            if dispute.dispute_id in seen_dispute_ids:
                errors.append(f"{path}: duplicate dispute_id '{dispute.dispute_id}'")
            seen_dispute_ids.add(dispute.dispute_id)
            if dispute.target_slug not in known_targets:
                errors.append(f"{path}: unknown target_slug '{dispute.target_slug}'")
            disputes.append(dispute)

    claims_dir = root / "claims_vs_replications"
    seen_claim_pairs: set[tuple[str, str]] = set()
    if claims_dir.exists():
        for path in sorted(claims_dir.glob("*.yaml")):
            try:
                data = _load_yaml_file(path)
                raw[path] = data
                claim = ClaimVsReplicationRecord.model_validate(data)
            except (yaml.YAMLError, ValidationError) as exc:
                errors.append(f"{path}: {exc}")
                continue
            pair = (claim.model_id, claim.benchmark_slug)
            if pair in seen_claim_pairs:
                errors.append(
                    f"{path}: duplicate claim pair ({claim.model_id}, {claim.benchmark_slug})"
                )
            seen_claim_pairs.add(pair)
            if claim.model_id not in models:
                errors.append(f"{path}: unknown model_id '{claim.model_id}'")
            if claim.benchmark_slug not in benchmarks:
                errors.append(f"{path}: unknown benchmark_slug '{claim.benchmark_slug}'")
            claims_vs_replications.append(claim)

    if errors:
        raise RegistryError(errors)

    return Registry(
        benchmarks=benchmarks,
        models=models,
        scores=scores,
        discrepancies=discrepancies,
        raw=raw,
        backlog_benchmarks=backlog_benchmarks,
        disputes=disputes,
        claims_vs_replications=claims_vs_replications,
    )


def _walk_unverified(obj: Any, prefix: str, out: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            if k == "verification_status" and v == "needs_verification":
                out.append(f"{path}=needs_verification")
            else:
                _walk_unverified(v, path, out)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _walk_unverified(item, f"{prefix}[{idx}]", out)
    elif isinstance(obj, str) and obj == "TODO_VERIFY":
        out.append(f"{prefix}=TODO_VERIFY")


def find_unverified(registry: Registry) -> list[str]:
    """Return every path in raw registry YAML with needs_verification or TODO_VERIFY."""
    found: list[str] = []
    for path in sorted(registry.raw.keys()):
        _walk_unverified(registry.raw[path], path.as_posix(), found)
    return found


def find_duplicate_scores(registry: Registry) -> list[str]:
    """Detect exact or rounded same-evaluator duplicate score records."""
    seen_exact: dict[tuple[Any, ...], int] = {}
    by_eval_date: dict[tuple[str, str, str, str], list[tuple[int, float]]] = {}
    duplicates: list[str] = []

    for idx, (mid, rec) in enumerate(registry.scores):
        slug = str(getattr(rec, "benchmark_slug", None) or getattr(rec, "benchmark", ""))
        raw_val = getattr(rec, "raw_score", None)
        raw = float(raw_val if raw_val is not None else (rec.score or 0.0))
        eval_date = str(getattr(rec, "evaluated_at", None) or rec.date or "")
        harness = str(getattr(rec, "harness", None) or "")
        inf_prov = str(getattr(rec, "inference_provider", None) or "").strip().lower()
        eval_org = str(getattr(rec, "evaluator_org", None) or "").strip().lower()
        source_url = str(getattr(rec, "source_url", None) or "").strip()

        exact_key = (mid, slug, round(raw, 4), source_url, eval_date, harness, inf_prov)
        if exact_key in seen_exact:
            duplicates.append(
                f"scores/{mid}.yaml[{idx}] ({slug}): "
                f"exact duplicate of record [{seen_exact[exact_key]}]"
            )
        else:
            seen_exact[exact_key] = idx

        # Redundant same-evaluator same-date duplicates when provider isn't differentiating
        actor = inf_prov or eval_org
        if actor and eval_date:
            eval_key = (mid, slug, eval_date, actor)
            for prev_idx, prev_raw in by_eval_date.get(eval_key, []):
                if abs(raw - prev_raw) <= 0.1 and (
                    not inf_prov or inf_prov == actor
                ):
                    duplicates.append(
                        f"scores/{mid}.yaml[{idx}] ({slug}): redundant same-evaluator duplicate "
                        f"of [{prev_idx}] ({actor}, {eval_date}, {prev_raw} vs {raw})"
                    )
            by_eval_date.setdefault(eval_key, []).append((idx, raw))

    return duplicates


def find_v2_schema_gaps(registry: Registry) -> list[str]:
    """Return paths of active benchmark, model, or score YAML files not yet at schema_version: 2."""
    gaps: list[str] = []
    for path in sorted(registry.raw.keys()):
        parent_name = path.parent.name
        if parent_name in ("benchmarks", "models", "scores"):
            data = registry.raw[path]
            if not _is_v2(data):
                gaps.append(f"{path.as_posix()} (missing schema_version: 2)")
    return gaps


def find_v3_coverage_gaps(registry: Registry) -> list[str]:
    """Return active benchmarks/models/claims/discrepancies missing required v3 metadata."""
    gaps: list[str] = []
    for slug in sorted(registry.benchmarks):
        bench = registry.benchmarks[slug]
        v3_ext = getattr(bench, "v3", None)
        if v3_ext is None:
            gaps.append(f"benchmarks/{slug}.yaml (missing v3 extension)")
        else:
            if getattr(v3_ext, "rubric_v3", None) is None:
                gaps.append(f"benchmarks/{slug}.yaml (missing v3.rubric_v3 axes 7-8)")
            if getattr(v3_ext, "metric_family", None) is None:
                gaps.append(f"benchmarks/{slug}.yaml (missing v3.metric_family)")
            if getattr(v3_ext, "clinical_domain", None) is None:
                gaps.append(f"benchmarks/{slug}.yaml (missing v3.clinical_domain)")
            if not getattr(v3_ext, "languages", None):
                gaps.append(f"benchmarks/{slug}.yaml (missing v3.languages)")
            if getattr(v3_ext, "geographic_region", None) is None:
                gaps.append(f"benchmarks/{slug}.yaml (missing v3.geographic_region)")
            if getattr(v3_ext, "regulatory_risk_tier", None) is None:
                gaps.append(f"benchmarks/{slug}.yaml (missing v3.regulatory_risk_tier)")
    for mid in sorted(registry.models):
        model = registry.models[mid]
        if getattr(model, "v3", None) is None:
            gaps.append(f"models/{mid}.yaml (missing v3 extension)")
    for disc in sorted(registry.discrepancies, key=lambda d: d.id):
        if getattr(disc, "variance_class", None) is None:
            gaps.append(f"discrepancies/{disc.id}.yaml (missing variance_class)")
    if not registry.claims_vs_replications:
        gaps.append("claims_vs_replications/ (no claim-vs-replication records found)")
    else:
        for claim in sorted(
            registry.claims_vs_replications,
            key=lambda c: (c.benchmark_slug, c.model_id),
        ):
            if getattr(claim, "variance_class", None) is None:
                gaps.append(
                    f"claims_vs_replications/{claim.benchmark_slug}__{claim.model_id}.yaml "
                    "(missing variance_class)"
                )
    return gaps


_V2_EXPORTS = {
    "BenchmarkV2",
    "ChaiPillar",
    "ClinicalModality",
    "ClinicalRiskTier",
    "ClinicalRubricProfile",
    "ClinicalSpecialty",
    "ConstructTaxonomy",
    "DeploymentTier",
    "DisputeRecord",
    "DisputeVerdict",
    "EvidenceRecord",
    "EvidenceType",
    "FailureMode",
    "GraderMethod",
    "HipaaBaaPosture",
    "ModelV2",
    "RubricType",
    "SaturationPoint",
    "ScoreFileV2",
    "ScoreRecordV2",
    "VerificationSource",
}


def __getattr__(name: str) -> Any:
    if name in _V2_EXPORTS:
        from engine import schemas_v2

        return getattr(schemas_v2, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
