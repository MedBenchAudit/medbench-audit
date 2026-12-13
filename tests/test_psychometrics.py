"""Unit tests covering 100% of engine/psychometrics.py."""

from __future__ import annotations

import datetime

import pytest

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


def test_wilson_ci_edges_and_errors() -> None:
    lo_0, hi_0 = wilson_ci(0.0, 100, is_percentage=True)
    assert lo_0 == 0.0 and 3.0 < hi_0 < 4.0

    lo_100, hi_100 = wilson_ci(100.0, 100, is_percentage=True)
    assert 96.0 < lo_100 < 97.0 and hi_100 == 100.0

    lo_prop, hi_prop = wilson_ci(0.5, 200, is_percentage=False)
    assert 0.42 < lo_prop < 0.5 < hi_prop < 0.58

    with pytest.raises(ValueError):
        wilson_ci(50.0, 0)
    with pytest.raises(ValueError):
        wilson_ci(50.0, 100, z=0.0)
    with pytest.raises(ValueError):
        wilson_ci(105.0, 100, is_percentage=True)
    with pytest.raises(ValueError):
        wilson_ci(1.5, 100, is_percentage=False)


def test_minimum_detectable_effect_and_power_tier() -> None:
    mde_large_n = minimum_detectable_effect(1000, 50.0)
    mde_small_n = minimum_detectable_effect(50, 50.0)
    mde_prop = minimum_detectable_effect(1000, 0.5, is_percentage=False)

    assert mde_large_n == pytest.approx(mde_prop * 100.0, abs=0.02)
    assert mde_small_n > mde_large_n
    assert power_tier(4.2) == "high_power"
    assert power_tier(8.0) == "moderate_power"
    assert power_tier(14.5) == "low_power"

    with pytest.raises(ValueError):
        minimum_detectable_effect(0)
    with pytest.raises(ValueError):
        minimum_detectable_effect(100, alpha=1.2)
    with pytest.raises(ValueError):
        minimum_detectable_effect(100, power=0.0)
    with pytest.raises(ValueError):
        minimum_detectable_effect(100, baseline_rate=-1.0)


def test_contamination_window_and_discrimination_velocity() -> None:
    d_model = datetime.date(2026, 3, 1)
    d_after = datetime.date(2026, 6, 1)
    d_before = datetime.date(2025, 12, 1)

    assert classify_contamination_window(d_model, d_after) == "prospective"
    assert classify_contamination_window(d_model, d_before) == "retrospective"
    assert classify_contamination_window(d_model, d_model) == "retrospective"
    assert classify_contamination_window(None, d_after) == "unknown"
    assert classify_contamination_window(d_model, None) == "unknown"

    res = benchmark_discrimination_and_velocity(
        [92.0, 88.0, 84.0, 80.0, 76.0, 72.0],
        history=[
            (datetime.date(2026, 1, 1), 70.0),
            (datetime.date(2026, 4, 2), 80.0),
            (datetime.date(2026, 7, 2), 90.0),
        ],
    )
    assert res["ceiling_headroom_pp"] == 8.0
    assert res["top_k_iqr"] == 10.0
    assert res["saturation_velocity_pp_per_quarter"] is not None
    assert 9.5 <= res["saturation_velocity_pp_per_quarter"] <= 10.5

    small = benchmark_discrimination_and_velocity(
        [80.0, 70.0],
        history=[(datetime.date(2026, 1, 1), 80.0), (datetime.date(2026, 1, 1), 82.0)],
    )
    assert small["top_k_iqr"] is None
    assert small["ceiling_headroom_pp"] == 20.0
    assert small["saturation_velocity_pp_per_quarter"] is None

    empty = benchmark_discrimination_and_velocity([])
    assert empty == {
        "top_k_iqr": None,
        "ceiling_headroom_pp": None,
        "saturation_velocity_pp_per_quarter": None,
    }


