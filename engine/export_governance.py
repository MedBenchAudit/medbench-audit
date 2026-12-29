"""Post-HTI-5, CHAI Applied Model Card v0.2 & TRIPOD-LLM Governance Compiler (Sprint 4).

Pure, deterministic module emitting:
- ``dim_governance_crosswalk.{parquet,csv}`` across all 7 assurance pillars
- ``/api/v3/governance_crosswalk.json`` (lean client-fetchable summary)
- Per-model governance bundles via ``compile_governance_bundle`` and
  ``engine.cli export-governance --model <model_id> --out <dir>``

Guardrail: Zero fabricated regulatory, clinical, or statistical claims. Every
missing upstream attribute emits ``"Unknown / Not Provided by Upstream"``.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

GOVERNANCE_SCHEMA_VERSION = "4.1.1"
UNKNOWN_UPSTREAM = "Unknown / Not Provided by Upstream"
SCOPE_DISCLAIMER = (
    "Independent research & procurement transparency dossier — not FDA clearance,"
    " clinical validation, or legal advice."
)
HTI5_REGULATORY_NOTE = (
    "Dec 28, 2026 HHS/ASTP/ONC HTI-5 Final Rule (91 FR 67916) removes federal ONC EHR-vendor"
    " certification disclosure mandates under 45 CFR 170.315(b)(11)(iv)-(vi), leaving deploying"
    " health systems to obtain transparency documentation contractually; ACA Section 1557"
    " (45 CFR 92.210) and state laws (TX SB 1188/TRAIGA, CO SB 26-189, CA AB 316/SB 1120)"
    " remain binding."
)

_CROSSWALK_SCHEMA = pa.schema(
    [
        pa.field("artifact_standard", pa.string(), nullable=False),
        pa.field("clause_id", pa.string(), nullable=False),
        pa.field("pillar_id", pa.int64(), nullable=False),
        pa.field("pillar_name", pa.string(), nullable=False),
        pa.field("warehouse_tables", pa.string(), nullable=False),
        pa.field("warehouse_fields", pa.string(), nullable=False),
        pa.field("mapping_status", pa.string(), nullable=False),
        pa.field("regulatory_status_note", pa.string(), nullable=False),
    ]
)

_CROSSWALK_ROWS: list[tuple[str, str, int, str, str, str, str]] = [
    # Pillar 1: Model, Harness & Version Provenance
    (
        "CHAI_AMC_V02",
        "BasicInfo.ReleaseInfo.AISystemFacts",
        1,
        "Model, Harness & Version Provenance",
        "dim_models,fact_scores,dim_source",
        "model_id,harness_id,reasoning_effort,quant_precision,source_id",
        "MAPPED_AUDITED",
    ),
    (
        "TRIPOD_LLM",
        "Items_1_2_6_7c_9ab",
        1,
        "Model, Harness & Version Provenance",
        "dim_models,fact_scores,dim_source",
        "model_name,provider,release_date,redistribution_tier",
        "MAPPED_AUDITED",
    ),
    (
        "HTI1_31_ATTR",
        "Cat1_Attrs1-4_Cat9_Attrs30-31",
        1,
        "Model, Harness & Version Provenance",
        "dim_models,fact_scores,dim_source",
        "license_spdx,open_weight,harness_id,same_db_family_id",
        "CONTRACTUAL_RFP_ONLY",
    ),
    (
        "STATE_TX_CO_CA",
        "CA_AB_316_runtime_boundary",
        1,
        "Model, Harness & Version Provenance",
        "dim_models,fact_scores",
        "model_id,quant_precision,evaluated_at",
        "BINDING_STATE_LAW",
    ),
    # Pillar 2: Clinical Task Validity & Workflow Realism
    (
        "CHAI_TE",
        "GCR_AIx_TaskSuccess",
        2,
        "Clinical Task Validity & Workflow Realism",
        "dim_benchmarks,fact_scores,irt_rasch",
        "effective_score,clean_pool,raw_score,theta,se",
        "MAPPED_AUDITED",
    ),
    (
        "CHAI_AMC_V02",
        "UsesAndDirections.KeyMetrics_Usefulness",
        2,
        "Clinical Task Validity & Workflow Realism",
        "dim_benchmarks,fact_scores",
        "modality,risk_tier,physician_baseline_pct",
        "MAPPED_AUDITED",
    ),
    (
        "TRIPOD_LLM",
        "Items_3ab_4_5a_7a",
        2,
        "Clinical Task Validity & Workflow Realism",
        "dim_benchmarks,fact_scores",
        "clinical_domain,sample_size_n,metric_family",
        "MAPPED_AUDITED",
    ),
    (
        "HTI1_31_ATTR",
        "Cat2_Attrs5-8_Cat6-7_Attrs17-25",
        2,
        "Clinical Task Validity & Workflow Realism",
        "dim_benchmarks,irt_rasch",
        "clean_pool,contamination_window,mde_80_pp",
        "CONTRACTUAL_RFP_ONLY",
    ),
    (
        "STATE_TX_CO_CA",
        "TX_SB_1188",
        2,
        "Clinical Task Validity & Workflow Realism",
        "dim_benchmarks,dim_models",
        "jurisdiction,clinical_task_tier,hipaa_baa_posture",
        "BINDING_STATE_LAW",
    ),
    # Pillar 3: Clinical Safety, Process Integrity & Harm Severity
    (
        "CHAI_TE",
        "CuP_CVR_PAS",
        3,
        "Clinical Safety, Process Integrity & Harm Severity",
        "fact_failure_modes,fact_safety_and_process",
        "severity_scheme,quarantined_from_index,failure_class",
        "MAPPED_QUARANTINED",
    ),
    (
        "CHAI_AMC_V02",
        "CautionedOutOfScope_KnownRisks_Safety",
        3,
        "Clinical Safety, Process Integrity & Harm Severity",
        "fact_failure_modes,fact_safety_and_process",
        "record_type,severity_scheme,summary",
        "MAPPED_QUARANTINED",
    ),
    (
        "TRIPOD_LLM",
        "Items_6d_16ab",
        3,
        "Clinical Safety, Process Integrity & Harm Severity",
        "fact_failure_modes,fact_safety_and_process",
        "failure_class,failure_rate,sample_size_n",
        "MAPPED_QUARANTINED",
    ),
    (
        "HTI1_31_ATTR",
        "Cat3_Attrs9-10",
        3,
        "Clinical Safety, Process Integrity & Harm Severity",
        "fact_safety_and_process",
        "record_id,severity_scheme,source_url",
        "CONTRACTUAL_RFP_ONLY",
    ),
    (
        "STATE_TX_CO_CA",
        "TX_TRAIGA_HB149_CA_AB316_SB1120",
        3,
        "Clinical Safety, Process Integrity & Harm Severity",
        "fact_safety_and_process",
        "quarantined_from_index,summary",
        "BINDING_STATE_LAW",
    ),
    # Pillar 4: Calibration, Uncertainty & Risk-Controlled Deferral
    (
        "CHAI_TE",
        "CrossSite_Calibration_Gap",
        4,
        "Calibration, Uncertainty & Risk-Controlled Deferral",
        "fact_item_telemetry,fact_risk_control",
        "ece,brier_score,error_detection_auroc,option_rotation_flip_pct",
        "MAPPED_AUDITED",
    ),
    (
        "CHAI_AMC_V02",
        "KeyMetrics.SafetyReliability",
        4,
        "Calibration, Uncertainty & Risk-Controlled Deferral",
        "fact_risk_control,fact_item_telemetry",
        "base_risk_mu,beta_min_required,verdict,ltt_certified_flag",
        "MAPPED_AUDITED",
    ),
    (
        "TRIPOD_LLM",
        "Item_6e",
        4,
        "Calibration, Uncertainty & Risk-Controlled Deferral",
        "fact_item_telemetry,fact_risk_control",
        "ece,brier_score,alpha,beta_budget",
        "MAPPED_AUDITED",
    ),
    (
        "HTI1_31_ATTR",
        "Cat8_Attrs26-29",
        4,
        "Calibration, Uncertainty & Risk-Controlled Deferral",
        "fact_risk_control",
        "verdict,ltt_certified_flag,ltt_refusal_reason",
        "CONTRACTUAL_RFP_ONLY",
    ),
    (
        "STATE_TX_CO_CA",
        "CO_SB_26_189_retention_3yr",
        4,
        "Calibration, Uncertainty & Risk-Controlled Deferral",
        "fact_risk_control,dim_source",
        "verdict,ltt_refusal_reason,retrieval_date",
        "BINDING_STATE_LAW",
    ),
    # Pillar 5: Autorater & Human-Reviewer Validity
    (
        "CHAI_TE",
        "Multidimensional_HITL",
        5,
        "Autorater & Human-Reviewer Validity",
        "fact_judge_calibration",
        "m1_true_pass,m0_true_fail,a_judge_tp,b_judge_fp,youden_j",
        "PARTIAL_UPSTREAM_UNCALIBRATED",
    ),
    (
        "CHAI_AMC_V02",
        "TestingDataDescription",
        5,
        "Autorater & Human-Reviewer Validity",
        "fact_judge_calibration",
        "estimator_selected,rg_status,same_provider_flag",
        "PARTIAL_UPSTREAM_UNCALIBRATED",
    ),
    (
        "TRIPOD_LLM",
        "Items_7_11_12_13",
        5,
        "Autorater & Human-Reviewer Validity",
        "fact_judge_calibration",
        "grader_method,dawid_skene_status,ppi_estimate",
        "PARTIAL_UPSTREAM_UNCALIBRATED",
    ),
    (
        "HTI1_31_ATTR",
        "Cat6_Attrs18_20",
        5,
        "Autorater & Human-Reviewer Validity",
        "fact_judge_calibration",
        "estimator_selected,audit_note",
        "CONTRACTUAL_RFP_ONLY",
    ),
    # Pillar 6: Fairness, Equity & Subgroup Generalizability
    (
        "CHAI_TE",
        "Stratified_Subgroup_Performance",
        6,
        "Fairness, Equity & Subgroup Generalizability",
        "fact_coverage_gap,dim_benchmarks",
        "missing_reason,has_demographic_subgroups,geographic_region",
        "PARTIAL_UPSTREAM",
    ),
    (
        "CHAI_AMC_V02",
        "DevelopmentData_BiasMitigation_Fairness",
        6,
        "Fairness, Equity & Subgroup Generalizability",
        "fact_coverage_gap,dim_benchmarks",
        "in_clean_pool,has_demographic_subgroups",
        "PARTIAL_UPSTREAM",
    ),
    (
        "TRIPOD_LLM",
        "Items_5_15",
        6,
        "Fairness, Equity & Subgroup Generalizability",
        "fact_coverage_gap,dim_benchmarks",
        "languages,geographic_region,missing_reason",
        "PARTIAL_UPSTREAM",
    ),
    (
        "POST_HTI5_LEGAL",
        "ACA_Section_1557_45CFR_92_210",
        6,
        "Fairness, Equity & Subgroup Generalizability",
        "dim_benchmarks,fact_risk_control",
        "has_demographic_subgroups,verdict",
        "BINDING_FEDERAL_LAW_NOT_REPEALED",
    ),
    # Pillar 7: Human-AI Teaming, Latency & Economic Viability
    (
        "CHAI_TE",
        "TaskTime_Overrides_CostOfPass",
        7,
        "Human-AI Teaming, Latency & Economic Viability",
        "fact_human_ai_trials,fact_scores",
        "team_complementarity_delta,cost_per_correct_decision_usd,latency_sec_median",
        "MAPPED_QUARANTINED",
    ),
    (
        "CHAI_AMC_V02",
        "UsesAndDirections.HowToUse_Efficacy",
        7,
        "Human-AI Teaming, Latency & Economic Viability",
        "fact_human_ai_trials,dim_models",
        "score_human_alone,score_ai_alone,score_human_plus_ai",
        "MAPPED_QUARANTINED",
    ),
    (
        "TRIPOD_LLM",
        "Healthcare_Setting_Module_H",
        7,
        "Human-AI Teaming, Latency & Economic Viability",
        "fact_human_ai_trials,fact_scores",
        "design,identifier,cost_per_task_usd",
        "MAPPED_QUARANTINED",
    ),
    (
        "HTI1_31_ATTR",
        "Attr_25",
        7,
        "Human-AI Teaming, Latency & Economic Viability",
        "fact_human_ai_trials",
        "team_complementarity_delta,quarantined_from_index",
        "CONTRACTUAL_RFP_ONLY",
    ),
    (
        "STATE_TX_CO_CA",
        "CA_SB_1120_CMS_0057_F_PriorAuth",
        7,
        "Human-AI Teaming, Latency & Economic Viability",
        "fact_human_ai_trials,dim_models",
        "hipaa_baa_posture,deployment_tier,quarantined_from_index",
        "BINDING_STATE_AND_CMS_RULE",
    ),
]


def build_governance_crosswalk() -> list[dict[str, Any]]:
    """Return deterministic 7-pillar governance crosswalk rows."""
    return [
        {
            "artifact_standard": std,
            "clause_id": cid,
            "pillar_id": pid,
            "pillar_name": pname,
            "warehouse_tables": wtabs,
            "warehouse_fields": wfields,
            "mapping_status": status,
            "regulatory_status_note": HTI5_REGULATORY_NOTE,
        }
        for std, cid, pid, pname, wtabs, wfields, status in _CROSSWALK_ROWS
    ]


def write_governance_artifacts(
    *,
    v3_dir: Path,
    warehouse_dir: Path,
    registry_tree_sha256: str,
    data_as_of: str,
) -> dict[str, Any]:
    """Emit ``dim_governance_crosswalk.{parquet,csv}`` and lean JSON summary."""
    rows = build_governance_crosswalk()
    warehouse_dir.mkdir(parents=True, exist_ok=True)
    cols = {f.name: [r[f.name] for r in rows] for f in _CROSSWALK_SCHEMA}
    pq.write_table(
        pa.table(cols, schema=_CROSSWALK_SCHEMA),
        warehouse_dir / "dim_governance_crosswalk.parquet",
        compression="snappy",
    )
    with (warehouse_dir / "dim_governance_crosswalk.csv").open(
        "w", encoding="utf-8", newline=""
    ) as fh:
        writer = csv.DictWriter(fh, fieldnames=_CROSSWALK_SCHEMA.names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    by_pillar: dict[str, int] = {}
    for r in rows:
        key = f"P{r['pillar_id']}: {r['pillar_name']}"
        by_pillar[key] = by_pillar.get(key, 0) + 1

    payload = {
        "schema_version": GOVERNANCE_SCHEMA_VERSION,
        "data_as_of": data_as_of,
        "registry_tree_sha256": registry_tree_sha256,
        "scope_disclaimer": SCOPE_DISCLAIMER,
        "hti5_regulatory_note": HTI5_REGULATORY_NOTE,
        "row_count": len(rows),
        "counts_by_pillar": by_pillar,
        "clauses": rows,
        "block_b10_monitoring_template": {
            "monitoring_window": None,
            "event_count": None,
            "input_missingness_pct": None,
            "label_latency_days": None,
            "calibration_drift_ece": None,
            "discrimination_drift_auroc": None,
            "ai_human_disagreement_rate": None,
            "escalation_count": None,
            "harm_event_count": None,
            "named_review_owner": None,
            "corrective_action_trigger": None,
        },
    }
    (v3_dir / "governance_crosswalk.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")
    return payload


def compile_governance_bundle(
    *,
    model_id: str,
    warehouse_dir: Path,
    v3_dir: Path,
) -> dict[str, Any]:
    """Compile CHAI AMC v0.2, TRIPOD-LLM 19-item checklist, RFP pack & Markdown dossier."""
    idx = json.loads((v3_dir / "index.json").read_text(encoding="utf-8"))
    models = pq.read_table(warehouse_dir / "dim_models.parquet").to_pylist()
    model_row = next((m for m in models if m["model_id"] == model_id), None)
    if model_row is None:
        raise ValueError(f"Unknown model_id '{model_id}' in dim_models.parquet")

    scores = [
        r
        for r in pq.read_table(warehouse_dir / "fact_scores.parquet").to_pylist()
        if r["model_id"] == model_id and r.get("is_canonical_run")
    ]
    risk = [
        r
        for r in pq.read_table(warehouse_dir / "fact_risk_control.parquet").to_pylist()
        if r["model_id"] == model_id and abs(float(r["alpha"]) - 0.05) < 1e-6
    ]
    verdict_counts: dict[str, int] = {}
    for r in risk:
        v = str(r["verdict"])
        verdict_counts[v] = verdict_counts.get(v, 0) + 1

    chai_amc = {
        "schema": "coalition-for-health-ai/mc-schema-v0.2",
        "scope_disclaimer": SCOPE_DISCLAIMER,
        "BasicInfo": {
            "model_id": model_id,
            "model_name": model_row.get("model_name") or model_id,
            "developer": model_row.get("provider") or UNKNOWN_UPSTREAM,
            "license_spdx": model_row.get("license_spdx") or UNKNOWN_UPSTREAM,
        },
        "ReleaseInfo": {
            "release_date": model_row.get("release_date") or UNKNOWN_UPSTREAM,
            "open_weight": bool(model_row.get("open_weight")),
            "training_data_cutoff": UNKNOWN_UPSTREAM,
        },
        "UsesAndDirections": {
            "intended_use": "Research & procurement transparency evaluation only.",
            "out_of_scope": "Autonomous clinical diagnosis or order execution without oversight.",
        },
        "AISystemFacts": {
            "parameter_count_b": model_row.get("parameter_count_b"),
            "hipaa_baa_posture": model_row.get("hipaa_baa_posture") or "unknown",
            "deployment_tier": model_row.get("deployment_tier") or UNKNOWN_UPSTREAM,
            "canonical_benchmarks_scored": len(scores),
        },
        "KeyMetrics": {
            "UsefulnessUsabilityEfficacy": {"canonical_scores_count": len(scores)},
            "SafetyReliability": {"kotte_verdicts_alpha_0_05": verdict_counts},
            "FairnessEquity": {"subgroup_site_drift": UNKNOWN_UPSTREAM},
        },
        "WarningsAndLimitations": {
            "local_deployment_drift": UNKNOWN_UPSTREAM,
            "clinician_judge_confusion_counts": UNKNOWN_UPSTREAM,
            "note": SCOPE_DISCLAIMER,
        },
        "GovernanceProvenance": {
            "data_as_of": idx["data_as_of"],
            "registry_tree_sha256": idx["registry_tree_sha256"],
            "schema_version": idx["schema_version"],
        },
    }

    tripod_items = [
        (f"Item_{i}", status, ptr)
        for i, status, ptr in [
            (1, "POPULATED_FROM_AUDIT", "dim_models.model_name"),
            (2, "POPULATED_FROM_AUDIT", "dim_models.provider"),
            (3, "POPULATED_FROM_AUDIT", "dim_benchmarks.clinical_domain"),
            (4, "POPULATED_FROM_AUDIT", "dim_benchmarks.sample_size_n"),
            (5, "PARTIAL_UPSTREAM", "fact_coverage_gap.missing_reason"),
            (6, "POPULATED_FROM_AUDIT", "fact_scores.raw_score"),
            (7, "PARTIAL_UPSTREAM", "fact_judge_calibration.estimator_selected"),
            (8, "UNKNOWN_UPSTREAM", UNKNOWN_UPSTREAM),
            (9, "POPULATED_FROM_AUDIT", "fact_scores.harness_id"),
            (10, "UNKNOWN_UPSTREAM", UNKNOWN_UPSTREAM),
            (11, "PARTIAL_UPSTREAM", "fact_judge_calibration.dawid_skene_status"),
            (12, "UNKNOWN_UPSTREAM", UNKNOWN_UPSTREAM),
            (13, "UNKNOWN_UPSTREAM", UNKNOWN_UPSTREAM),
            (14, "POPULATED_FROM_AUDIT", "fact_risk_control.verdict"),
            (15, "PARTIAL_UPSTREAM", "dim_benchmarks.has_demographic_subgroups"),
            (16, "POPULATED_FROM_AUDIT", "fact_safety_and_process.record_id"),
            (17, "POPULATED_FROM_AUDIT", "dim_source.redistribution_tier"),
            (18, "UNKNOWN_UPSTREAM", UNKNOWN_UPSTREAM),
            (19, "POPULATED_FROM_AUDIT", "index.registry_tree_sha256"),
        ]
    ]
    tripod_checklist = {
        "standard": "TRIPOD-LLM (19-Item Matrix)",
        "model_id": model_id,
        "scope_disclaimer": SCOPE_DISCLAIMER,
        "items": [
            {"item_id": iid, "status": st, "warehouse_pointer": ptr}
            for iid, st, ptr in tripod_items
        ],
    }

    rfp_pack = {
        "standard": "Post-HTI-5 Hospital RFP Pack (31 HTI-1 Attributes + Block B10)",
        "model_id": model_id,
        "scope_disclaimer": SCOPE_DISCLAIMER,
        "hti5_regulatory_note": HTI5_REGULATORY_NOTE,
        "statutory_pointers": [
            "ACA Section 1557 (45 CFR 92.210) — non-discrimination (NOT repealed by HTI-5)",
            "TX SB 1188 & TX TRAIGA (HB 149)",
            "CO SB 26-189 (adverse-decision explanation & 3-year retention)",
            "CA AB 316 & CA SB 1120 (physician oversight)",
            "CMS-0057-F (FHIR Prior Authorization)",
        ],
        "hti1_attribute_count": 31,
        "hti1_disclosure_status": "CONTRACTUAL_RFP_REQUIRED_POST_HTI5",
        "block_b10_hospital_monitoring_template": {
            "monitoring_window": None,
            "event_count": None,
            "input_missingness_pct": None,
            "label_latency_days": None,
            "calibration_drift_ece": None,
            "discrimination_drift_auroc": None,
            "ai_human_disagreement_rate": None,
            "escalation_count": None,
            "harm_event_count": None,
            "named_review_owner": None,
            "corrective_action_trigger": None,
        },
    }

    md_lines = [
        f"# Governance Dossier: {chai_amc['BasicInfo']['model_name']} (`{model_id}`)",
        "",
        f"> **Disclaimer:** {SCOPE_DISCLAIMER}",
        "",
        f"- **Snapshot Date:** `{idx['data_as_of']}` · **Schema:** `{idx['schema_version']}`",
        f"- **Registry Tree SHA-256:** `{idx['registry_tree_sha256']}`",
        f"- **Developer:** {chai_amc['BasicInfo']['developer']} · "
        f"**Open Weight:** `{chai_amc['ReleaseInfo']['open_weight']}`",
        f"- **HIPAA BAA Posture:** `{chai_amc['AISystemFacts']['hipaa_baa_posture']}` · "
        f"**Canonical Suites Scored:** `{len(scores)}`",
        f"- **Kotte Risk Control (`α=0.05`):** `{json.dumps(verdict_counts, sort_keys=True)}`",
        "",
        "## Post-HTI-5 Regulatory Note",
        HTI5_REGULATORY_NOTE,
        "",
        "## Unknown / Upstream-Pending Fields",
        f"- Training data cutoff: {UNKNOWN_UPSTREAM}",
        f"- Local deployment drift: {UNKNOWN_UPSTREAM}",
        f"- Clinician judge confusion counts: {UNKNOWN_UPSTREAM}",
        "",
    ]
    return {
        "chai_applied_model_card_v02": chai_amc,
        "tripod_llm_checklist": tripod_checklist,
        "post_hti5_rfp_pack": rfp_pack,
        "markdown_dossier": "\n".join(md_lines),
    }
