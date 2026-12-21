"""Deterministic Hypothesis property-based mathematical invariant tests."""

from __future__ import annotations

import json
import math
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from engine.psychometrics import minimum_detectable_effect, wilson_ci
from engine.scoring.stability import sample_dirichlet_weights
from engine.scoring.v2 import fit_bradley_terry

REPO_ROOT = Path(__file__).resolve().parent.parent


@settings(derandomize=True, max_examples=50)
@given(
    k=st.integers(min_value=0, max_value=1000),
    n=st.integers(min_value=1, max_value=1000),
)
def test_wilson_ci_bounded_and_contains_proportion(k: int, n: int) -> None:
    if k > n:
        k = k % (n + 1)
    score_pct = (k / n) * 100.0
    lo, hi = wilson_ci(score_pct, n)
    assert 0.0 <= lo <= hi <= 100.0
    assert lo - 1e-6 <= score_pct <= hi + 1e-6


@settings(derandomize=True, max_examples=40)
@given(
    n_small=st.integers(min_value=30, max_value=300),
    extra=st.integers(min_value=50, max_value=2000),
)
def test_mde_narrows_monotonically_with_sample_size(n_small: int, extra: int) -> None:
    mde_small = minimum_detectable_effect(n_small)
    mde_large = minimum_detectable_effect(n_small + extra)
    assert mde_large <= mde_small + 1e-9


@settings(derandomize=True, max_examples=40)
@given(seed=st.integers(min_value=1, max_value=10000))
def test_dirichlet_weights_conserve_simplex(seed: int) -> None:
    base = {
        "privacy": 0.25,
        "originality": 0.20,
        "grading": 0.20,
        "freshness": 0.15,
        "safety": 0.10,
        "scope": 0.10,
    }
    draws = sample_dirichlet_weights(base, n_draws=10, seed=seed)
    assert len(draws) == 10
    for w in draws:
        assert all(v >= 0.0 for v in w.values())
        assert math.isclose(sum(w.values()), 1.0, rel_tol=1e-6, abs_tol=1e-6)


@settings(derandomize=True, max_examples=30)
@given(scale=st.floats(min_value=0.5, max_value=5.0, allow_nan=False, allow_infinity=False))
def test_bradley_terry_positive_finite_and_ordered(scale: float) -> None:
    models = ["a", "b", "c"]
    bench_scores = {
        "b1": {"a": 90.0, "b": 70.0, "c": 50.0},
        "b2": {"a": 85.0, "b": 65.0, "c": 45.0},
    }
    bench_weights = {"b1": 1.0 * scale, "b2": 2.0 * scale}
    theta, bt_index, _iters, converged = fit_bradley_terry(models, bench_scores, bench_weights)
    assert converged is True
    assert all(math.isfinite(v) for v in theta.values())
    assert all(0.0 <= v <= 100.0 for v in bt_index.values())
    assert theta["a"] > theta["b"] > theta["c"]


def test_license_and_coverage_partition_invariants() -> None:
    dq = json.loads(
        (REPO_ROOT / "web" / "public" / "api" / "v3" / "dq_report.json").read_text(encoding="utf-8")
    )
    lp = dq["license_partition"]
    sp = dq["sparsity_summary"]
    assert lp["open_cc_by_count"] + lp["attributed_index_only_count"] == lp["total_scores"]
    assert sp["canonical_observed_pairs"] + sp["active_gap_cells"] == (
        sp["n_models"] * sp["n_active_benchmarks"]
    )
