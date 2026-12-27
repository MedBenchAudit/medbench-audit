"""Unit tests for Step 2B strict provenance gates."""

from __future__ import annotations

from types import SimpleNamespace

from engine.cli import verify_no_bare_homepages
from engine.sprint1 import classify_source_license


def test_verify_no_bare_homepages_gate() -> None:
    reg = SimpleNamespace(
        scores=[
            (
                "m-ok-hash",
                SimpleNamespace(
                    benchmark_slug="chi-bench",
                    source_url="https://inclusionmed.ai/#/benchmarks/chi",
                    verification_status="verified",
                ),
            ),
            (
                "m-ok-path",
                SimpleNamespace(
                    benchmark_slug="medscribe",
                    source_url="https://www.vals.ai/benchmarks/medscribe",
                    verification_status="verified",
                ),
            ),
            (
                "m-ok-quarantined",
                SimpleNamespace(
                    benchmark_slug="healthbench",
                    source_url="https://example.org/",
                    verification_status="quarantined",
                ),
            ),
            (
                "m-bad-root",
                SimpleNamespace(
                    benchmark_slug="medhelm",
                    source_url="https://medhelm.org/",
                    verification_status="verified",
                ),
            ),
            (
                "m-bad-empty",
                SimpleNamespace(
                    benchmark_slug="chi-bench",
                    source_url="https://inclusionmed.ai",
                    verification_status="verified",
                ),
            ),
        ]
    )
    errs = verify_no_bare_homepages(reg)
    assert len(errs) == 2
    assert "m-bad-root" in errs[0]
    assert "m-bad-empty" in errs[1]


def test_leaderboard_medhelm_preserves_open_cc_by() -> None:
    lic = classify_source_license("https://leaderboard.medhelm.org/#/leaderboard")
    assert lic["redistribution_tier"] == "OPEN_CC_BY"
    assert lic["source_doc_type"] == "official_leaderboard"
