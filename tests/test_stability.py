"""Unit tests for Institutional Policy Presets & Dirichlet Tier Stability %."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.exports import _build_stability_inputs, build_compiled
from engine.schemas import load_registry
from engine.scoring.stability import (
    POLICY_PRESETS,
    TIER_LABELS,
    BenchmarkStabilityInput,
    compute_stability_report,
    sample_dirichlet_weights,
    score_benchmark_with_weights,
)
from engine.scoring.v1 import WEIGHTS

REGISTRY_DIR = Path(__file__).resolve().parents[1] / "registry"


def test_policy_presets_weights_sum_to_one() -> None:
    assert set(POLICY_PRESETS.keys()) == {
        "balanced_default",
        "hospital_deployment",
        "frontier_research",
    }
    for spec in POLICY_PRESETS.values():
        w = spec["weights"]
        assert set(w.keys()) == set(WEIGHTS.keys())
        assert sum(w.values()) == pytest.approx(1.0)


def test_score_benchmark_with_weights_veto_and_status_branches() -> None:
    leak_veto = BenchmarkStabilityInput(
        slug="leak-veto",
        name="Leak Veto",
        axis_scores={
            "privacy": 1.5,
            "originality": 9.0,
            "freshness": 9.0,
            "grading": 9.0,
            "safety": 9.0,
            "scope": 9.0,
        },
        status="active",
        latest_sota=60.0,
        noise_ceiling_low=90.0,
        max_harness_discrepancy_pp=6.2,
        has_contamination_event=True,
    )
    res_leak = score_benchmark_with_weights(leak_veto, WEIGHTS)
    assert res_leak["veto_capped"] is True
    assert "PUBLIC_LEAK_CAP" in res_leak["veto_flags"]
    assert "HIGH_HARNESS_VARIANCE" in res_leak["veto_flags"]
    assert res_leak["effective_score"] == 4.9
    assert res_leak["in_clean_pool"] is False

    grading_retired = BenchmarkStabilityInput(
        slug="grade-ret",
        name="Grade Retired",
        axis_scores={
            "privacy": 8.0,
            "originality": 8.0,
            "freshness": 8.0,
            "grading": 2.0,
            "safety": 8.0,
            "scope": 8.0,
        },
        status="retired",
        latest_sota=None,
        noise_ceiling_low=None,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    res_ret = score_benchmark_with_weights(grading_retired, WEIGHTS)
    assert "GRADING_VALIDITY_CAP" in res_ret["veto_flags"]
    assert "SATURATED_CEILING" in res_ret["veto_flags"]
    assert res_ret["health_status"] == "RETIRED"

    sat_excluded = BenchmarkStabilityInput(
        slug="sat-bench",
        name="Saturated Bench",
        axis_scores={
            "privacy": 8.5,
            "originality": 8.5,
            "freshness": 8.5,
            "grading": 8.5,
            "safety": 8.5,
            "scope": 8.5,
        },
        status="active",
        latest_sota=90.0,
        noise_ceiling_low=91.0,
        max_harness_discrepancy_pp=1.0,
        has_contamination_event=False,
        exclude_from_true_index_pool=True,
    )
    res_sat = score_benchmark_with_weights(sat_excluded, WEIGHTS)
    assert res_sat["health_status"] == "SATURATED"
    assert res_sat["in_clean_pool"] is False


def test_dirichlet_sampling_and_stability_determinism() -> None:
    d1 = sample_dirichlet_weights(n_draws=25, seed=42)
    d2 = sample_dirichlet_weights(n_draws=25, seed=42)
    assert d1 == d2
    assert all(sum(w.values()) == pytest.approx(1.0) for w in d1)

    items = [
        BenchmarkStabilityInput(
            slug="borderline",
            name="Borderline Bench",
            axis_scores={
                "privacy": 8.4,
                "originality": 5.2,
                "freshness": 7.5,
                "grading": 8.0,
                "safety": 5.5,
                "scope": 5.0,
            },
            status="active",
            latest_sota=60.0,
            noise_ceiling_low=90.0,
            max_harness_discrepancy_pp=1.5,
            has_contamination_event=False,
        ),
        BenchmarkStabilityInput(
            slug="rock-solid-s",
            name="Rock Solid S",
            axis_scores={
                "privacy": 9.5,
                "originality": 9.5,
                "freshness": 9.0,
                "grading": 9.5,
                "safety": 9.0,
                "scope": 9.0,
            },
            status="active",
            latest_sota=50.0,
            noise_ceiling_low=90.0,
            max_harness_discrepancy_pp=0.5,
            has_contamination_event=False,
        ),
    ]
    r1 = compute_stability_report(items, n_draws=200, seed=42)
    r2 = compute_stability_report(items, n_draws=200, seed=42)
    assert json.dumps(r1, sort_keys=True) == json.dumps(r2, sort_keys=True)

    by_slug = {b["slug"]: b for b in r1["benchmarks"]}
    assert by_slug["rock-solid-s"]["tier_stability_pct"] == 100.0
    assert by_slug["rock-solid-s"]["clean_pool_stability_pct"] == 100.0
    assert by_slug["borderline"]["tier_stability_pct"] < 100.0
    for row in r1["benchmarks"]:
        assert 0.0 <= row["tier_stability_pct"] <= 100.0
        assert 0.0 <= row["clean_pool_stability_pct"] <= 100.0
        assert row["score_p05"] <= row["score_p95"]
        assert set(row["tier_distribution"].keys()) == set(TIER_LABELS)
        assert sum(row["tier_distribution"].values()) == pytest.approx(1.0, abs=0.01)


def test_live_registry_stability_matches_v1_baseline() -> None:
    reg = load_registry(REGISTRY_DIR)
    compiled, _ = build_compiled(reg)
    report = compute_stability_report(_build_stability_inputs(compiled))

    balanced_by_slug = {
        b["slug"]: b for b in report["presets"]["balanced_default"]["benchmarks"]
    }
    assert len(balanced_by_slug) == len(compiled["benchmarks"]) == 26
    for b in compiled["benchmarks"]:
        p_row = balanced_by_slug[b["slug"]]
        assert p_row["tier"] == b["computed"]["tier"]
        assert p_row["effective_score"] == b["computed"]["effective_score"]
