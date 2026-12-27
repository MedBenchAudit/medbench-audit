"""v3.0 Star-Schema Parquet Warehouse, Psychometrics, Decision Inputs & Ingestion Manifests."""

from __future__ import annotations

import csv
import datetime
import importlib.metadata
import json
import statistics
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from engine.decision import bootstrap_win_probabilities
from engine.forensics import (
    classify_retirement_status,
    compute_coverage_gaps,
    compute_frontier_velocity,
    compute_judge_bias_audit,
    compute_upgrade_regressions,
    compute_workflow_open_vs_closed_gaps,
)
from engine.psychometrics import (
    benchmark_discrimination_and_velocity,
    classify_contamination_window,
    dense_core_pca,
    inter_benchmark_spearman,
    latent_factor_pca,
    minimum_detectable_effect,
    power_tier,
    wilson_ci,
)
from engine.schemas import Registry

_ZENODO_DOI = "10.5281/zenodo.25037360"
_ZENODO_CONCEPT_DOI = "10.5281/zenodo.25037360"
_LATEST_ZENODO_ARCHIVE = {
    "version": "4.0.0",
    "version_doi": "10.5281/zenodo.25485733",
    "record_url": "https://zenodo.org/records/25485733",
    "concept_doi": "10.5281/zenodo.25037360",
    "published_date": "2026-12-21",
    "archived_counts": {"benchmarks": 41, "models": 112, "scores": 664},
    "previous_versions": [
        {
            "version": "3.0.0",
            "version_doi": "10.5281/zenodo.25448287",
            "published_date": "2026-12-20",
            "archived_counts": {"benchmarks": 38, "models": 112, "scores": 528},
        },
        {
            "version": "2.1.0",
            "version_doi": "10.5281/zenodo.25146446",
            "published_date": "2026-12-13",
            "archived_counts": {"benchmarks": 34, "models": 66, "scores": 373},
        },
        {
            "version": "2.0.1",
            "version_doi": "10.5281/zenodo.25037361",
            "published_date": "2026-12-10",
            "archived_counts": {"benchmarks": 26, "models": 39, "scores": 200},
        },
    ],
}
_SITE_ORIGIN = "https://medbenchaudit.org"
_DEFAULT_REG_DIR = Path(__file__).resolve().parents[1] / "registry"

_DIM_MODELS_FIELDS: list[tuple[str, pa.DataType, bool, str]] = [
    ("model_id", pa.string(), False, "Canonical model slug identifier."),
    ("model_name", pa.string(), False, "Human-readable model display name."),
    ("provider", pa.string(), False, "Model developer / provider organization."),
    ("cohort", pa.string(), False, "Evaluation cohort (2025-baseline or 2026-frontier)."),
    ("release_date", pa.string(), False, "ISO release date or month."),
    ("open_weight", pa.bool_(), False, "Whether weights are publicly downloadable."),
    ("license_spdx", pa.string(), True, "Standardized license identifier."),
    ("hipaa_baa_posture", pa.string(), False, "HIPAA BAA availability posture."),
    ("deployment_tier", pa.string(), True, "Legacy v2 hosting footprint tier."),
    ("input_cost_per_1m_usd", pa.float64(), True, "API input list price per 1M tokens."),
    ("output_cost_per_1m_usd", pa.float64(), True, "API output list price per 1M tokens."),
    ("context_window", pa.int64(), True, "Verified context window length in tokens."),
    ("params_total_b", pa.float64(), True, "Total model parameters in billions."),
    ("params_active_b", pa.float64(), True, "Active parameters per forward pass (billions)."),
    ("vision_capable", pa.bool_(), False, "Supports multimodal image/PDF inputs."),
    ("tool_calling_capable", pa.bool_(), False, "Supports structured function/tool calling."),
    ("min_ram_gb_quantized", pa.float64(), True, "Minimum quantized RAM/VRAM footprint (GB)."),
    ("min_vram_gb_bf16", pa.float64(), True, "Minimum BF16 VRAM footprint (GB)."),
    ("recommended_gpu_count", pa.int64(), True, "Recommended GPU count for self-hosting."),
    ("throughput_tok_per_sec", pa.float64(), True, "Measured output throughput (tok/s)."),
    ("deployment_profile", pa.string(), True, "v3 deployment profile classification."),
    ("effective_from", pa.string(), True, "Validity window start date (YYYY-MM-DD)."),
    ("effective_to", pa.string(), True, "Validity window end date (YYYY-MM-DD)."),
    (
        "model_paradigm",
        pa.string(),
        False,
        "Model paradigm: generative_llm, decision_classifier, or hybrid_router.",
    ),
    (
        "decision_primitives",
        pa.string(),
        True,
        "Comma-separated supported decision primitives (choice,score,noul,bbox,number,span).",
    ),
    (
        "output_tokens_free",
        pa.bool_(),
        False,
        "True when output tokens carry zero API charge (single-pass decision models).",
    ),
    (
        "aa_decision_index_v2_1",
        pa.float64(),
        True,
        "Artificial Analysis Decision Index v2.1 score (0-100).",
    ),
    ("model_segment", pa.string(), False, "UI/analytical model segment classification."),
    ("ranking_status", pa.string(), False, "Clean Pool ranking or classifier/emerging status."),
    ("model_family", pa.string(), True, "Canonical model lineage family identifier."),
    ("supersedes_model_id", pa.string(), True, "Prior model_id superseded by this release."),
    ("zdr_available", pa.bool_(), True, "Zero Data Retention (ZDR) availability posture."),
    ("snapshot_pinning", pa.string(), False, "API/weight snapshot immutability posture."),
    (
        "lifecycle_status",
        pa.string(),
        False,
        "Model lifecycle status (active, preview, deprecated).",
    ),
    ("cost_per_1m_tasks_usd", pa.float64(), True, "Task-priced cost per 1M decision tasks (USD)."),
    ("latency_ms_median", pa.float64(), True, "Median decision latency in milliseconds."),
    (
        "aa_symmetry_score",
        pa.float64(),
        True,
        "Artificial Analysis AA-Symmetry invariance score (0-100).",
    ),
]

_DIM_BENCHMARKS_FIELDS: list[tuple[str, pa.DataType, bool, str]] = [
    ("benchmark_slug", pa.string(), False, "Active benchmark slug identifier."),
    ("benchmark_name", pa.string(), False, "Benchmark display name."),
    ("tier", pa.string(), False, "Computed integrity audit tier (S, A, B, C, D)."),
    ("effective_score", pa.float64(), False, "Weighted 6-axis score after veto caps."),
    ("clean_pool", pa.bool_(), False, "Included in Clean Pool v2."),
    ("modality", pa.string(), False, "Construct modality taxonomy."),
    ("risk_tier", pa.string(), True, "Clinical decision risk tier."),
    ("physician_baseline_pct", pa.float64(), True, "Published clinician baseline score (%)."),
    ("specialties", pa.string(), False, "Comma-separated clinical specialties."),
    ("chai_pillars", pa.string(), False, "Comma-separated CHAI assurance pillars."),
    ("sample_size_n", pa.int64(), True, "Benchmark evaluation sample size N."),
    ("public_release_date", pa.string(), True, "Public benchmark release date (YYYY-MM-DD)."),
    ("fhir_native", pa.bool_(), False, "Uses live or bundle HL7 FHIR execution."),
    ("sql_execution", pa.bool_(), False, "Requires SQL/database execution."),
    ("execution_fidelity", pa.float64(), True, "Rubric Axis 7 execution fidelity (0-10)."),
    ("replication_integrity", pa.float64(), True, "Rubric Axis 8 replication integrity (0-10)."),
    ("metric_family", pa.string(), True, "Grading metric family (binomial, rubric, pairwise)."),
    ("ci_applicability", pa.string(), False, "Whether binomial Wilson CI / MDE applies."),
    ("mde_80_pp", pa.float64(), True, "Two-sided 80%-power Minimum Detectable Effect (pp)."),
    ("power_tier", pa.string(), True, "Statistical power tier from MDE at N."),
    ("clinical_domain", pa.string(), True, "Canonical clinical workflow domain."),
    ("languages", pa.string(), False, "Comma-separated ISO-639-1 language codes."),
    ("geographic_region", pa.string(), True, "Canonical geographic validation region."),
    ("regulatory_risk_tier", pa.string(), True, "Canonical regulatory risk tier."),
    ("clinician_baseline_type", pa.string(), False, "Human clinician comparator baseline type."),
    (
        "has_demographic_subgroups",
        pa.bool_(),
        False,
        "Reports disaggregated demographic equity subgroups.",
    ),
    ("has_adversarial_sycophancy", pa.bool_(), False, "Tests adversarial sycophancy or pushback."),
    (
        "pediatric_included",
        pa.bool_(),
        False,
        "Includes pediatric or adolescent clinical scenarios.",
    ),
    ("retirement_status", pa.string(), False, "Saturation/discrimination status classification."),
    (
        "is_graveyard",
        pa.bool_(),
        False,
        "True when tier in {C,D} or health_status in {RETIRED,SATURATED}.",
    ),
]

_FACT_SCORES_FIELDS: list[tuple[str, pa.DataType, bool, str]] = [
    ("run_id", pa.string(), False, "Deterministic unique evaluation run identifier."),
    ("source_id", pa.string(), False, "Normalized primary source or leaderboard key."),
    (
        "is_canonical_run",
        pa.bool_(),
        False,
        "True for the single canonical run per (model_id, benchmark_slug).",
    ),
    ("model_id", pa.string(), False, "Foreign key referencing dim_models.model_id."),
    (
        "benchmark_slug",
        pa.string(),
        False,
        "Foreign key referencing dim_benchmarks.benchmark_slug.",
    ),
    ("raw_score", pa.float64(), False, "Primary unadjusted benchmark score (0-100)."),
    ("length_adjusted_score", pa.float64(), True, "Length/verbosity-adjusted score (0-100)."),
    ("metric_family", pa.string(), True, "Benchmark grading metric family."),
    ("ci_applicability", pa.string(), False, "Whether binomial Wilson CI applies."),
    ("wilson_ci_low", pa.float64(), True, "Exact Wilson 95% CI lower bound (binomial only)."),
    ("wilson_ci_high", pa.float64(), True, "Exact Wilson 95% CI upper bound (binomial only)."),
    ("sample_size_n", pa.int64(), True, "Sample size N for this score evaluation."),
    ("n_runs", pa.int64(), False, "Number of repeated evaluation runs."),
    ("n_items", pa.int64(), True, "Item count N for composite run key."),
    ("harness_id", pa.string(), True, "Composite key harness identifier."),
    ("reasoning_effort", pa.string(), True, "Composite key reasoning effort level."),
    ("quant_precision", pa.string(), True, "Composite key weight quantization precision."),
    ("pass_at_1", pa.float64(), True, "Single-attempt pass@1 rate (%)."),
    ("pass_k_reliability", pa.float64(), True, "All-k-attempts Pass^k reliability (%)."),
    ("pass_k_value", pa.int64(), True, "Reliability horizon k (>= 2)."),
    ("harness_range_pp", pa.float64(), True, "Observed cross-harness range (pp)."),
    ("evidence_tier", pa.string(), True, "Evidence tier (A, B, C, or D)."),
    ("verification_source", pa.string(), False, "Primary verification class."),
    ("evaluator_org", pa.string(), True, "Independent evaluating organization."),
    ("evaluated_at", pa.string(), False, "Evaluation date (ISO-8601)."),
    ("contamination_window", pa.string(), False, "Prospective vs. retrospective timing."),
    ("reasoning_tokens_median", pa.int64(), True, "Median reasoning tokens per task."),
    ("answer_tokens_median", pa.int64(), True, "Median visible answer tokens per task."),
    ("latency_sec_median", pa.float64(), True, "Median task latency in seconds."),
    ("cost_per_task_usd", pa.float64(), True, "Measured USD cost per task."),
    ("cost_per_correct_decision_usd", pa.float64(), True, "Effective USD per correct task."),
    ("protocol_reasoning_effort", pa.string(), True, "EvalProtocol reasoning effort setting."),
    ("protocol_temperature", pa.float64(), True, "EvalProtocol sampling temperature."),
    ("protocol_thinking_enabled", pa.bool_(), True, "EvalProtocol thinking mode flag."),
    ("protocol_quantization", pa.string(), True, "EvalProtocol weight quantization."),
    ("protocol_scaffold_type", pa.string(), True, "EvalProtocol interaction scaffold."),
    ("protocol_judge_model_id", pa.string(), True, "EvalProtocol LLM judge model ID."),
    ("ece", pa.float64(), True, "Expected Calibration Error (0.0-1.0, lower is better)."),
    ("brier_score", pa.float64(), True, "Proper Brier score (0.0-2.0, lower is better)."),
    (
        "error_detection_auroc",
        pa.float64(),
        True,
        "AUROC of confidence/probability for separating correct vs incorrect answers.",
    ),
    (
        "overconfident_p1_pct",
        pa.float64(),
        True,
        "Percentage of answers assigned probability P = 1.0.",
    ),
    (
        "option_rotation_flip_pct",
        pa.float64(),
        True,
        "Answer instability (%) under MCQ option-order permutation.",
    ),
    (
        "referral_20pct_error_capture_pct",
        pa.float64(),
        True,
        "Share (%) of total errors captured in the least-confident 20% bracket.",
    ),
    (
        "judge_same_provider_flag",
        pa.bool_(),
        True,
        "True if LLM judge shares provider with evaluated model, False if cross-provider.",
    ),
    ("tokens_per_task_median", pa.int64(), True, "Median total tokens per task."),
    ("inference_provider", pa.string(), True, "Evaluating harness or inference provider tag."),
]

