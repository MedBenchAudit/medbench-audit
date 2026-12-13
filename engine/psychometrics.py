"""Statistical power, contamination timing, and latent-factor psychometrics for MedBench v3."""

from __future__ import annotations

import datetime
import math
from statistics import NormalDist
from typing import Any, Literal

import numpy as np

from engine.schemas_v3 import ContaminationWindow

_STANDARD_NORMAL = NormalDist(mu=0.0, sigma=1.0)
PowerTier = Literal["high_power", "moderate_power", "low_power"]


def wilson_ci(
    successes_or_rate: float,
    n: int,
    *,
    is_percentage: bool = True,
    z: float = 1.959963984540054,
) -> tuple[float, float]:
    """Return exact Wilson score confidence interval (0-100 scale if is_percentage else 0-1)."""
    if n <= 0:
        raise ValueError("n must be >= 1")
    if z <= 0.0:
        raise ValueError("z must be > 0")

    scale = 100.0 if is_percentage else 1.0
    if not (0.0 <= float(successes_or_rate) <= scale):
        raise ValueError(f"rate must be within [0.0, {scale}]")

    p = float(successes_or_rate) / scale
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p)) / n + z2 / (4.0 * n * n))) / denom

    low = max(0.0, min(1.0, center - half)) * scale
    high = max(0.0, min(1.0, center + half)) * scale
    return (round(low, 4), round(high, 4))


def minimum_detectable_effect(
    n: int,
    baseline_rate: float = 50.0,
    *,
    is_percentage: bool = True,
    alpha: float = 0.05,
    power: float = 0.80,
) -> float:
    """Compute two-sided two-proportion Minimum Detectable Effect (percentage points or 0-1)."""
    if n <= 0:
        raise ValueError("n must be >= 1")
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be in (0.0, 1.0)")
    if not (0.0 < power < 1.0):
        raise ValueError("power must be in (0.0, 1.0)")

    scale = 100.0 if is_percentage else 1.0
    if not (0.0 <= float(baseline_rate) <= scale):
        raise ValueError(f"baseline_rate must be within [0.0, {scale}]")

    p0 = float(baseline_rate) / scale
    z_alpha = _STANDARD_NORMAL.inv_cdf(1.0 - alpha / 2.0)
    z_beta = _STANDARD_NORMAL.inv_cdf(power)
    mde_prop = (z_alpha + z_beta) * math.sqrt((2.0 * p0 * (1.0 - p0)) / n)
    return round(mde_prop * scale, 4)


def power_tier(mde_pp: float) -> PowerTier:
    """Classify statistical discrimination power from Minimum Detectable Effect in pp."""
    if mde_pp <= 5.0:
        return "high_power"
    if mde_pp <= 10.0:
        return "moderate_power"
    return "low_power"


def classify_contamination_window(
    model_release_date: datetime.date | None,
    benchmark_public_release_date: datetime.date | None,
) -> ContaminationWindow:
    """Classify prospective vs. retrospective contamination exposure from release chronology."""
    if model_release_date is None or benchmark_public_release_date is None:
        return "unknown"
    if benchmark_public_release_date > model_release_date:
        return "prospective"
    return "retrospective"


def benchmark_discrimination_and_velocity(
    scores: list[float],
    history: list[tuple[datetime.date, float]] | None = None,
) -> dict[str, float | None]:
    """Compute top-10 IQR discrimination, ceiling headroom, and OLS saturation velocity."""
    if scores:
        top_scores = sorted(scores, reverse=True)[:10]
        ceiling_headroom = round(100.0 - float(top_scores[0]), 4)
        if len(top_scores) >= 4:
            q75, q25 = np.percentile(np.asarray(top_scores, dtype=float), [75, 25])
            top_k_iqr: float | None = round(float(q75 - q25), 4)
        else:
            top_k_iqr = None
    else:
        ceiling_headroom = None
        top_k_iqr = None

    velocity: float | None = None
    if history and len(history) >= 2:
        ordered = sorted(history, key=lambda item: item[0])
        t0 = ordered[0][0]
        quarters = np.asarray([(d - t0).days / 91.25 for d, _ in ordered], dtype=float)
        vals = np.asarray([float(v) for _, v in ordered], dtype=float)
        q_mean = float(np.mean(quarters))
        var_q = float(np.sum((quarters - q_mean) ** 2))
        if var_q > 0.0:
            v_mean = float(np.mean(vals))
            slope = float(np.sum((quarters - q_mean) * (vals - v_mean)) / var_q)
            velocity = round(slope, 4)

    return {
        "top_k_iqr": top_k_iqr,
        "ceiling_headroom_pp": ceiling_headroom,
        "saturation_velocity_pp_per_quarter": velocity,
    }


