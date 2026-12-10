"""Rank-reversal-free procurement TOPSIS, win probabilities, TCO & cascade models for v3."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from engine.schemas_v3 import EvidenceTier

_TIER_ORDER: dict[EvidenceTier, int] = {"A": 4, "B": 3, "C": 2, "D": 1}
_Z_95 = 1.959963984540054


@dataclass(frozen=True)
class TopsisCriterion:
    """Criterion specification with fixed domain bounds to guarantee rank-reversal invariance."""

    name: str
    weight: float
    ideal_best: float
    ideal_worst: float
    direction: Literal["benefit", "cost"] = "benefit"


def _normalize_fixed_criterion(value: float, spec: TopsisCriterion) -> float:
    span = spec.ideal_best - spec.ideal_worst
    if span == 0.0:
        return 1.0
    if spec.direction == "benefit":
        raw = (value - spec.ideal_worst) / span
    else:
        raw = (spec.ideal_worst - value) / span
    return max(0.0, min(1.0, float(raw)))


def _gate_failures(
    cand: dict[str, Any],
    *,
    require_hipaa_baa: bool,
    require_vision: bool,
    require_tool_calling: bool,
    max_vram_gb: float | None,
    min_evidence_tier: EvidenceTier | None,
) -> list[str]:
    reasons: list[str] = []
    if require_hipaa_baa and cand.get("hipaa_baa_posture") not in (
        "enterprise_api",
        "self_host_only",
    ):
        reasons.append("missing_hipaa_baa")
    if require_vision and not bool(cand.get("vision_capable", False)):
        reasons.append("missing_vision")
    if require_tool_calling and not bool(cand.get("tool_calling_capable", False)):
        reasons.append("missing_tool_calling")
    if max_vram_gb is not None:
        vram = cand.get("vram_gb")
        if not bool(cand.get("open_weight", False)) or vram is None or float(vram) > max_vram_gb:
            reasons.append(f"exceeds_max_vram_{max_vram_gb}gb")
    if min_evidence_tier is not None:
        tier = cand.get("evidence_tier")
        if tier not in _TIER_ORDER or _TIER_ORDER[tier] < _TIER_ORDER[min_evidence_tier]:
            reasons.append(f"below_min_evidence_tier_{min_evidence_tier}")
    return reasons


def rank_models_fixed_ideal_topsis(
    candidates: list[dict[str, Any]],
    criteria: list[TopsisCriterion],
    *,
    require_hipaa_baa: bool = False,
    require_vision: bool = False,
    require_tool_calling: bool = False,
    max_vram_gb: float | None = None,
    min_evidence_tier: EvidenceTier | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Rank feasible models via Fixed-Ideal TOPSIS with zero dependence on peer extremes."""
    total_w = sum(max(0.0, float(c.weight)) for c in criteria)
    norm_weights = [
        (max(0.0, float(c.weight)) / total_w) if total_w > 0.0 else 0.0 for c in criteria
    ]

    feasible: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for cand in candidates:
        mid = str(cand["model_id"])
        reasons = _gate_failures(
            cand,
            require_hipaa_baa=require_hipaa_baa,
            require_vision=require_vision,
            require_tool_calling=require_tool_calling,
            max_vram_gb=max_vram_gb,
            min_evidence_tier=min_evidence_tier,
        )
        missing_criteria = [c.name for c in criteria if cand.get(c.name) is None]
        if missing_criteria:
            reasons.extend(f"missing_criterion_{name}" for name in missing_criteria)

        if reasons:
            excluded.append({"model_id": mid, "reasons": reasons})
            continue

        norm_vals: dict[str, float] = {}
        d_pos_sq = 0.0
        d_neg_sq = 0.0
        for spec, w in zip(criteria, norm_weights, strict=True):
            nv = _normalize_fixed_criterion(float(cand[spec.name]), spec)
            norm_vals[spec.name] = round(nv, 4)
            d_pos_sq += (w * (1.0 - nv)) ** 2
            d_neg_sq += (w * nv) ** 2

        d_pos = math.sqrt(d_pos_sq)
        d_neg = math.sqrt(d_neg_sq)
        denom = d_pos + d_neg
        closeness = (d_neg / denom) if denom > 0.0 else 0.0
        feasible.append(
            {
                "model_id": mid,
                "closeness": round(closeness, 6),
                "d_pos": round(d_pos, 6),
                "d_neg": round(d_neg, 6),
                "normalized": norm_vals,
            }
        )

    feasible.sort(key=lambda row: (-row["closeness"], row["model_id"]))
    for rank, row in enumerate(feasible, start=1):
        row["rank"] = rank
    excluded.sort(key=lambda row: row["model_id"])
    return {"feasible_ranked": feasible, "excluded": excluded}