_FACT_CLAIMS_FIELDS: list[tuple[str, pa.DataType, bool, str]] = [
    ("record_id", pa.string(), False, "Unique claim-vs-replication identifier."),
    ("model_id", pa.string(), False, "Foreign key referencing dim_models.model_id."),
    (
        "benchmark_slug",
        pa.string(),
        False,
        "Foreign key referencing dim_benchmarks.benchmark_slug.",
    ),
    ("self_reported_score", pa.float64(), False, "Vendor or primary-card claimed score (%)."),
    ("independent_score", pa.float64(), False, "Independent replication score (%)."),
    ("replication_gap_pp", pa.float64(), False, "independent_score - self_reported_score (pp)."),
    ("severe_divergence_flag", pa.bool_(), False, "True when |replication_gap_pp| >= 10.0."),
    ("variance_class", pa.string(), True, "Classified methodological variance cause."),
    ("self_report_url", pa.string(), False, "Primary URL for claimed score."),
    ("independent_url", pa.string(), False, "Primary URL for independent replication."),
    ("self_report_protocol", pa.string(), True, "JSON-serialized claim EvalProtocol."),
    ("independent_protocol", pa.string(), True, "JSON-serialized independent EvalProtocol."),
    ("notes", pa.string(), True, "Methodological summary of replication delta."),
]

_FACT_FAILURE_MODES_FIELDS: list[tuple[str, pa.DataType, bool, str]] = [
    ("model_id", pa.string(), False, "Foreign key referencing dim_models.model_id."),
    (
        "benchmark_slug",
        pa.string(),
        False,
        "Foreign key referencing dim_benchmarks.benchmark_slug.",
    ),
    ("failure_class", pa.string(), False, "ClinicalFailureClass enum identifier."),
    ("rate_pct", pa.float64(), False, "Observed failure incidence rate (0-100%)."),
    ("sample_size_n", pa.int64(), False, "Denominator sample size N."),
    ("source_url", pa.string(), False, "Primary evidence URL."),
]


def _engine_version() -> str:
    try:
        ver = importlib.metadata.version("medbench-audit")
        return ver.replace("rc", "-rc.") if "rc" in ver and "-rc." not in ver else ver
    except importlib.metadata.PackageNotFoundError:
        return "3.0.0"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _parse_iso_date(value: Any) -> datetime.date | None:
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    if len(raw) == 7:
        raw = f"{raw}-01"
    try:
        return datetime.date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _arrow_to_sql(pa_type: pa.DataType, dialect: str) -> str:
    if pa.types.is_boolean(pa_type):
        return "BOOL" if dialect == "bigquery" else "BOOLEAN"
    if pa.types.is_integer(pa_type):
        return {"duckdb": "BIGINT", "snowflake": "NUMBER(38,0)", "bigquery": "INT64"}[dialect]
    if pa.types.is_floating(pa_type):
        return {"duckdb": "DOUBLE", "snowflake": "FLOAT", "bigquery": "FLOAT64"}[dialect]
    return {"duckdb": "VARCHAR", "snowflake": "VARCHAR", "bigquery": "STRING"}[dialect]


def _write_parquet_and_csv(
    warehouse_dir: Path,
    name: str,
    fields: list[tuple[str, pa.DataType, bool, str]],
    rows: list[dict[str, Any]],
) -> None:
    warehouse_dir.mkdir(parents=True, exist_ok=True)
    col_names = [f[0] for f in fields]
    schema = pa.schema(
        [pa.field(cname, ctype, nullable=nullable) for cname, ctype, nullable, _ in fields]
    )
    pa_cols = {cname: [r.get(cname) for r in rows] for cname in col_names}
    table = pa.table(pa_cols, schema=schema)
    pq.write_table(table, warehouse_dir / f"{name}.parquet", compression="snappy")

    with (warehouse_dir / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(col_names)
        for row in rows:
            writer.writerow(["" if row.get(col) is None else row.get(col) for col in col_names])


def _select_canonical_matrix(
    fact_scores_rows: list[dict[str, Any]],
    compiled_scores: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, float]]:
    """Select canonical raw_score per (benchmark_slug, model_id) and mark is_canonical_run."""
    _ = compiled_scores
    best: dict[tuple[str, str], tuple[tuple[int, int, str, int, float], int, float]] = {}
    for idx, row in enumerate(fact_scores_rows):
        slug = str(row["benchmark_slug"])
        mid = str(row["model_id"])
        raw = float(row["raw_score"])
        prio = (
            2
            if row["verification_source"] == "independent_replication"
            else (1 if row["verification_source"] == "benchmark_owner_reported" else 0),
            1 if row.get("_run_type") == "independent" else 0,
            str(row["evaluated_at"]),
            int(row["n_runs"]),
            raw,
        )
        pair = (slug, mid)
        if pair not in best or prio > best[pair][0]:
            best[pair] = (prio, idx, raw)

    canonical_indices = {item[1] for item in best.values()}
    for idx, row in enumerate(fact_scores_rows):
        row["is_canonical_run"] = idx in canonical_indices

    matrix: dict[str, dict[str, float]] = {}
    for (slug, mid), (_, _, raw) in best.items():
        matrix.setdefault(slug, {})[mid] = raw
    return matrix


def _classify_model_segment_and_status(
    m: dict[str, Any],
    *,
    is_ranked: bool,
    score_count: int,
) -> tuple[str, str]:
    v3 = m.get("v3") or {}
    paradigm = str(v3.get("model_paradigm") or "generative_llm")
    if paradigm == "decision_classifier":
        return "system_one_classifier", "system_one_classifier"
    if is_ranked:
        ranking_status = "ranked_clean_pool"
    elif score_count > 0:
        ranking_status = "emerging_partial_eval"
    else:
        ranking_status = "cataloged_awaiting_clinical_eval"

    is_open = bool(m.get("open_weight"))
    min_ram = v3.get("min_ram_gb_quantized")
    dep_prof = v3.get("deployment_profile")
    if is_open and (dep_prof == "edge_local" or (min_ram is not None and float(min_ram) <= 16.0)):
        segment = "edge_local"
    elif is_open:
        segment = "open_weight"
    elif ranking_status != "ranked_clean_pool":
        segment = "emerging"
    else:
        segment = "frontier_proprietary"
    return segment, ranking_status


def _build_dim_models(
    compiled_models: list[dict[str, Any]],
    compiled_scores: list[dict[str, Any]] | None = None,
    true_index_v2: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ranked_rows = (true_index_v2 or {}).get("ranked_models") or []
    ranked_by_id = {str(r["model_id"]): r for r in ranked_rows}
    score_counts: dict[str, int] = {}
    for s in compiled_scores or []:
        mid = str(s["model_id"])
        score_counts[mid] = score_counts.get(mid, 0) + 1

    rows: list[dict[str, Any]] = []
    for m in sorted(compiled_models, key=lambda item: str(item["id"])):
        mid = str(m["id"])
        v3 = m.get("v3") or {}
        mods = m.get("input_modalities") or ["text"]
        prims = v3.get("decision_primitives")
        segment, ranking_status = _classify_model_segment_and_status(
            m,
            is_ranked=mid in ranked_by_id,
            score_count=score_counts.get(mid, 0),
        )
        r_info = ranked_by_id.get(mid)
        rows.append(
            {
                "model_id": mid,
                "model_name": str(m["name"]),
                "provider": str(m["developer"]),
                "cohort": str(m.get("cohort") or "2025-baseline"),
                "release_date": str(m["release_date"]),
                "open_weight": bool(m["open_weight"]),
                "license_spdx": m.get("license_spdx"),
                "hipaa_baa_posture": str(m.get("hipaa_baa_posture") or "unknown"),
                "deployment_tier": m.get("deployment_tier"),
                "input_cost_per_1m_usd": m.get("input_cost_per_1m_usd"),
                "output_cost_per_1m_usd": m.get("output_cost_per_1m_usd"),
                "context_window": None,
                "params_total_b": v3.get("params_total_b") if v3 else m.get("parameter_count_b"),
                "params_active_b": v3.get("params_active_b"),
                "vision_capable": bool(v3.get("vision_capable", "image" in mods)),
                "tool_calling_capable": bool(v3.get("tool_calling_capable", True)),
                "min_ram_gb_quantized": v3.get("min_ram_gb_quantized"),
                "min_vram_gb_bf16": v3.get("min_vram_gb_bf16"),
                "recommended_gpu_count": v3.get("recommended_gpu_count"),
                "throughput_tok_per_sec": v3.get("throughput_tok_per_sec"),
                "deployment_profile": v3.get("deployment_profile"),
                "effective_from": v3.get("effective_from"),
                "effective_to": v3.get("effective_to"),
                "model_paradigm": str(v3.get("model_paradigm") or "generative_llm"),
                "decision_primitives": ",".join(str(p) for p in prims) if prims else None,
                "output_tokens_free": bool(v3.get("output_tokens_free", False)),
                "aa_decision_index_v2_1": v3.get("aa_decision_index_v2_1"),
                "model_segment": segment,
                "ranking_status": ranking_status,
                "model_family": v3.get("model_family"),
                "supersedes_model_id": v3.get("supersedes_model_id"),
                "zdr_available": v3.get("zdr_available"),
                "snapshot_pinning": str(v3.get("snapshot_pinning") or "unknown"),
                "lifecycle_status": str(v3.get("lifecycle_status") or "active"),
                "cost_per_1m_tasks_usd": v3.get("cost_per_1m_tasks_usd"),
                "latency_ms_median": v3.get("latency_ms_median"),
                "aa_symmetry_score": v3.get("aa_symmetry_score"),
                "_bt_index": float(r_info["bt_index"]) if r_info else None,
                "_k_clean": int(r_info["k_clean"]) if r_info else 0,
            }
        )

    status_order = {
        "ranked_clean_pool": 0,
        "system_one_classifier": 1,
        "emerging_partial_eval": 2,
        "cataloged_awaiting_clinical_eval": 3,
    }
    rows.sort(
        key=lambda r: (
            status_order.get(r["ranking_status"], 9),
            -(
                r["_bt_index"]
                if r["_bt_index"] is not None
                else (
                    float(r["aa_decision_index_v2_1"])
                    if r["aa_decision_index_v2_1"] is not None
                    else -1.0
                )
            ),
            -r["_k_clean"],
            r["model_id"],
        )
    )
    for r in rows:
        r.pop("_bt_index", None)
        r.pop("_k_clean", None)
    return rows


def _build_dim_benchmarks(
    compiled_benchmarks: list[dict[str, Any]], clean_pool_set: set[str]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for b in sorted(compiled_benchmarks, key=lambda item: str(item["slug"])):
        slug = str(b["slug"])
        c = b["computed"]
        construct = b.get("construct") or {}
        rubric_prof = b.get("clinical_rubric_profile") or {}
        v3 = b.get("v3") or {}
        rubric_v3 = v3.get("rubric_v3") or {}

        n_val = v3.get("sample_size_n") or b.get("n_items")
        m_fam = v3.get("metric_family")
        is_binomial = m_fam == "binomial_proportion"
        ci_app = "binomial_wilson_valid" if is_binomial else "non_binomial_metric_excluded"
        mde_val = (
            minimum_detectable_effect(int(n_val), baseline_rate=50.0, is_percentage=True)
            if is_binomial and n_val is not None and int(n_val) > 0
            else None
        )
        p_tier = power_tier(mde_val) if mde_val is not None else None
        specs = rubric_prof.get("specialties") or b.get("specialties") or []
        pillars = rubric_prof.get("chai_assurance_pillars") or []
        langs = v3.get("languages") or b.get("languages") or ["en"]

        rows.append(
            {
                "benchmark_slug": slug,
                "benchmark_name": str(b["name"]),
                "tier": str(c["tier"]),
                "effective_score": float(c["effective_score"]),
                "clean_pool": slug in clean_pool_set,
                "modality": str(construct.get("modality") or b.get("modality") or "Text"),
                "risk_tier": construct.get("risk_tier"),
                "physician_baseline_pct": rubric_prof.get("physician_baseline_pct"),
                "specialties": ",".join(str(x) for x in specs),
                "chai_pillars": ",".join(str(x) for x in pillars),
                "sample_size_n": int(n_val) if n_val is not None else None,
                "public_release_date": v3.get("public_release_date"),
                "fhir_native": bool(v3.get("fhir_native", False)),
                "sql_execution": bool(v3.get("sql_execution", False)),
                "execution_fidelity": rubric_v3.get("execution_fidelity"),
                "replication_integrity": rubric_v3.get("replication_integrity"),
                "metric_family": m_fam,
                "ci_applicability": ci_app,
                "mde_80_pp": mde_val,
                "power_tier": p_tier,
                "clinical_domain": v3.get("clinical_domain"),
                "languages": ",".join(str(x) for x in langs),
                "geographic_region": v3.get("geographic_region"),
                "regulatory_risk_tier": v3.get("regulatory_risk_tier"),
                "clinician_baseline_type": str(v3.get("clinician_baseline_type") or "none"),
                "has_demographic_subgroups": bool(v3.get("has_demographic_subgroups", False)),
                "has_adversarial_sycophancy": bool(v3.get("has_adversarial_sycophancy", False)),
                "pediatric_included": bool(v3.get("pediatric_included", False)),
                "retirement_status": "active_discriminating",
                "is_graveyard": str(c["tier"]) in ("C", "D")
                or str(c["health_status"]) in ("RETIRED", "SATURATED"),
            }
        )
    tier_order = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}
    rows.sort(
        key=lambda r: (
            -int(bool(r["clean_pool"])),
            tier_order.get(r["tier"], 9),
            -float(r["effective_score"]),
            -(int(r["sample_size_n"]) if r["sample_size_n"] is not None else 0),
            r["benchmark_slug"],
        )
    )
    return rows


def _normalize_source_id(s: dict[str, Any]) -> str:
    """Normalize primary source URL / provider / org into a deterministic source_id."""
    prov = str(s.get("inference_provider") or "").strip().lower()
    if prov:
        return prov.replace("-", "_").replace(" ", "_")
    url = str(s.get("source_url") or "").lower()
    if "vals.ai" in url:
        return "vals_ai"
    if "fireworks.ai" in url:
        return "fireworks_sii"
    if "artificialanalysis.ai" in url:
        return "artificial_analysis"
    if "inclusionmed" in url:
        return "inclusionmed"
    if "healthbenchprofessional.com" in url:
        return "healthbench_tracker"
    if "medhelm.org" in url or "crfm.stanford.edu" in url:
        return "medhelm_stanford"
    if "10.12701/jyms.2026.43.80" in url:
        return "jyms_2026_43_80"
    if "arxiv.org/abs/" in url:
        aid = url.split("arxiv.org/abs/", 1)[1].split("v", 1)[0].strip("/")
        return "arxiv_" + aid.replace(".", "_")
    org = str(s.get("evaluator_org") or "primary_source").strip().lower()
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in org).strip("_")
    return cleaned or "primary_source"


