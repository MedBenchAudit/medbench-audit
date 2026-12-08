"""Unit tests for Pydantic schema_version: 2 contracts, Disputes, CLI, and v1->v2 migration."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from engine import cli
from engine.exports import build_compiled
from engine.schemas import RegistryError, find_v2_schema_gaps, load_registry
from engine.schemas_v2 import (
    BenchmarkV2,
    ClinicalRubricProfile,
    ConstructTaxonomy,
    DisputeRecord,
    EvidenceRecord,
    ModelV2,
    SaturationPoint,
    ScoreFileV2,
    ScoreRecordV2,
)
from scripts.migrate_v1_to_v2 import migrate_registry
from tests.test_schemas import _benchmark_dict, _model_dict


def _v2_benchmark_dict(slug: str = "sample-bench-v2", **overrides: Any) -> dict[str, Any]:
    base = _benchmark_dict(slug=slug)
    base["schema_version"] = 2
    base["construct"] = {
        "modality": "multi_turn_dialogue",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination"],
    }
    base["evidence"] = [
        {
            "evidence_type": "harness_variant",
            "source_url": "https://example.org/harness",
            "observed_date": "2026-10-01",
            "delta_pp": -4.2,
            "summary": "Independent harness replication differed by -4.2 percentage points.",
        }
    ]
    base["saturation_history"] = [
        {
            "date": "2026-10-01",
            "model_id": "sample-model-v2",
            "score_pct": 65.0,
            "source_url": "https://example.org/sota",
        }
    ]
    base.update(overrides)
    return base


def _v2_model_dict(model_id: str = "sample-model-v2", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": 2,
        "id": model_id,
        "name": "Sample Model V2",
        "developer": "Sample Lab",
        "open_weight": True,
        "license": "Apache-2.0",
        "parameter_count_b": 27.0,
        "vram_gb": 16.5,
        "vram_basis": "4-bit weights + KV cache",
        "input_modalities": ["text", "image"],
        "release_date": "2026-06",
        "homepage_url": "https://example.org/model",
        "cohort": "2026-frontier",
        "verification_status": "verified",
        "source_url": "https://example.org/model",
        "notes": None,
    }
    base.update(overrides)
    return base


def _v2_score_record(benchmark_slug: str = "sample-bench-v2", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "benchmark_slug": benchmark_slug,
        "raw_score": 71.4,
        "length_adjusted_score": 59.9,
        "harness_range_pp": 11.5,
        "metric": "Length-Adjusted Score (%)",
        "run_type": "independent",
        "verification_source": "independent_replication",
        "harness": "official_leaderboard",
        "evaluated_at": "2026-12-05",
        "n_runs": 3,
        "ci_low": 55.0,
        "ci_high": 64.0,
        "stderr": None,
        "provenance_sha256": "a" * 64,
        "verification_status": "verified",
        "source_url": "https://example.org/run",
        "notes": "Verified v2 record",
    }
    base.update(overrides)
    return base


def _v2_dispute_dict(
    dispute_id: str = "disp-2026-001", target_slug: str = "sample-bench-v2", **overrides: Any
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": 2,
        "dispute_id": dispute_id,
        "target_slug": target_slug,
        "raised_by": "@clinical-reviewer",
        "raised_date": "2026-12-08",
        "claim": "Verify verbosity penalty separation between raw and adjusted scores.",
        "primary_evidence_urls": ["https://example.org/evidence"],
        "verdict": "accepted_updated",
        "resolution_summary": "Separated raw_score and length_adjusted_score fields cleanly.",
        "commit_sha": "abc1234",
        "verification_status": "verified",
    }
    base.update(overrides)
    return base


def test_v2_construct_and_enum_validation() -> None:
    ct = ConstructTaxonomy.model_validate(
        {
            "modality": "ehr_tool_agent",
            "risk_tier": "administrative",
            "failure_modes": ["omission", "over_treatment"],
        }
    )
    assert ct.modality == "ehr_tool_agent"

    with pytest.raises(ValidationError):
        ConstructTaxonomy.model_validate(
            {
                "modality": "invalid_modality",
                "risk_tier": "administrative",
                "failure_modes": ["omission"],
            }
        )
    with pytest.raises(ValidationError):
        ConstructTaxonomy.model_validate(
            {
                "modality": "single_turn_mcq",
                "risk_tier": "invalid_tier",
                "failure_modes": ["omission"],
            }
        )
    with pytest.raises(ValidationError):
        ConstructTaxonomy.model_validate(
            {
                "modality": "single_turn_mcq",
                "risk_tier": "triage",
                "failure_modes": ["unknown_failure_mode"],
            }
        )
    with pytest.raises(ValidationError):
        ConstructTaxonomy.model_validate(
            {
                "modality": "single_turn_mcq",
                "risk_tier": "triage",
                "failure_modes": ["omission", "omission"],
            }
        )

    ev = EvidenceRecord.model_validate(
        {
            "evidence_type": "leak_proof",
            "source_url": "https://example.org/leak",
            "observed_date": "2026-05",
            "delta_pp": -12.0,
            "summary": "Publicly scraped training split leak documented across 3 runs.",
        }
    )
    assert ev.evidence_type == "leak_proof"
    with pytest.raises(ValidationError):
        EvidenceRecord.model_validate(
            {
                "evidence_type": "invalid_ev",
                "source_url": "https://example.org/leak",
                "observed_date": "2026-05",
                "summary": "Publicly scraped training split leak documented.",
            }
        )

    sp = SaturationPoint.model_validate(
        {
            "date": "2026-11-01",
            "model_id": "m1",
            "score_pct": 88.2,
            "source_url": "https://example.org/pt",
        }
    )
    assert sp.score_pct == 88.2


def test_v2_benchmark_model_score_and_dispute_contracts() -> None:
    b2 = BenchmarkV2.model_validate(_v2_benchmark_dict())
    assert b2.schema_version == 2
    assert b2.construct.risk_tier == "clinical_decision_support"

    missing_construct = _v2_benchmark_dict()
    del missing_construct["construct"]
    with pytest.raises(ValidationError):
        BenchmarkV2.model_validate(missing_construct)

    m2 = ModelV2.model_validate(_v2_model_dict())
    assert m2.parameter_count_b == 27.0
    assert m2.params_b == 27.0
    assert m2.min_vram_gb == 16.5

    m2_int = ModelV2.model_validate(_v2_model_dict(vram_gb=24.0))
    assert m2_int.min_vram_gb == 24
    assert isinstance(m2_int.min_vram_gb, int)

    with pytest.raises(ValidationError):
        ModelV2.model_validate(_v2_model_dict(open_weight=False, vram_gb=24.0))

    rec_la = ScoreRecordV2.model_validate(_v2_score_record())
    assert rec_la.score == 59.9
    assert rec_la.date == "2026-12-05"

    rec_raw = ScoreRecordV2.model_validate(
        _v2_score_record(
            metric="Score (%)",
            raw_score=64.3,
            length_adjusted_score=57.0,
            ci_low=None,
            ci_high=None,
        )
    )
    assert rec_raw.score == 64.3

    with pytest.raises(ValidationError):
        ScoreRecordV2.model_validate(_v2_score_record(provenance_sha256="not-a-sha256"))
    with pytest.raises(ValidationError):
        ScoreRecordV2.model_validate(_v2_score_record(verification_source="invalid_source"))
    with pytest.raises(ValidationError):
        ScoreRecordV2.model_validate(_v2_score_record(ci_low=70.0, ci_high=60.0))
    with pytest.raises(ValidationError):
        ScoreRecordV2.model_validate(_v2_score_record(ci_low=65.0, ci_high=75.0))

    sf2 = ScoreFileV2.model_validate(
        {"schema_version": 2, "model_id": "sample-model-v2", "records": [_v2_score_record()]}
    )
    assert sf2.schema_version == 2

    disp = DisputeRecord.model_validate(_v2_dispute_dict())
    assert disp.verdict == "accepted_updated"
    with pytest.raises(ValidationError):
        DisputeRecord.model_validate(_v2_dispute_dict(verdict="invalid_verdict"))


def test_dispute_registry_loading_and_cli_strict_require_v2(tmp_path: Path) -> None:
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()
    (tmp_path / "disputes").mkdir()

    (tmp_path / "benchmarks" / "sample-bench-v2.yaml").write_text(
        yaml.safe_dump(_v2_benchmark_dict(), sort_keys=False), encoding="utf-8"
    )
    (tmp_path / "models" / "sample-model-v2.yaml").write_text(
        yaml.safe_dump(_v2_model_dict(), sort_keys=False), encoding="utf-8"
    )
    (tmp_path / "scores" / "sample-model-v2.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 2,
                "model_id": "sample-model-v2",
                "records": [_v2_score_record()],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "disputes" / "disp-2026-001.yaml").write_text(
        yaml.safe_dump(_v2_dispute_dict(), sort_keys=False), encoding="utf-8"
    )

    reg = load_registry(tmp_path)
    assert len(reg.disputes) == 1
    assert find_v2_schema_gaps(reg) == []
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict", "--require-v2"]) == 0

    # Mixed v1/v2 fails strict validate and --require-v2
    (tmp_path / "models" / "legacy-v1.yaml").write_text(
        yaml.safe_dump(_model_dict(model_id="legacy-v1"), sort_keys=False), encoding="utf-8"
    )
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict"]) == 1
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict", "--require-v2"]) == 1

    # Remove v1 model and inject invalid target_slug + TODO_VERIFY in dispute
    (tmp_path / "models" / "legacy-v1.yaml").unlink()
    (tmp_path / "disputes" / "disp-2026-001.yaml").write_text(
        yaml.safe_dump(_v2_dispute_dict(target_slug="nonexistent-slug"), sort_keys=False),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError) as exc_info:
        load_registry(tmp_path)
    assert any("unknown target_slug 'nonexistent-slug'" in e for e in exc_info.value.errors)

    (tmp_path / "disputes" / "disp-2026-001.yaml").write_text(
        yaml.safe_dump(
            _v2_dispute_dict(
                primary_evidence_urls=["TODO_VERIFY"],
                verification_status="needs_verification",
            ),
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict"]) == 1


def test_v1_to_v2_migration_idempotent_and_preserves_cti(tmp_path: Path) -> None:
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()
    (tmp_path / "discrepancies").mkdir()

    for slug in ("clean-a", "clean-b", "clean-c"):
        b = _benchmark_dict(
            slug=slug,
            modality="Agentic" if slug == "clean-a" else "Text",
            clinical_task_tier="Act/Coordinate" if slug == "clean-a" else "Document/Communicate",
        )
        (tmp_path / "benchmarks" / f"{slug}.yaml").write_text(
            f"# header {slug}\n" + yaml.safe_dump(b, sort_keys=False), encoding="utf-8"
        )

    for mid in ("m-one", "m-two"):
        m = _model_dict(
            model_id=mid,
            name=f"Model {mid}",
            open_weight=(mid == "m-one"),
            params_b=70.0 if mid == "m-one" else None,
            min_vram_gb=48 if mid == "m-one" else None,
        )
        (tmp_path / "models" / f"{mid}.yaml").write_text(
            yaml.safe_dump(m, sort_keys=False), encoding="utf-8"
        )
        recs = [
            {
                "benchmark_slug": slug,
                "score": 60.0 + idx * 5.0 + (2.0 if mid == "m-one" else 0.0),
                "metric": "Length-Adjusted Score (%)" if slug == "clean-b" else "Score (%)",
                "run_type": "independent",
                "harness": "official_leaderboard",
                "date": "2026-11-01",
                "n_runs": 1,
                "stderr": None,
                "verification_status": "verified",
                "source_url": "https://example.org/run",
                "notes": "67.0% raw vs 65.0% length-adjusted" if slug == "clean-b" else None,
            }
            for idx, slug in enumerate(("clean-a", "clean-b", "clean-c"))
        ]
        (tmp_path / "scores" / f"{mid}.yaml").write_text(
            yaml.safe_dump({"model_id": mid, "records": recs}, sort_keys=False), encoding="utf-8"
        )

    pre_reg = load_registry(tmp_path)
    pre_compiled, _ = build_compiled(pre_reg)
    pre_cti = pre_compiled["true_index_default"]["models"]

    migrate_registry(tmp_path)
    hashes_run1 = {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(tmp_path.rglob("*.yaml"))
    }
    migrate_registry(tmp_path)
    hashes_run2 = {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(tmp_path.rglob("*.yaml"))
    }
    assert hashes_run1 == hashes_run2

    post_reg = load_registry(tmp_path)
    assert find_v2_schema_gaps(post_reg) == []
    post_compiled, _ = build_compiled(post_reg)
    post_cti = post_compiled["true_index_default"]["models"]
    assert [(r["model_id"], r["adjusted_rank"], r["adjusted_index"]) for r in post_cti] == [
        (r["model_id"], r["adjusted_rank"], r["adjusted_index"]) for r in pre_cti
    ]


def test_v2_enterprise_rubric_economics_and_provenance_validation() -> None:
    rubric = ClinicalRubricProfile.model_validate(
        {
            "rubric_type": "physician_authored_criteria",
            "grader_method": "llm_judge_multi_panel",
            "physician_baseline_pct": 43.7,
            "inter_rater_agreement": "Cohen's kappa = 0.81",
            "specialties": ["primary_care", "womens_health"],
            "chai_assurance_pillars": ["clinical_validity", "safety_critical_failures"],
        }
    )
    assert rubric.physician_baseline_pct == 43.7

    bench_with_rubric = BenchmarkV2.model_validate(
        _v2_benchmark_dict(clinical_rubric_profile=rubric.model_dump(mode="json"))
    )
    assert bench_with_rubric.clinical_rubric_profile is not None
    assert bench_with_rubric.clinical_rubric_profile.rubric_type == "physician_authored_criteria"

    with pytest.raises(ValidationError):
        ClinicalRubricProfile.model_validate(
            {
                "rubric_type": "invalid_rubric",
                "grader_method": "llm_judge_single",
                "specialties": ["general_medicine"],
                "chai_assurance_pillars": ["clinical_validity"],
            }
        )
    with pytest.raises(ValidationError):
        ClinicalRubricProfile.model_validate(
            {
                "rubric_type": "board_exam_mcq",
                "grader_method": "deterministic_programmatic",
                "physician_baseline_pct": 105.0,
                "specialties": ["general_medicine"],
                "chai_assurance_pillars": ["clinical_validity"],
            }
        )

    m_ent = ModelV2.model_validate(
        _v2_model_dict(
            input_cost_per_1m_usd=2.0,
            output_cost_per_1m_usd=10.0,
            hipaa_baa_posture="enterprise_api",
            deployment_tier="open_weights_single_gpu",
            license_spdx="Apache-2.0",
        )
    )
    assert m_ent.input_cost_per_1m_usd == 2.0
    assert m_ent.hipaa_baa_posture == "enterprise_api"
    assert m_ent.license_spdx == "Apache-2.0"

    with pytest.raises(ValidationError):
        ModelV2.model_validate(_v2_model_dict(input_cost_per_1m_usd=-0.5))
    with pytest.raises(ValidationError):
        ModelV2.model_validate(_v2_model_dict(hipaa_baa_posture="baa_guaranteed"))

    rec_ent = ScoreRecordV2.model_validate(
        _v2_score_record(
            evaluator_org="Fireworks SII",
            latency_sec_median=14.2,
            cost_per_task_usd=0.042,
        )
    )
    assert rec_ent.evaluator_org == "Fireworks SII"
    assert rec_ent.latency_sec_median == 14.2
    assert rec_ent.cost_per_task_usd == 0.042

    with pytest.raises(ValidationError):
        ScoreRecordV2.model_validate(_v2_score_record(latency_sec_median=-1.0))
    with pytest.raises(ValidationError):
        ScoreRecordV2.model_validate(_v2_score_record(cost_per_task_usd=-0.01))
