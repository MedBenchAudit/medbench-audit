"""Observed-only 1PL MAP-IRT (Rasch), MNAR sensitivity & power-gated DiD engine (Sprint 3).

Pure, deterministic NumPy/SciPy implementation:
- Zero random seeds
- Zero missing-cell imputation
- Exact analytical gradients and Laplace Hessian SEs
- Explicit refusal codes (``UNPLACED``, ``INSUFFICIENT_POWER``)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import spearmanr


def fit_1pl_map_irt(
    *,
    model_ids: list[str],
    benchmark_slugs: list[str],
    observed_scores: dict[tuple[str, str], float],
    sample_sizes: dict[str, int | None],
    placed_model_ids: set[str] | None = None,
    lambda_theta: float = 1.0,
    lambda_b: float = 1.0,
    effective_n_cap: int = 500,
    fallback_n: int = 100,
    init_params: np.ndarray | None = None,
    bt_ratings: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Fit strictly convex L2-regularized 1PL binomial MAP-IRT over observed cells."""
    core_models = sorted(
        m for m in model_ids if placed_model_ids is None or m in placed_model_ids
    )
    unplaced_models = sorted(
        m for m in model_ids if placed_model_ids is not None and m not in placed_model_ids
    )
    benches = sorted(set(benchmark_slugs))
    n_m = len(core_models)
    n_b = len(benches)
    m_idx = {m: i for i, m in enumerate(core_models)}
    b_idx = {b: j for j, b in enumerate(benches)}

    obs_list: list[tuple[int, int, float, float]] = []
    n_eff_by_bench: dict[str, dict[str, Any]] = {}
    for slug in benches:
        raw_n = sample_sizes.get(slug)
        if raw_n is not None and raw_n > 0:
            n_eff = float(min(int(raw_n), int(effective_n_cap)))
            n_src = "verified_capped" if raw_n > effective_n_cap else "verified"
        else:
            n_eff = float(fallback_n)
            n_src = "fallback_default"
        n_eff_by_bench[slug] = {"n_eff": int(n_eff), "n_source": n_src}

    for (mid, slug), score in sorted(observed_scores.items()):
        if mid in m_idx and slug in b_idx:
            p = min(max(float(score) / 100.0, 0.0), 1.0)
            n_eff = float(n_eff_by_bench[slug]["n_eff"])
            obs_list.append((m_idx[mid], b_idx[slug], p * n_eff, n_eff))

    if n_m == 0 or n_b == 0 or not obs_list:
        return {
            "status": "EMPTY_CORE",
            "effective_n_cap": effective_n_cap,
            "fallback_n": fallback_n,
            "lambda_theta": lambda_theta,
            "lambda_b": lambda_b,
            "spearman_vs_bt_v2": None,
            "median_theta_se": None,
            "placed_count": 0,
            "unplaced_count": len(model_ids),
            "models": [
                {
                    "model_id": m,
                    "status": "UNPLACED",
                    "theta": None,
                    "se": None,
                    "ci_low": None,
                    "ci_high": None,
                }
                for m in sorted(model_ids)
            ],
            "benchmarks": [],
        }

    rows_m = np.array([x[0] for x in obs_list], dtype=np.int64)
    rows_b = np.array([x[1] for x in obs_list], dtype=np.int64)
    k_arr = np.array([x[2] for x in obs_list], dtype=np.float64)
    n_arr = np.array([x[3] for x in obs_list], dtype=np.float64)

    def _loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        theta = params[:n_m]
        b = params[n_m:]
        eta = theta[rows_m] - b[rows_b]
        # Stable softplus log-likelihood: n * log(1 + exp(eta)) - k * eta
        softplus = np.logaddexp(0.0, eta)
        nll = float(np.sum(n_arr * softplus - k_arr * eta))
        reg = 0.5 * lambda_theta * float(np.dot(theta, theta)) + 0.5 * lambda_b * float(
            np.dot(b, b)
        )
        probs = expit(eta)
        diff = n_arr * probs - k_arr
        g_theta = lambda_theta * theta
        g_b = lambda_b * b
        np.add.at(g_theta, rows_m, diff)
        np.add.at(g_b, rows_b, -diff)
        return nll + reg, np.concatenate([g_theta, g_b])

    x0 = (
        np.asarray(init_params, dtype=np.float64)
        if init_params is not None
        else np.zeros(n_m + n_b, dtype=np.float64)
    )
    opt = minimize(_loss_and_grad, x0, jac=True, method="L-BFGS-B", options={"ftol": 1e-13})
    p_hat = opt.x
    theta_hat = p_hat[:n_m]
    b_hat = p_hat[n_m:]

    # Exact Laplace Hessian H = grad^2 L(theta_hat, b_hat)
    eta_hat = theta_hat[rows_m] - b_hat[rows_b]
    probs_hat = expit(eta_hat)
    w_arr = n_arr * probs_hat * (1.0 - probs_hat)
    dim = n_m + n_b
    hess = np.zeros((dim, dim), dtype=np.float64)
    for i in range(n_m):
        hess[i, i] = lambda_theta
    for j in range(n_b):
        hess[n_m + j, n_m + j] = lambda_b
    for idx in range(len(obs_list)):
        i = int(rows_m[idx])
        j = n_m + int(rows_b[idx])
        w = float(w_arr[idx])
        hess[i, i] += w
        hess[j, j] += w
        hess[i, j] -= w
        hess[j, i] -= w
    cov = np.linalg.inv(hess)
    se_all = np.sqrt(np.maximum(np.diag(cov), 0.0))
    se_theta = se_all[:n_m]
    se_b = se_all[n_m:]

    model_rows: list[dict[str, Any]] = []
    for i, m in enumerate(core_models):
        th = float(theta_hat[i])
        se = float(se_theta[i])
        model_rows.append(
            {
                "model_id": m,
                "status": "PLACED",
                "theta": round(th, 6),
                "se": round(se, 6),
                "ci_low": round(th - 1.96 * se, 6),
                "ci_high": round(th + 1.96 * se, 6),
            }
        )
    for m in unplaced_models:
        model_rows.append(
            {
                "model_id": m,
                "status": "UNPLACED",
                "theta": None,
                "se": None,
                "ci_low": None,
                "ci_high": None,
            }
        )

    bench_rows: list[dict[str, Any]] = []
    for j, slug in enumerate(benches):
        bj = float(b_hat[j])
        se = float(se_b[j])
        bench_rows.append(
            {
                "benchmark_slug": slug,
                "difficulty_b": round(bj, 6),
                "se": round(se, 6),
                "ci_low": round(bj - 1.96 * se, 6),
                "ci_high": round(bj + 1.96 * se, 6),
                "n_eff": n_eff_by_bench[slug]["n_eff"],
                "n_source": n_eff_by_bench[slug]["n_source"],
            }
        )

    rho_bt: float | None = None
    if bt_ratings is not None:
        common = [m for m in core_models if m in bt_ratings]
        if len(common) >= 3:
            t_vec = [float(theta_hat[m_idx[m]]) for m in common]
            bt_vec = [float(bt_ratings[m]) for m in common]
            r_val = float(spearmanr(t_vec, bt_vec).statistic)
            rho_bt = round(r_val, 4) if math.isfinite(r_val) else None

    return {
        "status": "OK",
        "effective_n_cap": effective_n_cap,
        "fallback_n": fallback_n,
        "lambda_theta": lambda_theta,
        "lambda_b": lambda_b,
        "converged": bool(opt.success),
        "n_observed_cells": len(obs_list),
        "placed_count": n_m,
        "unplaced_count": len(unplaced_models),
        "spearman_vs_bt_v2": rho_bt,
        "median_theta_se": round(float(np.median(se_theta)), 6),
        "models": model_rows,
        "benchmarks": bench_rows,
    }