def _average_ranks(values: list[float]) -> np.ndarray:
    n = len(values)
    indexed = sorted(enumerate(values), key=lambda pair: pair[1])
    ranks = np.empty(n, dtype=float)
    pos = 0
    while pos < n:
        end = pos + 1
        while end < n and indexed[end][1] == indexed[pos][1]:
            end += 1
        avg_rank = 0.5 * ((pos + 1) + end)
        for k in range(pos, end):
            ranks[indexed[k][0]] = avg_rank
        pos = end
    return ranks


def inter_benchmark_spearman(
    matrix: dict[str, dict[str, float]],
    *,
    min_overlap: int = 3,
) -> dict[str, dict[str, float | None]]:
    """Compute pairwise Spearman rank correlation across sparse benchmark score columns."""
    slugs = sorted(matrix.keys())
    out: dict[str, dict[str, float | None]] = {s: {} for s in slugs}
    for i, si in enumerate(slugs):
        out[si][si] = 1.0
        for sj in slugs[i + 1 :]:
            common = sorted(set(matrix[si].keys()) & set(matrix[sj].keys()))
            if len(common) < min_overlap:
                rho: float | None = None
            else:
                rx = _average_ranks([float(matrix[si][m]) for m in common])
                ry = _average_ranks([float(matrix[sj][m]) for m in common])
                dx = rx - np.mean(rx)
                dy = ry - np.mean(ry)
                denom = float(math.sqrt(float(np.sum(dx * dx)) * float(np.sum(dy * dy))))
                rho = round(float(np.sum(dx * dy)) / denom, 4) if denom > 0.0 else None
            out[si][sj] = rho
            out[sj][si] = rho
    return out


def latent_factor_pca(
    matrix: dict[str, dict[str, float]],
    *,
    n_components: int = 2,
    min_models_per_benchmark: int = 3,
    max_imputed_fraction: float = 0.30,
    min_shared_models_for_pca: int = 5,
) -> dict[str, Any]:
    """Compute density-gated, sign-canonicalized SVD PCA loadings across benchmarks."""
    if n_components < 1:
        raise ValueError("n_components must be >= 1")
    if not (0.0 <= max_imputed_fraction <= 1.0):
        raise ValueError("max_imputed_fraction must be within [0.0, 1.0]")
    if min_shared_models_for_pca < 2:
        raise ValueError("min_shared_models_for_pca must be >= 2")

    eligible_slugs = sorted(
        slug for slug, scores in matrix.items() if len(scores) >= min_models_per_benchmark
    )
    model_ids = sorted({mid for slug in eligible_slugs for mid in matrix[slug]})

    if len(eligible_slugs) < 2 or len(model_ids) < min_shared_models_for_pca:
        return {
            "pca_status": "insufficient_density",
            "n_models": len(model_ids),
            "n_benchmarks": len(eligible_slugs),
            "benchmarks": eligible_slugs,
            "explained_variance_ratio": [],
            "loadings": {},
            "imputed_cell_fraction": 0.0,
            "reason": (
                f"Requires >= 2 benchmarks and >= {min_shared_models_for_pca} models "
                f"(found {len(eligible_slugs)} benchmarks, {len(model_ids)} models)."
            ),
        }

    n_rows = len(model_ids)
    n_cols = len(eligible_slugs)
    z_mat = np.zeros((n_rows, n_cols), dtype=float)
    missing_count = 0

    for j, slug in enumerate(eligible_slugs):
        col_scores = matrix[slug]
        observed = np.asarray([float(col_scores[m]) for m in model_ids if m in col_scores])
        mean_val = float(np.mean(observed))
        std_val = float(np.std(observed, ddof=0))
        for i, mid in enumerate(model_ids):
            if mid not in col_scores:
                missing_count += 1
                z_mat[i, j] = 0.0
            elif std_val > 0.0:
                z_mat[i, j] = (float(col_scores[mid]) - mean_val) / std_val
            else:
                z_mat[i, j] = 0.0

    imputed_frac = round(missing_count / (n_rows * n_cols), 4)
    if imputed_frac > max_imputed_fraction:
        return {
            "pca_status": "insufficient_density",
            "n_models": n_rows,
            "n_benchmarks": n_cols,
            "benchmarks": eligible_slugs,
            "explained_variance_ratio": [],
            "loadings": {},
            "imputed_cell_fraction": imputed_frac,
            "reason": (
                f"Imputed missingness ({imputed_frac:.1%}) exceeds maximum threshold "
                f"({max_imputed_fraction:.1%}); PCA loadings suppressed to avoid "
                "zero-imputation artifacts."
            ),
        }

    _, singular_values, vt = np.linalg.svd(z_mat, full_matrices=False)
    total_energy = float(np.sum(singular_values**2))

    if total_energy == 0.0:
        return {
            "pca_status": "degenerate_zero_variance",
            "n_models": n_rows,
            "n_benchmarks": n_cols,
            "benchmarks": eligible_slugs,
            "explained_variance_ratio": [],
            "loadings": {},
            "imputed_cell_fraction": imputed_frac,
            "reason": "All benchmark columns have zero variance.",
        }

    k_max = min(n_components, len(singular_values), n_cols)
    explained_ratio = [
        round(float((singular_values[k] ** 2) / total_energy), 4) for k in range(k_max)
    ]
    loadings: dict[str, list[float]] = {slug: [] for slug in eligible_slugs}

    for k in range(k_max):
        vec = vt[k].copy()
        anchor_idx = int(np.argmax(np.abs(vec)))
        if vec[anchor_idx] < 0.0:
            vec = -vec
        for j, slug in enumerate(eligible_slugs):
            loadings[slug].append(round(float(vec[j]), 4))

    return {
        "pca_status": "ok",
        "n_models": n_rows,
        "n_benchmarks": n_cols,
        "benchmarks": eligible_slugs,
        "explained_variance_ratio": explained_ratio,
        "loadings": loadings,
        "imputed_cell_fraction": imputed_frac,
        "reason": None,
    }


