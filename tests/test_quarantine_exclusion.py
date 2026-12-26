"""End-to-end zero-leakage regression tests for Stage 3 quarantine exclusion."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pyarrow.parquet as pq

from engine.cli import _cmd_validate
from engine.schemas import load_registry
from engine.scoring.v1 import (
    BenchmarkView,
    ModelView,
    RegistryView,
    Scenario,
    ScoreView,
    select_scores,
)
from engine.scoring.v2 import (
    BenchmarkV2View,
    ModelV2View,
    RegistryV2View,
    ScoreV2View,
    _select_v2_scores,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PUB = REPO_ROOT / "web" / "public"
V1_DIR = PUB / "api" / "v1"
V2_DIR = PUB / "api" / "v2"
V3_DIR = PUB / "api" / "v3"
WH_DIR = V3_DIR / "warehouse"
COMPILED_PATH = REPO_ROOT / "web" / "src" / "data" / "compiled.json"

QUARANTINED_SCORES = [
    ("gpt-6-2-astra", "healthbench-professional", 67.1),
    ("inkling-2-small", "healthbench-professional", 57.7),
    ("gemini-4-neon", "healthbench", 63.3),
]
QUARANTINED_DISCREPANCY_IDS = {
    "healthbench-professional__claude-opus-5-5",
    "healthbench__o3",
    "medhelm__deepseek-r1",
    "medmcqa__deepseek-r1",
    "medqa-usmle__deepseek-r1",
    "medqa-usmle__medgemma-27b",
}
QUARANTINED_CLAIM_IDS = {
    "healthbench-professional__claude-fable-5-1",
    "healthbench-professional__claude-opus-5-5",
    "healthbench-professional__gemini-4-neon",
    "healthbench-professional__gpt-6-2-astra",
    "healthbench-professional__gpt-6-luna",
    "medhelm__deepseek-r1",
    "medqa-usmle__deepseek-r1",
    "medqa-usmle__medgemma-27b",
}


def _has_quarantined_score(rows: list[dict[str, object]], score_key: str = "raw_score") -> bool:
    for r in rows:
        mid = str(r.get("model_id") or "")
        slug = str(r.get("benchmark_slug") or "")
        raw_val = r.get(score_key)
        if raw_val in (None, ""):
            continue
        val = float(raw_val)
        for q_mid, q_slug, q_val in QUARANTINED_SCORES:
            if mid == q_mid and slug == q_slug and abs(val - q_val) < 1e-6:
                return True
    return False


def test_quarantine_zero_leakage_across_all_outputs() -> None:
    """Every quarantined score, discrepancy, and claim must be absent from all outputs."""
    rc = _cmd_validate(REPO_ROOT / "registry", strict=True, require_v2=True, require_v3=True)
    assert rc == 0

    # 1. Warehouse Parquet tables
    for tname in ("fact_scores", "fact_scores_open", "fact_scores_index"):
        rows = pq.read_table(WH_DIR / f"{tname}.parquet").to_pylist()
        assert not _has_quarantined_score(rows), f"Leak in {tname}.parquet"

    f_claims_pq = pq.read_table(WH_DIR / "fact_claims_vs_replications.parquet").to_pylist()
    assert len(f_claims_pq) == 0

    # 2. Warehouse CSV + v2 CSV exports
    for csv_path, skey in (
        (WH_DIR / "fact_scores.csv", "raw_score"),
        (WH_DIR / "fact_scores_open.csv", "raw_score"),
        (WH_DIR / "fact_scores_index.csv", "raw_score"),
        (V2_DIR / "exports" / "medbench-audit-v2-scores.csv", "raw_score"),
        (V2_DIR / "exports" / "medbench-audit-v2-analytical.csv", "raw_score"),
    ):
        with csv_path.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        assert not _has_quarantined_score(rows, skey), f"Leak in {csv_path.name}"

    with (WH_DIR / "fact_claims_vs_replications.csv").open(encoding="utf-8") as fh:
        assert list(csv.DictReader(fh)) == []

    # 3. API v1, v2, v3 JSON outputs & compiled.json (excluding disputes ledger)
    v1_scores = json.loads((V1_DIR / "scores.json").read_text(encoding="utf-8"))
    v2_scores = json.loads((V2_DIR / "scores.json").read_text(encoding="utf-8"))
    assert not _has_quarantined_score(v1_scores, "score")
    assert not _has_quarantined_score(v2_scores, "raw_score")

    v1_ti = json.loads((V1_DIR / "true_index.json").read_text(encoding="utf-8"))
    iu1 = v1_ti["scenarios"]["es1-ec1-io0-iu1-ow-off"]["models"]
    iu0 = v1_ti["scenarios"]["es1-ec1-io0-iu0-ow-off"]["models"]
    assert iu1 == iu0, "Quarantined records must be excluded identically from iu1 and iu0"

    v2_ti = json.loads((V2_DIR / "true_index.json").read_text(encoding="utf-8"))
    v2_by_id = {m["model_id"]: m for m in v2_ti["ranked_models"]}
    assert "healthbench-professional" not in v2_by_id["inkling-2-small"]["clean_benchmarks"]
    assert "healthbench" not in v2_by_id["gemini-4-neon"]["clean_benchmarks"]

    # Confirm quarantined score URL arXiv:2604.27470 is absent from dim_source
    dim_src = pq.read_table(WH_DIR / "dim_source.parquet").to_pylist()
    assert not any("2604.27470" in str(r.get("source_url") or "") for r in dim_src)

    # Discrepancies & claims JSONs
    v2_discs = json.loads((V2_DIR / "discrepancies.json").read_text(encoding="utf-8"))
    assert v2_discs == []
    for did in QUARANTINED_DISCREPANCY_IDS:
        assert did not in {d["id"] for d in v2_discs}

    v3_claims = json.loads((V3_DIR / "claims_vs_replications.json").read_text(encoding="utf-8"))
    assert v3_claims["count"] == 0
    assert v3_claims["severe_divergence_count"] == 0
    assert v3_claims["records"] == []

    # compiled.json: route-sharded (no raw scores); disputes ledger is the ONLY audit home
    compiled = json.loads(COMPILED_PATH.read_text(encoding="utf-8"))
    assert "scores" not in compiled
    assert compiled["discrepancies"] == []
    for b in compiled["benchmarks"]:
        assert b["computed"]["max_harness_discrepancy_pp"] is None
    v1_benches_json = (V1_DIR / "benchmarks.json").read_text(encoding="utf-8")
    v2_benches_json = (V2_DIR / "benchmarks.json").read_text(encoding="utf-8")
    for did in QUARANTINED_DISCREPANCY_IDS:
        assert did not in v1_benches_json
        assert did not in v2_benches_json
    claims_json = json.dumps(v3_claims)
    for cid in QUARANTINED_CLAIM_IDS:
        assert cid not in claims_json

    # Verification counters truthful & data_status verified
    ver = compiled["meta"]["verification"]
    assert ver["quarantined_count"] == 17
    assert ver["scores_quarantined"] == 3
    assert ver["discrepancies_quarantined"] == 6
    assert ver["claims_quarantined"] == 8
    assert ver["unverified_count"] == 0
    assert compiled["meta"]["data_status"] == "verified"

    # Disputes ledger holds all 6 audit records with transparent AI-assisted self-audit wording
    disputes_v2 = json.loads((V2_DIR / "disputes.json").read_text(encoding="utf-8"))
    assert len(compiled["disputes"]) == len(disputes_v2) == 6
    d_ids = {d["dispute_id"] for d in disputes_v2}
    assert "disp-2026-001-gpt-6-2-astra-hbpro" in d_ids
    assert "disp-2026-004-claude-opus-5-5-hbpro-records" in d_ids
    assert "disp-2026-005-claims-audit-2026-12" in d_ids
    assert "disp-2026-006-discrepancies-audit-2026-12" in d_ids
    assert all("AI-Assisted Self-Audit" in d["raised_by"] for d in disputes_v2)

    # Clean Core, IRT, Kotte artifacts exist and match active 661-score dataset
    cc = json.loads((V3_DIR / "clean_core.json").read_text(encoding="utf-8"))
    irt = json.loads((V3_DIR / "irt_rasch.json").read_text(encoding="utf-8"))
    sp3 = json.loads((V3_DIR / "sprint3_telemetry.json").read_text(encoding="utf-8"))
    assert cc["frontier_clean_core"]["observed_pairs"] == 417
    assert irt["irt_1pl_map"]["spearman_vs_bt_v2"] is not None
    assert sp3["kotte_verdicts"]["alpha_0.05"]["PROVABLY_IMPOSSIBLE"] == 232

    # Direct v1/v2 scoring selector checks with quarantined records
    reg = load_registry(REPO_ROOT / "registry")
    assert sum(1 for _, r in reg.scores if r.verification_status == "quarantined") == 3
    b_v1 = BenchmarkView(
        slug="b1",
        tier="S",
        privacy=8.0,
        health_status="ACTIVE",
        contaminated=False,
        verification_status="verified",
    )
    m_v1 = ModelView(id="m1", name="M1", open_weight=False, min_vram_gb=None)
    s_q1 = ScoreView(
        model_id="m1",
        benchmark_slug="b1",
        score=99.0,
        run_type="independent",
        date="2026-12-01",
        n_runs=1,
        verification_status="quarantined",
    )
    sel1, _ = select_scores(
        RegistryView(benchmarks={"b1": b_v1}, models={"m1": m_v1}, scores=[s_q1]),
        Scenario(include_unverified=True),
    )
    assert sel1 == {}

    b_v2 = BenchmarkV2View(
        slug="b1",
        tier="S",
        privacy=8.0,
        health_status="ACTIVE",
        contaminated=False,
        verification_status="verified",
    )
    m_v2 = ModelV2View(id="m1", name="M1", open_weight=False, min_vram_gb=None)
    s_q2 = ScoreV2View(
        model_id="m1",
        benchmark_slug="b1",
        raw_score=99.0,
        run_type="independent",
        verification_source="independent_replication",
        evaluated_at="2026-12-01",
        n_runs=1,
        verification_status="quarantined",
    )
    sel2 = _select_v2_scores(
        RegistryV2View(benchmarks={"b1": b_v2}, models={"m1": m_v2}, scores=[s_q2]),
        {"b1"},
        independent_only=False,
    )
    assert sel2 == {}