def _build_fact_scores_and_failures(
    compiled_scores: list[dict[str, Any]],
    model_rows: list[dict[str, Any]],
    bench_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    model_rel = {r["model_id"]: _parse_iso_date(r["release_date"]) for r in model_rows}
    bench_pub = {r["benchmark_slug"]: _parse_iso_date(r["public_release_date"]) for r in bench_rows}
    bench_n = {r["benchmark_slug"]: r["sample_size_n"] for r in bench_rows}
    bench_fam = {r["benchmark_slug"]: r.get("metric_family") for r in bench_rows}
    bench_ci_app = {r["benchmark_slug"]: r["ci_applicability"] for r in bench_rows}

    score_rows: list[dict[str, Any]] = []
    failure_rows: list[dict[str, Any]] = []
    seen_run_ids: dict[str, int] = {}

    for s in compiled_scores:
        mid = str(s["model_id"])
        slug = str(s["benchmark_slug"])
        raw_score = float(s.get("raw_score", s["score"]))
        source_id = _normalize_source_id(s)
        base_run_id = f"{mid}__{slug}__{source_id}"
        idx_num = seen_run_ids.get(base_run_id, 0) + 1
        seen_run_ids[base_run_id] = idx_num
        run_id = f"{base_run_id}__r{idx_num}"
        m_fam = bench_fam.get(slug)
        ci_app = bench_ci_app.get(slug, "non_binomial_metric_excluded")
        n_val = s.get("sample_size_n") or bench_n.get(slug)
        if m_fam == "binomial_proportion" and n_val is not None and int(n_val) > 0:
            w_lo, w_hi = wilson_ci(raw_score, int(n_val), is_percentage=True)
        else:
            w_lo, w_hi = None, None

        cost_task = s.get("cost_per_task_usd")
        cost_correct = (
            round(float(cost_task) / (raw_score / 100.0), 6)
            if cost_task is not None and raw_score > 0.0
            else None
        )
        proto = s.get("eval_protocol") or {}
        contam_win = classify_contamination_window(model_rel.get(mid), bench_pub.get(slug))

        score_rows.append(
            {
                "run_id": run_id,
                "source_id": source_id,
                "is_canonical_run": True,
                "model_id": mid,
                "benchmark_slug": slug,
                "raw_score": raw_score,
                "length_adjusted_score": s.get("length_adjusted_score"),
                "metric_family": m_fam,
                "ci_applicability": ci_app,
                "wilson_ci_low": w_lo,
                "wilson_ci_high": w_hi,
                "sample_size_n": int(n_val) if n_val is not None else None,
                "n_runs": int(s.get("n_runs") or 1),
                "n_items": int(s["n_items"])
                if s.get("n_items") is not None
                else (int(n_val) if n_val is not None else None),
                "harness_id": str(s.get("harness_id") or s.get("harness") or "") or None,
                "reasoning_effort": (
                    s.get("reasoning_effort") or proto.get("reasoning_effort") or None
                ),
                "quant_precision": (
                    s.get("quant_precision") or proto.get("quantization") or None
                ),
                "pass_at_1": s.get("pass_at_1"),
                "pass_k_reliability": s.get("pass_k_reliability"),
                "pass_k_value": s.get("pass_k_value"),
                "harness_range_pp": s.get("harness_range_pp"),
                "evidence_tier": s.get("evidence_tier"),
                "verification_source": str(
                    s.get("verification_source") or "independent_replication"
                ),
                "evaluator_org": s.get("evaluator_org"),
                "evaluated_at": str(s.get("evaluated_at") or s.get("date") or ""),
                "contamination_window": contam_win,
                "reasoning_tokens_median": s.get("reasoning_tokens_median"),
                "answer_tokens_median": s.get("answer_tokens_median"),
                "latency_sec_median": s.get("latency_sec_median"),
                "cost_per_task_usd": cost_task,
                "cost_per_correct_decision_usd": cost_correct,
                "protocol_reasoning_effort": proto.get("reasoning_effort"),
                "protocol_temperature": proto.get("temperature"),
                "protocol_thinking_enabled": proto.get("thinking_enabled"),
                "protocol_quantization": proto.get("quantization"),
                "protocol_scaffold_type": proto.get("scaffold_type"),
                "protocol_judge_model_id": proto.get("judge_model_id"),
                "ece": s.get("ece"),
                "brier_score": s.get("brier_score"),
                "error_detection_auroc": s.get("error_detection_auroc"),
                "overconfident_p1_pct": s.get("overconfident_p1_pct"),
                "option_rotation_flip_pct": s.get("option_rotation_flip_pct"),
                "referral_20pct_error_capture_pct": s.get("referral_20pct_error_capture_pct"),
                "judge_same_provider_flag": None,
                "tokens_per_task_median": s.get("tokens_per_task_median"),
                "inference_provider": s.get("inference_provider"),
                "_run_type": s.get("run_type"),
                "_source_url": str(s.get("source_url") or "").strip(),
            }
        )

        fm = s.get("failure_modes")
        if isinstance(fm, dict):
            fm_n = int(fm["sample_size_n"])
            fm_url = str(fm["source_url"])
            rates = fm.get("rates") or {}
            counts = fm.get("counts") or {}
            seen_classes: set[str] = set()
            for f_cls in sorted(set(rates.keys()) | set(counts.keys())):
                if f_cls in seen_classes:
                    continue
                seen_classes.add(f_cls)
                if f_cls in rates:
                    r_pct = round(float(rates[f_cls]) * 100.0, 4)
                else:
                    r_pct = round((int(counts[f_cls]) / fm_n) * 100.0, 4)
                failure_rows.append(
                    {
                        "model_id": mid,
                        "benchmark_slug": slug,
                        "failure_class": str(f_cls),
                        "rate_pct": r_pct,
                        "sample_size_n": fm_n,
                        "source_url": fm_url,
                    }
                )

    failure_rows.sort(key=lambda r: (r["model_id"], r["benchmark_slug"], r["failure_class"]))
    ev_tier_order = {"A": 0, "B": 1, "C": 2, "D": 3}
    score_rows.sort(
        key=lambda r: (
            r["benchmark_slug"],
            -float(r["raw_score"]),
            ev_tier_order.get(r.get("evidence_tier"), 9),
            r["model_id"],
        )
    )
    return score_rows, failure_rows


def _build_fact_claims(registry: Registry | None) -> list[dict[str, Any]]:
    if registry is None:
        return []
    rows: list[dict[str, Any]] = []
    ordered = sorted(
        registry.claims_vs_replications,
        key=lambda c: (c.benchmark_slug, c.model_id),
    )
    for cl in ordered:
        if getattr(cl, "verification_status", "verified") == "quarantined":
            continue
        sr_proto = (
            json.dumps(
                cl.self_report_protocol.model_dump(mode="json", exclude_none=True),
                sort_keys=True,
            )
            if cl.self_report_protocol is not None
            else None
        )
        ind_proto = (
            json.dumps(
                cl.independent_protocol.model_dump(mode="json", exclude_none=True),
                sort_keys=True,
            )
            if cl.independent_protocol is not None
            else None
        )
        gap = cl.replication_gap_pp
        sign = "+" if gap > 0 else ""
        note = f"Independent vs claimed delta: {sign}{gap:.2f} pp"
        if cl.severe_divergence_flag:
            note += " (severe >= 10 pp divergence)"
        rows.append(
            {
                "record_id": f"{cl.benchmark_slug}__{cl.model_id}",
                "model_id": cl.model_id,
                "benchmark_slug": cl.benchmark_slug,
                "self_reported_score": float(cl.self_reported_score),
                "independent_score": float(cl.independent_score),
                "replication_gap_pp": float(gap),
                "severe_divergence_flag": bool(cl.severe_divergence_flag),
                "variance_class": cl.variance_class,
                "self_report_url": cl.self_report_url,
                "independent_url": cl.independent_url,
                "self_report_protocol": sr_proto,
                "independent_protocol": ind_proto,
                "notes": note,
            }
        )
    return rows


def _build_psychometrics_payload(
    *,
    compiled: dict[str, Any],
    bench_rows: list[dict[str, Any]],
    fact_scores_rows: list[dict[str, Any]],
    canonical_matrix: dict[str, dict[str, float]],
    engine_ver: str,
) -> dict[str, Any]:
    bench_by_slug = {str(b["slug"]): b for b in compiled["benchmarks"]}
    scores_by_bench: dict[str, list[dict[str, Any]]] = {}
    for row in fact_scores_rows:
        scores_by_bench.setdefault(str(row["benchmark_slug"]), []).append(row)

    bench_diags: list[dict[str, Any]] = []
    for br in bench_rows:
        slug = str(br["benchmark_slug"])
        comp_b = bench_by_slug[slug]
        canon_scores = list(canonical_matrix.get(slug, {}).values())

        history: list[tuple[datetime.date, float]] = []
        for pt in comp_b.get("saturation_history") or []:
            dt = _parse_iso_date(pt.get("date"))
            if dt is not None:
                history.append((dt, float(pt["score_pct"])))
        if not history:
            for pt in comp_b.get("saturation", {}).get("trajectory") or []:
                dt = _parse_iso_date(pt.get("date"))
                if dt is not None:
                    history.append((dt, float(pt["sota"])))

        disc = benchmark_discrimination_and_velocity(canon_scores, history)
        b_rows = scores_by_bench.get(slug, [])
        tier_counts = {t: 0 for t in ("A", "B", "C", "D")}
        prosp = retro = unk = 0
        for row in b_rows:
            et = row.get("evidence_tier")
            if et in tier_counts:
                tier_counts[et] += 1
            cw = row["contamination_window"]
            if cw == "prospective":
                prosp += 1
            elif cw == "retrospective":
                retro += 1
            else:
                unk += 1

        bench_diags.append(
            {
                "benchmark_slug": slug,
                "benchmark_name": br["benchmark_name"],
                "tier": br["tier"],
                "clean_pool": br["clean_pool"],
                "metric_family": br["metric_family"],
                "ci_applicability": br["ci_applicability"],
                "sample_size_n": br["sample_size_n"],
                "mde_80_pp": br["mde_80_pp"],
                "power_tier": br["power_tier"],
                "n_scored_models": len(canon_scores),
                "top_k_iqr": disc["top_k_iqr"],
                "ceiling_headroom_pp": disc["ceiling_headroom_pp"],
                "saturation_velocity_pp_per_quarter": disc["saturation_velocity_pp_per_quarter"],
                "prospective_score_count": prosp,
                "retrospective_score_count": retro,
                "unknown_window_score_count": unk,
                "evidence_tier_counts": tier_counts,
            }
        )

    total_s = len(fact_scores_rows)
    c_prosp = sum(1 for r in fact_scores_rows if r["contamination_window"] == "prospective")
    c_retro = sum(1 for r in fact_scores_rows if r["contamination_window"] == "retrospective")
    c_unk = total_s - c_prosp - c_retro

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
        "contamination_split": {
            "total_scores": total_s,
            "counts": {"prospective": c_prosp, "retrospective": c_retro, "unknown": c_unk},
            "percentages": {
                "prospective": round((c_prosp / total_s) * 100.0, 2) if total_s else 0.0,
                "retrospective": round((c_retro / total_s) * 100.0, 2) if total_s else 0.0,
                "unknown": round((c_unk / total_s) * 100.0, 2) if total_s else 0.0,
            },
        },
        "benchmarks": bench_diags,
        "inter_benchmark_spearman": inter_benchmark_spearman(canonical_matrix, min_overlap=3),
        "latent_factor_pca": latent_factor_pca(
            canonical_matrix,
            n_components=2,
            min_models_per_benchmark=3,
            max_imputed_fraction=0.30,
            min_shared_models_for_pca=5,
        ),
        "dense_core_pca": dense_core_pca(
            canonical_matrix,
            n_components=2,
            min_benchmarks=4,
            min_shared_models=5,
            max_imputed_fraction=0.30,
        ),
    }


