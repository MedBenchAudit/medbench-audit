"""Sprint 2 (v3.2.0-rc.1) unit & contract tests covering 100% of engine.clean_core."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pyarrow.parquet as pq

from engine.clean_core import (
    _bfs_connected,
    build_dual_view_clean_core,
    compute_bipartite_diagnostics,
)
from engine.cli import verify_scaffold_isolation
from engine.importers.clinicalbenchmarks import _is_self_reported

REPO_ROOT = Path(__file__).resolve().parent.parent
V3_DIR = REPO_ROOT / "web" / "public" / "api" / "v3"
WH_DIR = V3_DIR / "warehouse"


def test_clean_core_diagnostics_and_edge_cases() -> None:
    assert _bfs_connected({}, set()) is True
    assert _bfs_connected({}, {"m:only"}) is True

    empty = compute_bipartite_diagnostics([], [], set())
    assert empty["is_connected"] is False
    assert empty["min_vertex_cut"] == 0

    disc = compute_bipartite_diagnostics(
        ["m1", "m2"],
        ["b1", "b2"],
        {("m1", "b1"), ("m2", "b2")},
    )
    assert disc["is_connected"] is False
    assert disc["fiedler_lambda2"] == 0.0

    # Cut vertex (m1 bridges b1 and b2)
    cut1 = compute_bipartite_diagnostics(
        ["m1"],
        ["b1", "b2"],
        {("m1", "b1"), ("m1", "b2")},
    )
    assert cut1["is_connected"] is True
    assert cut1["min_vertex_cut"] == 1
    assert cut1["fiedler_lambda2"] > 0.0

    # K_{2,2} has min_vertex_cut >= 2 and Fiedler > 0
    k22 = compute_bipartite_diagnostics(
        ["m1", "m2"],
        ["b1", "b2"],
        {("m1", "b1"), ("m1", "b2"), ("m2", "b1"), ("m2", "b2"), ("m_out", "b_out")},
    )
    assert k22["is_connected"] is True
    assert k22["min_vertex_cut"] == 2
    assert k22["fiedler_lambda2"] > 0.0


def test_build_dual_view_clean_core_zero_imputation() -> None:
    benches = [
        {"slug": "b1", "computed": {"tier": "S", "default_pool": "clean", "effective_score": 9.0}},
        {"slug": "b2", "computed": {"tier": "A", "default_pool": "clean", "effective_score": 8.0}},
        {
            "slug": "b3",
            "computed": {"tier": "C", "default_pool": "exposed", "effective_score": 4.0},
        },
    ]
    models = [{"id": "m1"}, {"id": "m2"}, {"id": "m3"}]
    pairs = {
        ("m1", "b1"),
        ("m1", "b2"),
        ("m2", "b1"),
        ("m2", "b2"),
        ("m3", "b3"),
    }
    res = build_dual_view_clean_core(
        benchmarks=benches,
        models=models,
        observed_pairs=pairs,
        max_models=50,
        max_benchmarks=20,
    )
    assert res["global_archive"]["imputation_used"] is False
    assert res["frontier_clean_core"]["imputation_used"] is False
    assert res["frontier_clean_core"]["n_models"] == 2
    assert res["frontier_clean_core"]["n_benchmarks"] == 2
    assert res["frontier_clean_core"]["diagnostics"]["min_vertex_cut"] == 2
    assert res["frontier_clean_core"]["diagnostics"]["fiedler_lambda2"] > 0.0

    # Cover iterative drop_b -> drop_m branch in bipartite 2-core pruning
    benches2 = benches + [
        {"slug": "b4", "computed": {"tier": "A", "default_pool": "clean", "effective_score": 7.5}},
    ]
    models2 = models + [{"id": "m4"}, {"id": "m5"}]
    # b4 has 2 edges (m4, m5), m5 also has b1 & b2 (deg=3), m4 has b4 & b1 (deg=2)
    # With max_models=3, m4 is cut out -> b4 drops to deg 1 -> drop_b fires.
    # For drop_m, add m6 connected to b4 and b1, with max_models=4 so b4 drops -> m6 drops.
    pairs2 = pairs | {("m4", "b4"), ("m4", "b1"), ("m5", "b4"), ("m5", "b1"), ("m5", "b2")}
    res2 = build_dual_view_clean_core(
        benchmarks=benches2,
        models=models2,
        observed_pairs=pairs2,
        max_models=3,
        max_benchmarks=20,
    )
    assert res2["frontier_clean_core"]["diagnostics"]["min_vertex_cut"] == 2

    benches3 = [
        {"slug": "a1", "computed": {"tier": "S", "default_pool": "clean", "effective_score": 9.0}},
        {"slug": "a2", "computed": {"tier": "S", "default_pool": "clean", "effective_score": 8.5}},
        {"slug": "a3", "computed": {"tier": "A", "default_pool": "clean", "effective_score": 8.0}},
    ]
    models3 = [{"id": "x1"}, {"id": "x2"}, {"id": "x3"}, {"id": "x4"}]
    pairs3 = {
        ("x1", "a1"),
        ("x1", "a2"),
        ("x2", "a1"),
        ("x2", "a2"),
        ("x3", "a1"),
        ("x3", "a3"),
        ("x4", "a2"),
        ("x4", "a3"),
    }
    # Cutting to max_models=3 drops x4 -> a3 has only x3 (deg=1) -> drop_b removes a3 ->
    # x3 then has only a1 (deg=1) -> drop_m removes x3!
    res3 = build_dual_view_clean_core(
        benchmarks=benches3,
        models=models3,
        observed_pairs=pairs3,
        max_models=3,
        max_benchmarks=20,
    )
    assert res3["frontier_clean_core"]["diagnostics"]["min_vertex_cut"] == 2


def test_scaffold_isolation_gate_and_self_report_filter() -> None:
    assert _is_self_reported({"reportedBy": "vendor"}) is True
    assert _is_self_reported({"hollowSquare": True}) is True
    assert _is_self_reported({"reportedBy": "third_party"}) is False

    base_rec = SimpleNamespace(
        benchmark_slug="b1",
        raw_score=80.0,
        score=80.0,
        eval_protocol=None,
        harness_id="helm",
        harness="helm",
        reasoning_effort="high",
        quant_precision="bf16",
        inference_provider="api",
        source_url="https://example.org",
        evaluated_at="2026-12-01",
        date="2026-12-01",
    )
    bad_val = SimpleNamespace(
        benchmark_slug="b1",
        raw_score=105.0,
        score=105.0,
        eval_protocol=None,
        harness_id="helm",
        harness="helm",
        reasoning_effort="high",
        quant_precision="bf16",
        inference_provider="api",
        source_url="https://example.org",
        evaluated_at="2026-12-01",
        date="2026-12-01",
    )
    assert verify_scaffold_isolation(SimpleNamespace(scores=[("m1", base_rec), ("m1", base_rec)]))
    assert verify_scaffold_isolation(SimpleNamespace(scores=[("m1", bad_val)]))
    assert verify_scaffold_isolation(SimpleNamespace(scores=[("m1", base_rec)])) == []


def test_sprint2_artifacts_present_and_consistent() -> None:
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    assert idx["schema_version"] == "4.0.0-rc.1"
    assert idx["endpoints"]["clean_core"] == "/api/v3/clean_core.json"

    cc = json.loads((V3_DIR / "clean_core.json").read_text(encoding="utf-8"))
    assert cc["frontier_clean_core"]["imputation_used"] is False
    assert cc["frontier_clean_core"]["n_models"] <= 50
    assert cc["frontier_clean_core"]["n_benchmarks"] <= 20
    assert cc["frontier_clean_core"]["diagnostics"]["min_vertex_cut"] >= 2
    assert cc["frontier_clean_core"]["diagnostics"]["fiedler_lambda2"] > 0.0

    fs_cols = set(pq.read_table(WH_DIR / "fact_scores.parquet").column_names)
    for col in ("harness_id", "reasoning_effort", "quant_precision", "n_runs", "n_items"):
        assert col in fs_cols

    aims = pq.read_table(WH_DIR / "dim_aims_packages.parquet").to_pylist()
    assert len(aims) >= 200
    assert any(r["is_clinical_candidate"] for r in aims)

    # Verify CB alias resolver, secondary host blocklist, and same_db_family_id tagging
    from engine.importers.clinicalbenchmarks import _is_blocked_secondary_host, resolve_model_id

    mids = {"claude-opus-4-6", "tencent-hy4-flash", "qwen3-8-max"}
    assert resolve_model_id("claude-opus-4.6", mids) == "claude-opus-4-6"
    assert resolve_model_id("hy4-flash", mids) == "tencent-hy4-flash"
    assert resolve_model_id("qwen-3.8-max", mids) == "qwen3-8-max"
    assert resolve_model_id("unknown-model-x", mids) is None
    assert _is_blocked_secondary_host("https://x.com/foo/status/1") is True
    assert _is_blocked_secondary_host("https://www.mercor.com/apex") is False

    ds = pq.read_table(WH_DIR / "dim_source.parquet").to_pylist()
    assert any(r["same_db_family_id"] == "clinicalbenchmarks_shared_db" for r in ds)
    f_open = pq.read_table(WH_DIR / "fact_scores_open.parquet").to_pylist()
    assert len(f_open) == 140
    assert all(r.get("inference_provider") != "clinicalbenchmarks_shared_db" for r in f_open)
