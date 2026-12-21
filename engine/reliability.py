"""Deterministic multi-run reliability, calibration & permutation sensitivity engine."""

from __future__ import annotations

import math
from typing import Any


def compute_unbiased_pass_metrics(*, n: int, c: int, k: int) -> dict[str, Any]:
    """Compute exact combinatorial unbiased pass@k and pass^k vs. plug-in (c/n)^k."""
    if n < 1 or k < 1 or k > n or c < 0 or c > n:
        raise ValueError(f"Invalid (n={n}, c={c}, k={k}); require 0 <= c <= n and 1 <= k <= n")
    denom = math.comb(n, k)
    pass_at_1 = c / n
    pass_at_k = 1.0 - (math.comb(n - c, k) / denom) if (n - c) >= k else 1.0
    pass_pow_k_unbiased = (math.comb(c, k) / denom) if c >= k else 0.0
    plugin_pow_k = pass_at_1**k
    inflation = (plugin_pow_k / pass_pow_k_unbiased) if pass_pow_k_unbiased > 0.0 else None
    return {
        "n": n,
        "c": c,
        "k": k,
        "pass_at_1": round(pass_at_1, 6),
        "pass_at_k_unbiased": round(pass_at_k, 6),
        "pass_pow_k_unbiased": round(pass_pow_k_unbiased, 6),
        "plugin_pass_pow_k": round(plugin_pow_k, 6),
        "plugin_inflation_ratio": round(inflation, 4) if inflation is not None else None,
    }


def compute_calibration_metrics(
    *,
    probs: list[float],
    labels: list[int],
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute exact equal-width ECE, Brier score, clipped NLL, and zero-prob error rate."""
    if len(probs) != len(labels) or not probs:
        raise ValueError("probs and labels must be non-empty lists of equal length")
    eps = 1e-15
    n = len(probs)
    brier_sum = 0.0
    nll_sum = 0.0
    zero_prob_true = 0
    total_true = 0
    bins: list[list[tuple[float, int]]] = [[] for _ in range(n_bins)]

    for p_raw, y_raw in zip(probs, labels, strict=True):
        p = min(max(float(p_raw), 0.0), 1.0)
        y = 1 if int(y_raw) != 0 else 0
        brier_sum += (p - y) ** 2
        pc = min(max(p, eps), 1.0 - eps)
        nll_sum += -(y * math.log(pc) + (1 - y) * math.log(1.0 - pc))
        if y == 1:
            total_true += 1
            if p <= 0.01:
                zero_prob_true += 1
        idx = min(int(p * n_bins), n_bins - 1)
        bins[idx].append((p, y))

    ece = 0.0
    for bucket in bins:
        if bucket:
            avg_p = sum(x[0] for x in bucket) / len(bucket)
            avg_y = sum(x[1] for x in bucket) / len(bucket)
            ece += (len(bucket) / n) * abs(avg_p - avg_y)

    zero_rate = (zero_prob_true / total_true) if total_true > 0 else 0.0
    return {
        "n_items": n,
        "ece_10bin": round(ece, 6),
        "brier_score": round(brier_sum / n, 6),
        "nll": round(nll_sum / n, 6),
        "zero_prob_true_dx_rate": round(zero_rate, 6),
    }


def compute_option_rotation_delta(
    *,
    option_perm_dist: float,
    repeat_run_dist: float | None,
    re_acc: float | None = None,
    re_con: float | None = None,
) -> dict[str, Any]:
    """Compute noise-controlled option-rotation sensitivity delta."""
    if repeat_run_dist is None:
        return {
            "status": "UNCONTROLLED_SINGLE_PAIR_PERMUTATION",
            "option_perm_dist": round(float(option_perm_dist), 6),
            "repeat_run_dist": None,
            "net_perm_sensitivity_delta": None,
            "re_acc": re_acc,
            "re_con": re_con,
        }
    delta = float(option_perm_dist) - float(repeat_run_dist)
    return {
        "status": "OK",
        "option_perm_dist": round(float(option_perm_dist), 6),
        "repeat_run_dist": round(float(repeat_run_dist), 6),
        "net_perm_sensitivity_delta": round(delta, 6),
        "re_acc": re_acc,
        "re_con": re_con,
    }