def _median_or_none(
    values: list[float | int | None], *, is_int: bool = False
) -> float | int | None:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    med = float(statistics.median(clean))
    return round(med) if is_int else round(med, 4)


def _build_decision_inputs_payload(
    *,
    compiled: dict[str, Any],
    model_rows: list[dict[str, Any]],
    bench_rows: list[dict[str, Any]],
    fact_scores_rows: list[dict[str, Any]],
    true_index_v2: dict[str, Any] | None,
    engine_ver: str,
) -> dict[str, Any]:
    ti_ranked = (true_index_v2 or {}).get("ranked_models") or []
    ranked_by_id = {str(r["model_id"]): r for r in ti_ranked}
    clean_slugs = {str(br["benchmark_slug"]) for br in bench_rows if br["clean_pool"]}
    safety_slugs = {
        str(br["benchmark_slug"])
        for br in bench_rows
        if "safety_critical_failures" in str(br["chai_pillars"]).split(",")
    }

    scores_by_model: dict[str, list[dict[str, Any]]] = {}
    for row in fact_scores_rows:
        scores_by_model.setdefault(str(row["model_id"]), []).append(row)

    boot_rows = [
        {
            "model_id": str(r["model_id"]),
            "mean_index": float(r["bt_index"]),
            "ci_low": float(r["ci_low"]),
            "ci_high": float(r["ci_high"]),
        }
        for r in ti_ranked
    ]
    win_vs_overall: dict[str, dict[str, Any]] = {}
    win_vs_open: dict[str, dict[str, Any]] = {}
    top_overall_id = ti_ranked[0]["model_id"] if ti_ranked else None
    top_open_row = next((r for r in ti_ranked if r.get("open_weight")), None)
    top_open_id = top_open_row["model_id"] if top_open_row else None

    if boot_rows and top_overall_id:
        for res in bootstrap_win_probabilities(boot_rows, top_overall_id, n_draws=1000, seed=42):
            win_vs_overall[str(res["model_id"])] = res
    if boot_rows and top_open_id:
        for res in bootstrap_win_probabilities(boot_rows, top_open_id, n_draws=1000, seed=42):
            win_vs_open[str(res["model_id"])] = res

    candidates: list[dict[str, Any]] = []
    for mr in model_rows:
        mid = str(mr["model_id"])
        m_scores = scores_by_model.get(mid, [])
        tiers_present = {str(r["evidence_tier"]) for r in m_scores if r.get("evidence_tier")}
        best_tier = next((t for t in ("A", "B", "C", "D") if t in tiers_present), None)
        ab_count = sum(1 for r in m_scores if r.get("evidence_tier") in ("A", "B"))

        clean_ab_by_slug: dict[str, float] = {}
        safety_by_slug: dict[str, float] = {}
        for r in m_scores:
            slug = str(r["benchmark_slug"])
            val = float(r["raw_score"])
            if slug in clean_slugs and r.get("evidence_tier") in ("A", "B"):
                if slug not in clean_ab_by_slug or val > clean_ab_by_slug[slug]:
                    clean_ab_by_slug[slug] = val
            if slug in safety_slugs:
                if slug not in safety_by_slug or val > safety_by_slug[slug]:
                    safety_by_slug[slug] = val

        indep_clean_mean = (
            round(sum(clean_ab_by_slug.values()) / len(clean_ab_by_slug), 2)
            if clean_ab_by_slug
            else None
        )
        safety_mean = (
            round(sum(safety_by_slug.values()) / len(safety_by_slug), 2) if safety_by_slug else None
        )

        in_c = mr["input_cost_per_1m_usd"]
        out_c = mr["output_cost_per_1m_usd"]
        blended_cost = (
            round(0.75 * float(in_c) + 0.25 * float(out_c), 4)
            if in_c is not None and out_c is not None
            else None
        )

        r_info = ranked_by_id.get(mid)
        candidates.append(
            {
                "model_id": mid,
                "model_name": mr["model_name"],
                "provider": mr["provider"],
                "cohort": mr["cohort"],
                "open_weight": mr["open_weight"],
                "bt_rank": r_info["bt_rank"] if r_info else None,
                "bt_index": r_info["bt_index"] if r_info else None,
                "ci_low": r_info["ci_low"] if r_info else None,
                "ci_high": r_info["ci_high"] if r_info else None,
                "k_clean": r_info["k_clean"] if r_info else 0,
                "evidence_tier": best_tier,
                "evidence_tier_a_b_score_count": ab_count,
                "clean_tier_a_b_score_count": len(clean_ab_by_slug),
                "independent_only_clean_mean": indep_clean_mean,
                "safety_mean": safety_mean,
                "input_cost_per_1m_usd": in_c,
                "output_cost_per_1m_usd": out_c,
                "blended_cost_per_1m_usd": blended_cost,
                "reasoning_tokens_median": _median_or_none(
                    [r.get("reasoning_tokens_median") for r in m_scores], is_int=True
                ),
                "answer_tokens_median": _median_or_none(
                    [r.get("answer_tokens_median") for r in m_scores], is_int=True
                ),
                "cost_per_task_median_usd": _median_or_none(
                    [r.get("cost_per_task_usd") for r in m_scores]
                ),
                "latency_sec_median": _median_or_none(
                    [r.get("latency_sec_median") for r in m_scores]
                ),
                "throughput_tok_per_sec": mr["throughput_tok_per_sec"],
                "hipaa_baa_posture": mr["hipaa_baa_posture"],
                "vision_capable": mr["vision_capable"],
                "tool_calling_capable": mr["tool_calling_capable"],
                "vram_gb": mr["min_vram_gb_bf16"] if mr["open_weight"] else None,
                "min_ram_gb_quantized": mr["min_ram_gb_quantized"],
                "min_vram_gb_bf16": mr["min_vram_gb_bf16"],
                "recommended_gpu_count": mr["recommended_gpu_count"],
                "deployment_profile": mr["deployment_profile"],
                "deployment_tier": mr["deployment_tier"],
                "license_spdx": mr["license_spdx"],
                "model_paradigm": mr["model_paradigm"],
                "decision_primitives": (
                    mr["decision_primitives"].split(",") if mr.get("decision_primitives") else None
                ),
                "output_tokens_free": mr["output_tokens_free"],
                "aa_decision_index_v2_1": mr["aa_decision_index_v2_1"],
                "aa_symmetry_score": mr["aa_symmetry_score"],
                "model_segment": mr["model_segment"],
                "ranking_status": mr["ranking_status"],
                "model_family": mr["model_family"],
                "supersedes_model_id": mr["supersedes_model_id"],
                "zdr_available": mr["zdr_available"],
                "snapshot_pinning": mr["snapshot_pinning"],
                "lifecycle_status": mr["lifecycle_status"],
            }
        )

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
        "baselines": {
            "top_overall_model_id": top_overall_id,
            "top_open_weight_model_id": top_open_id,
        },
        "fixed_ideal_defaults": [
            {
                "name": "bt_index",
                "label": "Clinical True Index v2",
                "weight": 0.35,
                "ideal_best": 100.0,
                "ideal_worst": 0.0,
                "direction": "benefit",
            },
            {
                "name": "safety_mean",
                "label": "Clinical Safety-Critical Mean (%)",
                "weight": 0.25,
                "ideal_best": 100.0,
                "ideal_worst": 0.0,
                "direction": "benefit",
            },
            {
                "name": "independent_only_clean_mean",
                "label": "Tier A/B Independent Clean Mean (%)",
                "weight": 0.20,
                "ideal_best": 100.0,
                "ideal_worst": 0.0,
                "direction": "benefit",
            },
            {
                "name": "blended_cost_per_1m_usd",
                "label": "Blended API Cost ($/1M tok)",
                "weight": 0.10,
                "ideal_best": 0.05,
                "ideal_worst": 50.0,
                "direction": "cost",
            },
            {
                "name": "latency_sec_median",
                "label": "Median Latency (sec)",
                "weight": 0.10,
                "ideal_best": 1.0,
                "ideal_worst": 300.0,
                "direction": "cost",
            },
        ],
        "bootstrap_win_probabilities": {
            "vs_top_overall": win_vs_overall,
            "vs_top_open_weight": win_vs_open,
        },
        "candidates": candidates,
    }


def _build_dq_report(
    *,
    compiled: dict[str, Any],
    lockfile: dict[str, Any] | None,
    table_specs: list[tuple[str, list[tuple[str, pa.DataType, bool, str]], list[dict[str, Any]]]],
    model_rows: list[dict[str, Any]],
    bench_rows: list[dict[str, Any]],
    fact_scores_rows: list[dict[str, Any]],
    fact_claims_rows: list[dict[str, Any]],
    fact_failure_rows: list[dict[str, Any]],
    judge_audit: dict[str, Any] | None = None,
    coverage_gaps: dict[str, Any] | None = None,
    engine_ver: str,
) -> dict[str, Any]:
    model_ids = {r["model_id"] for r in model_rows}
    bench_slugs = {r["benchmark_slug"] for r in bench_rows}

    fk_checks: dict[str, dict[str, Any]] = {}
    for label, rows, fk_col, valid_set in (
        ("fact_scores.model_id -> dim_models.model_id", fact_scores_rows, "model_id", model_ids),
        (
            "fact_scores.benchmark_slug -> dim_benchmarks.benchmark_slug",
            fact_scores_rows,
            "benchmark_slug",
            bench_slugs,
        ),
        (
            "fact_claims_vs_replications.model_id -> dim_models.model_id",
            fact_claims_rows,
            "model_id",
            model_ids,
        ),
        (
            "fact_claims_vs_replications.benchmark_slug -> dim_benchmarks.benchmark_slug",
            fact_claims_rows,
            "benchmark_slug",
            bench_slugs,
        ),
        (
            "fact_failure_modes.model_id -> dim_models.model_id",
            fact_failure_rows,
            "model_id",
            model_ids,
        ),
        (
            "fact_failure_modes.benchmark_slug -> dim_benchmarks.benchmark_slug",
            fact_failure_rows,
            "benchmark_slug",
            bench_slugs,
        ),
    ):
        missing = sorted({str(r[fk_col]) for r in rows if r.get(fk_col) not in valid_set})
        fk_checks[label] = {
            "passed": len(missing) == 0,
            "violations": len(missing),
            "missing_keys": missing,
        }

    row_counts: dict[str, int] = {}
    completeness: dict[str, dict[str, float]] = {}
    completeness_detail: dict[str, dict[str, dict[str, float | int]]] = {}
    for tname, fields, rows in table_specs:
        n_rows = len(rows)
        row_counts[tname] = n_rows
        col_pcts: dict[str, float] = {}
        col_detail: dict[str, dict[str, float | int]] = {}
        for cname, _, _, _ in fields:
            non_null = sum(1 for r in rows if r.get(cname) is not None)
            pct = round((non_null / n_rows) * 100.0, 2) if n_rows else 0.0
            col_pcts[cname] = pct
            col_detail[cname] = {
                "non_null_count": non_null,
                "total_rows": n_rows,
                "fill_pct": pct,
            }
        completeness[tname] = col_pcts
        completeness_detail[tname] = col_detail

    tier_dist = {t: 0 for t in ("A", "B", "C", "D")}
    source_channels = {
        "third_party_leaderboard": 0,
        "peer_reviewed_or_preprint": 0,
        "vendor_self_report": 0,
    }
    for r in fact_scores_rows:
        et = r.get("evidence_tier")
        if et in tier_dist:
            tier_dist[et] += 1
        vs = str(r.get("verification_source") or "")
        sid = str(r.get("source_id") or "")
        if vs == "self_reported_blog":
            source_channels["vendor_self_report"] += 1
        elif vs == "primary_paper_author" or sid.startswith(
            ("arxiv_", "jyms_", "stanford_healthrex")
        ):
            source_channels["peer_reviewed_or_preprint"] += 1
        else:
            source_channels["third_party_leaderboard"] += 1

    contam_dist = {k: 0 for k in ("prospective", "retrospective", "unknown")}
    for r in fact_scores_rows:
        cw = str(r.get("contamination_window") or "unknown")
        contam_dist[cw] = contam_dist.get(cw, 0) + 1

    all_fk_ok = all(item["passed"] for item in fk_checks.values())
    non_empty_core = (
        row_counts.get("dim_models", 0) > 0
        and row_counts.get("dim_benchmarks", 0) > 0
        and row_counts.get("fact_scores", 0) > 0
    )

    lang_dist: dict[str, int] = {}
    reg_dist: dict[str, int] = {}
    for br in bench_rows:
        for lc in str(br.get("languages") or "en").split(","):
            code = lc.strip()
            if code:
                lang_dist[code] = lang_dist.get(code, 0) + 1
        gr = str(br.get("geographic_region") or "unknown")
        reg_dist[gr] = reg_dist.get(gr, 0) + 1

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "generated_at": compiled["meta"]["data_as_of"],
        "registry_tree_sha256": (lockfile or {}).get("registry_tree_sha256", "unknown"),
        "dq_passed": bool(all_fk_ok and non_empty_core),
        "table_row_counts": row_counts,
        "foreign_key_checks": fk_checks,
        "evidence_tier_distribution": tier_dist,
        "source_channel_distribution": source_channels,
        "contamination_window_distribution": contam_dist,
        "language_distribution": dict(sorted(lang_dist.items())),
        "geographic_region_distribution": dict(sorted(reg_dist.items())),
        "equity_coverage": (coverage_gaps or {}).get("equity_counts", {}),
        "judge_conflict_summary": (judge_audit or {}).get("global_summary", {}),
        "summary_counts": compiled.get("summary_counts", {}),
        "column_completeness_pct": completeness,
        "column_completeness": completeness_detail,
    }


