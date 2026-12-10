"""Unit tests covering 100% of engine/decision.py including Fixed-Ideal TOPSIS invariance."""

from __future__ import annotations

import pytest

from engine.decision import (
    TopsisCriterion,
    bootstrap_win_probabilities,
    rank_models_fixed_ideal_topsis,
    simulate_cascade_router,
    simulate_clinical_tco,
)


def _sample_criteria() -> list[TopsisCriterion]:
    return [
        TopsisCriterion(
            "quality", weight=0.6, ideal_best=100.0, ideal_worst=0.0, direction="benefit"
        ),
        TopsisCriterion("cost", weight=0.3, ideal_best=0.0, ideal_worst=20.0, direction="cost"),
        TopsisCriterion("flat", weight=0.1, ideal_best=5.0, ideal_worst=5.0, direction="benefit"),
    ]


def test_fixed_ideal_topsis_rank_reversal_invariance_and_gates() -> None:
    base_candidates = [
        {
            "model_id": "model-alpha",
            "quality": 82.0,
            "cost": 4.0,
            "flat": 5.0,
            "hipaa_baa_posture": "enterprise_api",
            "vision_capable": True,
            "tool_calling_capable": True,
            "open_weight": False,
            "vram_gb": None,
            "evidence_tier": "A",
        },
        {
            "model_id": "model-beta",
            "quality": 76.0,
            "cost": 1.0,
            "flat": 5.0,
            "hipaa_baa_posture": "self_host_only",
            "vision_capable": True,
            "tool_calling_capable": True,
            "open_weight": True,
            "vram_gb": 48.0,
            "evidence_tier": "B",
        },
    ]
    res_base = rank_models_fixed_ideal_topsis(base_candidates, _sample_criteria())

    # Inject extreme decoy model (far superior quality AND absurdly high cost)
    with_decoy = base_candidates + [
        {
            "model_id": "decoy-extreme",
            "quality": 99.0,
            "cost": 200.0,
            "flat": 5.0,
            "hipaa_baa_posture": "enterprise_api",
            "vision_capable": True,
            "tool_calling_capable": True,
            "open_weight": False,
            "vram_gb": None,
            "evidence_tier": "A",
        }
    ]
    res_decoy = rank_models_fixed_ideal_topsis(with_decoy, _sample_criteria())

    base_scores = {r["model_id"]: r["closeness"] for r in res_base["feasible_ranked"]}
    decoy_scores = {r["model_id"]: r["closeness"] for r in res_decoy["feasible_ranked"]}
    assert decoy_scores["model-alpha"] == base_scores["model-alpha"]
    assert decoy_scores["model-beta"] == base_scores["model-beta"]

    # Hard gates and zero-weight edge branch
    gated_pool = base_candidates + [
        {
            "model_id": "blocked-all",
            "quality": None,
            "cost": 2.0,
            "flat": 5.0,
            "hipaa_baa_posture": "none",
            "vision_capable": False,
            "tool_calling_capable": False,
            "open_weight": True,
            "vram_gb": 160.0,
            "evidence_tier": "D",
        }
    ]
    gated = rank_models_fixed_ideal_topsis(
        gated_pool,
        _sample_criteria(),
        require_hipaa_baa=True,
        require_vision=True,
        require_tool_calling=True,
        max_vram_gb=80.0,
        min_evidence_tier="B",
    )
    assert [r["model_id"] for r in gated["feasible_ranked"]] == ["model-beta"]
    excl = {e["model_id"]: e["reasons"] for e in gated["excluded"]}
    assert "exceeds_max_vram_80.0gb" in excl["model-alpha"]
    assert set(excl["blocked-all"]) == {
        "missing_hipaa_baa",
        "missing_vision",
        "missing_tool_calling",
        "exceeds_max_vram_80.0gb",
        "below_min_evidence_tier_B",
        "missing_criterion_quality",
    }

    zero_w = rank_models_fixed_ideal_topsis(
        base_candidates[:1],
        [TopsisCriterion("quality", weight=0.0, ideal_best=100.0, ideal_worst=0.0)],
    )
    assert zero_w["feasible_ranked"][0]["closeness"] == 0.0


def test_bootstrap_win_probabilities_determinism() -> None:
    models = [
        {"model_id": "m-strong", "mean_index": 72.0, "ci_low": 68.0, "ci_high": 76.0},
        {"model_id": "m-base", "mean_index": 58.0, "ci_low": 54.0, "ci_high": 62.0},
        {"model_id": "m-exact", "mean_index": 50.0, "ci_low": 50.0, "ci_high": 50.0},
    ]
    r1 = bootstrap_win_probabilities(models, "m-base", n_draws=1000, seed=42)
    r2 = bootstrap_win_probabilities(models, "m-base", n_draws=1000, seed=42)
    assert r1 == r2
    by_id = {r["model_id"]: r for r in r1}
    assert by_id["m-strong"]["p_beats_baseline"] > 0.99
    assert by_id["m-base"]["p_beats_baseline"] == 0.0
    assert by_id["m-strong"]["minimax_regret"] == 0.0

    with pytest.raises(ValueError):
        bootstrap_win_probabilities(models, "m-base", n_draws=0)
    with pytest.raises(ValueError):
        bootstrap_win_probabilities(models, "missing-id")


