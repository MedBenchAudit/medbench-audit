"""Schema validation and registry cross-reference unit tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from engine.schemas import (
    AxisAssessment,
    Benchmark,
    Model,
    RegistryError,
    find_unverified,
    load_registry,
)


def _axis(score: float = 8.0, url: str = "https://example.org/evidence") -> dict[str, Any]:
    return {
        "score": score,
        "risk_level": "low" if score >= 7 else ("moderate" if score >= 4 else "high"),
        "rationale": "Detailed clinical audit rationale exceeding twenty characters.",
        "evidence_urls": [url],
    }


def _benchmark_dict(slug: str = "sample-bench", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "slug": slug,
        "name": "Sample Bench",
        "full_name": "Sample Medical Benchmark",
        "aliases": [],
        "steward": "Sample Institute",
        "release_year": 2025,
        "version": "1.0",
        "license": "CC-BY-4.0",
        "homepage_url": "https://example.org/home",
        "paper_url": "https://example.org/paper",
        "repo_url": "https://example.org/repo",
        "clinical_task_tier": "Detect/Interpret",
        "modality": "Text",
        "specialties": ["Internal Medicine"],
        "access": "Gated",
        "status": "active",
        "jurisdiction": "Global",
        "languages": ["en"],
        "n_items": 500,
        "grading_method": "Blinded physician rubric",
        "harnesses": ["inspect_ai"],
        "reproduce": [{"label": "Inspect AI", "url": "https://inspect.aisi.org.uk/"}],
        "axes": {
            "privacy": _axis(8.0),
            "originality": _axis(8.0),
            "freshness": _axis(8.0),
            "grading": _axis(8.0),
            "safety": _axis(8.0),
            "scope": _axis(8.0),
        },
        "saturation": {
            "metric": "Accuracy (%)",
            "noise_ceiling_low": 85.0,
            "noise_ceiling_high": 92.0,
            "human_baseline": 82.0,
            "human_baseline_label": "Board-certified physicians",
            "latest_sota": 65.0,
            "trajectory": [
                {
                    "date": "2025-06",
                    "sota": 65.0,
                    "model": "Baseline",
                    "verification_status": "verified",
                    "source_url": "https://example.org/sota",
                }
            ],
            "verification_status": "verified",
        },
        "timeline": [
            {
                "date": "2025-05-01",
                "type": "release",
                "title": "Initial public benchmark release",
                "url": "https://example.org/release",
                "verification_status": "verified",
            }
        ],
        "citation": {
            "key": "sample_bench_2025",
            "entry_type": "article",
            "title": "Sample Medical Benchmark",
            "authors": ["Jane Doe"],
            "year": 2025,
            "venue": "Nature Medicine",
            "arxiv_id": "2505.12345",
            "doi": "10.1038/example",
            "url": "https://example.org/paper",
            "verification_status": "verified",
        },
        "graveyard_note": None,
        "verification_status": "verified",
        "source_url": "https://example.org/home",
        "last_audited": "2026-12-01",
        "auditors": ["MedBench Audit Editorial Team"],
    }
    base.update(overrides)
    return base


def _model_dict(model_id: str = "sample-model", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": model_id,
        "name": "Sample Model",
        "developer": "Sample Lab",
        "open_weight": False,
        "license": "Proprietary API",
        "params_b": None,
        "min_vram_gb": None,
        "vram_basis": None,
        "input_modalities": ["text"],
        "release_date": "2025-08",
        "homepage_url": "https://example.org/model",
        "verification_status": "verified",
        "source_url": "https://example.org/model",
        "notes": None,
    }
    base.update(overrides)
    return base


def test_axis_validation_errors() -> None:
    with pytest.raises(ValidationError):
        AxisAssessment.model_validate(_axis(score=10.1))

    short_rat = _axis()
    short_rat["rationale"] = "19 chars exactly!!!"
    assert len(short_rat["rationale"]) == 19
    with pytest.raises(ValidationError):
        AxisAssessment.model_validate(short_rat)

    empty_ev = _axis()
    empty_ev["evidence_urls"] = []
    with pytest.raises(ValidationError):
        AxisAssessment.model_validate(empty_ev)

    bad_url = _axis(url="ftp://invalid.example.org")
    with pytest.raises(ValidationError):
        AxisAssessment.model_validate(bad_url)


def test_closed_model_cannot_have_vram() -> None:
    with pytest.raises(ValidationError):
        Model.model_validate(_model_dict(open_weight=False, min_vram_gb=24))


def test_unquoted_yaml_date_accepted(tmp_path: Path) -> None:
    raw_yaml = yaml.safe_dump(_benchmark_dict(), sort_keys=False).replace(
        "last_audited: '2026-12-01'", "last_audited: 2026-12-01"
    )
    loaded = yaml.safe_load(raw_yaml)
    bench = Benchmark.model_validate(loaded)
    assert bench.last_audited == "2026-12-01"


def test_registry_cross_references_and_filename_mismatch(tmp_path: Path) -> None:
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()
    (tmp_path / "discrepancies").mkdir()

    # Mismatched filename vs slug
    (tmp_path / "benchmarks" / "wrong-name.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="sample-bench")), encoding="utf-8"
    )
    (tmp_path / "models" / "sample-model.yaml").write_text(
        yaml.safe_dump(_model_dict()), encoding="utf-8"
    )
    (tmp_path / "scores" / "sample-model.yaml").write_text(
        yaml.safe_dump(
            {
                "model_id": "sample-model",
                "records": [
                    {
                        "benchmark_slug": "missing-bench",
                        "score": 70.0,
                        "metric": "Accuracy",
                        "run_type": "independent",
                        "harness": "inspect_ai",
                        "date": "2026-01-01",
                        "n_runs": 1,
                        "stderr": None,
                        "verification_status": "verified",
                        "source_url": "https://example.org/run",
                        "notes": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "discrepancies" / "d1.yaml").write_text(
        yaml.safe_dump(
            {
                "id": "d1",
                "benchmark_slug": "missing-bench",
                "model_id": "missing-model",
                "vendor_score": 80.0,
                "independent_score": 70.0,
                "independent_harness": "inspect_ai",
                "scaffold_notes": "Vendor used 5-shot CoT; independent used 0-shot.",
                "vendor_source_url": "https://example.org/v",
                "independent_source_url": "https://example.org/i",
                "date": "2026-01-01",
                "verification_status": "verified",
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(RegistryError) as exc_info:
        load_registry(tmp_path)
    joined = "\n".join(exc_info.value.errors)
    assert "does not match filename" in joined
    assert "unknown benchmark 'missing-bench'" in joined
    assert "unknown model_id 'missing-model'" in joined


def test_find_unverified_detects_status_and_todo(tmp_path: Path) -> None:
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    bench = _benchmark_dict(
        slug="draft-bench",
        homepage_url="TODO_VERIFY",
        verification_status="needs_verification",
    )
    (tmp_path / "benchmarks" / "draft-bench.yaml").write_text(
        yaml.safe_dump(bench), encoding="utf-8"
    )
    reg = load_registry(tmp_path)
    found = find_unverified(reg)
    assert any(item.endswith(".homepage_url=TODO_VERIFY") for item in found)
    assert any(item.endswith(".verification_status=needs_verification") for item in found)


def test_backlog_benchmarks_isolated_from_strict_unverified(tmp_path: Path) -> None:
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "backlog" / "benchmarks").mkdir(parents=True)

    # Verified Golden Core benchmark
    (tmp_path / "benchmarks" / "verified-core.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="verified-core")), encoding="utf-8"
    )
    # Unverified backlog draft benchmark
    backlog_draft = _benchmark_dict(
        slug="upcoming-draft",
        homepage_url="TODO_VERIFY",
        verification_status="needs_verification",
    )
    (tmp_path / "backlog" / "benchmarks" / "upcoming-draft.yaml").write_text(
        yaml.safe_dump(backlog_draft), encoding="utf-8"
    )

    reg = load_registry(tmp_path)
    assert list(reg.benchmarks.keys()) == ["verified-core"]
    assert list(reg.backlog_benchmarks.keys()) == ["upcoming-draft"]
    assert find_unverified(reg) == []

    # Duplicate slug across active and backlog must fail
    dup = _benchmark_dict(slug="verified-core", verification_status="needs_verification")
    (tmp_path / "backlog" / "benchmarks" / "verified-core.yaml").write_text(
        yaml.safe_dump(dup), encoding="utf-8"
    )
    with pytest.raises(RegistryError) as exc_info:
        load_registry(tmp_path)
    assert any("duplicates active benchmark" in e for e in exc_info.value.errors)


def test_parent_benchmark_validation(tmp_path: Path) -> None:
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()

    # Unknown parent_benchmark
    (tmp_path / "benchmarks" / "child.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="child", parent_benchmark="missing-parent")),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError) as exc_info:
        load_registry(tmp_path)
    assert any("unknown parent_benchmark" in e for e in exc_info.value.errors)

    # Self-referential parent_benchmark
    (tmp_path / "benchmarks" / "child.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="child", parent_benchmark="child")),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError) as exc_info2:
        load_registry(tmp_path)
    assert any("cannot reference self" in e for e in exc_info2.value.errors)


def test_optional_repo_url_null_accepted() -> None:
    bench = Benchmark.model_validate(_benchmark_dict(repo_url=None))
    assert bench.repo_url is None

    with pytest.raises(ValidationError):
        Benchmark.model_validate(_benchmark_dict(repo_url="not-a-url"))