def _build_snapshot_diff(
    *,
    registry_dir: Path | None,
    model_rows: list[dict[str, Any]],
    bench_rows: list[dict[str, Any]],
    fact_scores_rows: list[dict[str, Any]],
    fact_claims_rows: list[dict[str, Any]],
    true_index_v2: dict[str, Any] | None,
    data_as_of: str,
    engine_ver: str,
) -> dict[str, Any]:
    reg_root = registry_dir if registry_dir is not None else _DEFAULT_REG_DIR
    baseline_path = reg_root / "baselines" / "v2.0.1-summary.json"
    if baseline_path.exists():
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    else:
        baseline = {
            "baseline_version": "unknown",
            "benchmarks": [],
            "models": [],
            "score_count": 0,
            "open_weight_ranked_count": 0,
            "min_vertex_cut": 0,
            "claims_vs_replications_count": 0,
        }

    base_benches = set(baseline.get("benchmarks", []))
    base_models = set(baseline.get("models", []))
    cur_benches = {r["benchmark_slug"] for r in bench_rows}
    cur_models = {r["model_id"] for r in model_rows}

    ranked = (true_index_v2 or {}).get("ranked_models") or []
    cur_ow_ranked = sum(1 for r in ranked if r.get("open_weight"))
    cur_min_cut = int(
        (true_index_v2 or {}).get("bridge_diagnostics", {}).get("min_vertex_cut") or 0
    )

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": data_as_of,
        "baseline_version": str(baseline.get("baseline_version", "2.0.1")),
        "benchmarks_added": sorted(cur_benches - base_benches),
        "benchmarks_removed": sorted(base_benches - cur_benches),
        "models_added": sorted(cur_models - base_models),
        "models_removed": sorted(base_models - cur_models),
        "score_delta": len(fact_scores_rows) - int(baseline.get("score_count", 0)),
        "open_weight_ranked_delta": (
            cur_ow_ranked - int(baseline.get("open_weight_ranked_count", 0))
        ),
        "claims_vs_replications_added": (
            len(fact_claims_rows) - int(baseline.get("claims_vs_replications_count", 0))
        ),
        "min_vertex_cut_delta": cur_min_cut - int(baseline.get("min_vertex_cut", 0)),
        "totals": {
            "baseline": {
                "benchmarks": len(base_benches),
                "models": len(base_models),
                "scores": int(baseline.get("score_count", 0)),
                "open_weight_ranked": int(baseline.get("open_weight_ranked_count", 0)),
                "claims_vs_replications": int(baseline.get("claims_vs_replications_count", 0)),
                "min_vertex_cut": int(baseline.get("min_vertex_cut", 0)),
            },
            "current": {
                "benchmarks": len(cur_benches),
                "models": len(cur_models),
                "scores": len(fact_scores_rows),
                "open_weight_ranked": cur_ow_ranked,
                "claims_vs_replications": len(fact_claims_rows),
                "min_vertex_cut": cur_min_cut,
            },
        },
    }


def _escape_bibtex(text: str) -> str:
    """Escape BibTeX special characters cleanly without double-escaping."""
    out: list[str] = []
    escaped = False
    for ch in text:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch in {"&", "%", "_", "#"}:
            out.append(f"\\{ch}")
        elif ch in {"{", "}"}:
            out.append(f"\\{ch}")
        else:
            out.append(ch)
    return "".join(out)


def _format_bibtex_authors(authors: list[str], fallback_name: str) -> str:
    cleaned = [a.strip() for a in authors if a and a.strip()]
    if not cleaned:
        return f"{{{_escape_bibtex(fallback_name)} Authors}}"
    formatted: list[str] = []
    for a in cleaned:
        if a.lower() in {"et al.", "et al"}:
            formatted.append("others")
        elif " " not in a or any(
            kw in a.lower()
            for kw in ("team", "labs", "research", "group", "ai", "vals", "commure", "stanford")
        ):
            formatted.append(f"{{{_escape_bibtex(a)}}}")
        else:
            formatted.append(_escape_bibtex(a))
    return " and ".join(formatted)


def _build_claims_vs_replications_payload(
    *,
    registry: Registry | None,
    fact_claims_rows: list[dict[str, Any]],
    model_rows: list[dict[str, Any]],
    bench_rows: list[dict[str, Any]],
    data_as_of: str,
    engine_ver: str,
) -> dict[str, Any]:
    _ = registry
    model_names = {str(r["model_id"]): str(r["model_name"]) for r in model_rows}
    bench_names = {str(r["benchmark_slug"]): str(r["benchmark_name"]) for r in bench_rows}

    records: list[dict[str, Any]] = []
    for row in fact_claims_rows:
        mid = str(row["model_id"])
        slug = str(row["benchmark_slug"])
        sr_proto = (
            json.loads(str(row["self_report_protocol"]))
            if row.get("self_report_protocol")
            else None
        )
        ind_proto = (
            json.loads(str(row["independent_protocol"]))
            if row.get("independent_protocol")
            else None
        )
        records.append(
            {
                "record_id": str(row["record_id"]),
                "model_id": mid,
                "model_name": model_names.get(mid, mid),
                "benchmark_slug": slug,
                "benchmark_name": bench_names.get(slug, slug),
                "self_reported_score": float(row["self_reported_score"]),
                "independent_score": float(row["independent_score"]),
                "replication_gap_pp": float(row["replication_gap_pp"]),
                "severe_divergence_flag": bool(row["severe_divergence_flag"]),
                "variance_class": row.get("variance_class"),
                "self_report_url": str(row["self_report_url"]),
                "independent_url": str(row["independent_url"]),
                "self_report_protocol": sr_proto,
                "independent_protocol": ind_proto,
                "notes": row.get("notes"),
            }
        )

    records.sort(key=lambda item: (-abs(float(item["replication_gap_pp"])), str(item["record_id"])))
    severe_count = sum(1 for item in records if item["severe_divergence_flag"])
    vendor_audit_count = sum(
        1 for item in records if item.get("variance_class") == "vendor_vs_independent_audit"
    )

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": data_as_of,
        "count": len(records),
        "severe_divergence_count": severe_count,
        "vendor_audit_count": vendor_audit_count,
        "records": records,
    }


def _build_bibtex_catalog_payload(
    *,
    compiled: dict[str, Any],
    lockfile: dict[str, Any] | None,
    engine_ver: str,
) -> dict[str, Any]:
    tree_sha = str((lockfile or {}).get("registry_tree_sha256", "unknown"))
    short_sha = tree_sha[:12] if tree_sha != "unknown" else "unknown"
    medbench_title = (
        "MedBench Audit: Independent Integrity Auditing & Scale-Invariant Evaluation "
        "of Clinical AI Benchmarks"
    )
    medbench_key = "malhotra2026medbenchaudit"
    medbench_bibtex = "\n".join(
        [
            f"@software{{{medbench_key},",
            "  author       = {Malhotra, Chetanya},",
            f"  title        = {{{_escape_bibtex(medbench_title)}}},",
            "  year         = {2026},",
            f"  version      = {{v{engine_ver}}},",
            "  publisher    = {Zenodo},",
            f"  doi          = {{{_ZENODO_DOI}}},",
            f"  url          = {{{_SITE_ORIGIN}}},",
            f"  note         = {{Evergreen Concept DOI resolving to latest version; "
            f"Registry Tree SHA-256: {short_sha}}}",
            "}",
        ]
    )

    benchmarks: dict[str, dict[str, Any]] = {}
    for b in sorted(compiled["benchmarks"], key=lambda item: str(item["slug"])):
        slug = str(b["slug"])
        bname = str(b["name"])
        cit = b.get("citation") or {}
        cite_key = str(cit.get("key") or slug.replace("-", "_"))
        raw_entry_type = str(cit.get("entry_type") or "misc")
        venue = cit.get("venue")
        if raw_entry_type == "article" and not venue:
            entry_type = "misc"
        elif raw_entry_type == "inproceedings" and not venue:
            entry_type = "misc"
        else:
            entry_type = raw_entry_type

        title = str(cit.get("title") or b.get("full_name") or bname)
        year = int(cit.get("year") or b.get("release_year") or 2026)
        primary_url = str(
            cit.get("url") or b.get("paper_url") or b.get("homepage_url") or _SITE_ORIGIN
        )
        authors = list(cit.get("authors") or [])
        author_str = _format_bibtex_authors(authors, bname)

        lines = [
            f"@{entry_type}{{{cite_key},",
            f"  title        = {{{_escape_bibtex(title)}}},",
            f"  author       = {{{author_str}}},",
            f"  year         = {{{year}}},",
        ]
        if venue:
            venue_field = (
                "journal"
                if entry_type == "article"
                else ("booktitle" if entry_type == "inproceedings" else "howpublished")
            )
            lines.append(f"  {venue_field:<12} = {{{_escape_bibtex(str(venue))}}},")
        else:
            lines.append(f"  howpublished = {{\\url{{{primary_url}}}}},")
        if cit.get("arxiv_id"):
            lines.append(f"  eprint       = {{{cit['arxiv_id']}}},")
            lines.append("  archivePrefix = {arXiv},")
        if cit.get("doi"):
            lines.append(f"  doi          = {{{cit['doi']}}},")
        lines.append(f"  url          = {{{primary_url}}}")
        lines.append("}")

        benchmarks[slug] = {
            "cite_key": cite_key,
            "benchmark_slug": slug,
            "benchmark_name": bname,
            "title": title,
            "year": year,
            "url": primary_url,
            "bibtex": "\n".join(lines),
        }

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "live_build_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
        "zenodo_doi": _ZENODO_DOI,
        "latest_zenodo_archive": _LATEST_ZENODO_ARCHIVE,
        "registry_tree_sha256": tree_sha,
        "medbench_audit": {
            "cite_key": medbench_key,
            "title": medbench_title,
            "year": 2026,
            "doi": _ZENODO_DOI,
            "concept_doi": _ZENODO_CONCEPT_DOI,
            "url": _SITE_ORIGIN,
            "version": f"v{engine_ver}",
            "registry_tree_sha256": tree_sha,
            "bibtex": medbench_bibtex,
        },
        "benchmarks": benchmarks,
    }


