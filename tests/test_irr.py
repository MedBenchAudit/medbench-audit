"""Unit tests achieving 100% line coverage for engine/irr.py."""

from __future__ import annotations

import pytest

from engine.irr import icc_two_way_agreement, weighted_cohens_kappa


def test_weighted_cohens_kappa_and_icc_agreement() -> None:
    a = [8.0, 6.0, 9.0, 4.0, 7.0, 5.0]
    b = [8.0, 6.0, 9.0, 4.0, 7.0, 5.0]
    assert weighted_cohens_kappa(a, b, weights="quadratic") == 1.0
    assert weighted_cohens_kappa(a, b, weights="linear") == 1.0

    b_near = [7.5, 6.5, 8.5, 4.5, 7.0, 5.5]
    kq = weighted_cohens_kappa(a, b_near, weights="quadratic")
    kl = weighted_cohens_kappa(a, b_near, weights="linear")
    assert 0.85 < kq <= 1.0
    assert 0.70 < kl <= 1.0

    # Constant identical ratings -> D_e == 0, D_o == 0 -> 1.0
    assert weighted_cohens_kappa([5.0, 5.0, 5.0], [5.0, 5.0, 5.0]) == 1.0
    # Constant distinct ratings -> D_e == D_o > 0 -> 0.0
    assert weighted_cohens_kappa([2.0, 2.0, 2.0], [8.0, 8.0, 8.0]) == 0.0

    # ICC(2,1) two-way random, absolute agreement, single measures
    perfect_mat = [[8.0, 8.0], [6.0, 6.0], [9.0, 9.0], [4.0, 4.0]]
    assert icc_two_way_agreement(perfect_mat) == 1.0

    near_mat = [[8.0, 7.5], [6.0, 6.5], [9.0, 8.5], [4.0, 4.5], [7.0, 7.0]]
    icc_val = icc_two_way_agreement(near_mat)
    assert 0.85 < icc_val < 1.0

    # Zero-variance degenerate matrix -> 1.0 when all entries identical
    assert icc_two_way_agreement([[5.0, 5.0], [5.0, 5.0], [5.0, 5.0]]) == 1.0


def test_irr_validation_errors() -> None:
    with pytest.raises(ValueError):
        weighted_cohens_kappa([5.0], [5.0])
    with pytest.raises(ValueError):
        weighted_cohens_kappa([5.0, 6.0], [5.0])
    with pytest.raises(ValueError):
        weighted_cohens_kappa([5.0, 6.0], [5.0, 6.0], scale_min=10.0, scale_max=5.0)
    with pytest.raises(ValueError):
        weighted_cohens_kappa([5.0, 6.0], [5.0, 6.0], weights="cubic")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        weighted_cohens_kappa([12.0, 6.0], [5.0, 6.0], scale_min=0.0, scale_max=10.0)

    with pytest.raises(ValueError):
        icc_two_way_agreement([[1.0, 2.0]])
    with pytest.raises(ValueError):
        icc_two_way_agreement([[1.0], [2.0]])
    with pytest.raises(ValueError):
        icc_two_way_agreement([[1.0, 2.0], [3.0]])