def compute_mnar_sensitivity_bands(
    *,
    model_ids: list[str],
    benchmark_slugs: list[str],
    observed_scores: dict[tuple[str, str], float],
) -> list[dict[str, Any]]:
    """Compute observed-only mean and worst-case MNAR missingness bounds."""
    b_bounds: dict[str, tuple[float, float]] = {}
    for slug in benchmark_slugs:
        vals = [float(v) for (_, s), v in observed_scores.items() if s == slug]
        if vals:
            b_bounds[slug] = (min(vals), max(vals))

    total_b = len(b_bounds)
    out: list[dict[str, Any]] = []
    for mid in sorted(model_ids):
        obs_vals = [
            float(observed_scores[(mid, s)]) for s in b_bounds if (mid, s) in observed_scores
        ]
        if not obs_vals or total_b == 0:
            continue
        obs_sum = sum(obs_vals)
        miss_low = sum(b_bounds[s][0] for s in b_bounds if (mid, s) not in observed_scores)
        miss_high = sum(b_bounds[s][1] for s in b_bounds if (mid, s) not in observed_scores)
        out.append(
            {
                "model_id": mid,
                "n_observed": len(obs_vals),
                "n_missing": total_b - len(obs_vals),
                "observed_mean": round(obs_sum / len(obs_vals), 2),
                "mnar_lower": round((obs_sum + miss_low) / total_b, 2),
                "mnar_upper": round((obs_sum + miss_high) / total_b, 2),
            }
        )
    return out