def _build_decision_classifiers_payload(
    *,
    compiled: dict[str, Any],
    model_rows: list[dict[str, Any]],
    bench_rows: list[dict[str, Any]],
    fact_scores_rows: list[dict[str, Any]],
    engine_ver: str,
) -> dict[str, Any]:
    """Emit /api/v3/decision_classifiers.json summarizing System One classifiers & cascades."""
    compiled_model_map = {str(m["id"]): m for m in compiled["models"]}
    bench_names = {str(br["benchmark_slug"]): str(br["benchmark_name"]) for br in bench_rows}
    scores_by_model: dict[str, list[dict[str, Any]]] = {}
    for row in fact_scores_rows:
        scores_by_model.setdefault(str(row["model_id"]), []).append(row)

    compiled_score_urls: dict[tuple[str, str], str] = {}
    for cs in compiled["scores"]:
        pair = (str(cs["model_id"]), str(cs["benchmark_slug"]))
        if pair not in compiled_score_urls:
            compiled_score_urls[pair] = str(cs.get("source_url") or "")

    classifiers: list[dict[str, Any]] = []
    for mr in model_rows:
        if mr.get("model_paradigm") != "decision_classifier":
            continue
        mid = str(mr["model_id"])
        cm = compiled_model_map.get(mid, {})
        m_scores = sorted(
            scores_by_model.get(mid, []),
            key=lambda r: (str(r["benchmark_slug"]), -float(r["raw_score"])),
        )
        clinical_scores: list[dict[str, Any]] = []
        for s in m_scores:
            slug = str(s["benchmark_slug"])
            clinical_scores.append(
                {
                    "benchmark_slug": slug,
                    "benchmark_name": bench_names.get(slug, slug),
                    "raw_score": s["raw_score"],
                    "wilson_ci_low": s["wilson_ci_low"],
                    "wilson_ci_high": s["wilson_ci_high"],
                    "ece": s["ece"],
                    "brier_score": s["brier_score"],
                    "error_detection_auroc": s["error_detection_auroc"],
                    "overconfident_p1_pct": s["overconfident_p1_pct"],
                    "option_rotation_flip_pct": s["option_rotation_flip_pct"],
                    "referral_20pct_error_capture_pct": s["referral_20pct_error_capture_pct"],
                    "latency_sec_median": s["latency_sec_median"],
                    "cost_per_task_usd": s["cost_per_task_usd"],
                    "evaluated_at": s["evaluated_at"],
                    "source_url": compiled_score_urls.get((mid, slug)),
                }
            )

        prims = mr.get("decision_primitives")
        classifiers.append(
            {
                "model_id": mid,
                "model_name": mr["model_name"],
                "provider": mr["provider"],
                "release_date": mr["release_date"],
                "open_weight": mr["open_weight"],
                "license_spdx": mr["license_spdx"],
                "hipaa_baa_posture": mr["hipaa_baa_posture"],
                "deployment_profile": mr["deployment_profile"],
                "input_cost_per_1m_usd": mr["input_cost_per_1m_usd"],
                "output_cost_per_1m_usd": mr["output_cost_per_1m_usd"],
                "output_tokens_free": mr["output_tokens_free"],
                "params_total_b": mr["params_total_b"],
                "params_active_b": mr["params_active_b"],
                "min_vram_gb_bf16": mr["min_vram_gb_bf16"],
                "vision_capable": mr["vision_capable"],
                "decision_primitives": prims.split(",") if prims else [],
                "aa_decision_index_v2_1": mr["aa_decision_index_v2_1"],
                "source_url": cm.get("source_url"),
                "notes": cm.get("notes"),
                "calibration_summary": {
                    "n_clinical_scores": len(clinical_scores),
                    "median_ece": _median_or_none([s["ece"] for s in m_scores]),
                    "median_brier_score": _median_or_none([s["brier_score"] for s in m_scores]),
                    "median_error_detection_auroc": _median_or_none(
                        [s["error_detection_auroc"] for s in m_scores]
                    ),
                    "median_overconfident_p1_pct": _median_or_none(
                        [s["overconfident_p1_pct"] for s in m_scores]
                    ),
                    "median_referral_20pct_error_capture_pct": _median_or_none(
                        [s["referral_20pct_error_capture_pct"] for s in m_scores]
                    ),
                },
                "clinical_scores": clinical_scores,
            }
        )

    verified_cascade_studies = [
        {
            "study_id": "jyms-2026-43-80",
            "title": (
                "Referring uncertain answers by decision-model confidence: "
                "Jev, OpenAI Decisions and Clef on Korean and US medical licensing questions"
            ),
            "source_url": "https://doi.org/10.12701/jyms.2026.43.80",
            "escalation_model_id": "gpt-6-1-sol",
            "referral_fraction_pct": 20.0,
            "outcomes": [
                {
                    "benchmark_slug": "medqa-usmle",
                    "sample_size_n": 1273,
                    "classifier_model_id": "jev-1-13",
                    "classifier_alone_pct": 87.7,
                    "cascade_accuracy_pct": 94.7,
                    "error_capture_pct": 71.6,
                    "cascade_cost_per_1k_usd": 0.234,
                    "escalation_alone_cost_per_1k_usd": 0.830,
                    "uncertain_error_rotation_flip_pct": 33.3,
                    "confident_error_rotation_flip_pct": 3.2,
                },
                {
                    "benchmark_slug": "medqa-usmle",
                    "sample_size_n": 1273,
                    "classifier_model_id": "openai-decisions-luna",
                    "classifier_alone_pct": 87.3,
                    "cascade_accuracy_pct": 94.1,
                    "error_capture_pct": 71.4,
                    "cascade_cost_per_1k_usd": 0.240,
                    "escalation_alone_cost_per_1k_usd": 0.830,
                    "uncertain_error_rotation_flip_pct": 41.2,
                    "confident_error_rotation_flip_pct": 11.1,
                },
                {
                    "benchmark_slug": "medqa-usmle",
                    "sample_size_n": 1273,
                    "classifier_model_id": "cloudflare-clef-27b",
                    "classifier_alone_pct": 84.8,
                    "cascade_accuracy_pct": 93.0,
                    "error_capture_pct": 62.4,
                    "cascade_cost_per_1k_usd": 0.294,
                    "escalation_alone_cost_per_1k_usd": 0.830,
                    "uncertain_error_rotation_flip_pct": 49.0,
                    "confident_error_rotation_flip_pct": 15.1,
                },
                {
                    "benchmark_slug": "kormedmcqa",
                    "sample_size_n": 435,
                    "classifier_model_id": "jev-1-13",
                    "classifier_alone_pct": 86.9,
                    "cascade_accuracy_pct": 94.0,
                    "error_capture_pct": 56.1,
                    "cascade_cost_per_1k_usd": 0.237,
                    "escalation_alone_cost_per_1k_usd": 0.906,
                },
                {
                    "benchmark_slug": "kormedmcqa",
                    "sample_size_n": 435,
                    "classifier_model_id": "openai-decisions-luna",
                    "classifier_alone_pct": 92.0,
                    "cascade_accuracy_pct": 98.2,
                    "error_capture_pct": 91.2,
                    "cascade_cost_per_1k_usd": 0.266,
                    "escalation_alone_cost_per_1k_usd": 0.906,
                },
                {
                    "benchmark_slug": "kormedmcqa",
                    "sample_size_n": 435,
                    "classifier_model_id": "cloudflare-clef-27b",
                    "classifier_alone_pct": 83.4,
                    "cascade_accuracy_pct": 92.9,
                    "error_capture_pct": 59.7,
                    "cascade_cost_per_1k_usd": 0.313,
                    "escalation_alone_cost_per_1k_usd": 0.906,
                },
            ],
        },
        {
            "study_id": "arxiv-2609-34024",
            "title": "Jev in Medicine: A Benchmark Evaluation",
            "source_url": "https://arxiv.org/abs/2609.34024",
            "benchmark_slug": "metamedqa",
            "sample_size_n": 1373,
            "selective_threshold_p": 0.90,
            "outcomes": [
                {
                    "model_id": "jev-1-13",
                    "overall_accuracy_pct": 74.8,
                    "ece": 0.063,
                    "coverage_at_threshold_pct": 52.9,
                    "accuracy_at_threshold_pct": 93.4,
                    "errors_at_threshold_pct": 13.9,
                },
                {
                    "model_id": "gpt-6-sol",
                    "overall_accuracy_pct": 82.7,
                    "ece": 0.146,
                    "coverage_at_threshold_pct": 93.2,
                    "accuracy_at_threshold_pct": 85.9,
                    "errors_at_threshold_pct": 75.9,
                },
            ],
        },
    ]

    return {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
        "count": len(classifiers),
        "classifiers": classifiers,
        "verified_cascade_studies": verified_cascade_studies,
    }


def _build_openapi_spec(engine_ver: str) -> dict[str, Any]:
    paths: dict[str, Any] = {}
    endpoints = [
        ("/api/v3/index.json", "v3 Warehouse & API Manifest", "application/json"),
        (
            "/api/v3/psychometrics.json",
            "Statistical Power, Contamination & PCA Diagnostics",
            "application/json",
        ),
        (
            "/api/v3/decision_inputs.json",
            "Procurement TOPSIS Candidates & Win Probabilities",
            "application/json",
        ),
        (
            "/api/v3/decision_classifiers.json",
            "System One Decision Classifiers, Calibration & Cascade Referral Profiles",
            "application/json",
        ),
        (
            "/api/v3/default_scenario.json",
            "Default Clinical True Index Scenario & Model Roster",
            "application/json",
        ),
        (
            "/api/v3/dq_report.json",
            "Warehouse Data Quality & FK Integrity Report",
            "application/json",
        ),
        (
            "/api/v3/snapshot_diff.json",
            "Deterministic Diff vs Baseline Release",
            "application/json",
        ),
        (
            "/api/v3/claims_vs_replications.json",
            "Verified Vendor Claim vs Independent Replication Deltas",
            "application/json",
        ),
        (
            "/api/v3/bibtex_catalog.json",
            "Machine-Generated BibTeX Catalog for Active Benchmarks",
            "application/json",
        ),
        (
            "/api/v3/judge_bias_audit.json",
            "LLM-Judge Same-Provider Conflict Exposure Audit",
            "application/json",
        ),
        (
            "/api/v3/upgrade_regressions.json",
            "Model Lineage Upgrade Regressions & Token Bloat Ratios",
            "application/json",
        ),
        (
            "/api/v3/workflow_open_vs_closed_gaps.json",
            "Best Proprietary vs Open-Weight Gaps by Clinical Workflow Domain",
            "application/json",
        ),
        (
            "/api/v3/coverage_gaps.json",
            "Field White-Space Coverage Gaps Across Region, Risk Tier & Equity",
            "application/json",
        ),
        (
            "/api/v3/frontier_velocity.json",
            "Chronological Frontier SOTA Envelopes & Quarterly Velocity",
            "application/json",
        ),
        (
            "/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb",
            "Hash-Pinned Jupyter Notebook Reproducing MedBench Audit v3 Analytics",
            "application/x-ipynb+json",
        ),
        (
            "/api/v3/reproducibility/medbench_audit_v3_reproduce.R",
            "Hash-Pinned R Script Reproducing MedBench Audit v3 Analytics",
            "text/plain",
        ),
        ("/api/v3/openapi.json", "OpenAPI 3.1.0 Specification", "application/json"),
    ]
    for tname in (
        "dim_models",
        "dim_benchmarks",
        "fact_scores",
        "fact_claims_vs_replications",
        "fact_failure_modes",
    ):
        endpoints.append(
            (
                f"/api/v3/warehouse/{tname}.parquet",
                f"Apache Parquet table: {tname}",
                "application/vnd.apache.parquet",
            )
        )
        endpoints.append(
            (f"/api/v3/warehouse/{tname}.csv", f"RFC 4180 CSV table: {tname}", "text/csv")
        )

    for path_url, summary, ctype in endpoints:
        paths[path_url] = {
            "get": {
                "summary": summary,
                "responses": {
                    "200": {
                        "description": f"Static artifact served over CDN ({ctype}).",
                        "content": {ctype: {"schema": {"type": "string"}}},
                    }
                },
            }
        }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "MedBench Audit Open Data Warehouse API (v3)",
            "version": engine_ver,
            "description": (
                "Static $0/mo clinical AI benchmark integrity star-schema warehouse, "
                "psychometric power diagnostics, and procurement decision payloads."
            ),
            "license": {"name": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
        },
        "servers": [{"url": _SITE_ORIGIN}],
        "paths": paths,
    }


def _write_manifests(
    manifests_dir: Path,
    table_specs: list[tuple[str, list[tuple[str, pa.DataType, bool, str]], list[dict[str, Any]]]],
) -> None:
    manifests_dir.mkdir(parents=True, exist_ok=True)

    # 1. dbt_sources.yml
    pk_map = {
        "dim_models": "model_id",
        "dim_benchmarks": "benchmark_slug",
        "fact_claims_vs_replications": "record_id",
    }
    dbt_tables: list[dict[str, Any]] = []
    for tname, fields, _ in table_specs:
        cols: list[dict[str, Any]] = []
        for cname, _, nullable, desc in fields:
            col_entry: dict[str, Any] = {"name": cname, "description": desc}
            tests: list[Any] = []
            if not nullable:
                tests.append("not_null")
            if pk_map.get(tname) == cname:
                tests.append("unique")
            if tname.startswith("fact_") and cname == "model_id":
                tests.append(
                    {
                        "relationships": {
                            "to": "source('medbench_audit_v3', 'dim_models')",
                            "field": "model_id",
                        }
                    }
                )
            if tname.startswith("fact_") and cname == "benchmark_slug":
                tests.append(
                    {
                        "relationships": {
                            "to": "source('medbench_audit_v3', 'dim_benchmarks')",
                            "field": "benchmark_slug",
                        }
                    }
                )
            if tests:
                col_entry["tests"] = tests
            cols.append(col_entry)
        dbt_tables.append({"name": tname, "columns": cols})

    dbt_doc = {
        "version": 2,
        "sources": [
            {
                "name": "medbench_audit_v3",
                "description": "MedBench Audit v3.0 Star-Schema Parquet Data Warehouse",
                "tables": dbt_tables,
            }
        ],
    }
    (manifests_dir / "dbt_sources.yml").write_text(
        yaml.safe_dump(dbt_doc, sort_keys=False, allow_unicode=True, width=100),
        encoding="utf-8",
     newline="\n")

    # 2. duckdb_init.sql
    duck_lines = ["-- MedBench Audit v3.0 DuckDB Remote Parquet Views + Starter Queries", ""]
    for tname, _, _ in table_specs:
        url = f"{_SITE_ORIGIN}/api/v3/warehouse/{tname}.parquet"
        duck_lines.append(f"CREATE OR REPLACE VIEW {tname} AS SELECT * FROM read_parquet('{url}');")
    duck_lines.extend(
        [
            "",
            "-- Query 1: Evidence Tier A+B vs All Tiers Mean Clean Pool Score",
            "SELECT m.model_id, m.open_weight,",
            "  ROUND(AVG(CASE WHEN s.evidence_tier IN ('A','B')",
            "    THEN s.raw_score END), 2) AS tier_ab_mean,",
            "  ROUND(AVG(s.raw_score), 2) AS all_tiers_mean, COUNT(*) AS n_clean",
            "FROM fact_scores s",
            "JOIN dim_models m USING (model_id)",
            "JOIN dim_benchmarks b USING (benchmark_slug)",
            "WHERE s.is_canonical_run = TRUE AND b.clean_pool = TRUE "
            "GROUP BY 1, 2 ORDER BY tier_ab_mean DESC NULLS LAST;",
            "",
            "-- Query 2: Claim vs Replication Divergences",
            "SELECT model_id, benchmark_slug, self_reported_score, independent_score,",
            "  replication_gap_pp, severe_divergence_flag",
            "FROM fact_claims_vs_replications ORDER BY ABS(replication_gap_pp) DESC;",
            "",
            "-- Query 3: Cost-per-Correct-Decision Pareto Frontier",
            "SELECT s.model_id, b.benchmark_name, s.raw_score, s.cost_per_task_usd,",
            "  s.cost_per_correct_decision_usd, s.reasoning_tokens_median",
            "FROM fact_scores s JOIN dim_benchmarks b USING (benchmark_slug)",
            "WHERE s.cost_per_correct_decision_usd IS NOT NULL",
            "ORDER BY s.cost_per_correct_decision_usd ASC, s.raw_score DESC LIMIT 25;",
        ]
    )
    (manifests_dir / "duckdb_init.sql").write_text(
        "\n".join(duck_lines) + "\n", encoding="utf-8", newline="\n"
    )

    # 3. snowflake_ddl.sql & bigquery_ddl.sql
    sf_lines = ["-- MedBench Audit v3.0 Snowflake Table DDL (load from Parquet stage)", ""]
    bq_lines = ["-- MedBench Audit v3.0 BigQuery Table / LOAD DATA DDL", ""]
    for tname, fields, _ in table_specs:
        sf_cols = ",\n  ".join(f"{c} {_arrow_to_sql(t, 'snowflake')}" for c, t, _, _ in fields)
        sf_lines.append(f"CREATE OR REPLACE TABLE {tname} (\n  {sf_cols}\n);\n")

        bq_cols = ",\n  ".join(f"{c} {_arrow_to_sql(t, 'bigquery')}" for c, t, _, _ in fields)
        bq_lines.append(f"CREATE OR REPLACE TABLE `medbench_audit_v3.{tname}` (\n  {bq_cols}\n);\n")
    (manifests_dir / "snowflake_ddl.sql").write_text(
        "\n".join(sf_lines), encoding="utf-8", newline="\n"
    )
    (manifests_dir / "bigquery_ddl.sql").write_text(
        "\n".join(bq_lines), encoding="utf-8", newline="\n"
    )