def dense_core_pca(
    matrix: dict[str, dict[str, float]],
    *,
    n_components: int = 2,
    min_benchmarks: int = 4,
    min_shared_models: int = 5,
    max_imputed_fraction: float = 0.30,
    max_candidates: int = 10,
) -> dict[str, Any]:
    """Identify the largest dense submatrix (<= max_imputed_fraction) and run PCA on it."""
    from itertools import combinations

    top_benches = sorted(matrix.items(), key=lambda item: (-len(item[1]), item[0]))[:max_candidates]
    top_slugs = [slug for slug, _ in top_benches]

    best_submatrix: dict[str, dict[str, float]] | None = None
    best_score = (-1, -1, -1.0)

    for k in range(len(top_slugs), min_benchmarks - 1, -1):
        min_obs_per_model = math.ceil((1.0 - max_imputed_fraction) * k)
        for comb in combinations(top_slugs, k):
            all_models = sorted({m for slug in comb for m in matrix[slug]})
            dense_models = [
                m
                for m in all_models
                if sum(1 for slug in comb if m in matrix[slug]) >= min_obs_per_model
            ]
            if len(dense_models) < min_shared_models:
                continue
            obs = sum(1 for m in dense_models for slug in comb if m in matrix[slug])
            miss_frac = 1.0 - (obs / (len(dense_models) * k))
            score = (len(dense_models) * k, k, -miss_frac)
            if score > best_score:
                best_score = score
                best_submatrix = {
                    slug: {m: matrix[slug][m] for m in dense_models if m in matrix[slug]}
                    for slug in comb
                }

    if best_submatrix is None:
        return {
            "pca_status": "insufficient_density",
            "n_models": 0,
            "n_benchmarks": 0,
            "benchmarks": [],
            "explained_variance_ratio": [],
            "loadings": {},
            "imputed_cell_fraction": 0.0,
            "reason": (
                f"No dense submatrix with >= {min_benchmarks} benchmarks, >= {min_shared_models} "
                f"models, and <= {max_imputed_fraction:.0%} missingness found."
            ),
        }

    return latent_factor_pca(
        best_submatrix,
        n_components=n_components,
        min_models_per_benchmark=min_shared_models,
        max_imputed_fraction=max_imputed_fraction,
        min_shared_models_for_pca=min_shared_models,
    )
