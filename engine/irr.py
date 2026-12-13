"""Inter-rater reliability (IRR) metrics for dual-coding benchmark audits."""

from __future__ import annotations

from typing import Literal

import numpy as np


def weighted_cohens_kappa(
    rater_a: list[float],
    rater_b: list[float],
    *,
    weights: Literal["linear", "quadratic"] = "quadratic",
    scale_min: float = 0.0,
    scale_max: float = 10.0,
) -> float:
    """Compute weighted Cohen's kappa across ratings on [scale_min, scale_max]."""
    if len(rater_a) != len(rater_b) or len(rater_a) < 2:
        raise ValueError("rater_a and rater_b must have identical length >= 2")
    if scale_max <= scale_min:
        raise ValueError("scale_max must be > scale_min")
    if weights not in ("linear", "quadratic"):
        raise ValueError("weights must be 'linear' or 'quadratic'")

    a = np.asarray(rater_a, dtype=float)
    b = np.asarray(rater_b, dtype=float)
    if np.any((a < scale_min) | (a > scale_max)) or np.any((b < scale_min) | (b > scale_max)):
        raise ValueError(f"All ratings must lie within [{scale_min}, {scale_max}]")

    span = float(scale_max - scale_min)
    diff_obs = np.abs(a - b) / span
    diff_exp = np.abs(a[:, None] - b[None, :]) / span

    if weights == "quadratic":
        d_obs = float(np.mean(diff_obs**2))
        d_exp = float(np.mean(diff_exp**2))
    else:
        d_obs = float(np.mean(diff_obs))
        d_exp = float(np.mean(diff_exp))

    if d_exp == 0.0:
        return 1.0 if d_obs == 0.0 else 0.0
    return round(1.0 - (d_obs / d_exp), 4)


def icc_two_way_agreement(ratings_matrix: list[list[float]]) -> float:
    """Compute ICC(2,1) two-way random effects, absolute agreement, single measures."""
    n = len(ratings_matrix)
    if n < 2:
        raise ValueError("ratings_matrix must have >= 2 subjects (rows)")
    k = len(ratings_matrix[0])
    if k < 2:
        raise ValueError("ratings_matrix must have >= 2 raters (columns)")
    for row in ratings_matrix:
        if len(row) != k:
            raise ValueError("All rows in ratings_matrix must have identical rater count")

    mat = np.asarray(ratings_matrix, dtype=float)
    row_means = np.mean(mat, axis=1, keepdims=True)
    col_means = np.mean(mat, axis=0, keepdims=True)
    grand_mean = float(np.mean(mat))

    ss_rows = float(k * np.sum((row_means - grand_mean) ** 2))
    ss_cols = float(n * np.sum((col_means - grand_mean) ** 2))
    ss_err = float(np.sum((mat - row_means - col_means + grand_mean) ** 2))

    ms_rows = ss_rows / (n - 1)
    ms_cols = ss_cols / (k - 1)
    ms_err = ss_err / ((n - 1) * (k - 1))

    denom = ms_rows + (k - 1) * ms_err + (k / n) * (ms_cols - ms_err)
    if denom <= 0.0:
        return 1.0 if ms_rows == 0.0 and ms_err == 0.0 else 0.0
    icc = (ms_rows - ms_err) / denom
    return round(float(icc), 4)
