"""Comprehensive tests for Clinical True Index v2, bridge diagnostics, LOBO & v1-vs-v2 diff."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from engine.exports import _build_v2_registry_view, build_compiled
from engine.schemas import load_registry
from engine.scoring.v2 import (
    BenchmarkV2View,
    ModelV2View,
    RegistryV2View,
    ScoreV2View,
    _solve_bt_from_matrices,
    analyze_bipartite_bridges,
    compute_true_index_v2,
    compute_v1_vs_v2_diff,
    fit_bradley_terry,
)

REGISTRY_DIR = Path(__file__).resolve().parents[1] / "registry"


def test_bradley_terry_empty_single_and_nonconvergence() -> None:
    assert fit_bradley_terry([], {}, {}) == ({}, {}, 0, True)
    assert fit_bradley_terry(["m1"], {}, {}) == ({"m1": 0.0}, {"m1": 50.0}, 0, True)
    assert _solve_bt_from_matrices(np.zeros((0, 0)), np.zeros((0, 0))) == ([], 0, True)
    assert _solve_bt_from_matrices(np.zeros((1, 1)), np.zeros((1, 1))) == ([0.0], 0, True)

    thetas, indices, iters, converged = fit_bradley_terry(
        ["m1", "m2"],
        {"b1": {"m1": 90.0, "m2": 60.0}, "b2": {"m1": 85.0, "m2": 55.0}},
        {"b1": 1.0, "b2": 1.25},
        max_iter=1,
        tol=1e-12,
    )
    assert iters == 1
    assert converged is False
    assert indices["m1"] > indices["m2"]
    assert thetas["m1"] > 0 > thetas["m2"]


def test_bradley_terry_scale_invariance_and_ties() -> None:
    models = ["m1", "m2", "m3", "m4"]
    base_scores = {
        "b1": {"m1": 80.0, "m2": 72.0, "m3": 64.0, "m4": 56.0},
        "b2": {"m1": 75.0, "m2": 70.0, "m3": 60.0, "m4": 50.0},
        "b3": {"m1": 90.0, "m2": 80.0, "m3": 70.0, "m4": 60.0},
        "b_tie": {"m1": 50.0, "m2": 50.0, "m3": 50.0},
        "b_single": {"m1": 99.0},
    }
    weights = {"b1": 1.25, "b2": 1.0, "b3": 1.0, "b_tie": 1.0, "b_single": 1.0}
    th_a, idx_a, _, conv_a = fit_bradley_terry(models, base_scores, weights)

    rescaled_scores = {
        "b1": {m: 0.15 * v + 12.0 for m, v in base_scores["b1"].items()},
        "b2": {m: 3.5 * v - 10.0 for m, v in base_scores["b2"].items()},
        "b3": base_scores["b3"],
        "b_tie": base_scores["b_tie"],
        "b_single": base_scores["b_single"],
    }
    th_b, idx_b, _, conv_b = fit_bradley_terry(models, rescaled_scores, weights)

    assert conv_a is True and conv_b is True
    assert th_a == th_b
    assert idx_a == idx_b
    assert idx_a["m1"] > idx_a["m2"] > idx_a["m3"] > idx_a["m4"]


def test_bipartite_bridge_diagnostics_synthetic_graphs() -> None:
    empty = analyze_bipartite_bridges({})
    assert empty["connected_components"] == 0
    assert empty["graph_connected"] is False
    assert empty["min_vertex_cut"] == 0
    assert empty["weak_bridge_warning"] is True

    empty_edges = analyze_bipartite_bridges({"m1": []})
    assert empty_edges["n_edges"] == 0
    assert empty_edges["min_vertex_cut"] == 0

    disconnected = analyze_bipartite_bridges(
        {
            "m1": ["b1", "b2"],
            "m2": ["b1", "b2"],
            "m3": ["b3", "b4"],
            "m4": ["b3", "b4"],
        }
    )
    assert disconnected["connected_components"] == 2
    assert disconnected["graph_connected"] is False
    assert disconnected["fiedler_value"] == 0.0
    assert disconnected["min_vertex_cut"] == 0
    assert disconnected["weak_bridge_warning"] is True

    model_bridge = analyze_bipartite_bridges(
        {
            "m1": ["b1", "b2"],
            "m2": ["b1", "b2"],
            "bridge_m": ["b1", "b3"],
            "m3": ["b3", "b4"],
            "m4": ["b3", "b4"],
        }
    )
    assert model_bridge["graph_connected"] is True
    assert model_bridge["fiedler_value"] > 0.0
    assert model_bridge["min_vertex_cut"] == 1
    assert model_bridge["bridge_models"] == ["bridge_m"]
    assert model_bridge["weak_bridge_warning"] is True

    bench_bridge = analyze_bipartite_bridges(
        {
            "m1": ["b1", "bridge_b"],
            "m2": ["b1", "bridge_b"],
            "m3": ["bridge_b", "b3"],
            "m4": ["bridge_b", "b3"],
        }
    )
    assert bench_bridge["graph_connected"] is True
    assert bench_bridge["min_vertex_cut"] == 1
    assert bench_bridge["bridge_benchmarks"] == ["bridge_b"]
    assert bench_bridge["weak_bridge_warning"] is True

    k11 = analyze_bipartite_bridges({"m1": ["b1"]})
    assert k11["graph_connected"] is True
    assert k11["min_vertex_cut"] == 1

    k33 = analyze_bipartite_bridges(
        {
            "m1": ["b1", "b2", "b3"],
            "m2": ["b1", "b2", "b3"],
            "m3": ["b1", "b2", "b3"],
        }
    )
    assert k33["connected_components"] == 1
    assert k33["graph_connected"] is True
    assert k33["fiedler_value"] > 0.0
    assert k33["min_vertex_cut"] == 3
    assert k33["bridge_models"] == []
    assert k33["bridge_benchmarks"] == []
    assert k33["weak_bridge_warning"] is False


def _sv(
    mid: str,
    slug: str,
    raw: float,
    rt: str = "independent",
    src: str = "independent_replication",
    dt: str = "2026-02-01",
    n_runs: int = 1,
    len_adj: float | None = None,
    hrange: float | None = None,
) -> ScoreV2View:
    return ScoreV2View(
        model_id=mid,
        benchmark_slug=slug,
        raw_score=raw,
        run_type=rt,
        verification_source=src,
        evaluated_at=dt,
        n_runs=n_runs,
        verification_status="verified",
        length_adjusted_score=len_adj,
        harness_range_pp=hrange,
    )


def test_compute_true_index_v2_bootstrap_lobo_and_priority() -> None:
    benchmarks = {
        "b1": BenchmarkV2View("b1", "S", 9.0, "ACTIVE", False, "verified"),
        "b1-sub": BenchmarkV2View(
            "b1-sub", "A", 8.0, "ACTIVE", False, "verified", parent_benchmark="b1"
        ),
        "b2": BenchmarkV2View("b2", "A", 8.5, "ACTIVE", False, "verified"),
        "b3": BenchmarkV2View("b3", "A", 8.0, "ACTIVE", False, "verified"),
        "b4": BenchmarkV2View("b4", "S", 9.0, "ACTIVE", False, "verified"),
        "b-sat": BenchmarkV2View("b-sat", "A", 8.0, "SATURATED", False, "verified"),
    }
    models = {
        "m1": ModelV2View("m1", "Model One", False, None),
        "m2": ModelV2View("m2", "Model Two", True, 24),
        "m3": ModelV2View("m3", "Model Three", True, 80),
        "m-em": ModelV2View("m-em", "Emerging Model", True, 8),
    }
    scores = [
        _sv("m1", "b1", 80.0, rt="self_reported", src="self_reported", dt="2026-01-01"),
        _sv("m1", "b1", 88.0, n_runs=3, len_adj=84.5, hrange=2.1),
        _sv("m1", "b1", 70.0, rt="self_reported", src="self_reported", dt="2025-12-01"),
        _sv("m1", "b1-sub", 95.0),
        _sv("m1", "b2", 82.0),
        _sv("m1", "b3", 84.0),
        _sv("m1", "b4", 86.0, rt="self_reported", src="self_reported"),
        _sv("m2", "b1", 76.0),
        _sv("m2", "b2", 75.0),
        _sv("m2", "b3", 74.0),
        _sv("m2", "b4", 94.0, rt="self_reported", src="self_reported"),
        _sv("m3", "b1", 65.0),
        _sv("m3", "b2", 68.0),
        _sv("m3", "b3", 64.0),
        _sv("m3", "b4", 60.0, rt="self_reported", src="self_reported"),
        _sv("m-em", "b1", 77.0),
        _sv("m-em", "b2", 78.0),
        _sv("m-em", "b-sat", 99.0),
        _sv("unknown-m", "b1", 50.0, rt="self_reported", src="self_reported"),
    ]
    view = RegistryV2View(benchmarks=benchmarks, models=models, scores=scores)

    res1 = compute_true_index_v2(view, bootstrap_b=100)
    res2 = compute_true_index_v2(view, bootstrap_b=100)
    assert json.dumps(res1, sort_keys=True) == json.dumps(res2, sort_keys=True)

    assert res1["convergence"]["converged"] is True
    assert "b1-sub" not in res1["clean_pool"]
    assert len(res1["ranked_models"]) == 3
    assert [r["model_id"] for r in res1["emerging_models"]] == ["m-em"]

    top = res1["ranked_models"][0]
    assert top["model_id"] == "m1"
    assert top["k_clean"] == 4
    assert top["independent_clean_count"] == 3
    assert top["max_harness_range_pp"] == pytest.approx(2.1)
    assert top["length_penalty_observed_pp"] == pytest.approx(3.5)
    assert top["ci_low"] <= top["bt_index"] <= top["ci_high"]
    assert top["lobo_best_rank"] <= top["bt_rank"] <= top["lobo_worst_rank"]
    assert top["most_influential_benchmark"] in res1["clean_pool"]

    # Independent-only sub-ranking excludes self-reported b4
    indep_pool = res1["independent_only"]["clean_pool"]
    assert "b4" not in indep_pool
    assert len(res1["independent_only"]["ranked_models"]) == 3


def test_compute_true_index_v2_single_model_cohort() -> None:
    benchmarks = {
        "b1": BenchmarkV2View("b1", "S", 9.0, "ACTIVE", False, "verified"),
        "b2": BenchmarkV2View("b2", "S", 9.0, "ACTIVE", False, "verified"),
        "b3": BenchmarkV2View("b3", "S", 9.0, "ACTIVE", False, "verified"),
    }
    models = {"m1": ModelV2View("m1", "Solo", True, 24)}
    scores = [_sv("m1", "b1", 80.0), _sv("m1", "b2", 81.0), _sv("m1", "b3", 82.0)]
    res = compute_true_index_v2(RegistryV2View(benchmarks, models, scores), bootstrap_b=20)
    assert len(res["ranked_models"]) == 1
    assert res["ranked_models"][0]["ci_low"] == 50.0
    assert res["ranked_models"][0]["most_influential_benchmark"] is None


def test_v1_vs_v2_diff_correlations_and_edge_cases() -> None:
    v1_sc = {
        "models": [
            {"model_id": "a", "eligible": True, "adjusted_rank": 1, "adjusted_index": 80.0},
            {"model_id": "b", "eligible": True, "adjusted_rank": 2, "adjusted_index": 70.0},
            {"model_id": "c", "eligible": True, "adjusted_rank": 3, "adjusted_index": 60.0},
        ]
    }
    v2_same = {
        "ranked_models": [
            {"model_id": "a", "name": "A", "bt_rank": 1, "bt_index": 75.0, "k_clean": 5},
            {"model_id": "b", "name": "B", "bt_rank": 2, "bt_index": 50.0, "k_clean": 4},
            {"model_id": "c", "name": "C", "bt_rank": 3, "bt_index": 25.0, "k_clean": 3},
        ]
    }
    diff_same = compute_v1_vs_v2_diff(v1_sc, v2_same)
    assert diff_same["spearman_rho"] == 1.0
    assert diff_same["kendall_tau_b"] == 1.0
    assert diff_same["max_abs_rank_shift"] == 0

    v2_rev = {
        "ranked_models": [
            {"model_id": "c", "name": "C", "bt_rank": 1, "bt_index": 75.0, "k_clean": 3},
            {"model_id": "b", "name": "B", "bt_rank": 2, "bt_index": 50.0, "k_clean": 4},
            {"model_id": "a", "name": "A", "bt_rank": 3, "bt_index": 25.0, "k_clean": 5},
        ]
    }
    diff_rev = compute_v1_vs_v2_diff(v1_sc, v2_rev)
    assert diff_rev["spearman_rho"] == -1.0
    assert diff_rev["kendall_tau_b"] == -1.0
    assert diff_rev["max_abs_rank_shift"] == 2

    # Constant ranks produce NaN correlation cleanly mapped to None
    v1_const = {
        "models": [
            {"model_id": "a", "eligible": True, "adjusted_rank": 1, "adjusted_index": 80.0},
            {"model_id": "b", "eligible": True, "adjusted_rank": 1, "adjusted_index": 80.0},
        ]
    }
    v2_two = {
        "ranked_models": [
            {"model_id": "a", "name": "A", "bt_rank": 1, "bt_index": 60.0, "k_clean": 3},
            {"model_id": "b", "name": "B", "bt_rank": 2, "bt_index": 40.0, "k_clean": 3},
        ]
    }
    diff_nan = compute_v1_vs_v2_diff(v1_const, v2_two)
    assert diff_nan["spearman_rho"] is None
    assert diff_nan["kendall_tau_b"] is None

    # < 2 overlapping models
    diff_one = compute_v1_vs_v2_diff(
        {
            "models": [
                {"model_id": "a", "eligible": True, "adjusted_rank": 1, "adjusted_index": 80.0}
            ]
        },
        {
            "ranked_models": [
                {"model_id": "a", "name": "A", "bt_rank": 1, "bt_index": 50.0, "k_clean": 3}
            ]
        },
    )
    assert diff_one["spearman_rho"] is None
    assert diff_one["kendall_tau_b"] is None


def test_live_registry_v2_converges_and_correlates() -> None:
    reg = load_registry(REGISTRY_DIR)
    compiled, _ = build_compiled(reg)
    v2 = compute_true_index_v2(_build_v2_registry_view(compiled))
    diff = compute_v1_vs_v2_diff(compiled["true_index_default"], v2)

    assert v2["convergence"]["converged"] is True
    assert len(v2["clean_pool"]) >= 9
    assert len(v2["ranked_models"]) >= 10
    assert diff["spearman_rho"] is not None
    assert diff["kendall_tau_b"] is not None
    assert 0.0 < v2["bridge_diagnostics"]["fiedler_value"]
