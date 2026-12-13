"""Exhaustive unit tests for engine/forensics.py (100.00% line coverage)."""

from __future__ import annotations

import datetime

from engine.forensics import (
    _ols_pp_per_quarter,
    _parse_iso_date,
    classify_retirement_status,
    compute_coverage_gaps,
    compute_frontier_velocity,
    compute_judge_bias_audit,
    compute_upgrade_regressions,
    compute_workflow_open_vs_closed_gaps,
    normalize_provider,
    resolve_judge_provider,
)


def test_normalize_and_resolve_judge_provider() -> None:
    assert normalize_provider(None) is None
    assert normalize_provider("   ") is None
    assert normalize_provider("Google Research") == "Google"
    assert normalize_provider("CustomLab") == "CustomLab"

    models = {
        "gpt-4-1": {"provider": "OpenAI", "model_name": "GPT-4.1", "open_weight": False},
        "mystery": {"provider": None, "model_name": "Mystery", "open_weight": True},
    }
    assert resolve_judge_provider(None, models) is None
    assert resolve_judge_provider("  ", models) is None
    assert resolve_judge_provider("gpt-4-1", models) == "OpenAI"
    assert resolve_judge_provider("mystery", models) is None
    assert resolve_judge_provider("claude-opus-5", models) == "Anthropic"
    assert resolve_judge_provider("gemini-3-flash", models) == "Google"
    assert resolve_judge_provider("unknown-judge-x", models) is None


