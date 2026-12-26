"""Frozen /api/v1/ contract tests and /api/v2/ Schema, Parquet, CSV & lockfile verification."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pyarrow.parquet as pq

from engine.exports import build_compiled, write_outputs
from engine.schemas import load_registry
from engine.schemas_v2 import BenchmarkV2, DisputeRecord, ModelV2, ScoreRecordV2

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = REPO_ROOT / "registry"


def test_frozen_v1_api_contracts(tmp_path: Path) -> None:
    reg = load_registry(REGISTRY_DIR)
    compiled, scenarios_bundle = build_compiled(reg)
    write_outputs(compiled, scenarios_bundle, tmp_path, registry=reg, registry_dir=REGISTRY_DIR)

    v1 = tmp_path / "public" / "api" / "v1"
    for fname in (
        "index.json",
        "benchmarks.json",
        "models.json",
        "scores.json",
        "stats.json",
        "true_index.json",
        "true_index_scenarios.json",
    ):
        assert (v1 / fname).exists(), f"Missing frozen v1 artifact: {fname}"

    idx = json.loads((v1 / "index.json").read_text(encoding="utf-8"))
    assert idx["meta"]["counts"]["benchmarks"] == 41
    assert idx["meta"]["counts"]["models"] == 112
    assert idx["meta"]["counts"]["score_records"] == 661
    assert {"benchmarks", "models", "scores", "stats", "true_index", "true_index_scenarios"} <= set(
        idx["endpoints"].keys()
    )

    models_v1 = json.loads((v1 / "models.json").read_text(encoding="utf-8"))
    assert len(models_v1) == 112
    for m in models_v1:
        assert {"id", "name", "developer", "open_weight", "params_b", "min_vram_gb"} <= set(
            m.keys()
        )

    scores_v1 = json.loads((v1 / "scores.json").read_text(encoding="utf-8"))
    assert len(scores_v1) == 661
    for s in scores_v1:
        assert {"model_id", "benchmark_slug", "score", "date", "run_type", "harness"} <= set(
            s.keys()
        )
        assert isinstance(s["score"], (int, float))
        assert isinstance(s["date"], str)

    ti = json.loads((v1 / "true_index.json").read_text(encoding="utf-8"))
    assert "default_key" in ti and "scenarios" in ti
    assert len(ti["scenarios"]) == 80
    default_sc = ti["scenarios"][ti["default_key"]]
    assert default_sc["graph_connected"] is True
    assert len(default_sc["clean_pool"]) >= 9


def test_v2_api_schemas_parquet_csv_and_deterministic_lockfile(tmp_path: Path) -> None:
    reg = load_registry(REGISTRY_DIR)
    compiled, scenarios_bundle = build_compiled(reg)
    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    write_outputs(compiled, scenarios_bundle, out1, registry=reg, registry_dir=REGISTRY_DIR)
    write_outputs(compiled, scenarios_bundle, out2, registry=reg, registry_dir=REGISTRY_DIR)

    v2 = out1 / "public" / "api" / "v2"
    idx = json.loads((v2 / "index.json").read_text(encoding="utf-8"))
    assert idx["schema_version"] == 2
    assert idx["counts"]["benchmarks"] == 41
    assert idx["counts"]["score_records"] == 661

    # Validate v2 endpoints strictly against schema_version 2 Pydantic models
    benchmarks_v2 = json.loads((v2 / "benchmarks.json").read_text(encoding="utf-8"))
    assert len(benchmarks_v2) == 41
    for b in benchmarks_v2:
        stripped = {k: v for k, v in b.items() if k not in ("computed", "bibtex")}
        BenchmarkV2.model_validate(stripped)

    models_v2 = json.loads((v2 / "models.json").read_text(encoding="utf-8"))
    assert len(models_v2) == 112
    for m in models_v2:
        ModelV2.model_validate(m)

    scores_v2 = json.loads((v2 / "scores.json").read_text(encoding="utf-8"))
    assert len(scores_v2) == 661
    for s in scores_v2:
        stripped = {k: v for k, v in s.items() if k != "model_id"}
        ScoreRecordV2.model_validate(stripped)

    disputes_v2 = json.loads((v2 / "disputes.json").read_text(encoding="utf-8"))
    for d in disputes_v2:
        DisputeRecord.model_validate(d)

    # JSON Schemas generated cleanly
    for name in (
        "benchmark.schema.json",
        "model.schema.json",
        "score-file.schema.json",
        "dispute.schema.json",
    ):
        schema_doc = json.loads((v2 / "schema" / name).read_text(encoding="utf-8"))
        assert "properties" in schema_doc and "title" in schema_doc

    # Bulk CSV & Parquet round-trip checks
    with (v2 / "exports" / "medbench-audit-v2-benchmarks.csv").open(encoding="utf-8") as fh:
        b_rows = list(csv.DictReader(fh))
    assert len(b_rows) == 41
    assert all(r["construct_modality"] and r["construct_risk_tier"] for r in b_rows)
    assert {
        "rubric_type",
        "grader_method",
        "physician_baseline_pct",
        "chai_assurance_pillars",
    } <= set(b_rows[0].keys())

    with (v2 / "exports" / "medbench-audit-v2-scores.csv").open(encoding="utf-8") as fh:
        s_rows = list(csv.DictReader(fh))
    assert len(s_rows) == 661

    pq_table = pq.read_table(v2 / "exports" / "medbench-audit-v2-scores.parquet")
    assert pq_table.num_rows == 661
    assert "raw_score" in pq_table.column_names
    assert "verification_source" in pq_table.column_names
    assert {"evaluator_org", "latency_sec_median", "cost_per_task_usd"} <= set(
        pq_table.column_names
    )

    # Lockfile determinism across consecutive runs
    lock1_bytes = (out1 / "public" / "api" / "v2" / "audit-snapshot.lock.json").read_bytes()
    lock2_bytes = (out2 / "public" / "api" / "v2" / "audit-snapshot.lock.json").read_bytes()
    assert lock1_bytes == lock2_bytes

    lock = json.loads(lock1_bytes.decode("utf-8"))
    assert lock["schema_version"] == 2
    assert len(lock["registry_tree_sha256"]) == 64
    # benchmarks + models + scores + discrepancies + disputes + claims_vs_replications
    assert len(lock["files"]) == 41 + 112 + 109 + 6 + 6 + 8

    # Clinical True Index v2, v1_vs_v2_diff & Stability exports registered and deterministic
    assert {"true_index", "v1_vs_v2_diff", "stability", "data_dictionary"} <= set(
        idx["endpoints"].keys()
    )
    assert {
        "analytical_csv",
        "analytical_parquet",
        "matrix_csv",
        "matrix_parquet",
    } <= set(idx["exports"].keys())

    # Pre-joined analytical CSV & Parquet checks
    with (v2 / "exports" / "medbench-audit-v2-analytical.csv").open(encoding="utf-8") as fh:
        an_rows = list(csv.DictReader(fh))
    assert len(an_rows) == 661
    assert len(an_rows[0]) == 27
    an_pq = pq.read_table(v2 / "exports" / "medbench-audit-v2-analytical.parquet")
    assert an_pq.num_rows == 661
    assert len(an_pq.column_names) == 27
    assert {
        "model_id",
        "open_weight",
        "hipaa_baa_posture",
        "benchmark_slug",
        "clean_pool",
        "physician_baseline_pct",
        "raw_score",
        "evaluator_org",
    } <= set(an_pq.column_names)

    # Wide-pivot matrix CSV & Parquet checks
    with (v2 / "exports" / "medbench-audit-v2-matrix.csv").open(encoding="utf-8") as fh:
        mat_rows = list(csv.DictReader(fh))
    assert len(mat_rows) == 112
    assert len(mat_rows[0]) == 3 + 41
    mat_pq = pq.read_table(v2 / "exports" / "medbench-audit-v2-matrix.parquet")
    assert mat_pq.num_rows == 112
    assert len(mat_pq.column_names) == 3 + 41

    # Machine-readable data dictionary matches exported column names
    data_dict = json.loads((v2 / "data-dictionary.json").read_text(encoding="utf-8"))
    assert data_dict["schema_version"] == 2
    assert set(data_dict["datasets"].keys()) == {"analytical", "matrix", "benchmarks", "scores"}
    assert [c["name"] for c in data_dict["datasets"]["analytical"]] == an_pq.column_names
    assert [c["name"] for c in data_dict["datasets"]["matrix"]] == mat_pq.column_names
    for ds_cols in data_dict["datasets"].values():
        for col in ds_cols:
            assert {"name", "type", "unit", "nullable", "description"} <= set(col.keys())

    for fname in ("true_index.json", "v1_vs_v2_diff.json", "stability.json"):
        b1 = (out1 / "public" / "api" / "v2" / fname).read_bytes()
        b2 = (out2 / "public" / "api" / "v2" / fname).read_bytes()
        assert b1 == b2, f"Non-deterministic v2 payload: {fname}"

    ti_v2 = json.loads((v2 / "true_index.json").read_text(encoding="utf-8"))
    assert ti_v2["schema_version"] == 2
    assert ti_v2["convergence"]["converged"] is True
    assert len(ti_v2["ranked_models"]) >= 10
    assert {"fiedler_value", "min_vertex_cut", "weak_bridge_warning"} <= set(
        ti_v2["bridge_diagnostics"].keys()
    )
    assert ti_v2["bridge_diagnostics"]["min_vertex_cut"] >= 2
    assert ti_v2["bridge_diagnostics"]["weak_bridge_warning"] is False

    diff_v2 = json.loads((v2 / "v1_vs_v2_diff.json").read_text(encoding="utf-8"))
    assert diff_v2["n_overlap"] >= 10
    assert diff_v2["spearman_rho"] is not None
    assert diff_v2["kendall_tau_b"] is not None

    stab_v2 = json.loads((v2 / "stability.json").read_text(encoding="utf-8"))
    assert set(stab_v2["presets"].keys()) == {
        "balanced_default",
        "hospital_deployment",
        "frontier_research",
    }
    assert len(stab_v2["benchmarks"]) == 41

    headers = (out1 / "public" / "_headers").read_text(encoding="utf-8")
    assert "/api/v2/*" in headers