def _write_reproducibility_scripts(
    repro_dir: Path,
    *,
    engine_ver: str,
    data_as_of: str,
    tree_sha: str,
) -> None:
    """Emit hash-pinned .ipynb and .R reproducibility scripts under /api/v3/reproducibility/."""
    repro_dir.mkdir(parents=True, exist_ok=True)

    def _cell_lines(text: str) -> list[str]:
        return [line + "\n" for line in text.splitlines()]

    md_cell = "\n".join(
        [
            f"# MedBench Audit v{engine_ver} — Reproducibility Notebook",
            "",
            f"- **Snapshot Date:** `{data_as_of}`",
            f"- **v4.0.0 Version DOI:** `https://doi.org/{_LATEST_ZENODO_ARCHIVE['version_doi']}`",
            f"- **Evergreen Zenodo Concept DOI:** `https://doi.org/{_ZENODO_CONCEPT_DOI}`",
            f"- **Pinned Registry Tree SHA-256:** `{tree_sha}`",
            "- **Licenses:** MIT (engine/scripts) · CC-BY-4.0 (registry & Parquet data)",
            "- **Scope Note:** Zenodo `10.5281/zenodo.25037360` is the software/dataset archive; ",
            "rubric weights/inclusion were not preregistered under OSF `10.17605/OSF.IO/JZDVN`.",
        ]
    )

    py_verify = "\n".join(
        [
            "import json",
            "import urllib.request",
            "",
            f'PINNED_TREE_SHA256 = "{tree_sha}"',
            f'INDEX_URL = "{_SITE_ORIGIN}/api/v3/index.json"',
            "with urllib.request.urlopen(INDEX_URL, timeout=20) as r:",
            "    idx = json.loads(r.read().decode('utf-8'))",
            "live_sha = idx['registry_tree_sha256']",
            "print('Engine:', idx['engine_version'], '| Snapshot:', idx['data_as_of'])",
            "print('Live tree SHA-256:', live_sha)",
            "assert live_sha == PINNED_TREE_SHA256, (",
            "    f'Hash mismatch: {live_sha} != {PINNED_TREE_SHA256}'",
            ")",
        ]
    )

    py_mount = "\n".join(
        [
            "import duckdb",
            "",
            "con = duckdb.connect(':memory:')",
            "con.execute('INSTALL httpfs; LOAD httpfs;')",
            "tables = [",
            "    'dim_models',",
            "    'dim_benchmarks',",
            "    'dim_source',",
            "    'fact_scores',",
            "    'fact_scores_open',",
            "    'fact_scores_index',",
            "    'fact_coverage_gap',",
            "    'dim_aims_packages',",
            "    'dim_governance_crosswalk',",
            "    'fact_judge_calibration',",
            "    'fact_item_telemetry',",
            "    'fact_risk_control',",
            "    'fact_safety_and_process',",
            "    'fact_human_ai_trials',",
            "    'fact_claims_vs_replications',",
            "    'fact_failure_modes',",
            "]",
            "for t in tables:",
            f"    url = f'{_SITE_ORIGIN}/api/v3/warehouse/{{t}}.parquet'",
            "    con.execute(",
            "        f\"CREATE OR REPLACE VIEW {t} AS SELECT * FROM read_parquet('{url}');\"",
            "    )",
            "    cnt = con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]",
            "    print(f'{t}: {cnt} rows')",
            "",
            "# Foreign-key integrity check",
            "fk_m = con.execute(",
            "    'SELECT COUNT(*) FROM fact_scores s LEFT JOIN dim_models m USING (model_id) '",
            "    'WHERE m.model_id IS NULL'",
            ").fetchone()[0]",
            "fk_b = con.execute(",
            "    'SELECT COUNT(*) FROM fact_scores s '",
            "    'LEFT JOIN dim_benchmarks b USING (benchmark_slug) '",
            "    'WHERE b.benchmark_slug IS NULL'",
            ").fetchone()[0]",
            "assert fk_m == 0 and fk_b == 0, f'FK violations: models={fk_m}, benchmarks={fk_b}'",
        ]
    )

    py_analyses = "\n".join(
        [
            "# 1. Tier A+B Independent Binomial Leaderboard (metric_family quarantine)",
            "q_binom = '''",
            "SELECT s.model_id, COUNT(*) AS n_suites, ROUND(AVG(s.raw_score), 2) AS mean_score",
            "FROM fact_scores s",
            "JOIN dim_benchmarks b USING (benchmark_slug)",
            "WHERE s.is_canonical_run = TRUE",
            "  AND s.evidence_tier IN ('A', 'B')",
            "  AND b.metric_family = 'binomial_proportion'",
            "GROUP BY 1 HAVING COUNT(*) >= 3 ORDER BY mean_score DESC LIMIT 15",
            "'''",
            "print('=== Tier A+B Binomial (>=3 suites) ===')",
            "print(con.execute(q_binom).df().to_string(index=False))",
            "",
            "# 2. Contamination Timing Split",
            "print('\\n=== Contamination Split ===')",
            "q_contam = (",
            "    'SELECT contamination_window, COUNT(*) AS n FROM fact_scores '",
            "    'GROUP BY 1 ORDER BY 2 DESC'",
            ")",
            "print(con.execute(q_contam).df().to_string(index=False))",
            "",
            "# 3. System One Calibration Summary",
            "q_cal = '''",
            "SELECT m.model_name, s.benchmark_slug, s.raw_score, s.ece,",
            "       s.brier_score, s.option_rotation_flip_pct",
            "FROM fact_scores s JOIN dim_models m USING (model_id)",
            "WHERE m.model_paradigm = 'decision_classifier' AND s.ece IS NOT NULL",
            "ORDER BY s.ece ASC",
            "'''",
            "print('\\n=== System One Calibration ===')",
            "print(con.execute(q_cal).df().to_string(index=False))",
            "",
            "# 4. Within-Benchmark Open-Weight vs Proprietary Gaps (same metric_family)",
            "q_gaps = '''",
            "SELECT s.benchmark_slug, b.metric_family,",
            "  MAX(CASE WHEN NOT m.open_weight THEN s.raw_score END) AS best_prop,",
            "  MAX(CASE WHEN m.open_weight THEN s.raw_score END) AS best_open,",
            "  ROUND(",
            "    MAX(CASE WHEN NOT m.open_weight THEN s.raw_score END)",
            "    - MAX(CASE WHEN m.open_weight THEN s.raw_score END),",
            "    2",
            "  ) AS gap_pp",
            "FROM fact_scores s",
            "JOIN dim_models m USING (model_id)",
            "JOIN dim_benchmarks b USING (benchmark_slug)",
            "GROUP BY 1, 2 HAVING best_prop IS NOT NULL AND best_open IS NOT NULL",
            "ORDER BY gap_pp ASC",
            "'''",
            "print('\\n=== Open-Weight vs Proprietary Within-Benchmark Gaps ===')",
            "print(con.execute(q_gaps).df().to_string(index=False))",
        ]
    )

    py_psy = "\n".join(
        [
            "import json",
            "import urllib.request",
            "",
            f'PSY_URL = "{_SITE_ORIGIN}/api/v3/psychometrics.json"',
            "with urllib.request.urlopen(PSY_URL, timeout=20) as r:",
            "    psy = json.loads(r.read().decode('utf-8'))",
            "dc = psy['dense_core_pca']",
            "sp = psy['latent_factor_pca']",
            "print(",
            "    'dense_core_pca:', dc['pca_status'], dc['n_models'], 'x',",
            "    dc['n_benchmarks'], 'var=', dc['explained_variance_ratio'],",
            "    'imputed=', dc['imputed_cell_fraction'],",
            ")",
            "print(",
            "    'latent_factor_pca:', sp['pca_status'],",
            "    'imputed=', sp['imputed_cell_fraction'], 'reason=', sp.get('reason'),",
            ")",
        ]
    )

    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3.11"},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": _cell_lines(md_cell),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": _cell_lines(py_verify),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": _cell_lines(py_mount),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": _cell_lines(py_analyses),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": _cell_lines(py_psy),
            },
        ],
    }
    _write_json(repro_dir / "medbench_audit_v3_reproduce.ipynb", notebook)

    r_lines = [
        f"# MedBench Audit v{engine_ver} — Hash-Pinned R Reproducibility Script",
        f"# Snapshot Date: {data_as_of}",
        f"# v4.0.0 Version DOI: https://doi.org/{_LATEST_ZENODO_ARCHIVE['version_doi']}",
        f"# Evergreen Zenodo Concept DOI: https://doi.org/{_ZENODO_CONCEPT_DOI}",
        f"# Pinned Registry Tree SHA-256: {tree_sha}",
        "# Licenses: MIT (code) / CC-BY-4.0 (data)",
        "",
        "library(DBI)",
        "library(duckdb)",
        "library(jsonlite)",
        "",
        f'pinned_sha <- "{tree_sha}"',
        f'idx <- fromJSON("{_SITE_ORIGIN}/api/v3/index.json")',
        "stopifnot(identical(idx$registry_tree_sha256, pinned_sha))",
        (
            'cat(sprintf("Verified MedBench Audit v%s (%s) tree=%s\\n", '
            "idx$engine_version, idx$data_as_of, pinned_sha))"
        ),
        "",
        "con <- dbConnect(duckdb::duckdb())",
        'dbExecute(con, "INSTALL httpfs; LOAD httpfs;")',
        "",
        "tables <- c(",
        '  "dim_models",',
        '  "dim_benchmarks",',
        '  "dim_source",',
        '  "fact_scores",',
        '  "fact_scores_open",',
        '  "fact_scores_index",',
        '  "fact_coverage_gap",',
        '  "dim_aims_packages",',
        '  "dim_governance_crosswalk",',
        '  "fact_judge_calibration",',
        '  "fact_item_telemetry",',
        '  "fact_risk_control",',
        '  "fact_safety_and_process",',
        '  "fact_human_ai_trials",',
        '  "fact_claims_vs_replications",',
        '  "fact_failure_modes"',
        ")",
        "for (t in tables) {",
        f'  url <- sprintf("{_SITE_ORIGIN}/api/v3/warehouse/%s.parquet", t)',
        (
            '  dbExecute(con, sprintf("CREATE OR REPLACE VIEW %s AS '
            "SELECT * FROM read_parquet('%s');\", t, url))"
        ),
        "}",
        "",
        'summary_df <- dbGetQuery(con, "',
        "  SELECT b.metric_family, s.contamination_window, COUNT(*) AS n_scores,",
        "         ROUND(AVG(s.raw_score), 2) AS mean_raw_score",
        "  FROM fact_scores s",
        "  JOIN dim_benchmarks b USING (benchmark_slug)",
        "  WHERE s.is_canonical_run = TRUE AND s.evidence_tier IN ('A', 'B')",
        "  GROUP BY 1, 2",
        "  ORDER BY 1, 2",
        '")',
        "print(summary_df)",
        "dbDisconnect(con, shutdown = TRUE)",
    ]
    (repro_dir / "medbench_audit_v3_reproduce.R").write_text(
        "\n".join(r_lines) + "\n", encoding="utf-8"
    , newline="\n")


