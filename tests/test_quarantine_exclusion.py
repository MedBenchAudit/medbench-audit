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

    # 1. Warehouse Parquet tables: old wrong scores absent, repointed verified scores present
    for tname in ("fact_scores", "fact_scores_open", "fact_scores_index"):
        rows = pq.read_table(WH_DIR / f"{tname}.parquet").to_pylist()
        assert not _has_quarantined_score(rows), f"Stale mis-cited score in {tname}.parquet"

    fs_rows = pq.read_table(WH_DIR / "fact_scores.parquet").to_pylist()
    assert len(fs_rows) == 684
    ds_by_id = {r["source_id"]: r for r in pq.read_table(WH_DIR / "dim_source.parquet").to_pylist()}
    for mid, slug, raw_expected, adj_expected, url_expected in (
        (
            "gpt-6-2-astra",
            "healthbench-professional",
            67.08,
            67.08,
            "https://fireworks.ai/specialized-intelligence-index/benchmarks/healthcare/healthbench-professional",
        ),
        (
            "inkling-2-small",
            "healthbench-professional",
            57.67,
            57.67,
            "https://fireworks.ai/specialized-intelligence-index/benchmarks/healthcare/healthbench-professional",
        ),
        (
            "gemini-4-neon",
            "healthbench",
            63.3,
            52.98,
            "https://artificialanalysis.ai/evaluations/healthbench",
        ),
    ):
        matches = [
            r
            for r in fs_rows
            if r["model_id"] == mid
            and r["benchmark_slug"] == slug
            and abs(float(r["raw_score"]) - raw_expected) < 1e-6
        ]
        assert len(matches) == 1, f"Repointed row missing/ambiguous: {mid} / {slug}"
        assert abs(float(matches[0]["length_adjusted_score"]) - adj_expected) < 1e-6
        assert ds_by_id[matches[0]["source_id"]]["source_url"] == url_expected

    f_claims_pq = pq.read_table(WH_DIR / "fact_claims_vs_replications.parquet").to_pylist()
    assert [
        (r["model_id"], r["benchmark_slug"]) for r in f_claims_pq
    ] == [("gpt-6-3-astra", "healthbench-professional")]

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
        f_claims_csv = list(csv.DictReader(fh))
        assert [
            (r["model_id"], r["benchmark_slug"]) for r in f_claims_csv
        ] == [("gpt-6-3-astra", "healthbench-professional")]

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
    assert "healthbench-professional" in v2_by_id["inkling-2-small"]["clean_benchmarks"]
    assert "healthbench" in v2_by_id["gemini-4-neon"]["clean_benchmarks"]

    # Confirm Gemini 4 Neon release_date is updated to 2026-11-18
    v2_models = json.loads((V2_DIR / "models.json").read_text(encoding="utf-8"))
    neon = next(m for m in v2_models if m["id"] == "gemini-4-neon")
    assert neon["release_date"] == "2026-11-18"

    # Confirm quarantined score URL arXiv:2604.27470 is absent from dim_source
    dim_src = pq.read_table(WH_DIR / "dim_source.parquet").to_pylist()
    assert not any("2604.27470" in str(r.get("source_url") or "") for r in dim_src)

    # Discrepancies & claims JSONs
    v2_discs = json.loads((V2_DIR / "discrepancies.json").read_text(encoding="utf-8"))
    assert v2_discs == []
    for did in QUARANTINED_DISCREPANCY_IDS:
        assert did not in {d["id"] for d in v2_discs}

    v3_claims = json.loads((V3_DIR / "claims_vs_replications.json").read_text(encoding="utf-8"))
    assert v3_claims["count"] == 1
    assert v3_claims["severe_divergence_count"] == 0
    assert [
        (r["model_id"], r["benchmark_slug"]) for r in v3_claims["records"]
    ] == [("gpt-6-3-astra", "healthbench-professional")]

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

    # Verification counters truthful & data_status verified (0 scores, 6 discs, 8 claims)
    ver = compiled["meta"]["verification"]
    assert ver["quarantined_count"] == 14
    assert ver["scores_quarantined"] == 0
    assert ver["discrepancies_quarantined"] == 6
    assert ver["claims_quarantined"] == 8
    assert ver["unverified_count"] == 0
    assert compiled["meta"]["data_status"] == "verified"

    # Disputes ledger holds all 9 audit records; 001-009 closed as accepted_updated
    disputes_v2 = json.loads((V2_DIR / "disputes.json").read_text(encoding="utf-8"))
    assert len(compiled["disputes"]) == len(disputes_v2) == 9
    d_by_id = {d["dispute_id"]: d for d in disputes_v2}
    for closed_id in (
        "disp-2026-001-gpt-6-2-astra-hbpro",
        "disp-2026-002-inkling-2-small-hbpro",
        "disp-2026-003-gemini-4-neon-healthbench",
        "disp-2026-004-claude-opus-5-5-hbpro-records",
        "disp-2026-005-claims-audit-2026-12",
        "disp-2026-006-discrepancies-audit-2026-12",
        "disp-2026-009-gpt-5-healthbench-citation",
    ):
        assert closed_id in d_by_id
        assert d_by_id[closed_id]["verdict"] == "accepted_updated"
    assert all("AI-Assisted Self-Audit" in d["raised_by"] for d in disputes_v2)

    # Clean Core, IRT, Kotte artifacts exist and match active 664-score dataset
    cc = json.loads((V3_DIR / "clean_core.json").read_text(encoding="utf-8"))
    irt = json.loads((V3_DIR / "irt_rasch.json").read_text(encoding="utf-8"))
    sp3 = json.loads((V3_DIR / "sprint3_telemetry.json").read_text(encoding="utf-8"))
    assert cc["frontier_clean_core"]["observed_pairs"] == 419
    assert irt["irt_1pl_map"]["spearman_vs_bt_v2"] is not None
    assert sp3["kotte_verdicts"]["alpha_0.05"]["PROVABLY_IMPOSSIBLE"] == 237

    # Direct v1/v2 scoring selector checks with synthetic quarantined score records
    reg = load_registry(REPO_ROOT / "registry")
    assert sum(1 for _, r in reg.scores if r.verification_status == "quarantined") == 0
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

    # Synthetic quarantined score exclusion check in engine.sprint1 helpers
    from types import SimpleNamespace

    from engine.sprint1 import build_dim_source_and_score_map, compute_objective_rubric_ablation

    first_mid, first_rec = reg.scores[0]
    q_rec = first_rec.model_copy(
        update={
            "verification_status": "quarantined",
            "source_url": "https://example.invalid/quarantined-score",
        }
    )
    reg_syn = SimpleNamespace(
        **{
            **vars(reg),
            "scores": [*reg.scores, (first_mid, q_rec)],
        }
    )
    syn_sources, syn_map = build_dim_source_and_score_map(reg_syn)  # type: ignore[arg-type]
    assert not any("quarantined-score" in str(s.get("source_url") or "") for s in syn_sources)
    assert (first_mid, q_rec.benchmark_slug, str(q_rec.source_url)) not in syn_map
    ab_real = compute_objective_rubric_ablation(reg, compiled)
    ab_syn = compute_objective_rubric_ablation(reg_syn, compiled)  # type: ignore[arg-type]
    assert ab_syn == ab_real
