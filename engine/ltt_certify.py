"""Two-tier deterministic finite-sample clinical risk control (Kotte + LTT binomial)."""

from __future__ import annotations

import math
from typing import Any

from scipy.stats import binom


def audit_kotte_feasibility(
    *,
    score_pct: float | None,
    metric_family: str | None,
    alpha: float,
    beta_budget: float = 0.20,
    loss_bound_m: float = 1.0,
) -> dict[str, Any]:
    """Tier 1 Kotte closed-form feasibility verdict for [0, 1] error-bounded suites."""
    if score_pct is None or metric_family not in ("binomial_proportion", "composite_or_f1"):
        return {
            "alpha": alpha,
            "beta_budget": beta_budget,
            "base_risk_mu": None,
            "beta_min_required": None,
            "verdict": "NOT_APPLICABLE_METRIC",
        }

    score_unit = min(max(float(score_pct) / 100.0, 0.0), 1.0)
    mu = 1.0 - score_unit
    denom = max(loss_bound_m - alpha, 1e-12)
    beta_min = max(0.0, (mu - alpha) / denom)

    if mu <= alpha:
        verdict = "ANSWERING_ALL_MEETS_ALPHA"
    elif mu > alpha + beta_budget * (loss_bound_m - alpha):
        verdict = "PROVABLY_IMPOSSIBLE"
    else:
        verdict = "NEEDS_ITEM_CALIBRATION"

    return {
        "alpha": alpha,
        "beta_budget": beta_budget,
        "base_risk_mu": round(mu, 6),
        "beta_min_required": round(beta_min, 6),
        "verdict": verdict,
    }


def certify_ltt_binomial(
    *,
    n_cal_items: int,
    n_answered_cal: int,
    n_errors_cal: int,
    alpha: float,
    delta: float = 0.05,
    n_hypotheses: int = 1,
    fresh_prospective_split_flag: bool = False,
) -> dict[str, Any]:
    """Tier 2 exact binomial Learn-Then-Test (LTT) certifier with Bonferroni control."""
    n_min = math.ceil(math.log(delta) / math.log(1.0 - alpha))
    delta_adj = delta / max(int(n_hypotheses), 1)
    if not fresh_prospective_split_flag:
        return {
            "certified_flag": False,
            "n_min_required": n_min,
            "p_value": None,
            "delta_adjusted": round(delta_adj, 6),
            "refusal_reason": "NON_PROSPECTIVE_SPLIT_REFUSED",
        }
    if n_cal_items < n_min or n_answered_cal <= 0:
        return {
            "certified_flag": False,
            "n_min_required": n_min,
            "p_value": None,
            "delta_adjusted": round(delta_adj, 6),
            "refusal_reason": "INSUFFICIENT_CALIBRATION_ITEMS",
        }

    p_val = float(binom.cdf(int(n_errors_cal), int(n_answered_cal), float(alpha)))
    certified = p_val <= delta_adj
    return {
        "certified_flag": certified,
        "n_min_required": n_min,
        "p_value": round(p_val, 8),
        "delta_adjusted": round(delta_adj, 6),
        "refusal_reason": None if certified else "P_VALUE_EXCEEDS_DELTA",
    }


def compute_team_complementarity_delta(
    *,
    score_human_alone: float,
    score_ai_alone: float,
    score_human_plus_ai: float,
) -> float:
    """Compute exact human-AI teaming complementarity delta."""
    return round(
        float(score_human_plus_ai) - max(float(score_human_alone), float(score_ai_alone)), 4
    )


def build_not_applicable_breakdown(
    canonical_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Group NOT_APPLICABLE_METRIC canonical pairs by metric_family and benchmark_slug."""
    reasons = {
        "rubric_score": (
            "Unbounded or continuous weighted clinician rubric scale (not [0,1] error)."
        ),
        "pairwise_win_rate": "Cohort-relative pairwise win rate (not standalone [0,1] accuracy).",
    }
    by_family: dict[str, int] = {}
    by_bench: dict[str, int] = {}
    total = 0
    for row in canonical_rows:
        fam = str(row.get("metric_family") or "unknown")
        if fam in ("binomial_proportion", "composite_or_f1"):
            continue
        slug = str(row.get("benchmark_slug") or "unknown")
        by_family[fam] = by_family.get(fam, 0) + 1
        by_bench[slug] = by_bench.get(slug, 0) + 1
        total += 1
    return {
        "total_not_applicable_pairs": total,
        "by_metric_family": dict(sorted(by_family.items())),
        "by_benchmark_slug": dict(sorted(by_bench.items())),
        "domain_reasons": {
            k: reasons.get(k, "Non-[0,1] error-bounded metric.") for k in sorted(by_family)
        },
    }