def test_inter_benchmark_spearman_and_latent_factor_pca() -> None:
    matrix = {
        "b1": {"m1": 90.0, "m2": 80.0, "m3": 80.0, "m4": 60.0},
        "b2": {"m1": 85.0, "m2": 75.0, "m3": 75.0, "m4": 55.0},
        "b_const": {"m1": 50.0, "m2": 50.0, "m3": 50.0},
        "b_sparse": {"m1": 70.0, "m4": 65.0},
    }
    corr = inter_benchmark_spearman(matrix, min_overlap=3)
    assert corr["b1"]["b1"] == 1.0
    assert corr["b1"]["b2"] == 1.0
    assert corr["b1"]["b_const"] is None
    assert corr["b1"]["b_sparse"] is None

    pca = latent_factor_pca(
        {
            "b1": {"m1": 90.0, "m2": 80.0, "m3": 70.0, "m4": 60.0, "m5": 50.0},
            "b2": {"m1": 85.0, "m2": 75.0, "m3": 65.0, "m4": 55.0, "m5": 45.0},
            "b_const": {"m1": 50.0, "m2": 50.0, "m3": 50.0, "m4": 50.0, "m5": 50.0},
        },
        n_components=2,
        min_models_per_benchmark=3,
        max_imputed_fraction=0.30,
        min_shared_models_for_pca=5,
    )
    assert pca["pca_status"] == "ok"
    assert pca["benchmarks"] == ["b1", "b2", "b_const"]
    assert pca["imputed_cell_fraction"] == 0.0
    assert len(pca["explained_variance_ratio"]) == 2
    assert pca["explained_variance_ratio"][0] == 1.0
    # Sign canonicalization keeps PC1 anchor positive on both b1 and b2
    assert pca["loadings"]["b1"][0] > 0.0
    assert pca["loadings"]["b2"][0] > 0.0

    # Sparse matrix (> 30% missingness) is gated cleanly
    sparse_pca = latent_factor_pca(
        {
            "s1": {"m1": 90.0, "m2": 80.0, "m3": 70.0},
            "s2": {"m4": 60.0, "m5": 50.0, "m6": 40.0},
        },
        min_models_per_benchmark=3,
        max_imputed_fraction=0.30,
        min_shared_models_for_pca=5,
    )
    assert sparse_pca["pca_status"] == "insufficient_density"
    assert sparse_pca["explained_variance_ratio"] == []
    assert sparse_pca["loadings"] == {}
    assert sparse_pca["imputed_cell_fraction"] == 0.5
    assert "exceeds maximum threshold" in sparse_pca["reason"]

    # Degenerate zero-variance matrix & too-few benchmarks handled cleanly
    const_only = {
        "c1": {"m1": 50.0, "m2": 50.0, "m3": 50.0, "m4": 50.0, "m5": 50.0},
        "c2": {"m1": 60.0, "m2": 60.0, "m3": 60.0, "m4": 60.0, "m5": 60.0},
    }
    pca_zero = latent_factor_pca(const_only, min_models_per_benchmark=3)
    assert pca_zero["pca_status"] == "degenerate_zero_variance"
    assert pca_zero["explained_variance_ratio"] == []
    assert pca_zero["loadings"] == {}

    pca_small = latent_factor_pca({"only": {"m1": 50.0}}, min_models_per_benchmark=3)
    assert pca_small["pca_status"] == "insufficient_density"
    assert pca_small["explained_variance_ratio"] == []
    assert pca_small["loadings"] == {}

    # dense_core_pca extracts dense core submatrix and handles insufficient density
    dense_mat = {
        f"d{i}": {f"m{j}": float(50 + i * 5 + j * 3) for j in range(1, 7)}
        for i in range(1, 5)
    }
    dense_mat["d_sparse"] = {"m10": 10.0, "m11": 20.0}
    dc_ok = dense_core_pca(dense_mat, min_benchmarks=4, min_shared_models=5)
    assert dc_ok["pca_status"] == "ok"
    assert dc_ok["n_benchmarks"] == 4
    assert dc_ok["n_models"] == 6

    dc_none = dense_core_pca(
        {"a": {"m1": 1.0}, "b": {"m2": 2.0}, "c": {"m3": 3.0}, "d": {"m4": 4.0}},
        min_benchmarks=4,
    )
    assert dc_none["pca_status"] == "insufficient_density"
    assert dc_none["explained_variance_ratio"] == []

    with pytest.raises(ValueError):
        latent_factor_pca(matrix, n_components=0)
    with pytest.raises(ValueError):
        latent_factor_pca(matrix, max_imputed_fraction=1.5)
    with pytest.raises(ValueError):
        latent_factor_pca(matrix, min_shared_models_for_pca=1)
