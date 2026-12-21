"""Sprint 3 (v3.3.0-rc.1) unit & Hypothesis property tests for 4 statistical engines."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from engine.irt_rasch import (
    compute_contamination_did,
    compute_mnar_sensitivity_bands,
    fit_1pl_map_irt,
)
from engine.judge_debias import check_dawid_skene_eligibility, debias_judge_estimate
from engine.ltt_certify import (
    audit_kotte_feasibility,
    certify_ltt_binomial,
    compute_team_complementarity_delta,
)
from engine.reliability import (
    compute_calibration_metrics,
    compute_option_rotation_delta,
    compute_unbiased_pass_metrics,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
V3_DIR = REPO_ROOT / "web" / "public" / "api" / "v3"
WH_DIR = V3_DIR / "warehouse"


def test_irt_rasch_convexity_mnar_did_and_empty() -> None:
    empty = fit_1pl_map_irt(
        model_ids=["m1"],
        benchmark_slugs=[],
        observed_scores={},
        sample_sizes={},
        placed_model_ids=set(),
    )
    assert empty["status"] == "EMPTY_CORE"
    assert empty["unplaced_count"] == 1

    scores = {
        ("m1", "b1"): 85.0,
        ("m1", "b2"): 78.0,
        ("m2", "b1"): 72.0,
        ("m2", "b2"): 64.0,
        ("m3", "b1"): 55.0,
        ("m3", "b2"): 48.0,
    }
    sizes = {"b1": 1000, "b2": None}
    bt = {"m1": 80.0, "m2": 65.0, "m3": 45.0}

    r1 = fit_1pl_map_irt(
        model_ids=["m1", "m2", "m3", "m_out"],
        benchmark_slugs=["b1", "b2"],
        observed_scores=scores,
        sample_sizes=sizes,
        placed_model_ids={"m1", "m2", "m3"},
        init_params=np.zeros(5),
        bt_ratings=bt,
    )
    r2 = fit_1pl_map_irt(
        model_ids=["m1", "m2", "m3", "m_out"],
        benchmark_slugs=["b1", "b2"],
        observed_scores=scores,
        sample_sizes=sizes,
        placed_model_ids={"m1", "m2", "m3"},
        init_params=np.array([1.5, -1.2, 0.7, -0.5, 0.8]),
        bt_ratings=bt,
    )
    assert r1["status"] == "OK" and r1["converged"] is True
    assert r1["placed_count"] == 3 and r1["unplaced_count"] == 1
    assert r1["spearman_vs_bt_v2"] == 1.0
    for a, b in zip(r1["models"], r2["models"], strict=True):
        if a["status"] == "PLACED":
            assert abs(a["theta"] - b["theta"]) < 1e-5
            assert a["se"] > 0.0
        else:
            assert a["theta"] is None

    mnar = compute_mnar_sensitivity_bands(
        model_ids=["m1", "m_missing"],
        benchmark_slugs=["b1", "b2", "b_empty"],
        observed_scores={("m1", "b1"): 80.0, ("m2", "b1"): 50.0, ("m2", "b2"): 60.0},
    )
    assert len(mnar) == 1
    assert mnar[0]["observed_mean"] == 80.0
    assert mnar[0]["mnar_lower"] == 70.0
    assert mnar[0]["mnar_upper"] == 70.0
    assert mnar[0]["mnar_lower"] <= mnar[0]["mnar_upper"]

    under = compute_contamination_did(prospective_deltas=[1.0, 2.0], retrospective_deltas=[3.0])
    assert under["status"] == "INSUFFICIENT_POWER" and under["lift_pp"] is None

    did = compute_contamination_did(
        prospective_deltas=[50.0, 52.0, 48.0, 51.0, 49.0, 53.0, 47.0, 50.0],
        retrospective_deltas=[60.0, 62.0, 58.0, 61.0, 59.0, 63.0, 57.0, 60.0],
    )
    assert did["status"] == "OK" and did["significant_at_05"] is True and did["lift_pp"] == 10.0


def test_judge_debias_gates_and_estimators() -> None:
    assert (
        check_dawid_skene_eligibility(has_clinician_anchors=False, n_llm_judges=3)
        == "DAWID_SKENE_CORRELATED_JURY_REFUSED"
    )
    assert check_dawid_skene_eligibility(has_clinician_anchors=True, n_llm_judges=3) == "ELIGIBLE"

    uncal = debias_judge_estimate(
        m1_true_pass=None,
        m0_true_fail=None,
        a_judge_tp=None,
        b_judge_fp=None,
        raw_unlabeled_pass_rate=0.7,
        n_unlabeled=100,
    )
    assert uncal["estimator_selected"] == "UNCALIBRATED_JUDGE_OBSERVED"

    low_j = debias_judge_estimate(
        m1_true_pass=20,
        m0_true_fail=20,
        a_judge_tp=12,
        b_judge_fp=8,
        raw_unlabeled_pass_rate=0.6,
        n_unlabeled=200,
    )
    assert low_j["rg_status"] == "LOW_YOUDEN_VARIANCE_EXPLOSION"
    assert low_j["rg_estimate"] is None
    assert low_j["estimator_selected"] == "PPI_PLUS_PLUS_EIF"

    high_j = debias_judge_estimate(
        m1_true_pass=40,
        m0_true_fail=40,
        a_judge_tp=36,
        b_judge_fp=4,
        raw_unlabeled_pass_rate=0.65,
        n_unlabeled=500,
        paired_y_true=[1] * 40 + [0] * 40,
        paired_y_hat=[1] * 36 + [0] * 4 + [1] * 4 + [0] * 36,
    )
    assert high_j["rg_status"] == "RG_VALID"
    assert 0.0 <= high_j["rg_estimate"] <= 1.0
    assert high_j["ppi_ci_low"] <= high_j["ppi_estimate"] <= high_j["ppi_ci_high"]


def test_reliability_metrics_and_edges() -> None:
    ref = compute_unbiased_pass_metrics(n=5, c=3, k=3)
    assert ref["pass_pow_k_unbiased"] == 0.1
    assert ref["plugin_pass_pow_k"] == 0.216
    assert ref["plugin_inflation_ratio"] == 2.16

    with pytest.raises(ValueError):
        compute_unbiased_pass_metrics(n=3, c=5, k=2)

    cal = compute_calibration_metrics(
        probs=[0.005, 0.2, 0.8, 0.99],
        labels=[1, 0, 1, 1],
    )
    assert 0.0 <= cal["ece_10bin"] <= 1.0
    assert cal["zero_prob_true_dx_rate"] == round(1 / 3, 6)

    with pytest.raises(ValueError):
        compute_calibration_metrics(probs=[], labels=[])

    uncontrolled = compute_option_rotation_delta(option_perm_dist=0.15, repeat_run_dist=None)
    assert uncontrolled["status"] == "UNCONTROLLED_SINGLE_PAIR_PERMUTATION"

    ok_rot = compute_option_rotation_delta(
        option_perm_dist=0.15, repeat_run_dist=0.05, re_acc=0.8, re_con=0.9
    )
    assert ok_rot["status"] == "OK" and ok_rot["net_perm_sensitivity_delta"] == 0.1


def test_ltt_certify_and_kotte_verdicts() -> None:
    na = audit_kotte_feasibility(score_pct=70.0, metric_family="rubric_score", alpha=0.05)
    assert na["verdict"] == "NOT_APPLICABLE_METRIC"
    assert (
        audit_kotte_feasibility(score_pct=97.0, metric_family="binomial_proportion", alpha=0.05)[
            "verdict"
        ]
        == "ANSWERING_ALL_MEETS_ALPHA"
    )
    assert (
        audit_kotte_feasibility(score_pct=85.0, metric_family="binomial_proportion", alpha=0.05)[
            "verdict"
        ]
        == "NEEDS_ITEM_CALIBRATION"
    )
    assert (
        audit_kotte_feasibility(score_pct=50.0, metric_family="binomial_proportion", alpha=0.05)[
            "verdict"
        ]
        == "PROVABLY_IMPOSSIBLE"
    )

    non_prosp = certify_ltt_binomial(
        n_cal_items=100,
        n_answered_cal=100,
        n_errors_cal=0,
        alpha=0.05,
        fresh_prospective_split_flag=False,
    )
    assert non_prosp["n_min_required"] == 59
    assert non_prosp["certified_flag"] is False
    assert non_prosp["refusal_reason"] == "NON_PROSPECTIVE_SPLIT_REFUSED"

    small_n = certify_ltt_binomial(
        n_cal_items=20,
        n_answered_cal=20,
        n_errors_cal=0,
        alpha=0.01,
        fresh_prospective_split_flag=True,
    )
    assert small_n["n_min_required"] == 299
    assert small_n["refusal_reason"] == "INSUFFICIENT_CALIBRATION_ITEMS"

    cert = certify_ltt_binomial(
        n_cal_items=80,
        n_answered_cal=80,
        n_errors_cal=0,
        alpha=0.05,
        delta=0.05,
        fresh_prospective_split_flag=True,
    )
    assert cert["certified_flag"] is True and cert["refusal_reason"] is None
    assert compute_team_complementarity_delta(
        score_human_alone=60.0, score_ai_alone=72.0, score_human_plus_ai=78.5
    ) == 6.5


@given(
    n=st.integers(min_value=2, max_value=12),
    c_frac=st.floats(min_value=0.0, max_value=1.0),
    k=st.integers(min_value=2, max_value=6),
)
@settings(max_examples=40, derandomize=True)
def test_property_unbiased_pass_ordering(n: int, c_frac: float, k: int) -> None:
    if k > n:
        return
    c = int(round(c_frac * n))
    res = compute_unbiased_pass_metrics(n=n, c=c, k=k)
    assert 0.0 <= res["pass_pow_k_unbiased"] <= res["pass_at_1"] <= res["pass_at_k_unbiased"] <= 1.0
    assert res["plugin_pass_pow_k"] >= res["pass_pow_k_unbiased"] - 1e-6


@given(
    score=st.floats(min_value=0.0, max_value=100.0),
    alpha=st.sampled_from([0.01, 0.05, 0.10]),
)
@settings(max_examples=40, derandomize=True)
def test_property_kotte_feasibility_monotonicity(score: float, alpha: float) -> None:
    res = audit_kotte_feasibility(
        score_pct=score, metric_family="binomial_proportion", alpha=alpha, beta_budget=0.20
    )
    mu = 1.0 - (score / 100.0)
    if mu > alpha + 0.20 * (1.0 - alpha) + 1e-9:
        assert res["verdict"] == "PROVABLY_IMPOSSIBLE"


def test_sprint3_artifacts_and_budgets() -> None:
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    assert idx["schema_version"] == "4.0.0-rc.1"
    for fname in ("irt_rasch.json", "sprint3_telemetry.json"):
        gz_len = len(gzip.compress((V3_DIR / fname).read_bytes()))
        assert gz_len < 50 * 1024
    for tname in (
        "fact_judge_calibration",
        "fact_item_telemetry",
        "fact_risk_control",
        "fact_safety_and_process",
        "fact_human_ai_trials",
    ):
        assert (WH_DIR / f"{tname}.parquet").exists()
        assert (WH_DIR / f"{tname}.csv").exists()
    croissant = json.loads((V3_DIR / "croissant.json").read_text(encoding="utf-8"))
    dist_names = {d["name"] for d in croissant["distribution"]}
    assert "fact_risk_control.parquet" in dist_names
    assert "fact_scores_index.parquet" not in dist_names
    assert len(pq.read_table(WH_DIR / "fact_risk_control.parquet").to_pylist()) > 0