def test_simulate_clinical_tco_api_and_self_host() -> None:
    api_tco = simulate_clinical_tco(
        monthly_tasks=10_000,
        accuracy_pct=80.0,
        flag_rate_pct=15.0,
        clinician_review_cost_usd=6.0,
        input_tokens_per_task=1000,
        answer_tokens_per_task=200,
        reasoning_tokens_per_task=800,
        input_cost_per_1m_usd=2.0,
        output_cost_per_1m_usd=10.0,
    )
    # Inference = $20 + $20 + $80 = $120; review = 1500 * $6 = $9000; total = $9120
    assert api_tco["monthly_inference_cost_usd"] == 120.0
    assert api_tco["monthly_clinician_review_cost_usd"] == 9000.0
    assert api_tco["monthly_total_cost_usd"] == 9120.0
    assert api_tco["reasoning_token_cost_share_pct"] == pytest.approx(66.6667, abs=0.001)
    assert api_tco["cost_per_correct_decision_usd"] == pytest.approx(1.14, abs=1e-4)

    gpu_tco = simulate_clinical_tco(
        monthly_tasks=1000,
        accuracy_pct=0.0,
        flag_rate_pct=0.0,
        clinician_review_cost_usd=0.0,
        gpu_count=1,
        gpu_hourly_usd=0.0,
    )
    assert gpu_tco["monthly_total_cost_usd"] == 0.0
    assert gpu_tco["cost_per_correct_decision_usd"] is None
    assert gpu_tco["reasoning_token_cost_share_pct"] == 0.0

    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=0, accuracy_pct=50.0, flag_rate_pct=10.0, clinician_review_cost_usd=1.0
        )
    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=10, accuracy_pct=120.0, flag_rate_pct=10.0, clinician_review_cost_usd=1.0
        )
    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=10, accuracy_pct=50.0, flag_rate_pct=-5.0, clinician_review_cost_usd=1.0
        )
    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=10, accuracy_pct=50.0, flag_rate_pct=10.0, clinician_review_cost_usd=-1.0
        )
    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=10,
            accuracy_pct=50.0,
            flag_rate_pct=10.0,
            clinician_review_cost_usd=1.0,
            gpu_count=0,
            gpu_hourly_usd=1.0,
        )
    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=10,
            accuracy_pct=50.0,
            flag_rate_pct=10.0,
            clinician_review_cost_usd=1.0,
            input_cost_per_1m_usd=-1.0,
            output_cost_per_1m_usd=2.0,
        )
    with pytest.raises(ValueError):
        simulate_clinical_tco(
            monthly_tasks=10, accuracy_pct=50.0, flag_rate_pct=10.0, clinician_review_cost_usd=1.0
        )


def test_simulate_cascade_router_boundaries_and_validation() -> None:
    rows_mid = simulate_cascade_router(
        tier1_accuracy_pct=60.0,
        tier1_cost_per_task_usd=0.002,
        tier2_accuracy_pct=90.0,
        tier2_cost_per_task_usd=0.04,
        escalation_rates=[0.0, 0.25, 0.5, 1.0],
        router_selectivity=0.5,
    )
    assert rows_mid[0]["blended_accuracy_pct"] == 60.0
    assert rows_mid[0]["blended_cost_per_task_usd"] == 0.002
    assert rows_mid[-1]["blended_accuracy_pct"] == 90.0
    assert rows_mid[-1]["blended_cost_per_task_usd"] == 0.042
    assert rows_mid[1]["cost_savings_vs_tier2_pct"] == 70.0

    rows_oracle = simulate_cascade_router(
        tier1_accuracy_pct=60.0,
        tier1_cost_per_task_usd=0.002,
        tier2_accuracy_pct=90.0,
        tier2_cost_per_task_usd=0.04,
        escalation_rates=[0.25],
        router_selectivity=1.0,
    )
    rows_rand = simulate_cascade_router(
        tier1_accuracy_pct=60.0,
        tier1_cost_per_task_usd=0.002,
        tier2_accuracy_pct=90.0,
        tier2_cost_per_task_usd=0.04,
        escalation_rates=[0.25],
        router_selectivity=0.0,
    )
    assert rows_oracle[0]["blended_accuracy_pct"] > rows_rand[0]["blended_accuracy_pct"]

    zero_edge = simulate_cascade_router(
        tier1_accuracy_pct=0.0,
        tier1_cost_per_task_usd=0.0,
        tier2_accuracy_pct=0.0,
        tier2_cost_per_task_usd=0.0,
        escalation_rates=[0.5],
    )
    assert zero_edge[0]["cost_savings_vs_tier2_pct"] is None
    assert zero_edge[0]["accuracy_retention_vs_tier2_pct"] is None

    with pytest.raises(ValueError):
        simulate_cascade_router(
            tier1_accuracy_pct=110.0,
            tier1_cost_per_task_usd=0.01,
            tier2_accuracy_pct=80.0,
            tier2_cost_per_task_usd=0.02,
            escalation_rates=[0.5],
        )
    with pytest.raises(ValueError):
        simulate_cascade_router(
            tier1_accuracy_pct=60.0,
            tier1_cost_per_task_usd=-0.01,
            tier2_accuracy_pct=80.0,
            tier2_cost_per_task_usd=0.02,
            escalation_rates=[0.5],
        )
    with pytest.raises(ValueError):
        simulate_cascade_router(
            tier1_accuracy_pct=60.0,
            tier1_cost_per_task_usd=0.01,
            tier2_accuracy_pct=80.0,
            tier2_cost_per_task_usd=0.02,
            escalation_rates=[0.5],
            router_selectivity=1.5,
        )
    with pytest.raises(ValueError):
        simulate_cascade_router(
            tier1_accuracy_pct=60.0,
            tier1_cost_per_task_usd=0.01,
            tier2_accuracy_pct=80.0,
            tier2_cost_per_task_usd=0.02,
            escalation_rates=[1.2],
        )
