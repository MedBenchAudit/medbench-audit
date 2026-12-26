"""Unit test for finite-sample PPI++ tuning weight in engine.judge_debias."""

from __future__ import annotations

import numpy as np
import pytest

from engine.judge_debias import debias_judge_estimate


def test_finite_sample_ppi_plus_plus_lambda() -> None:
    """Verify Angelopoulos et al. finite-sample tuning weight cov / ((1 + n/N) * var)."""
    y_true = [1] * 45 + [1] * 5 + [0] * 40 + [0] * 10
    y_hat = [1] * 45 + [0] * 5 + [0] * 40 + [1] * 10
    n_unlab = 1000
    res = debias_judge_estimate(
        m1_true_pass=50,
        m0_true_fail=50,
        a_judge_tp=45,
        b_judge_fp=10,
        raw_unlabeled_pass_rate=0.55,
        n_unlabeled=n_unlab,
        paired_y_true=y_true,
        paired_y_hat=y_hat,
    )
    yt = np.asarray(y_true, dtype=float)
    yh = np.asarray(y_hat, dtype=float)
    cov_yf = float(np.cov(yt, yh, ddof=1)[0, 1])
    var_f = float(np.var(yh, ddof=1))
    expected_lam = round(cov_yf / ((1.0 + len(yt) / float(n_unlab)) * var_f), 6)
    assert res["ppi_lambda"] == expected_lam
    assert res["ppi_lambda"] == pytest.approx(0.642792, abs=1e-6)