def test_compute_judge_bias_audit_and_power_gating() -> None:
    models = {
        "gpt-6": {"provider": "OpenAI", "model_name": "GPT-6", "open_weight": False},
        "gpt-5": {"provider": "OpenAI", "model_name": "GPT-5", "open_weight": False},
        "claude-5": {"provider": "Anthropic", "model_name": "Claude 5", "open_weight": False},
        "gemini-3": {"provider": "Google", "model_name": "Gemini 3", "open_weight": False},
        "orphan": {"provider": None, "model_name": "Orphan", "open_weight": True},
    }
    scores = [
        # Powered benchmark b1: 2 same-provider (OpenAI), 2 cross-provider
        {
            "model_id": "gpt-6",
            "benchmark_slug": "b1",
            "raw_score": 82.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        {
            "model_id": "gpt-5",
            "benchmark_slug": "b1",
            "raw_score": 78.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        {
            "model_id": "claude-5",
            "benchmark_slug": "b1",
            "raw_score": 74.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        {
            "model_id": "gemini-3",
            "benchmark_slug": "b1",
            "raw_score": 70.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        # Underpowered benchmark b2: 1 same, 1 cross -> mean_delta_pp must be None
        {
            "model_id": "gpt-6",
            "benchmark_slug": "b2",
            "raw_score": 60.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        {
            "model_id": "claude-5",
            "benchmark_slug": "b2",
            "raw_score": 55.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        # Unjudged / unresolved
        {
            "model_id": "orphan",
            "benchmark_slug": "b2",
            "raw_score": 50.0,
            "protocol_judge_model_id": "gpt-4.1",
        },
        {
            "model_id": "gpt-6",
            "benchmark_slug": "b3",
            "raw_score": 90.0,
            "protocol_judge_model_id": None,
        },
    ]
    res = compute_judge_bias_audit(scores, models, {"b1": {"benchmark_name": "Bench 1"}})
    assert res["per_score_flags"] == [True, True, False, False, True, False, None, None]
    assert res["global_summary"]["llm_judged_count"] == 6
    assert res["global_summary"]["same_provider_count"] == 3
    assert res["global_summary"]["cross_provider_count"] == 3
    assert res["global_summary"]["same_provider_exposure_pct"] == 50.0

    b1 = next(x for x in res["by_benchmark"] if x["benchmark_slug"] == "b1")
    assert b1["mean_delta_pp"] == 8.0
    b2 = next(x for x in res["by_benchmark"] if x["benchmark_slug"] == "b2")
    assert b2["mean_delta_pp"] is None

    empty = compute_judge_bias_audit([], models)
    assert empty["global_summary"]["same_provider_exposure_pct"] == 0.0


def test_compute_upgrade_regressions() -> None:
    models = {
        "m-v1": {"model_name": "M v1", "open_weight": False, "supersedes_model_id": None},
        "m-v2": {
            "model_name": "M v2",
            "open_weight": False,
            "supersedes_model_id": "m-v1",
            "model_family": "m",
        },
        "m-orphan": {
            "model_name": "M Orphan",
            "open_weight": False,
            "supersedes_model_id": "missing",
        },
    }
    benchmarks = {
        "b1": {"benchmark_name": "B1", "metric_family": "binomial_proportion"},
        "b2": {"benchmark_name": "B2", "metric_family": "rubric_score"},
    }
    scores = [
        # Duplicate score on b1 to exercise canonical selection
        {
            "model_id": "m-v1",
            "benchmark_slug": "b1",
            "raw_score": 70.0,
            "verification_source": "self_reported_blog",
            "run_type": "vendor_self_report",
            "evaluated_at": "2026-01-01",
            "n_runs": 1,
        },
        {
            "model_id": "m-v1",
            "benchmark_slug": "b1",
            "raw_score": 75.0,
            "verification_source": "independent_replication",
            "run_type": "independent",
            "evaluated_at": "2026-02-01",
            "n_runs": 1,
            "tokens_per_task_median": 1000,
            "latency_sec_median": 10.0,
            "cost_per_task_usd": 0.10,
        },
        {
            "model_id": "m-v2",
            "benchmark_slug": "b1",
            "raw_score": 72.0,
            "verification_source": "independent_replication",
            "run_type": "independent",
            "evaluated_at": "2026-03-01",
            "n_runs": 1,
            "reasoning_tokens_median": 2000,
            "answer_tokens_median": 500,
            "latency_sec_median": 25.0,
            "cost_per_task_usd": 0.20,
        },
        {
            "model_id": "m-v1",
            "benchmark_slug": "b2",
            "raw_score": 60.0,
            "reasoning_tokens_median": 500,
        },
        {
            "model_id": "m-v2",
            "benchmark_slug": "b2",
            "raw_score": 65.0,
            "tokens_per_task_median": None,
        },
    ]
    res = compute_upgrade_regressions(models, scores, benchmarks)
    assert res["pair_count"] == 2
    assert res["regression_count"] == 1
    assert res["token_bloat_count"] == 1
    top = res["comparisons"][0]
    assert top["benchmark_slug"] == "b1"
    assert top["score_delta_pp"] == -3.0
    assert top["tokens_ratio"] == 2.5
    assert top["regression_flag"] is True
    assert top["token_bloat_flag"] is True
    second = res["comparisons"][1]
    assert second["tokens_ratio"] is None


def test_compute_workflow_open_vs_closed_gaps() -> None:
    models = {
        "prop-1": {"model_name": "Prop 1", "open_weight": False},
        "prop-2": {"model_name": "Prop 2", "open_weight": False},
        "open-1": {"model_name": "Open 1", "open_weight": True},
        "open-2": {"model_name": "Open 2", "open_weight": True},
    }
    benchmarks = {
        "b-diag": {
            "benchmark_name": "Diag",
            "clinical_domain": "clinical_reasoning_diagnosis",
            "metric_family": "binomial_proportion",
        },
        "b-unpaired": {
            "benchmark_name": "Unpaired",
            "clinical_domain": "custom_domain",
            "metric_family": "rubric_score",
        },
    }
    scores = [
        {"model_id": "prop-1", "benchmark_slug": "b-diag", "raw_score": 80.0},
        {"model_id": "prop-2", "benchmark_slug": "b-diag", "raw_score": 85.0},
        {"model_id": "open-1", "benchmark_slug": "b-diag", "raw_score": 79.0},
        {"model_id": "open-2", "benchmark_slug": "b-diag", "raw_score": 76.0},
        {"model_id": "prop-1", "benchmark_slug": "b-unpaired", "raw_score": 70.0},
    ]
    res = compute_workflow_open_vs_closed_gaps(
        scores, models, benchmarks, {"b-diag": 4.0, "b-unpaired": None}
    )
    diag = next(d for d in res["domains"] if d["clinical_domain"] == "clinical_reasoning_diagnosis")
    assert diag["median_gap_pp"] == 6.0
    assert diag["benchmarks"][0]["exceeds_binomial_mde"] is True


def test_compute_coverage_gaps() -> None:
    benches = [
        {
            "clinical_domain": "clinical_reasoning_diagnosis",
            "geographic_region": "us_centric",
            "regulatory_risk_tier": "clinical_decision_support",
            "has_demographic_subgroups": True,
            "has_adversarial_sycophancy": False,
            "pediatric_included": True,
            "languages": "en",
        },
        {
            "clinical_domain": "safety_ethics_hallucination",
            "geographic_region": "east_asia",
            "regulatory_risk_tier": "autonomous_order_high_risk",
            "has_demographic_subgroups": False,
            "has_adversarial_sycophancy": True,
            "pediatric_included": False,
            "languages": ["ko", "en"],
        },
    ]
    res = compute_coverage_gaps(benches)
    assert res["total_active_benchmarks"] == 2
    assert res["equity_counts"]["has_demographic_subgroups"] == 1
    assert res["equity_counts"]["has_adversarial_sycophancy"] == 1
    assert res["equity_counts"]["pediatric_included"] == 1
    assert res["equity_counts"]["non_english_count"] == 1
    assert res["equity_counts"]["english_only_count"] == 1
    assert len(res["white_space_gaps"]) > 0


def test_compute_frontier_velocity_and_retirement_status() -> None:
    models = {
        "p1": {"open_weight": False, "release_date": "2025-01-01"},
        "p2": {"open_weight": False, "release_date": "2025-06"},
        "p3": {"open_weight": False, "release_date": "2025-09-01"},
        "p4": {"open_weight": False, "release_date": "2025-12-01"},
        "o1": {"open_weight": True, "release_date": ""},
    }
    benchmarks = {"b1": {"benchmark_name": "B1"}, "b2": {"benchmark_name": "B2"}}
    scores = [
        {"model_id": "p1", "benchmark_slug": "b1", "raw_score": 50.0, "evaluated_at": "2025-01-01"},
        {
            "model_id": "p2",
            "benchmark_slug": "b1",
            "raw_score": 60.0,
            "evaluated_at": datetime.date(2025, 4, 1),
        },
        {
            "model_id": "p3",
            "benchmark_slug": "b1",
            "raw_score": 70.0,
            "evaluated_at": datetime.datetime(2025, 7, 1, 0, 0),
        },
        {"model_id": "p4", "benchmark_slug": "b1", "raw_score": 80.0, "evaluated_at": "2025-10-01"},
        {"model_id": "o1", "benchmark_slug": "b1", "raw_score": 65.0, "evaluated_at": "bad-date"},
        {
            "model_id": "unknown-m",
            "benchmark_slug": "b1",
            "raw_score": 99.0,
            "evaluated_at": "2026-01-01",
        },
        # Same-day points
        {"model_id": "p1", "benchmark_slug": "b2", "raw_score": 10.0, "evaluated_at": "2026-01-01"},
    ]
    assert _parse_iso_date(None) is None
    assert _parse_iso_date("2025-06") == datetime.date(2025, 6, 1)
    same_day = datetime.date(2026, 1, 1)
    assert (
        _ols_pp_per_quarter(
            [(same_day, 10.0), (same_day, 20.0), (same_day, 30.0), (same_day, 40.0)]
        )
        is None
    )

    res = compute_frontier_velocity(models, scores, benchmarks)
    b1 = next(b for b in res["benchmarks"] if b["benchmark_slug"] == "b1")
    assert b1["proprietary_sota_latest"] == 80.0
    assert (
        b1["proprietary_velocity_pp_per_quarter"] is not None
        and b1["proprietary_velocity_pp_per_quarter"] > 9.0
    )
    assert b1["open_weight_sota_latest"] is None
    b2 = next(b for b in res["benchmarks"] if b["benchmark_slug"] == "b2")
    assert b2["proprietary_velocity_pp_per_quarter"] is None

    assert classify_retirement_status(4.5, 5.0) == "saturated_baseline_only"
    assert classify_retirement_status(12.0, 1.5) == "saturated_baseline_only"
    assert classify_retirement_status(8.0, 5.0) == "approaching_ceiling"
    assert classify_retirement_status(15.0, 5.0) == "active_discriminating"
    assert classify_retirement_status(None, None) == "active_discriminating"
