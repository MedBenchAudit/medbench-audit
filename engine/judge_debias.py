"""Deterministic autorater debiasing engine (PPI++ / EIF & conditional Rogan-Gladen).

Guardrails:
- Hard Rogan-Gladen variance gate: refuses RG when Youden's J < 0.65
  (``LOW_YOUDEN_VARIANCE_EXPLOSION``).
- Refuses unanchored multi-LLM Dawid-Skene juries
  (``DAWID_SKENE_CORRELATED_JURY_REFUSED``).
- Emits explicit ``UNCALIBRATED_JUDGE_OBSERVED`` rows when clinician
  ``(m1, m0, A, B)`` counts are unavailable.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

YOUDEN_RG_MIN = 0.65


def check_dawid_skene_eligibility(
    *,
    has_clinician_anchors: bool,
    n_llm_judges: int,
) -> str:
    """Block unanchored multi-LLM Dawid-Skene aggregation."""
    if not has_clinician_anchors and n_llm_judges >= 2:
        return "DAWID_SKENE_CORRELATED_JURY_REFUSED"
    return "ELIGIBLE"


def debias_judge_estimate(
    *,
    m1_true_pass: int | None,
    m0_true_fail: int | None,
    a_judge_tp: int | None,
    b_judge_fp: int | None,
    raw_unlabeled_pass_rate: float,
    n_unlabeled: int,
    paired_y_true: list[int] | None = None,
    paired_y_hat: list[int] | None = None,
) -> dict[str, Any]:
    """Compute PPI++/EIF and conditionally gated Rogan-Gladen debiased estimates."""
    if (
        m1_true_pass is None
        or m0_true_fail is None
        or a_judge_tp is None
        or b_judge_fp is None
        or m1_true_pass <= 0
        or m0_true_fail <= 0
    ):
        return {
            "estimator_selected": "UNCALIBRATED_JUDGE_OBSERVED",
            "tpr_hat": None,
            "tnr_hat": None,
            "youden_j": None,
            "ppi_estimate": None,
            "ppi_ci_low": None,
            "ppi_ci_high": None,
            "ppi_lambda": None,
            "rg_status": "NO_CLINICIAN_CALIBRATION",
            "rg_estimate": None,
            "rg_ci95_width": None,
        }

    tpr = float(a_judge_tp) / float(m1_true_pass)
    tnr = 1.0 - float(b_judge_fp) / float(m0_true_fail)
    youden_j = tpr + tnr - 1.0
    p_hat = min(max(float(raw_unlabeled_pass_rate), 0.0), 1.0)

    # Conditional Rogan-Gladen gate (Youden J >= 0.65)
    if youden_j < YOUDEN_RG_MIN:
        rg_status = "LOW_YOUDEN_VARIANCE_EXPLOSION"
        rg_est: float | None = None
        rg_ci_w: float | None = None
    else:
        rg_status = "RG_VALID"
        rg_raw = (p_hat + tnr - 1.0) / youden_j
        rg_est = round(min(max(rg_raw, 0.0), 1.0), 6)
        n_u = max(int(n_unlabeled), 1)
        var_p = p_hat * (1.0 - p_hat) / n_u
        var_tpr = tpr * (1.0 - tpr) / float(m1_true_pass)
        var_tnr = tnr * (1.0 - tnr) / float(m0_true_fail)
        theta_c = min(max(rg_raw, 0.0), 1.0)
        var_rg = (var_p + (theta_c**2) * var_tpr + ((1.0 - theta_c) ** 2) * var_tnr) / (
            youden_j**2
        )
        rg_ci_w = round(2.0 * 1.96 * math.sqrt(max(var_rg, 0.0)), 6)

    # Power-tuned PPI++ / EIF estimate using paired calibration vector
    if paired_y_true is not None and paired_y_hat is not None and len(paired_y_true) >= 2:
        y_arr = np.asarray(paired_y_true, dtype=np.float64)
        yh_arr = np.asarray(paired_y_hat, dtype=np.float64)
    else:
        y_arr = np.concatenate(
            [np.ones(m1_true_pass, dtype=np.float64), np.zeros(m0_true_fail, dtype=np.float64)]
        )
        yh_arr = np.concatenate(
            [
                np.ones(a_judge_tp, dtype=np.float64),
                np.zeros(m1_true_pass - a_judge_tp, dtype=np.float64),
                np.ones(b_judge_fp, dtype=np.float64),
                np.zeros(m0_true_fail - b_judge_fp, dtype=np.float64),
            ]
        )

    n_cal = len(y_arr)
    n_u = max(int(n_unlabeled), 1)
    var_yh = float(np.var(yh_arr, ddof=1))
    cov_yyh = float(np.cov(y_arr, yh_arr, ddof=1)[0, 1])
    lam = (
        min(max(cov_yyh / ((1.0 + float(n_cal) / float(n_u)) * var_yh), 0.0), 1.0)
        if var_yh > 0.0
        else 0.0
    )
    y_bar = float(np.mean(y_arr))
    yh_bar = float(np.mean(yh_arr))
    ppi_raw = y_bar + lam * (p_hat - yh_bar)
    ppi_est = min(max(ppi_raw, 0.0), 1.0)
    resid = y_arr - lam * yh_arr
    se_ppi = math.sqrt(
        max(float(np.var(resid, ddof=1)) / float(n_cal), 0.0)
        + (lam**2) * p_hat * (1.0 - p_hat) / float(n_u)
    )
    ci_lo = round(max(0.0, ppi_est - 1.96 * se_ppi), 6)
    ci_hi = round(min(1.0, ppi_est + 1.96 * se_ppi), 6)

    return {
        "estimator_selected": "PPI_PLUS_PLUS_EIF",
        "tpr_hat": round(tpr, 6),
        "tnr_hat": round(tnr, 6),
        "youden_j": round(youden_j, 6),
        "ppi_estimate": round(ppi_est, 6),
        "ppi_ci_low": ci_lo,
        "ppi_ci_high": ci_hi,
        "ppi_lambda": round(lam, 6),
        "rg_status": rg_status,
        "rg_estimate": rg_est,
        "rg_ci95_width": rg_ci_w,
    }
