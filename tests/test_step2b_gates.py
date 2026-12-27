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


def test_benchmark_owner_reported_priority_and_io1_exclusion() -> None:
    from engine.scoring.v1 import (
        BenchmarkView,
        ModelView,
        RegistryView,
        Scenario,
        ScoreView,
        select_scores,
    )

    view = RegistryView(
        benchmarks={
            "b1": BenchmarkView(
                slug="b1",
                tier="A",
                privacy=8.0,
                health_status="ACTIVE",
                contaminated=False,
                verification_status="verified",
            )
        },
        models={"m1": ModelView(id="m1", name="M1", open_weight=False, min_vram_gb=None)},
        scores=[
            ScoreView(
                model_id="m1",
                benchmark_slug="b1",
                score=50.0,
                run_type="independent",
                date="2026-12-01",
                n_runs=1,
                verification_status="verified",
                verification_source="benchmark_owner_reported",
            ),
            ScoreView(
                model_id="m1",
                benchmark_slug="b1",
                score=48.0,
                run_type="vendor_self_report",
                date="2026-12-01",
                n_runs=1,
                verification_status="verified",
                verification_source="primary_paper_author",
            ),
        ],
    )
    # Default keeps benchmark_owner_reported (and ranks it above vendor self-report)
    default_scores, _ = select_scores(view, Scenario(independent_only=False))
    assert default_scores[("m1", "b1")] == 50.0
    # Strict independent_only (io1) excludes benchmark_owner_reported
    io1_scores, _ = select_scores(view, Scenario(independent_only=True))
    assert ("m1", "b1") not in io1_scores


def test_verify_eval_after_release_gate() -> None:
    from engine.cli import verify_eval_after_release

    reg = SimpleNamespace(
        models={"m1": SimpleNamespace(release_date="2026-11-18")},
        scores=[
            (
                "m1",
                SimpleNamespace(
                    benchmark_slug="ok-after",
                    evaluated_at="2026-12-01",
                    verification_status="verified",
                    notes="",
                ),
            ),
            (
                "m1",
                SimpleNamespace(
                    benchmark_slug="ok-preview",
                    evaluated_at="2026-11-01",
                    verification_status="verified",
                    notes="Preview checkpoint [verified pre-release preview]",
                ),
            ),
            (
                "m1",
                SimpleNamespace(
                    benchmark_slug="ok-quarantined",
                    evaluated_at="2026-09-01",
                    verification_status="quarantined",
                    notes="",
                ),
            ),
            (
                "m1",
                SimpleNamespace(
                    benchmark_slug="bad-before",
                    evaluated_at="2026-10-01",
                    verification_status="verified",
                    notes="",
                ),
            ),
        ],
    )
    errs = verify_eval_after_release(reg)
    assert len(errs) == 1
    assert "bad-before" in errs[0]