def bootstrap_win_probabilities(
    models: list[dict[str, Any]],
    baseline_model_id: str,
    *,
    n_draws: int = 1000,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Estimate P(model > baseline) and 95th-percentile minimax regret from CI intervals."""
    if n_draws < 1:
        raise ValueError("n_draws must be >= 1")
    by_id = {str(m["model_id"]): m for m in models}
    if baseline_model_id not in by_id:
        raise ValueError(f"baseline_model_id '{baseline_model_id}' not found in models")

    ordered_ids = sorted(by_id.keys())
    rng = np.random.default_rng(seed)
    draws: dict[str, np.ndarray] = {}

    for mid in ordered_ids:
        row = by_id[mid]
        mean_val = float(row["mean_index"])
        sigma = max(0.0, (float(row["ci_high"]) - float(row["ci_low"])) / (2.0 * _Z_95))
        draws[mid] = (
            rng.normal(loc=mean_val, scale=sigma, size=n_draws)
            if sigma > 0.0
            else np.full(n_draws, mean_val, dtype=float)
        )

    matrix = np.column_stack([draws[mid] for mid in ordered_ids])
    best_per_draw = np.max(matrix, axis=1)
    baseline_draws = draws[baseline_model_id]

    out: list[dict[str, Any]] = []
    for idx, mid in enumerate(ordered_ids):
        col = matrix[:, idx]
        p_win = float(np.mean(col > baseline_draws))
        regret_95 = float(np.percentile(best_per_draw - col, 95))
        out.append(
            {
                "model_id": mid,
                "mean_index": round(float(by_id[mid]["mean_index"]), 4),
                "p_beats_baseline": round(p_win, 4),
                "minimax_regret": round(regret_95, 4),
            }
        )

    out.sort(key=lambda row: (-row["p_beats_baseline"], row["minimax_regret"], row["model_id"]))
    return out


def simulate_clinical_tco(
    *,
    monthly_tasks: int,
    accuracy_pct: float,
    flag_rate_pct: float,
    clinician_review_cost_usd: float,
    input_tokens_per_task: int = 0,
    answer_tokens_per_task: int = 0,
    reasoning_tokens_per_task: int = 0,
    input_cost_per_1m_usd: float | None = None,
    output_cost_per_1m_usd: float | None = None,
    gpu_count: int | None = None,
    gpu_hourly_usd: float | None = None,
    hours_per_month: float = 730.0,
) -> dict[str, float | None]:
    """Compute monthly clinical Total Cost of Ownership under API or self-hosted GPU pricing."""
    if monthly_tasks < 1:
        raise ValueError("monthly_tasks must be >= 1")
    if not (0.0 <= accuracy_pct <= 100.0):
        raise ValueError("accuracy_pct must be within [0.0, 100.0]")
    if not (0.0 <= flag_rate_pct <= 100.0):
        raise ValueError("flag_rate_pct must be within [0.0, 100.0]")
    if clinician_review_cost_usd < 0.0:
        raise ValueError("clinician_review_cost_usd must be >= 0.0")

    reasoning_cost_usd = 0.0
    if gpu_count is not None and gpu_hourly_usd is not None:
        if gpu_count < 1 or gpu_hourly_usd < 0.0 or hours_per_month <= 0.0:
            raise ValueError("Invalid GPU parameters")
        monthly_inference = float(gpu_count) * float(gpu_hourly_usd) * float(hours_per_month)
    elif input_cost_per_1m_usd is not None and output_cost_per_1m_usd is not None:
        if input_cost_per_1m_usd < 0.0 or output_cost_per_1m_usd < 0.0:
            raise ValueError("API token prices must be >= 0.0")
        in_cost = (monthly_tasks * max(0, input_tokens_per_task) / 1_000_000.0) * (
            input_cost_per_1m_usd
        )
        ans_cost = (monthly_tasks * max(0, answer_tokens_per_task) / 1_000_000.0) * (
            output_cost_per_1m_usd
        )
        reasoning_cost_usd = (
            monthly_tasks * max(0, reasoning_tokens_per_task) / 1_000_000.0
        ) * output_cost_per_1m_usd
        monthly_inference = in_cost + ans_cost + reasoning_cost_usd
    else:
        raise ValueError("Provide either API token rates or GPU hourly hosting rates")

    monthly_review = monthly_tasks * (flag_rate_pct / 100.0) * clinician_review_cost_usd
    monthly_total = monthly_inference + monthly_review
    cost_per_task = monthly_total / monthly_tasks
    correct_tasks = monthly_tasks * (accuracy_pct / 100.0)
    cost_per_correct: float | None = (
        round(monthly_total / correct_tasks, 6) if correct_tasks > 0.0 else None
    )
    reasoning_share = (
        round((reasoning_cost_usd / monthly_inference) * 100.0, 4)
        if monthly_inference > 0.0
        else 0.0
    )

    return {
        "monthly_inference_cost_usd": round(monthly_inference, 4),
        "monthly_clinician_review_cost_usd": round(monthly_review, 4),
        "monthly_total_cost_usd": round(monthly_total, 4),
        "cost_per_task_usd": round(cost_per_task, 6),
        "cost_per_correct_decision_usd": cost_per_correct,
        "reasoning_token_cost_share_pct": reasoning_share,
    }


def simulate_cascade_router(
    *,
    tier1_accuracy_pct: float,
    tier1_cost_per_task_usd: float,
    tier2_accuracy_pct: float,
    tier2_cost_per_task_usd: float,
    escalation_rates: list[float],
    router_selectivity: float = 0.5,
) -> list[dict[str, float | None]]:
    """Simulate a two-tier Tier-1 -> Tier-2 clinical routing cascade across escalation rates."""
    if not (0.0 <= tier1_accuracy_pct <= 100.0 and 0.0 <= tier2_accuracy_pct <= 100.0):
        raise ValueError("Accuracies must be within [0.0, 100.0]")
    if tier1_cost_per_task_usd < 0.0 or tier2_cost_per_task_usd < 0.0:
        raise ValueError("Costs per task must be >= 0.0")
    if not (0.0 <= router_selectivity <= 1.0):
        raise ValueError("router_selectivity must be within [0.0, 1.0]")

    a1 = tier1_accuracy_pct / 100.0
    a2 = tier2_accuracy_pct / 100.0
    err1 = 1.0 - a1

    results: list[dict[str, float | None]] = []
    for esc in escalation_rates:
        if not (0.0 <= esc <= 1.0):
            raise ValueError("Each escalation rate must be within [0.0, 1.0]")

        random_blended = (1.0 - esc) * a1 + esc * a2
        oracle_blended = (a1 + esc * a2) if esc <= err1 else ((1.0 - esc) + esc * a2)
        blended_acc_pct = (
            (1.0 - router_selectivity) * random_blended + router_selectivity * oracle_blended
        ) * 100.0

        blended_cost = tier1_cost_per_task_usd + esc * tier2_cost_per_task_usd
        savings_pct: float | None = (
            round(((tier2_cost_per_task_usd - blended_cost) / tier2_cost_per_task_usd) * 100.0, 4)
            if tier2_cost_per_task_usd > 0.0
            else None
        )
        retention_pct: float | None = (
            round((blended_acc_pct / tier2_accuracy_pct) * 100.0, 4)
            if tier2_accuracy_pct > 0.0
            else None
        )

        results.append(
            {
                "escalation_rate": round(float(esc), 4),
                "blended_accuracy_pct": round(blended_acc_pct, 4),
                "blended_cost_per_task_usd": round(blended_cost, 6),
                "cost_savings_vs_tier2_pct": savings_pct,
                "accuracy_retention_vs_tier2_pct": retention_pct,
            }
        )
    return results