def compute_contamination_did(
    *,
    prospective_deltas: list[float],
    retrospective_deltas: list[float],
    min_arm_n: int = 8,
) -> dict[str, Any]:
    """Power-gated Difference-in-Differences contamination lift estimator."""
    n_p = len(prospective_deltas)
    n_r = len(retrospective_deltas)
    if n_p < min_arm_n or n_r < min_arm_n:
        return {
            "status": "INSUFFICIENT_POWER",
            "n_prospective": n_p,
            "n_retrospective": n_r,
            "min_arm_n": min_arm_n,
            "lift_pp": None,
            "mde_80_pp": None,
        }

    p_arr = np.asarray(prospective_deltas, dtype=np.float64)
    r_arr = np.asarray(retrospective_deltas, dtype=np.float64)
    lift = float(np.mean(r_arr) - np.mean(p_arr))
    pooled_var = (
        (n_p - 1) * float(np.var(p_arr, ddof=1)) + (n_r - 1) * float(np.var(r_arr, ddof=1))
    ) / (n_p + n_r - 2)
    se = math.sqrt(max(pooled_var, 0.0) * (1.0 / n_p + 1.0 / n_r))
    # Two-sided alpha=0.05 (1.96), power=0.80 (0.8416) -> 2.8016 * SE
    mde_80 = 2.8016 * se
    return {
        "status": "OK",
        "n_prospective": n_p,
        "n_retrospective": n_r,
        "min_arm_n": min_arm_n,
        "lift_pp": round(lift, 4),
        "se_pp": round(se, 4),
        "mde_80_pp": round(mde_80, 4),
        "significant_at_05": bool(abs(lift) > 1.96 * se) if se > 0.0 else False,
    }


def _cluster_se(residuals: np.ndarray, clusters: list[str]) -> float:
    """Compute one-way Liang-Zeger-style cluster-robust SE for group mean residual."""
    n = len(residuals)
    if n <= 1:
        return 0.0
    sums: dict[str, float] = {}
    for r, c in zip(residuals, clusters, strict=True):
        sums[c] = sums.get(c, 0.0) + float(r)
    g = len(sums)
    if g <= 1:
        return 0.0
    var = (g / (g - 1)) * sum(s * s for s in sums.values()) / (n * n)
    return math.sqrt(max(var, 0.0))


