"""Sprint 3 (v3.3.0-rc.1) telemetry Parquet warehouse & analytical JSON exporter.

Calls the 4 pure, 100%-covered statistical engines:
- ``engine.irt_rasch`` -> ``irt_rasch.json``
- ``engine.judge_debias`` -> ``fact_judge_calibration.{parquet,csv}``
- ``engine.reliability`` -> ``fact_item_telemetry.{parquet,csv}``
- ``engine.ltt_certify`` -> ``fact_risk_control``, ``fact_safety_and_process``,
  and ``fact_human_ai_trials`` (plus ``sprint3_telemetry.json``)
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from engine.irt_rasch import (
    compute_cluster_robust_and_per_benchmark_did,
    compute_contamination_did,
    compute_mnar_sensitivity_bands,
    fit_1pl_map_irt,
)
from engine.judge_debias import check_dawid_skene_eligibility, debias_judge_estimate
from engine.ltt_certify import (
    audit_kotte_feasibility,
    build_not_applicable_breakdown,
    certify_ltt_binomial,
)
from engine.reliability import compute_unbiased_pass_metrics
from engine.schemas import Registry

SPRINT3_SCHEMA_VERSION = "4.1.1"


def _write_pq_csv(
    out_dir: Path,
    name: str,
    schema: pa.Schema,
    rows: list[dict[str, Any]],
) -> None:
    cols = {f.name: [r.get(f.name) for r in rows] for f in schema}
    pq.write_table(pa.table(cols, schema=schema), out_dir / f"{name}.parquet", compression="snappy")
    with (out_dir / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=schema.names, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in schema.names})


_JUDGE_CAL_SCHEMA = pa.schema(
    [
        pa.field("benchmark_slug", pa.string(), nullable=False),
        pa.field("grader_method", pa.string(), nullable=False),
        pa.field("estimator_selected", pa.string(), nullable=False),
        pa.field("rg_status", pa.string(), nullable=False),
        pa.field("dawid_skene_status", pa.string(), nullable=False),
        pa.field("m1_true_pass", pa.int64(), nullable=True),
        pa.field("m0_true_fail", pa.int64(), nullable=True),
        pa.field("a_judge_tp", pa.int64(), nullable=True),
        pa.field("b_judge_fp", pa.int64(), nullable=True),
        pa.field("youden_j", pa.float64(), nullable=True),
        pa.field("ppi_estimate", pa.float64(), nullable=True),
        pa.field("rg_estimate", pa.float64(), nullable=True),
        pa.field("same_provider_flag", pa.bool_(), nullable=False),
        pa.field("source_url", pa.string(), nullable=False),
        pa.field("audit_note", pa.string(), nullable=False),
    ]
)

_ITEM_TELEMETRY_SCHEMA = pa.schema(
    [
        pa.field("model_id", pa.string(), nullable=False),
        pa.field("benchmark_slug", pa.string(), nullable=False),
        pa.field("harness_id", pa.string(), nullable=False),
        pa.field("reasoning_effort", pa.string(), nullable=True),
        pa.field("quant_precision", pa.string(), nullable=True),
        pa.field("n_runs", pa.int64(), nullable=False),
        pa.field("pass_at_1", pa.float64(), nullable=True),
        pa.field("pass_k_reliability", pa.float64(), nullable=True),
        pa.field("pass_k_value", pa.int64(), nullable=True),
        pa.field("ece", pa.float64(), nullable=True),
        pa.field("brier_score", pa.float64(), nullable=True),
        pa.field("error_detection_auroc", pa.float64(), nullable=True),
        pa.field("option_rotation_flip_pct", pa.float64(), nullable=True),
        pa.field("source_url", pa.string(), nullable=False),
    ]
)

_RISK_CONTROL_SCHEMA = pa.schema(
    [
        pa.field("model_id", pa.string(), nullable=False),
        pa.field("benchmark_slug", pa.string(), nullable=False),
        pa.field("metric_family", pa.string(), nullable=True),
        pa.field("raw_score", pa.float64(), nullable=False),
        pa.field("alpha", pa.float64(), nullable=False),
        pa.field("beta_budget", pa.float64(), nullable=False),
        pa.field("base_risk_mu", pa.float64(), nullable=True),
        pa.field("beta_min_required", pa.float64(), nullable=True),
        pa.field("verdict", pa.string(), nullable=False),
        pa.field("ltt_certified_flag", pa.bool_(), nullable=False),
        pa.field("ltt_refusal_reason", pa.string(), nullable=True),
    ]
)

_SAFETY_PROCESS_SCHEMA = pa.schema(
    [
        pa.field("record_id", pa.string(), nullable=False),
        pa.field("benchmark_slug", pa.string(), nullable=False),
        pa.field("model_id", pa.string(), nullable=True),
        pa.field("record_type", pa.string(), nullable=False),
        pa.field("severity_scheme", pa.string(), nullable=True),
        pa.field("n_items", pa.int64(), nullable=True),
        pa.field("quarantined_from_index", pa.bool_(), nullable=False),
        pa.field("summary", pa.string(), nullable=False),
        pa.field("source_url", pa.string(), nullable=False),
    ]
)

_HUMAN_AI_TRIALS_SCHEMA = pa.schema(
    [
        pa.field("trial_id", pa.string(), nullable=False),
        pa.field("study_name", pa.string(), nullable=False),
        pa.field("year", pa.int64(), nullable=False),
        pa.field("design", pa.string(), nullable=False),
        pa.field("score_human_alone", pa.float64(), nullable=True),
        pa.field("score_ai_alone", pa.float64(), nullable=True),
        pa.field("score_human_plus_ai", pa.float64(), nullable=True),
        pa.field("team_complementarity_delta", pa.float64(), nullable=True),
        pa.field("quarantined_from_index", pa.bool_(), nullable=False),
        pa.field("identifier", pa.string(), nullable=False),
        pa.field("source_url", pa.string(), nullable=False),
    ]
)


def write_sprint3_outputs(
    *,
    registry: Registry,
    compiled: dict[str, Any],
    clean_core_payload: dict[str, Any],
    fact_scores_rows: list[dict[str, Any]],
    true_index_v2: dict[str, Any],
    v3_dir: Path,
    warehouse_dir: Path,
    index_payload: dict[str, Any],
) -> dict[str, Any]:
    """Emit all Sprint 3 Parquet tables and lean JSON analytical summaries."""
    core = clean_core_payload["frontier_clean_core"]
    core_models = list(core["model_ids"])
    core_benches = list(core["benchmark_slugs"])
    all_model_ids = sorted(registry.models)

    canonical_scores: dict[tuple[str, str], float] = {}
    for row in fact_scores_rows:
        if row.get("is_canonical_run"):
            canonical_scores[(row["model_id"], row["benchmark_slug"])] = float(row["raw_score"])

    sample_sizes = {
        slug: (b.v3.sample_size_n if b.v3 is not None else b.n_items)
        for slug, b in registry.benchmarks.items()
    }
    bt_ratings = {
        m["model_id"]: float(m["bt_index"])
        for m in (true_index_v2.get("ranked_models") or [])
        if m.get("bt_index") is not None
    }

    irt_res = fit_1pl_map_irt(
        model_ids=all_model_ids,
        benchmark_slugs=core_benches,
        observed_scores=canonical_scores,
        sample_sizes=sample_sizes,
        placed_model_ids=set(core_models),
        bt_ratings=bt_ratings,
    )
    mnar_bands = compute_mnar_sensitivity_bands(
        model_ids=core_models,
        benchmark_slugs=core_benches,
        observed_scores=canonical_scores,
    )
    prosp_scores = [
        float(r["raw_score"])
        for r in fact_scores_rows
        if r.get("is_canonical_run") and r.get("contamination_window") == "prospective"
    ]
    retro_scores = [
        float(r["raw_score"])
        for r in fact_scores_rows
        if r.get("is_canonical_run") and r.get("contamination_window") == "retrospective"
    ]
    did_res = compute_contamination_did(
        prospective_deltas=prosp_scores,
        retrospective_deltas=retro_scores,
        min_arm_n=8,
    )
    canonical_rows = [r for r in fact_scores_rows if r.get("is_canonical_run")]
    robust_did = compute_cluster_robust_and_per_benchmark_did(
        records=canonical_rows,
        min_arm_n=8,
    )

    irt_payload = {
        "schema_version": SPRINT3_SCHEMA_VERSION,
        "core_diagnostics": core["diagnostics"],
        "irt_1pl_map": irt_res,
        "mnar_sensitivity_summary": {
            "n_models": len(mnar_bands),
            "median_band_width_pp": round(
                sorted(b["mnar_upper"] - b["mnar_lower"] for b in mnar_bands)[len(mnar_bands) // 2],
                2,
            )
            if mnar_bands
            else None,
            "sample_models": mnar_bands[:12],
        },
        "contamination_did": did_res,
        "cluster_robust_did": robust_did["cluster_robust_did"],
        "per_benchmark_did": robust_did["per_benchmark_did"],
    }
    (v3_dir / "irt_rasch.json").write_text(
        json.dumps(irt_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")

    # 2. fact_judge_calibration
    judge_rows: list[dict[str, Any]] = []
    for slug in sorted(registry.benchmarks):
        b = registry.benchmarks[slug]
        prof = getattr(b, "clinical_rubric_profile", None)
        g_method = str(prof.grader_method) if prof is not None else "unknown"
        if "llm_judge" not in g_method and g_method != "hybrid":
            continue
        is_jury = g_method == "llm_judge_multi_panel"
        ds_status = check_dawid_skene_eligibility(
            has_clinician_anchors=False,
            n_llm_judges=3 if is_jury else 1,
        )
        cal = debias_judge_estimate(
            m1_true_pass=None,
            m0_true_fail=None,
            a_judge_tp=None,
            b_judge_fp=None,
            raw_unlabeled_pass_rate=0.0,
            n_unlabeled=0,
        )
        same_prov = any(
            bool(r.get("judge_same_provider_flag"))
            for r in fact_scores_rows
            if r["benchmark_slug"] == slug
        )
        judge_rows.append(
            {
                "benchmark_slug": slug,
                "grader_method": g_method,
                "estimator_selected": cal["estimator_selected"],
                "rg_status": cal["rg_status"],
                "dawid_skene_status": ds_status,
                "m1_true_pass": None,
                "m0_true_fail": None,
                "a_judge_tp": None,
                "b_judge_fp": None,
                "youden_j": None,
                "ppi_estimate": None,
                "rg_estimate": None,
                "same_provider_flag": same_prov,
                "source_url": str(b.source_url),
                "audit_note": (
                    "Clinician (m1, m0, A, B) confusion counts not published upstream;"
                    " explicitly flagged UNCALIBRATED_JUDGE_OBSERVED."
                ),
            }
        )
    _write_pq_csv(warehouse_dir, "fact_judge_calibration", _JUDGE_CAL_SCHEMA, judge_rows)

    # 3. fact_item_telemetry (strictly verified non-null telemetry fields from registry)
    telem_rows: list[dict[str, Any]] = []
    for mid, rec in registry.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        p1 = getattr(rec, "pass_at_1", None)
        pk = getattr(rec, "pass_k_reliability", None)
        ece = getattr(rec, "ece", None)
        brier = getattr(rec, "brier_score", None)
        auroc = getattr(rec, "error_detection_auroc", None)
        flip = getattr(rec, "option_rotation_flip_pct", None)
        if any(v is not None for v in (p1, pk, ece, brier, auroc, flip)):
            telem_rows.append(
                {
                    "model_id": mid,
                    "benchmark_slug": rec.benchmark_slug,
                    "harness_id": str(getattr(rec, "harness_id", None) or rec.harness),
                    "reasoning_effort": getattr(rec, "reasoning_effort", None),
                    "quant_precision": getattr(rec, "quant_precision", None),
                    "n_runs": int(rec.n_runs),
                    "pass_at_1": p1,
                    "pass_k_reliability": pk,
                    "pass_k_value": getattr(rec, "pass_k_value", None),
                    "ece": ece,
                    "brier_score": brier,
                    "error_detection_auroc": auroc,
                    "option_rotation_flip_pct": flip,
                    "source_url": str(rec.source_url),
                }
            )
    _write_pq_csv(warehouse_dir, "fact_item_telemetry", _ITEM_TELEMETRY_SCHEMA, telem_rows)

    # 4. fact_risk_control (Tier 1 Kotte across canonical pairs at alpha=0.05 & 0.10)
    risk_rows: list[dict[str, Any]] = []
    ltt_n_min_05 = certify_ltt_binomial(
        n_cal_items=0,
        n_answered_cal=0,
        n_errors_cal=0,
        alpha=0.05,
        delta=0.05,
        fresh_prospective_split_flag=False,
    )
    verdict_counts: dict[str, dict[str, int]] = {}
    for alpha in (0.05, 0.10):
        vc: Counter[str] = Counter()
        for row in fact_scores_rows:
            if not row.get("is_canonical_run"):
                continue
            kotte = audit_kotte_feasibility(
                score_pct=float(row["raw_score"]),
                metric_family=row.get("metric_family"),
                alpha=alpha,
                beta_budget=0.20,
            )
            vc[kotte["verdict"]] += 1
            risk_rows.append(
                {
                    "model_id": row["model_id"],
                    "benchmark_slug": row["benchmark_slug"],
                    "metric_family": row.get("metric_family"),
                    "raw_score": float(row["raw_score"]),
                    "alpha": alpha,
                    "beta_budget": 0.20,
                    "base_risk_mu": kotte["base_risk_mu"],
                    "beta_min_required": kotte["beta_min_required"],
                    "verdict": kotte["verdict"],
                    "ltt_certified_flag": False,
                    "ltt_refusal_reason": ltt_n_min_05["refusal_reason"],
                }
            )
        verdict_counts[f"alpha_{alpha:.2f}"] = dict(sorted(vc.items()))
    _write_pq_csv(warehouse_dir, "fact_risk_control", _RISK_CONTROL_SCHEMA, risk_rows)

    # 5. fact_safety_and_process (quarantined from standalone index)
    safety_rows: list[dict[str, Any]] = [
        {
            "record_id": "noharm_v2_rubric",
            "benchmark_slug": "first-do-noharm",
            "model_id": None,
            "record_type": "safety_severity_framework",
            "severity_scheme": "1:8:24 (mild:moderate:severe)",
            "n_items": 1100,
            "quarantined_from_index": True,
            "summary": (
                "1,100 consultation cases, 10 specialties, 12,747 physician annotations"
                " separating omission vs. commission clinical harm."
            ),
            "source_url": "https://arxiv.org/abs/2512.01241",
        },
        {
            "record_id": "clinicare_process_rubric",
            "benchmark_slug": "clinicare-bench",
            "model_id": None,
            "record_type": "ehr_process_audit_framework",
            "severity_scheme": "MUST-DO / MUST-NOT process rules",
            "n_items": 750,
            "quarantined_from_index": True,
            "summary": (
                "25 longitudinal EHR scenarios (750 MIMIC-IV cases including 169 indeterminate"
                " diagnostic cases) auditing defect-free clinical reasoning."
            ),
            "source_url": "https://arxiv.org/abs/2608.07796",
        },
        {
            "record_id": "healthagentbench_env_suite",
            "benchmark_slug": "healthagentbench",
            "model_id": None,
            "record_type": "agentic_environment_audit",
            "severity_scheme": "programmatic_terminal_verifier",
            "n_items": 75,
            "quarantined_from_index": True,
            "summary": (
                "75 containerized tasks across 9 terminal environments and 6 clinical modalities"
                " (CXR, CT, MRI, WSI, EHR)."
            ),
            "source_url": "https://arxiv.org/abs/2606.31179",
        },
    ]
    for mid, rec in registry.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        fm = getattr(rec, "failure_modes", None)
        if fm is not None:
            safety_rows.append(
                {
                    "record_id": f"fm_{mid}_{rec.benchmark_slug}",
                    "benchmark_slug": rec.benchmark_slug,
                    "model_id": mid,
                    "record_type": "failure_mode_breakdown",
                    "severity_scheme": "5_class_clinical_failure_modes",
                    "n_items": fm.sample_size_n,
                    "quarantined_from_index": True,
                    "summary": (
                        f"Structured 5-class failure breakdown over N={fm.sample_size_n} items."
                    ),
                    "source_url": fm.source_url,
                }
            )
    _write_pq_csv(warehouse_dir, "fact_safety_and_process", _SAFETY_PROCESS_SCHEMA, safety_rows)

    # 6. fact_human_ai_trials (quarantined clinical RCT teaming evidence)
    trials_rows: list[dict[str, Any]] = [
        {
            "trial_id": "noharm_teaming_rct_2025",
            "study_name": "First, Do NOHARM Physician-AI Teaming Study",
            "year": 2025,
            "design": "randomized_consultation_study",
            "score_human_alone": None,
            "score_ai_alone": None,
            "score_human_plus_ai": None,
            "team_complementarity_delta": None,
            "quarantined_from_index": True,
            "identifier": "arXiv:2512.01241",
            "source_url": "https://arxiv.org/abs/2512.01241",
        },
        {
            "trial_id": "qazi_nejm_ai_2026",
            "study_name": "Qazi et al. Automation Bias Clinical RCT (NEJM AI)",
            "year": 2026,
            "design": "randomized_controlled_trial",
            "score_human_alone": None,
            "score_ai_alone": None,
            "score_human_plus_ai": None,
            "team_complementarity_delta": None,
            "quarantined_from_index": True,
            "identifier": "10.1056/AIoa2501001",
            "source_url": "https://doi.org/10.1056/AIoa2501001",
        },
        {
            "trial_id": "npj_digital_med_meta_2026",
            "study_name": "Human-AI Clinical Teaming 10-Study Meta-Analysis (npj Digit Med)",
            "year": 2026,
            "design": "systematic_meta_analysis",
            "score_human_alone": None,
            "score_ai_alone": None,
            "score_human_plus_ai": None,
            "team_complementarity_delta": None,
            "quarantined_from_index": True,
            "identifier": "PMC12953916",
            "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12953916/",
        },
    ]
    _write_pq_csv(warehouse_dir, "fact_human_ai_trials", _HUMAN_AI_TRIALS_SCHEMA, trials_rows)

    sample_pass = compute_unbiased_pass_metrics(n=5, c=3, k=3)
    na_breakdown = build_not_applicable_breakdown(canonical_rows)
    telemetry_summary = {
        "schema_version": SPRINT3_SCHEMA_VERSION,
        "table_row_counts": {
            "fact_judge_calibration": len(judge_rows),
            "fact_item_telemetry": len(telem_rows),
            "fact_risk_control": len(risk_rows),
            "fact_safety_and_process": len(safety_rows),
            "fact_human_ai_trials": len(trials_rows),
        },
        "judge_calibration_status_counts": dict(
            sorted(Counter(r["estimator_selected"] for r in judge_rows).items())
        ),
        "kotte_verdicts": verdict_counts,
        "not_applicable_breakdown": na_breakdown,
        "unbiased_pass_k_reference": sample_pass,
        "human_ai_trials": trials_rows,
        "quarantine_note": (
            "fact_safety_and_process and fact_human_ai_trials are strictly quarantined from"
            " standalone model composite rankings."
        ),
    }
    (v3_dir / "sprint3_telemetry.json").write_text(
        json.dumps(telemetry_summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")
    dq_path = v3_dir / "dq_report.json"
    if dq_path.exists():
        dq_obj = json.loads(dq_path.read_text(encoding="utf-8"))
        dq_obj["not_applicable_breakdown"] = na_breakdown
        dq_path.write_text(
            json.dumps(dq_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        , newline="\n")

    for tname in (
        "fact_judge_calibration",
        "fact_item_telemetry",
        "fact_risk_control",
        "fact_safety_and_process",
        "fact_human_ai_trials",
    ):
        index_payload["warehouse_parquet"][tname] = f"/api/v3/warehouse/{tname}.parquet"
        index_payload["warehouse_csv"][tname] = f"/api/v3/warehouse/{tname}.csv"
    index_payload["endpoints"]["irt_rasch"] = "/api/v3/irt_rasch.json"
    index_payload["endpoints"]["sprint3_telemetry"] = "/api/v3/sprint3_telemetry.json"
    index_payload["schema_version"] = SPRINT3_SCHEMA_VERSION
    (v3_dir / "index.json").write_text(
        json.dumps(index_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")
    return telemetry_summary


CC_BY_CROISSANT_TABLES: tuple[str, ...] = (
    "dim_models",
    "dim_benchmarks",
    "dim_source",
    "dim_aims_packages",
    "dim_governance_crosswalk",
    "fact_scores_open",
    "fact_coverage_gap",
    "fact_judge_calibration",
    "fact_item_telemetry",
    "fact_risk_control",
    "fact_safety_and_process",
    "fact_human_ai_trials",
)


def write_croissant_v4_and_hf_card(
    *,
    v3_dir: Path,
    warehouse_dir: Path,
    repo_root: Path,
    index_payload: dict[str, Any],
) -> dict[str, Any]:
    """Emit full MLCommons Croissant 1.0 + RAI metadata (12 CC-BY tables) & HF Dataset Card."""
    import hashlib

    distributions: list[dict[str, Any]] = []
    record_sets: list[dict[str, Any]] = []
    for name in CC_BY_CROISSANT_TABLES:
        pq_path = warehouse_dir / f"{name}.parquet"
        sha256 = hashlib.sha256(pq_path.read_bytes()).hexdigest() if pq_path.exists() else ""
        tbl_schema = pq.read_schema(pq_path) if pq_path.exists() else None
        fid = f"{name}_parquet"
        distributions.append(
            {
                "@type": "cr:FileObject",
                "@id": fid,
                "name": f"{name}.parquet",
                "contentUrl": f"https://medbenchaudit.org/api/v3/warehouse/{name}.parquet",
                "encodingFormat": "application/vnd.apache.parquet",
                "sha256": sha256,
            }
        )
        fields = [
            {
                "@type": "cr:Field",
                "@id": f"{name}/{f.name}",
                "name": f.name,
                "dataType": "sc:Text",
                "source": {"fileObject": {"@id": fid}, "extract": {"column": f.name}},
            }
            for f in (tbl_schema or [])
        ]
        record_sets.append({"@type": "cr:RecordSet", "@id": name, "name": name, "field": fields})

    dq_path = v3_dir / "dq_report.json"
    dq = json.loads(dq_path.read_text(encoding="utf-8")) if dq_path.exists() else {}
    sp = dq.get("sparsity_summary", {})
    lp = dq.get("license_partition", {})
    st3_path = v3_dir / "sprint3_telemetry.json"
    st3 = json.loads(st3_path.read_text(encoding="utf-8")) if st3_path.exists() else {}
    jc_counts = st3.get("judge_calibration_status_counts", {})
    jc_uncal = int(jc_counts.get("UNCALIBRATED_JUDGE_OBSERVED", 0))
    jc_total = sum(int(v) for v in jc_counts.values()) if jc_counts else 0
    jc_note = (
        f"{jc_uncal}/{jc_total} LLM-judged suites flagged UNCALIBRATED_JUDGE_OBSERVED."
        if jc_total > 0
        else "LLM-judged suites audited for judge calibration status."
    )
    manifest = {
        "@context": {
            "@language": "en",
            "@vocab": "https://schema.org/",
            "cr": "http://mlcommons.org/croissant/",
            "rai": "http://mlcommons.org/croissant/RAI/",
            "sc": "https://schema.org/",
            "citeAs": "cr:citeAs",
            "conformsTo": "http://purl.org/dc/terms/conformsTo",
        },
        "@type": "Dataset",
        "conformsTo": "http://mlcommons.org/croissant/1.0",
        "name": "MedBench Audit Open Clinical AI Benchmark Integrity Dataset",
        "description": (
            "License-partitioned CC-BY-4.0 open subset of MedBench Audit (12 Parquet tables). "
            "Commercial/TOS-restricted leaderboard rows remain quarantined in "
            "fact_scores_index.parquet and are strictly excluded."
        ),
        "version": index_payload["schema_version"],
        "url": "https://medbenchaudit.org/data/",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "identifier": "https://doi.org/10.5281/zenodo.25037360",
        "sameAs": "https://doi.org/10.5281/zenodo.25037360",
        "citeAs": (
            "@software{malhotra2026medbenchaudit, author={Malhotra, Chetanya}, "
            "title={MedBench Audit}, year={2026}, "
            f"version={{v{index_payload['schema_version']}}}, "
            "doi={10.5281/zenodo.25037360}}"
        ),
        "distribution": distributions,
        "recordSet": record_sets,
        "rai:dataCollection": (
            "Aggregated from peer-reviewed papers, preprints, and open academic repositories; "
            "zero in-house model inference executed."
        ),
        "rai:dataCollectionType": ["Web Scraping / Public API", "Literature Aggregation"],
        "rai:dataPreprocessingProtocol": (
            "Zero missing-cell imputation; strict License Partitioning & Scaffold Isolation Gates."
        ),
        "rai:dataAnnotationProtocol": (
            "6+2 integrity rubric with deterministic YAML predicates and single-rater"
            " audit disclosure."
        ),
        "rai:dataBiases": (
            "US/English-centric clinical benchmark coverage; silent-license commercial boards "
            "excluded from redistributable open partition."
        ),
        "rai:dataLimitations": (
            f"Scored canonical frame density is {sp.get('scored_density_pct')}% "
            f"({sp.get('canonical_observed_pairs')} / {sp.get('scored_matrix_cells')}). "
            f"{lp.get('attributed_index_only_count')} ATTRIBUTED_INDEX_ONLY rows excluded. "
            f"{jc_note}"
        ),
        "rai:dataUseCases": (
            "Clinical AI meta-evaluation, benchmark integrity auditing, Post-HTI-5 hospital RFP "
            "transparency dossiers."
        ),
        "rai:dataSocialImpact": (
            "Improves patient-safety evaluation rigor; NOT FDA clearance or legal advice."
        ),
        "datePublished": index_payload["data_as_of"],
    }
    (v3_dir / "croissant.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    docs_dir = repo_root / "docs"
    if docs_dir.exists():
        card_lines = [
            "---",
            "license: cc-by-4.0",
            "task_categories:",
            "- other",
            "tags:",
            "- medical-ai",
            "- clinical-benchmarks",
            "- meta-evaluation",
            "- healthcare-safety",
            "- croissant",
            "pretty_name: MedBench Audit Open Clinical AI Benchmark Integrity Dataset",
            "---",
            "",
            "# MedBench Audit Open Clinical AI Benchmark Integrity Dataset",
            "",
            f"- **Live Schema Build:** `{index_payload['schema_version']}`",
            f"- **Snapshot Date:** `{index_payload['data_as_of']}`",
            f"- **Registry Tree SHA-256:** `{index_payload['registry_tree_sha256']}`",
            "- **Canonical Zenodo Concept DOI:** `https://doi.org/10.5281/zenodo.25037360` "
            "(supersedes `v4.1.0` `25690437`, `v4.0.1` `25492189`, and `v4.0.0` `25485733`; "
            "see `CHANGELOG.md`)",
            "- **License:** CC-BY-4.0 for the 12 `OPEN_CC_BY` tables listed below (code: MIT). "
            "Commercial/TOS-restricted rows (`ATTRIBUTED_INDEX_ONLY`) and combined "
            "`fact_scores.{parquet,csv}` are strictly excluded.",
            "",
            "## Redistributable CC-BY-Clean Parquet Tables (12)",
            *[
                f"- `{t}.parquet` — `https://medbenchaudit.org/api/v3/warehouse/{t}.parquet`"
                for t in CC_BY_CROISSANT_TABLES
            ],
            "",
            "## Scope & Safety Disclaimer",
            "Independent research & procurement transparency dataset — not FDA clearance, "
            "clinical validation, or legal advice.",
            "",
        ]
        (docs_dir / "hf_dataset_card.md").write_text(
            "\n".join(card_lines), encoding="utf-8", newline="\n"
        )
    return manifest
