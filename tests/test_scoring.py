"""Comprehensive unit tests for engine.scoring (100% coverage target)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine.scoring import (
    WEIGHTS,
    BenchmarkView,
    ModelView,
    RegistryView,
    Scenario,
    ScoreView,
    all_scenarios,
    assign_pools,
    compute_scenario,
    effective_latest_sota,
    find_saturated_date,
    raw_composite,
    round_half_up,
    score_benchmark,
    select_scores,
    tier_for,
)


def test_weights_sum_to_one() -> None:
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_raw_composite_known_vector() -> None:
    scores = {
        "privacy": 8.0,
        "originality": 9.0,
        "freshness": 7.0,
        "grading": 8.0,
        "safety": 6.0,
        "scope": 5.0,
    }
    # 0.25*8 + 0.20*9 + 0.15*7 + 0.20*8 + 0.10*6 + 0.10*5 = 2.0+1.8+1.05+1.6+0.6+0.5 = 7.55
    assert raw_composite(scores) == 7.55


@pytest.mark.parametrize(
    ("val", "nd", "expected"),
    [
        (6.05, 1, 6.1),
        (6.85, 1, 6.9),
        (2.65, 1, 2.7),
        (4.44, 1, 4.4),
        (4.5, 0, 5.0),
    ],
)
def test_round_half_up(val: float, nd: int, expected: float) -> None:
    assert round_half_up(val, nd) == expected


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (8.5, "S"),
        (8.4, "A"),
        (7.0, "A"),
        (6.9, "B"),
        (5.0, "B"),
        (4.9, "C"),
        (3.0, "C"),
        (2.9, "D"),
    ],
)
def test_tier_boundaries(score: float, expected: str) -> None:
    assert tier_for(score) == expected


def test_privacy_veto_and_non_trigger() -> None:
    capped = score_benchmark(
        axis_scores={
            "privacy": 2.0,
            "originality": 10.0,
            "freshness": 10.0,
            "grading": 10.0,
            "safety": 10.0,
            "scope": 10.0,
        },
        status="active",
        latest_sota=60.0,
        noise_ceiling_low=90.0,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert capped.raw_composite == 8.0
    assert capped.base_tier == "A"
    assert capped.effective_score == 4.9
    assert capped.tier == "C"
    assert "PUBLIC_LEAK_CAP" in capped.veto_flags
    assert "Vetoed" in capped.warning_chips

    not_capped = score_benchmark(
        axis_scores={
            "privacy": 2.1,
            "originality": 10.0,
            "freshness": 10.0,
            "grading": 10.0,
            "safety": 10.0,
            "scope": 10.0,
        },
        status="active",
        latest_sota=60.0,
        noise_ceiling_low=90.0,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert "PUBLIC_LEAK_CAP" not in not_capped.veto_flags
    assert not_capped.tier == "A"


def test_grading_veto_and_both_vetoes() -> None:
    res = score_benchmark(
        axis_scores={
            "privacy": 10.0,
            "originality": 10.0,
            "freshness": 10.0,
            "grading": 2.0,
            "safety": 10.0,
            "scope": 10.0,
        },
        status="active",
        latest_sota=None,
        noise_ceiling_low=None,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert res.effective_score == 4.9
    assert res.tier == "C"
    assert res.veto_flags == ["GRADING_VALIDITY_CAP"]

    both = score_benchmark(
        axis_scores={
            "privacy": 1.0,
            "originality": 10.0,
            "freshness": 10.0,
            "grading": 1.0,
            "safety": 10.0,
            "scope": 10.0,
        },
        status="active",
        latest_sota=None,
        noise_ceiling_low=None,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert "PUBLIC_LEAK_CAP" in both.veto_flags
    assert "GRADING_VALIDITY_CAP" in both.veto_flags
    assert both.effective_score == 4.9


def test_veto_never_raises_low_score() -> None:
    res = score_benchmark(
        axis_scores={
            "privacy": 1.0,
            "originality": 5.0,
            "freshness": 1.0,
            "grading": 2.0,
            "safety": 3.0,
            "scope": 3.0,
        },
        status="active",
        latest_sota=None,
        noise_ceiling_low=None,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert res.raw_composite == 2.4
    assert res.effective_score == 2.4
    assert res.tier == "D"
    assert "PUBLIC_LEAK_CAP" in res.veto_flags
    assert "GRADING_VALIDITY_CAP" in res.veto_flags


def test_saturation_and_retired_rules() -> None:
    axes = {k: 8.0 for k in WEIGHTS}
    sat = score_benchmark(axes, "active", 88.5, 90.0, None, False)
    assert sat.health_status == "SATURATED"
    assert "SATURATED_CEILING" in sat.veto_flags
    assert "Saturated" in sat.warning_chips

    not_sat = score_benchmark(axes, "active", 88.4, 90.0, None, False)
    assert not_sat.health_status == "ACTIVE"
    assert "SATURATED_CEILING" not in not_sat.veto_flags

    no_ceil = score_benchmark(axes, "active", 95.0, None, None, False)
    assert no_ceil.health_status == "ACTIVE"

    explicit_sat = score_benchmark(axes, "saturated", 95.0, None, None, False)
    assert explicit_sat.health_status == "SATURATED"
    assert "SATURATED_CEILING" in explicit_sat.veto_flags

    override_sat = score_benchmark(
        axes, "active", 95.0, None, None, False, saturated_override=True
    )
    assert override_sat.health_status == "SATURATED"
    assert "SATURATED_CEILING" in override_sat.veto_flags

    retired = score_benchmark(axes, "retired", 50.0, 90.0, None, False)
    assert retired.health_status == "RETIRED"
    assert "SATURATED_CEILING" in retired.veto_flags
    assert "Retired" in retired.warning_chips


def test_harness_variance_thresholds() -> None:
    axes = {k: 8.0 for k in WEIGHTS}
    at_5 = score_benchmark(axes, "active", None, None, 5.0, False)
    assert "HIGH_HARNESS_VARIANCE" in at_5.veto_flags
    assert "High Variance" in at_5.warning_chips

    below = score_benchmark(axes, "active", None, None, 4.9, False)
    assert "HIGH_HARNESS_VARIANCE" not in below.veto_flags

    neg = score_benchmark(axes, "active", None, None, -6.0, False)
    assert "HIGH_HARNESS_VARIANCE" in neg.veto_flags


def test_effective_latest_sota_and_saturated_date() -> None:
    sat_explicit = SimpleNamespace(latest_sota=72.0, trajectory=[])
    assert effective_latest_sota(sat_explicit) == 72.0

    pts = [
        SimpleNamespace(date="2024-01", sota=60.0),
        SimpleNamespace(date="2025-06", sota=89.0),
        SimpleNamespace(date="2026-01", sota=92.0),
    ]
    sat_traj = SimpleNamespace(latest_sota=None, trajectory=pts)
    assert effective_latest_sota(sat_traj) == 92.0
    assert find_saturated_date(sat_traj, 88.5) == "2025-06"
    assert find_saturated_date(sat_traj, 95.0) is None
    assert find_saturated_date(sat_traj, None) is None

    sat_empty = SimpleNamespace(latest_sota=None, trajectory=[])
    assert effective_latest_sota(sat_empty) is None
    assert find_saturated_date(sat_empty, 80.0) is None


def test_scenarios_and_keys() -> None:
    default = Scenario()
    assert default.key() == "es1-ec1-io0-iu1-ow-off"
    assert default.to_dict()["exclude_saturated"] is True
    all_sc = all_scenarios()
    assert len(all_sc) == 80
    assert len({s.key() for s in all_sc}) == 80


def test_assign_pools_disjointness() -> None:
    benches = {
        "clean-s": BenchmarkView("clean-s", "S", 9.0, "ACTIVE", False, "verified"),
        "sat-a": BenchmarkView("sat-a", "A", 7.0, "SATURATED", False, "verified"),
        "fresh-open-a": BenchmarkView("fresh-open-a", "A", 3.0, "ACTIVE", False, "verified"),
        "contam-a": BenchmarkView("contam-a", "A", 3.0, "ACTIVE", True, "verified"),
        "unver-a": BenchmarkView("unver-a", "A", 8.0, "ACTIVE", False, "needs_verification"),
        "exp-d": BenchmarkView("exp-d", "D", 1.0, "SATURATED", True, "verified"),
        "mid-b": BenchmarkView("mid-b", "B", 5.0, "ACTIVE", False, "verified"),
    }

    clean, exposed = assign_pools(
        benches, Scenario(exclude_saturated=True, exclude_contaminated=True)
    )
    assert clean == ["clean-s", "fresh-open-a", "unver-a"]
    assert exposed == ["contam-a", "exp-d"]
    assert not (set(clean) & set(exposed))

    # privacy == 2.0 triggers contaminated=True even without timeline contamination events
    priv2 = score_benchmark(
        axis_scores={
            "privacy": 2.0,
            "originality": 8.0,
            "freshness": 8.0,
            "grading": 8.0,
            "safety": 8.0,
            "scope": 8.0,
        },
        status="active",
        latest_sota=None,
        noise_ceiling_low=None,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert priv2.contaminated is True

    priv3 = score_benchmark(
        axis_scores={
            "privacy": 3.0,
            "originality": 9.0,
            "freshness": 9.0,
            "grading": 8.0,
            "safety": 8.0,
            "scope": 8.5,
        },
        status="active",
        latest_sota=None,
        noise_ceiling_low=None,
        max_harness_discrepancy_pp=None,
        has_contamination_event=False,
    )
    assert priv3.contaminated is False

    clean_ec_off, exposed_ec_off = assign_pools(
        benches, Scenario(exclude_saturated=True, exclude_contaminated=False)
    )
    assert "contam-a" in clean_ec_off
    assert "contam-a" not in exposed_ec_off
    assert not (set(clean_ec_off) & set(exposed_ec_off))

    clean_es_off, _ = assign_pools(
        benches, Scenario(exclude_saturated=False, exclude_contaminated=True)
    )
    assert "sat-a" in clean_es_off

    clean_ver, _ = assign_pools(benches, Scenario(include_unverified=False))
    assert "unver-a" not in clean_ver


def test_select_scores_priority_and_filters() -> None:
    benches = {
        "b1": BenchmarkView("b1", "S", 9.0, "ACTIVE", False, "verified"),
        "b2": BenchmarkView("b2", "A", 8.0, "ACTIVE", False, "needs_verification"),
    }
    models = {
        "m-closed": ModelView("m-closed", "Closed", False, None),
        "m-open-8": ModelView("m-open-8", "Open8", True, 8),
        "m-open-80": ModelView("m-open-80", "Open80", True, 80),
        "m-open-none": ModelView("m-open-none", "OpenNone", True, None),
    }
    scores = [
        ScoreView("m-closed", "b1", 90.0, "vendor_self_report", "2026-01-01", 1, "verified"),
        ScoreView("m-closed", "b1", 82.0, "independent", "2025-06-01", 1, "needs_verification"),
        ScoreView("m-closed", "b1", 84.0, "independent", "2025-07-01", 3, "verified"),
        ScoreView("m-open-8", "b1", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-open-8", "b2", 65.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-open-80", "b1", 75.0, "vendor_self_report", "2026-01-01", 1, "verified"),
        ScoreView("m-open-none", "b1", 78.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("ghost-model", "b1", 50.0, "independent", "2026-01-01", 1, "verified"),
    ]
    view = RegistryView(benches, models, scores)

    sel, _ = select_scores(view, Scenario())
    assert sel[("m-closed", "b1")] == 84.0

    sel_io, _ = select_scores(view, Scenario(independent_only=True))
    assert ("m-open-80", "b1") not in sel_io

    sel_ver, _ = select_scores(view, Scenario(include_unverified=False))
    assert ("m-open-8", "b2") not in sel_ver

    sel_ow_all, _ = select_scores(view, Scenario(open_weight="all"))
    assert ("m-closed", "b1") not in sel_ow_all
    assert ("m-open-none", "b1") in sel_ow_all

    sel_ow_8, _ = select_scores(view, Scenario(open_weight=8))
    assert list(sel_ow_8.keys()) == [("m-open-8", "b1"), ("m-open-8", "b2")]


def test_difficulty_adjusted_worked_examples_and_clamping() -> None:
    # Worked example 1: S b1, A b2, A b3; X = 80/60/70, Y = 60/40/50
    benches = {
        "b1": BenchmarkView("b1", "S", 9.0, "ACTIVE", False, "verified"),
        "b2": BenchmarkView("b2", "A", 8.0, "ACTIVE", False, "verified"),
        "b3": BenchmarkView("b3", "A", 8.0, "ACTIVE", False, "verified"),
    }
    models = {
        "x": ModelView("x", "Model X", False, None),
        "y": ModelView("y", "Model Y", False, None),
    }
    scores = [
        ScoreView("x", "b1", 80.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("x", "b2", 60.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("x", "b3", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("y", "b1", 60.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("y", "b2", 40.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("y", "b3", 50.0, "independent", "2026-01-01", 1, "verified"),
    ]
    res = compute_scenario(RegistryView(benches, models, scores), Scenario())
    assert res["mu_clean_bar"] == 60.0
    assert res["spearman_raw_vs_adjusted"] is None  # n=2 < 3
    by_id = {m["model_id"]: m for m in res["models"]}
    assert by_id["x"]["adjusted_index"] == 70.0
    assert by_id["y"]["adjusted_index"] == 50.0
    assert by_id["x"]["adjusted_ci"] == [70.0, 70.0]

    # Worked example 2: asymmetric S weighting (1.25 vs 1.0) + clamping + sigma floor
    scores2 = [
        ScoreView("x", "b1", 98.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("x", "b2", 90.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("x", "b3", 86.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("y", "b1", 2.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("y", "b2", 90.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("y", "b3", 86.0, "independent", "2026-01-01", 1, "verified"),
    ]
    # mu_b1=50, mu_b2=90, mu_b3=86 -> mu_clean_bar = (50+90+86)/3 = 75.3333...
    # For x: adj_b1 = clamp(98 - (50 - 75.3333)) = 100.0 (w=1.25)
    #        adj_b2 = 90 - (90 - 75.3333) = 75.3333 (w=1.0)
    #        adj_b3 = 86 - (86 - 75.3333) = 75.3333 (w=1.0)
    # weighted mean = (1.25*100 + 75.333333 + 75.333333) / 3.25 = 84.82
    res2 = compute_scenario(RegistryView(benches, models, scores2), Scenario())
    assert res2["benchmark_stats"]["b2"]["sigma"] == 5.0  # sigma floor enforced
    by_id2 = {m["model_id"]: m for m in res2["models"]}
    assert by_id2["x"]["adjusted_index"] == 84.82
    assert by_id2["y"]["adjusted_index"] < by_id2["x"]["adjusted_index"]
    # Bootstrap CI deterministic and brackets point estimate
    res2_repeat = compute_scenario(RegistryView(benches, models, scores2), Scenario())
    by_id2_rep = {m["model_id"]: m for m in res2_repeat["models"]}
    assert by_id2["x"]["adjusted_ci"] == by_id2_rep["x"]["adjusted_ci"]
    lo, hi = by_id2["x"]["adjusted_ci"]
    assert lo <= by_id2["x"]["adjusted_index"] <= hi


def test_coverage_floor_exam_maxxing_rank_shift_and_spearman() -> None:
    benches = {
        "c1": BenchmarkView("c1", "S", 9.0, "ACTIVE", False, "verified"),
        "c2": BenchmarkView("c2", "A", 8.0, "ACTIVE", False, "verified"),
        "c3": BenchmarkView("c3", "A", 8.0, "ACTIVE", False, "verified"),
        "e1": BenchmarkView("e1", "D", 1.0, "SATURATED", True, "verified"),
        "e2": BenchmarkView("e2", "D", 1.0, "SATURATED", True, "verified"),
    }
    models = {
        "m-gen": ModelView("m-gen", "Generalizer", False, None),
        "m-mid": ModelView("m-mid", "Balanced", False, None),
        "m-norm": ModelView("m-norm", "NormalModel", False, None),
        "m-max": ModelView("m-max", "ExamMaxxer", False, None),
        "m-low": ModelView("m-low", "LowCoverage", True, 8),
    }
    scores = [
        # m-gen: high clean (80), moderate exposed (82) -> boost +2
        ScoreView("m-gen", "c1", 80.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-gen", "c2", 80.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-gen", "c3", 80.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-gen", "e1", 82.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-gen", "e2", 82.0, "independent", "2026-01-01", 1, "verified"),
        # m-mid: clean 70, exposed 78 -> boost +8
        ScoreView("m-mid", "c1", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-mid", "c2", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-mid", "c3", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-mid", "e1", 78.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-mid", "e2", 78.0, "independent", "2026-01-01", 1, "verified"),
        # m-norm: clean 72, exposed 84 -> boost +12 (cohort-rel +2 -> normal)
        ScoreView("m-norm", "c1", 72.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-norm", "c2", 72.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-norm", "c3", 72.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-norm", "e1", 84.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-norm", "e2", 84.0, "independent", "2026-01-01", 1, "verified"),
        # m-max: low clean (68), huge exposed (99) -> boost +31, raw unfiltered > m-mid
        ScoreView("m-max", "c1", 68.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-max", "c2", 68.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-max", "c3", 68.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-max", "e1", 99.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-max", "e2", 99.0, "independent", "2026-01-01", 1, "verified"),
        # m-low: only 2 clean, 1 exposed -> ineligible & no exam boost
        ScoreView("m-low", "c1", 75.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-low", "c2", 75.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m-low", "e1", 90.0, "independent", "2026-01-01", 1, "verified"),
    ]
    res = compute_scenario(RegistryView(benches, models, scores), Scenario())
    by_id = {m["model_id"]: m for m in res["models"]}

    assert by_id["m-low"]["eligible"] is False
    assert by_id["m-low"]["k_clean"] == 2
    assert by_id["m-low"]["adjusted_ci"] is None
    assert by_id["m-low"]["exam_maxxing_boost_pp"] is None

    # Median boost across {2, 8, 12, 31} is 10.0
    assert res["median_boost_pp"] == 10.0
    assert by_id["m-gen"]["exam_signal"] == "strong_generalization"
    assert by_id["m-norm"]["exam_signal"] == "normal"
    assert by_id["m-max"]["exam_signal"] == "high"

    # m-max drops in adjusted rank relative to raw unfiltered rank
    assert by_id["m-mid"]["rank_shift_adjusted"] > 0
    assert by_id["m-max"]["rank_shift_adjusted"] < 0
    assert res["spearman_raw_vs_adjusted"] is not None


def test_empty_scenario_graceful() -> None:
    empty = RegistryView(benchmarks={}, models={}, scores=[])
    res = compute_scenario(empty, Scenario())
    assert res["mu_clean_bar"] is None
    assert res["median_boost_pp"] is None
    assert res["spearman_raw_vs_adjusted"] is None
    assert res["models"] == []


def test_parent_subset_deduplication_and_pool_exclusion() -> None:
    # 1. exclude_from_true_index_pool=True removes benchmark from both clean and exposed pools
    benches_excl = {
        "p": BenchmarkView("p", "A", 8.0, "ACTIVE", False, "verified"),
        "c_excl": BenchmarkView(
            "c_excl",
            "A",
            8.0,
            "ACTIVE",
            False,
            "verified",
            exclude_from_true_index_pool=True,
            parent_benchmark="p",
        ),
    }
    clean, exposed = assign_pools(benches_excl, Scenario())
    assert clean == ["p"]
    assert exposed == []

    # 2. parent_benchmark deduplication prevents parent + subset double-counting toward >=3 floor
    benches_fam = {
        "b1": BenchmarkView("b1", "S", 9.0, "ACTIVE", False, "verified"),
        "hb": BenchmarkView("hb", "A", 8.0, "ACTIVE", False, "verified"),
        "hb-hard": BenchmarkView(
            "hb-hard", "A", 8.0, "ACTIVE", False, "verified", parent_benchmark="hb"
        ),
    }
    models = {"m1": ModelView("m1", "Model 1", False, None)}
    scores = [
        ScoreView("m1", "b1", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "hb", 75.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "hb-hard", 60.0, "independent", "2026-01-01", 1, "verified"),
    ]
    res = compute_scenario(RegistryView(benches_fam, models, scores), Scenario())
    row = res["models"][0]
    assert row["k_clean"] == 2
    assert row["eligible"] is False
    assert row["clean_benchmarks"] == ["b1", "hb"]


def test_min_models_for_norm_bipartite_connectivity_and_partial_shelf() -> None:
    benches = {
        "b1": BenchmarkView("b1", "S", 9.0, "ACTIVE", False, "verified"),
        "b2": BenchmarkView("b2", "A", 8.0, "ACTIVE", False, "verified"),
        "b3": BenchmarkView("b3", "A", 8.0, "ACTIVE", False, "verified"),
        "b_single": BenchmarkView("b_single", "A", 8.0, "ACTIVE", False, "verified"),
        "b4": BenchmarkView("b4", "A", 8.0, "ACTIVE", False, "verified"),
        "b5": BenchmarkView("b5", "A", 8.0, "ACTIVE", False, "verified"),
        "b6": BenchmarkView("b6", "A", 8.0, "ACTIVE", False, "verified"),
    }
    # 1. Mixed normalized (>=2 models) + single-model (n=1) benchmark guard
    models_norm = {
        "m1": ModelView("m1", "Model 1", False, None),
        "m2": ModelView("m2", "Model 2", False, None),
        "m_partial": ModelView("m_partial", "Model Partial", True, 24),
        "m_zero": ModelView("m_zero", "Model Zero", True, 8),
    }
    scores_norm = [
        ScoreView("m1", "b1", 80.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "b2", 60.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "b_single", 90.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m2", "b1", 60.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m2", "b2", 40.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m2", "b3", 50.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m_partial", "b1", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m_partial", "b2", 68.0, "independent", "2026-01-01", 1, "verified"),
    ]
    res_norm = compute_scenario(RegistryView(benches, models_norm, scores_norm), Scenario())
    assert res_norm["benchmark_stats"]["b1"]["normalized"] is True
    assert res_norm["benchmark_stats"]["b3"]["normalized"] is False
    assert res_norm["benchmark_stats"]["b_single"]["normalized"] is False
    # Only b1 (mu=70) and b2 (mu=56) have >=2 models, so mu_clean_bar = 63.0
    assert res_norm["mu_clean_bar"] == 63.0
    by_mid = {m["model_id"]: m for m in res_norm["models"]}
    # m1 on b_single keeps raw 90.0 unshifted instead of collapsing to mu_clean_bar!
    # adj_b1 = 80 - (70 - 63) = 73 (w=1.25), adj_b2 = 60 - (56 - 63) = 67 (w=1.0),
    # b_single keeps raw 90 (w=1.0) -> weighted = (1.25*73 + 67 + 90) / 3.25 = 76.38
    assert by_mid["m1"]["adjusted_index"] == 76.38
    assert res_norm["graph_connected"] is True
    assert res_norm["disconnected_components"] == []
    assert len(res_norm["partial_coverage_models"]) == 1
    assert res_norm["partial_coverage_models"][0]["model_id"] == "m_partial"
    assert res_norm["partial_coverage_models"][0]["clean_scores"] == {"b1": 70.0, "b2": 68.0}

    # 2. Disconnected 2-component bipartite graph where NO benchmark has >= 2 models
    models_disc = {
        "a": ModelView("a", "Model A", False, None),
        "b": ModelView("b", "Model B", False, None),
    }
    scores_disc = [
        ScoreView("a", "b1", 70.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("a", "b2", 80.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("a", "b3", 90.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("b", "b4", 50.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("b", "b5", 60.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("b", "b6", 70.0, "independent", "2026-01-01", 1, "verified"),
    ]
    res_disc = compute_scenario(RegistryView(benches, models_disc, scores_disc), Scenario())
    assert res_disc["mu_clean_bar"] is None
    assert res_disc["graph_connected"] is False
    assert len(res_disc["disconnected_components"]) == 2
    assert res_disc["disconnected_components"][0] == {
        "models": ["a"],
        "benchmarks": ["b1", "b2", "b3"],
    }
    assert res_disc["disconnected_components"][1] == {
        "models": ["b"],
        "benchmarks": ["b4", "b5", "b6"],
    }
    assert res_disc["partial_coverage_models"] == []


def test_pairwise_win_rate_quarantined_from_exam_maxxing() -> None:
    benches = {
        "c1": BenchmarkView(
            "c1", "A", 8.0, "ACTIVE", False, "verified", metric_family="rubric_score"
        ),
        "c_pw": BenchmarkView(
            "c_pw", "A", 8.0, "ACTIVE", False, "verified", metric_family="pairwise_win_rate"
        ),
        "e1": BenchmarkView(
            "e1", "D", 1.0, "SATURATED", True, "verified", metric_family="binomial_proportion"
        ),
        "e2": BenchmarkView(
            "e2", "D", 1.0, "SATURATED", True, "verified", metric_family="binomial_proportion"
        ),
    }
    models = {"m1": ModelView("m1", "Model 1", False, None)}
    scores = [
        ScoreView("m1", "c1", 60.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "c_pw", 50.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "e1", 90.0, "independent", "2026-01-01", 1, "verified"),
        ScoreView("m1", "e2", 90.0, "independent", "2026-01-01", 1, "verified"),
    ]
    res = compute_scenario(RegistryView(benches, models, scores), Scenario())
    assert res["pairwise_win_rate_benchmarks"] == ["c_pw"]
    row = res["models"][0]
    assert row["pairwise_win_rate_scores"] == {"c_pw": 50.0}
    # Only 1 bounded clean suite (c1), so exam_maxxing_boost_pp is None instead of subtracting c_pw
    assert row["exam_maxxing_boost_pp"] is None