def write_v3_outputs(
    compiled: dict[str, Any],
    web_dir: Path,
    *,
    registry: Registry | None = None,
    registry_dir: Path | None = None,
    true_index_v2: dict[str, Any] | None = None,
    lockfile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Emit /api/v3/ star-schema Parquet/CSV warehouse, analytics JSONs, and manifests."""
    v3_dir = web_dir / "public" / "api" / "v3"
    warehouse_dir = v3_dir / "warehouse"
    manifests_dir = v3_dir / "manifests"
    v3_dir.mkdir(parents=True, exist_ok=True)
    engine_ver = _engine_version()

    clean_pool_set = set((true_index_v2 or {}).get("clean_pool") or [])
    model_rows = _build_dim_models(compiled["models"], compiled["scores"], true_index_v2)
    bench_rows = _build_dim_benchmarks(compiled["benchmarks"], clean_pool_set)
    fact_scores_rows, fact_failure_rows = _build_fact_scores_and_failures(
        compiled["scores"], model_rows, bench_rows
    )
    fact_claims_rows = _build_fact_claims(registry)

    models_by_id = {str(mr["model_id"]): mr for mr in model_rows}
    benchmarks_by_slug = {str(br["benchmark_slug"]): br for br in bench_rows}
    mde_by_benchmark = {str(br["benchmark_slug"]): br.get("mde_80_pp") for br in bench_rows}

    judge_audit_raw = compute_judge_bias_audit(fact_scores_rows, models_by_id, benchmarks_by_slug)
    for row, flag in zip(fact_scores_rows, judge_audit_raw["per_score_flags"], strict=True):
        row["judge_same_provider_flag"] = flag

    canonical_matrix = _select_canonical_matrix(fact_scores_rows, compiled["scores"])
    psychometrics = _build_psychometrics_payload(
        compiled=compiled,
        bench_rows=bench_rows,
        fact_scores_rows=fact_scores_rows,
        canonical_matrix=canonical_matrix,
        engine_ver=engine_ver,
    )
    psy_by_slug = {str(b["benchmark_slug"]): b for b in psychometrics["benchmarks"]}
    for br in bench_rows:
        pb = psy_by_slug.get(str(br["benchmark_slug"]), {})
        br["retirement_status"] = classify_retirement_status(
            pb.get("ceiling_headroom_pp"),
            pb.get("top_k_iqr"),
        )

    upgrade_regressions_raw = compute_upgrade_regressions(
        models_by_id, fact_scores_rows, benchmarks_by_slug
    )
    workflow_gaps_raw = compute_workflow_open_vs_closed_gaps(
        fact_scores_rows, models_by_id, benchmarks_by_slug, mde_by_benchmark
    )
    coverage_gaps_raw = compute_coverage_gaps(bench_rows)
    frontier_velocity_raw = compute_frontier_velocity(
        models_by_id, fact_scores_rows, benchmarks_by_slug
    )

    run_source_urls: dict[str, str] = {}
    for row in fact_scores_rows:
        row.pop("_run_type", None)
        run_source_urls[str(row["run_id"])] = str(row.pop("_source_url", "")).strip()

    table_specs: list[
        tuple[str, list[tuple[str, pa.DataType, bool, str]], list[dict[str, Any]]]
    ] = [
        ("dim_models", _DIM_MODELS_FIELDS, model_rows),
        ("dim_benchmarks", _DIM_BENCHMARKS_FIELDS, bench_rows),
        ("fact_scores", _FACT_SCORES_FIELDS, fact_scores_rows),
        ("fact_claims_vs_replications", _FACT_CLAIMS_FIELDS, fact_claims_rows),
        ("fact_failure_modes", _FACT_FAILURE_MODES_FIELDS, fact_failure_rows),
    ]
    for tname, fields, rows in table_specs:
        _write_parquet_and_csv(warehouse_dir, tname, fields, rows)

    decision_inputs = _build_decision_inputs_payload(
        compiled=compiled,
        model_rows=model_rows,
        bench_rows=bench_rows,
        fact_scores_rows=fact_scores_rows,
        true_index_v2=true_index_v2,
        engine_ver=engine_ver,
    )
    decision_classifiers = _build_decision_classifiers_payload(
        compiled=compiled,
        model_rows=model_rows,
        bench_rows=bench_rows,
        fact_scores_rows=fact_scores_rows,
        engine_ver=engine_ver,
    )
    dq_report = _build_dq_report(
        compiled=compiled,
        lockfile=lockfile,
        table_specs=table_specs,
        model_rows=model_rows,
        bench_rows=bench_rows,
        fact_scores_rows=fact_scores_rows,
        fact_claims_rows=fact_claims_rows,
        fact_failure_rows=fact_failure_rows,
        judge_audit=judge_audit_raw,
        coverage_gaps=coverage_gaps_raw,
        engine_ver=engine_ver,
    )
    snapshot_diff = _build_snapshot_diff(
        registry_dir=registry_dir,
        model_rows=model_rows,
        bench_rows=bench_rows,
        fact_scores_rows=fact_scores_rows,
        fact_claims_rows=fact_claims_rows,
        true_index_v2=true_index_v2,
        data_as_of=compiled["meta"]["data_as_of"],
        engine_ver=engine_ver,
    )
    claims_vs_replications = _build_claims_vs_replications_payload(
        registry=registry,
        fact_claims_rows=fact_claims_rows,
        model_rows=model_rows,
        bench_rows=bench_rows,
        data_as_of=compiled["meta"]["data_as_of"],
        engine_ver=engine_ver,
    )
    bibtex_catalog = _build_bibtex_catalog_payload(
        compiled=compiled,
        lockfile=lockfile,
        engine_ver=engine_ver,
    )
    meta_hdr = {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
    }
    judge_bias_audit = {
        **meta_hdr,
        "global_summary": judge_audit_raw["global_summary"],
        "by_benchmark": judge_audit_raw["by_benchmark"],
    }
    upgrade_regressions = {**meta_hdr, **upgrade_regressions_raw}
    workflow_open_vs_closed_gaps = {**meta_hdr, **workflow_gaps_raw}
    coverage_gaps = {**meta_hdr, **coverage_gaps_raw}
    frontier_velocity = {**meta_hdr, **frontier_velocity_raw}

    openapi_spec = _build_openapi_spec(engine_ver)
    _write_manifests(manifests_dir, table_specs)
    tree_sha = str((lockfile or {}).get("registry_tree_sha256", "unknown"))
    _write_reproducibility_scripts(
        v3_dir / "reproducibility",
        engine_ver=engine_ver,
        data_as_of=compiled["meta"]["data_as_of"],
        tree_sha=tree_sha,
    )

    default_scenario_payload = {
        "schema_version": 3,
        "engine_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
        "default_scenario": compiled["true_index_default"],
        "models": compiled["models"],
    }
    index_payload = {
        "schema_version": 3,
        "engine_version": engine_ver,
        "live_build_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
        "zenodo_doi": _ZENODO_DOI,
        "latest_zenodo_archive": _LATEST_ZENODO_ARCHIVE,
        "registry_tree_sha256": (lockfile or {}).get("registry_tree_sha256", "unknown"),
        "counts": dq_report["table_row_counts"],
        "summary_counts": compiled.get("summary_counts", {}),
        "endpoints": {
            "index": "/api/v3/index.json",
            "psychometrics": "/api/v3/psychometrics.json",
            "decision_inputs": "/api/v3/decision_inputs.json",
            "decision_classifiers": "/api/v3/decision_classifiers.json",
            "default_scenario": "/api/v3/default_scenario.json",
            "dq_report": "/api/v3/dq_report.json",
            "snapshot_diff": "/api/v3/snapshot_diff.json",
            "claims_vs_replications": "/api/v3/claims_vs_replications.json",
            "bibtex_catalog": "/api/v3/bibtex_catalog.json",
            "judge_bias_audit": "/api/v3/judge_bias_audit.json",
            "upgrade_regressions": "/api/v3/upgrade_regressions.json",
            "workflow_open_vs_closed_gaps": "/api/v3/workflow_open_vs_closed_gaps.json",
            "coverage_gaps": "/api/v3/coverage_gaps.json",
            "frontier_velocity": "/api/v3/frontier_velocity.json",
            "openapi": "/api/v3/openapi.json",
        },
        "warehouse_parquet": {
            tname: f"/api/v3/warehouse/{tname}.parquet" for tname, _, _ in table_specs
        },
        "warehouse_csv": {tname: f"/api/v3/warehouse/{tname}.csv" for tname, _, _ in table_specs},
        "manifests": {
            "dbt_sources": "/api/v3/manifests/dbt_sources.yml",
            "duckdb_init": "/api/v3/manifests/duckdb_init.sql",
            "snowflake_ddl": "/api/v3/manifests/snowflake_ddl.sql",
            "bigquery_ddl": "/api/v3/manifests/bigquery_ddl.sql",
        },
        "reproducibility": {
            "notebook_ipynb": "/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb",
            "r_script": "/api/v3/reproducibility/medbench_audit_v3_reproduce.R",
        },
    }

    _write_json(v3_dir / "index.json", index_payload)
    _write_json(v3_dir / "default_scenario.json", default_scenario_payload)
    _write_json(v3_dir / "psychometrics.json", psychometrics)
    _write_json(v3_dir / "decision_inputs.json", decision_inputs)
    _write_json(v3_dir / "decision_classifiers.json", decision_classifiers)
    _write_json(v3_dir / "dq_report.json", dq_report)
    _write_json(v3_dir / "snapshot_diff.json", snapshot_diff)
    _write_json(v3_dir / "claims_vs_replications.json", claims_vs_replications)
    _write_json(v3_dir / "bibtex_catalog.json", bibtex_catalog)
    _write_json(v3_dir / "judge_bias_audit.json", judge_bias_audit)
    _write_json(v3_dir / "upgrade_regressions.json", upgrade_regressions)
    _write_json(v3_dir / "workflow_open_vs_closed_gaps.json", workflow_open_vs_closed_gaps)
    _write_json(v3_dir / "coverage_gaps.json", coverage_gaps)
    _write_json(v3_dir / "frontier_velocity.json", frontier_velocity)
    _write_json(v3_dir / "openapi.json", openapi_spec)
    index_payload["schema_version"] = "3.2.1-rc.1"
    if (warehouse_dir / "dim_aims_packages.parquet").exists():
        index_payload["warehouse_parquet"]["dim_aims_packages"] = (
            "/api/v3/warehouse/dim_aims_packages.parquet"
        )
        index_payload["warehouse_csv"]["dim_aims_packages"] = (
            "/api/v3/warehouse/dim_aims_packages.csv"
        )
    if registry is not None:
        from engine.clean_core import build_dual_view_clean_core
        from engine.sprint1 import write_sprint1_outputs

        observed_pairs = {
            (mid, rec.benchmark_slug)
            for mid, rec in registry.scores
            if rec.verification_status != "quarantined"
        }
        clean_core_payload = build_dual_view_clean_core(
            benchmarks=compiled["benchmarks"],
            models=compiled["models"],
            observed_pairs=observed_pairs,
        )
        _write_json(v3_dir / "clean_core.json", clean_core_payload)
        index_payload["endpoints"]["clean_core"] = "/api/v3/clean_core.json"

        write_sprint1_outputs(
            registry=registry,
            compiled=compiled,
            v3_dir=v3_dir,
            warehouse_dir=warehouse_dir,
            public_dir=v3_dir.parent.parent,
            index_payload=index_payload,
            dq_report=dq_report,
            run_source_urls=run_source_urls,
        )
        from engine.sprint3_warehouse import write_sprint3_outputs

        write_sprint3_outputs(
            registry=registry,
            compiled=compiled,
            clean_core_payload=clean_core_payload,
            fact_scores_rows=fact_scores_rows,
            true_index_v2=true_index_v2,
            v3_dir=v3_dir,
            warehouse_dir=warehouse_dir,
            index_payload=index_payload,
        )
        from engine.export_governance import write_governance_artifacts
        from engine.sprint3_warehouse import write_croissant_v4_and_hf_card

        gov_payload = write_governance_artifacts(
            v3_dir=v3_dir,
            warehouse_dir=warehouse_dir,
            registry_tree_sha256=index_payload["registry_tree_sha256"],
            data_as_of=index_payload["data_as_of"],
        )
        index_payload["warehouse_parquet"]["dim_governance_crosswalk"] = (
            "/api/v3/warehouse/dim_governance_crosswalk.parquet"
        )
        index_payload["warehouse_csv"]["dim_governance_crosswalk"] = (
            "/api/v3/warehouse/dim_governance_crosswalk.csv"
        )
        index_payload["endpoints"]["governance_crosswalk"] = "/api/v3/governance_crosswalk.json"
        index_payload["schema_version"] = gov_payload["schema_version"]
        _write_json(v3_dir / "index.json", index_payload)
        write_croissant_v4_and_hf_card(
            v3_dir=v3_dir,
            warehouse_dir=warehouse_dir,
            repo_root=v3_dir.parent.parent.parent.parent,
            index_payload=index_payload,
        )
    return index_payload
