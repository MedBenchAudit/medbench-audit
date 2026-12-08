"""Institutional Policy Presets and Dirichlet rubric-weight Tier Stability engine."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

import numpy as np

from engine.scoring.v1 import (
    CONTAMINATION_PRIVACY_MAX,
    HARNESS_VARIANCE_PP,
    SATURATION_MARGIN,
    VETO_CAP,
    VETO_THRESHOLD,
    WEIGHTS,
    round_half_up,
    tier_for,
)

TIER_LABELS: tuple[str, ...] = ("S", "A", "B", "C", "D")
DIRICHLET_CONCENTRATION: float = 20.0
DIRICHLET_DRAWS: int = 1000
DIRICHLET_SEED: int = 42

POLICY_PRESETS: dict[str, dict[str, Any]] = {
    "balanced_default": {
        "label": "Balanced Default",
        "description": "Canonical MedBench Audit 6-axis institutional weighting.",
        "weights": dict(WEIGHTS),
    },
    "hospital_deployment": {
        "label": "Hospital Deployment",
        "description": "Strict leak resistance and elevated clinical harm sensitivity.",
        "weights": {
            "privacy": 0.30,
            "originality": 0.20,
            "freshness": 0.15,
            "grading": 0.15,
            "safety": 0.15,
            "scope": 0.05,
        },
    },
    "frontier_research": {
        "label": "Frontier Research",
        "description": "De-duplicated clinical realism and post-cutoff freshness emphasis.",
        "weights": {
            "privacy": 0.20,
            "originality": 0.25,
            "freshness": 0.20,
            "grading": 0.20,
            "safety": 0.05,
            "scope": 0.10,
        },
    },
}


@dataclass(frozen=True)
class BenchmarkStabilityInput:
    slug: str
    name: str
    axis_scores: dict[str, float]
    status: str
    latest_sota: float | None
    noise_ceiling_low: float | None
    max_harness_discrepancy_pp: float | None
    has_contamination_event: bool
    saturated_override: bool = False
    exclude_from_true_index_pool: bool = False


def score_benchmark_with_weights(
    item: BenchmarkStabilityInput, weights: dict[str, float]
) -> dict[str, Any]:
    """Score one active benchmark under custom 6-axis weights with identical v1 veto rules."""
    raw = round(sum(float(weights[ax]) * float(item.axis_scores[ax]) for ax in WEIGHTS), 4)
    veto_flags: list[str] = []
    cap_triggered = False

    if float(item.axis_scores["privacy"]) <= VETO_THRESHOLD:
        veto_flags.append("PUBLIC_LEAK_CAP")
        cap_triggered = True
    if float(item.axis_scores["grading"]) <= VETO_THRESHOLD:
        veto_flags.append("GRADING_VALIDITY_CAP")
        cap_triggered = True

    effective_raw = min(raw, VETO_CAP) if cap_triggered else raw
    effective_score = round_half_up(effective_raw, 1)
    tier = tier_for(effective_score)

    sat_threshold = (
        round(item.noise_ceiling_low - SATURATION_MARGIN, 4)
        if item.noise_ceiling_low is not None
        else None
    )
    ceiling_saturated = (
        sat_threshold is not None
        and item.latest_sota is not None
        and item.latest_sota >= sat_threshold
    )
    if item.status == "retired":
        health_status = "RETIRED"
        veto_flags.append("SATURATED_CEILING")
    elif item.status == "saturated" or item.saturated_override or ceiling_saturated:
        health_status = "SATURATED"
        veto_flags.append("SATURATED_CEILING")
    else:
        health_status = "ACTIVE"

    if (
        item.max_harness_discrepancy_pp is not None
        and abs(item.max_harness_discrepancy_pp) >= HARNESS_VARIANCE_PP
    ):
        veto_flags.append("HIGH_HARNESS_VARIANCE")

    contaminated = (
        float(item.axis_scores["privacy"]) <= CONTAMINATION_PRIVACY_MAX
        or item.has_contamination_event
    )
    in_clean_pool = (
        not item.exclude_from_true_index_pool
        and tier in ("S", "A")
        and health_status == "ACTIVE"
        and not contaminated
    )

    return {
        "slug": item.slug,
        "name": item.name,
        "raw_composite": raw,
        "effective_score": effective_score,
        "tier": tier,
        "veto_capped": cap_triggered,
        "veto_flags": veto_flags,
        "health_status": health_status,
        "contaminated": contaminated,
        "in_clean_pool": in_clean_pool,
    }


def sample_dirichlet_weights(
    base_weights: dict[str, float] = WEIGHTS,
    concentration: float = DIRICHLET_CONCENTRATION,
    n_draws: int = DIRICHLET_DRAWS,
    seed: int = DIRICHLET_SEED,
) -> list[dict[str, float]]:
    """Sample deterministic Dirichlet(concentration * base_weights) rubric weight vectors."""
    rng = random.Random(seed)
    axes = tuple(WEIGHTS.keys())
    draws: list[dict[str, float]] = []
    for _ in range(n_draws):
        gammas = [rng.gammavariate(concentration * float(base_weights[ax]), 1.0) for ax in axes]
        total = sum(gammas)
        draws.append({ax: g / total for ax, g in zip(axes, gammas, strict=True)})
    return draws


def compute_stability_report(
    items: list[BenchmarkStabilityInput],
    concentration: float = DIRICHLET_CONCENTRATION,
    n_draws: int = DIRICHLET_DRAWS,
    seed: int = DIRICHLET_SEED,
) -> dict[str, Any]:
    """Evaluate 3 Institutional Policy Presets & Dirichlet Tier Stability % per benchmark."""
    ordered = sorted(items, key=lambda x: x.slug)

    presets_out: dict[str, dict[str, Any]] = {}
    for key, spec in POLICY_PRESETS.items():
        rows = [score_benchmark_with_weights(item, spec["weights"]) for item in ordered]
        rows.sort(key=lambda r: (-r["effective_score"], -r["raw_composite"], r["slug"]))
        for rank, row in enumerate(rows, start=1):
            row["rank"] = rank
        clean_slugs = sorted(r["slug"] for r in rows if r["in_clean_pool"])
        presets_out[key] = {
            "label": spec["label"],
            "description": spec["description"],
            "weights": dict(spec["weights"]),
            "clean_pool_count": len(clean_slugs),
            "clean_pool_slugs": clean_slugs,
            "benchmarks": rows,
        }

    weight_draws = sample_dirichlet_weights(
        WEIGHTS, concentration=concentration, n_draws=n_draws, seed=seed
    )
    bench_stability: list[dict[str, Any]] = []
    for item in ordered:
        base = score_benchmark_with_weights(item, WEIGHTS)
        tier_counts = {t: 0 for t in TIER_LABELS}
        same_tier = 0
        clean_count = 0
        scores: list[float] = []
        for w in weight_draws:
            scored = score_benchmark_with_weights(item, w)
            t = scored["tier"]
            tier_counts[t] += 1
            if t == base["tier"]:
                same_tier += 1
            if scored["in_clean_pool"]:
                clean_count += 1
            scores.append(float(scored["effective_score"]))

        p05, p95 = np.percentile(np.asarray(scores, dtype=np.float64), [5.0, 95.0])
        bench_stability.append(
            {
                "slug": item.slug,
                "name": item.name,
                "baseline_tier": base["tier"],
                "baseline_score": base["effective_score"],
                "baseline_in_clean_pool": base["in_clean_pool"],
                "veto_capped": base["veto_capped"],
                "tier_stability_pct": round(100.0 * same_tier / n_draws, 2),
                "clean_pool_stability_pct": round(100.0 * clean_count / n_draws, 2),
                "tier_counts": tier_counts,
                "tier_distribution": {
                    t: round(tier_counts[t] / n_draws, 4) for t in TIER_LABELS
                },
                "score_p05": round(float(p05), 2),
                "score_p95": round(float(p95), 2),
            }
        )

    return {
        "schema_version": 2,
        "method": "dirichlet_rubric_perturbation",
        "seed": seed,
        "n_draws": n_draws,
        "concentration": concentration,
        "baseline_weights": dict(WEIGHTS),
        "presets": presets_out,
        "benchmarks": bench_stability,
    }