def compute_cluster_robust_and_per_benchmark_did(
    *,
    records: list[dict[str, Any]],
    min_arm_n: int = 8,
) -> dict[str, Any]:
    """Two-way demeaned cluster-robust DiD plus power-gated per-benchmark DiD."""
    eligible = [
        r
        for r in records
        if r.get("contamination_window") in ("prospective", "retrospective")
        and r.get("raw_score") is not None
    ]
    prosp = [float(r["raw_score"]) for r in eligible if r["contamination_window"] == "prospective"]
    retro = [
        float(r["raw_score"]) for r in eligible if r["contamination_window"] == "retrospective"
    ]

    # Per-benchmark strict min_arm_n power gate
    by_bench: dict[str, tuple[list[float], list[float]]] = {}
    for r in eligible:
        slug = str(r["benchmark_slug"])
        p_l, r_l = by_bench.setdefault(slug, ([], []))
        if r["contamination_window"] == "prospective":
            p_l.append(float(r["raw_score"]))
        else:
            r_l.append(float(r["raw_score"]))

    per_benchmark_did: dict[str, dict[str, Any]] = {}
    for slug in sorted(by_bench):
        p_l, r_l = by_bench[slug]
        per_benchmark_did[slug] = compute_contamination_did(
            prospective_deltas=p_l,
            retrospective_deltas=r_l,
            min_arm_n=min_arm_n,
        )

    if len(prosp) < min_arm_n or len(retro) < min_arm_n:
        return {
            "cluster_robust_did": {
                "status": "INSUFFICIENT_POWER",
                "n_prospective": len(prosp),
                "n_retrospective": len(retro),
                "min_arm_n": min_arm_n,
                "lift_pp": None,
                "se_model_cluster": None,
                "se_benchmark_cluster": None,
                "conservative_cluster_se": None,
                "ci95_low": None,
                "ci95_high": None,
                "mde_80_pp": None,
            },
            "per_benchmark_did": per_benchmark_did,
        }

    # Two-way demean (model + benchmark fixed-effect residualization, deterministic 5 iters)
    y = np.asarray([float(r["raw_score"]) for r in eligible], dtype=np.float64)
    m_ids = [str(r["model_id"]) for r in eligible]
    b_ids = [str(r["benchmark_slug"]) for r in eligible]
    is_retro = np.asarray(
        [1.0 if r["contamination_window"] == "retrospective" else 0.0 for r in eligible],
        dtype=np.float64,
    )
    resid = y.copy()
    for _ in range(5):
        m_sum: dict[str, list[float]] = {}
        for val, mid in zip(resid, m_ids, strict=True):
            acc = m_sum.setdefault(mid, [0.0, 0.0])
            acc[0] += float(val)
            acc[1] += 1.0
        resid = np.asarray(
            [float(v) - m_sum[mid][0] / m_sum[mid][1] for v, mid in zip(resid, m_ids, strict=True)]
        )
        b_sum: dict[str, list[float]] = {}
        for val, bid in zip(resid, b_ids, strict=True):
            acc = b_sum.setdefault(bid, [0.0, 0.0])
            acc[0] += float(val)
            acc[1] += 1.0
        resid = np.asarray(
            [float(v) - b_sum[bid][0] / b_sum[bid][1] for v, bid in zip(resid, b_ids, strict=True)]
        )

    r_vals = resid[is_retro == 1.0]
    p_vals = resid[is_retro == 0.0]
    lift = float(np.mean(r_vals) - np.mean(p_vals))
    se_m = math.sqrt(
        _cluster_se(
            r_vals - np.mean(r_vals),
            [m for m, f in zip(m_ids, is_retro, strict=True) if f == 1.0],
        )
        ** 2
        + _cluster_se(
            p_vals - np.mean(p_vals),
            [m for m, f in zip(m_ids, is_retro, strict=True) if f == 0.0],
        )
        ** 2
    )
    se_b = math.sqrt(
        _cluster_se(
            r_vals - np.mean(r_vals),
            [b for b, f in zip(b_ids, is_retro, strict=True) if f == 1.0],
        )
        ** 2
        + _cluster_se(
            p_vals - np.mean(p_vals),
            [b for b, f in zip(b_ids, is_retro, strict=True) if f == 0.0],
        )
        ** 2
    )
    cons_se = max(se_m, se_b)
    return {
        "cluster_robust_did": {
            "status": "OK",
            "n_prospective": len(prosp),
            "n_retrospective": len(retro),
            "min_arm_n": min_arm_n,
            "lift_pp": round(lift, 4),
            "se_model_cluster": round(se_m, 4),
            "se_benchmark_cluster": round(se_b, 4),
            "conservative_cluster_se": round(cons_se, 4),
            "ci95_low": round(lift - 1.96 * cons_se, 4),
            "ci95_high": round(lift + 1.96 * cons_se, 4),
            "mde_80_pp": round(2.8016 * cons_se, 4),
            "significant_at_05": bool(abs(lift) > 1.96 * cons_se) if cons_se > 0.0 else False,
        },
        "per_benchmark_did": per_benchmark_did,
    }
