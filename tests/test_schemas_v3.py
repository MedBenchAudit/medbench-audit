"""Unit tests for Pydantic schema_version: 3 contracts."""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from engine import cli
from engine.schemas import RegistryError, find_v3_coverage_gaps, load_registry
from engine.schemas_v3 import (
    BenchmarkV3Extension,
    ClaimVsReplicationRecord,
    EvalProtocol,
    FailureModeBreakdown,
    HardwareSizingProfile,
    ModelV3Extension,
    RubricV3Axes,
    ScoreRecordV3,
)


def _protocol_dict(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "reasoning_effort": "high",
        "temperature": 0.2,
        "top_p": 0.95,
        "thinking_enabled": True,
        "quantization": "bf16",
        "scaffold_type": "fhir_agent",
        "max_turns": 8,
        "judge_model_id": "claude-sonnet-5-5",
    }
    base.update(overrides)
    return base


def _score_v3_dict(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "benchmark_slug": "medhelm",
        "raw_score": 78.5,
        "length_adjusted_score": None,
        "harness_range_pp": 2.4,
        "metric": "Pass@1 (%)",
        "run_type": "independent",
        "verification_source": "independent_replication",
        "harness": "helm",
        "evaluated_at": "2026-12-01",
        "n_runs": 3,
        "ci_low": 74.0,
        "ci_high": 82.0,
        "stderr": None,
        "evaluator_org": "Stanford CRFM",
        "latency_sec_median": 12.4,
        "cost_per_task_usd": 0.03,
        "provenance_sha256": None,
        "verification_status": "verified",
        "source_url": "https://crfm.stanford.edu/helm/medhelm/latest/",
        "notes": None,
        "evidence_tier": "A",
        "sample_size_n": 300,
        "pass_at_1": 78.5,
        "pass_k_reliability": 64.0,
        "pass_k_value": 3,
        "reasoning_tokens_median": 1200,
        "answer_tokens_median": 180,
        "eval_protocol": _protocol_dict(),
        "failure_modes": {
            "rates": {"critical_omission": 0.14, "commission_harm": 0.05},
            "counts": {"critical_omission": 42},
            "sample_size_n": 300,
            "source_url": "https://crfm.stanford.edu/helm/medhelm/latest/",
        },
    }
    base.update(overrides)
    return base


def test_eval_protocol_failure_modes_and_rubric_v3_validation() -> None:
    proto = EvalProtocol.model_validate(_protocol_dict())
    assert proto.scaffold_type == "fhir_agent"

    with pytest.raises(ValidationError):
        EvalProtocol.model_validate(_protocol_dict(temperature=2.5))
    with pytest.raises(ValidationError):
        EvalProtocol.model_validate(_protocol_dict(top_p=0.0))

    fm = FailureModeBreakdown.model_validate(
        {
            "rates": {"commission_harm": 0.1},
            "counts": {"commission_harm": 5},
            "sample_size_n": 50,
            "source_url": "https://example.org/fm",
        }
    )
    assert fm.counts["commission_harm"] == 5

    with pytest.raises(ValidationError):
        FailureModeBreakdown.model_validate(
            {"rates": {"commission_harm": 1.2}, "sample_size_n": 50, "source_url": "https://x.org"}
        )
    with pytest.raises(ValidationError):
        FailureModeBreakdown.model_validate(
            {"counts": {"commission_harm": -1}, "sample_size_n": 50, "source_url": "https://x.org"}
        )
    with pytest.raises(ValidationError):
        FailureModeBreakdown.model_validate(
            {"sample_size_n": 50, "source_url": "https://example.org/fm"}
        )
    with pytest.raises(ValidationError):
        FailureModeBreakdown.model_validate(
            {
                "counts": {"commission_harm": 60},
                "sample_size_n": 50,
                "source_url": "https://example.org/fm",
            }
        )

    rubric = RubricV3Axes.model_validate(
        {
            "execution_fidelity": 8.5,
            "replication_integrity": 9.0,
            "execution_rationale": "Full live FHIR sandbox tool calls with Pass^3 tracking.",
            "replication_rationale": "Independently replicated across 3 neutral evaluators.",
        }
    )
    assert rubric.execution_fidelity == 8.5


def test_score_v3_and_claim_vs_replication_contracts() -> None:
    rec = ScoreRecordV3.model_validate(_score_v3_dict())
    assert rec.evidence_tier == "A"
    assert rec.pass_k_value == 3

    with pytest.raises(ValidationError):
        ScoreRecordV3.model_validate(_score_v3_dict(pass_k_reliability=64.0, pass_k_value=None))

    claim = ClaimVsReplicationRecord.model_validate(
        {
            "model_id": "deepseek-r1",
            "benchmark_slug": "medhelm",
            "self_reported_score": 66.0,
            "independent_score": 56.5,
            "self_report_url": "https://example.org/self",
            "independent_url": "https://example.org/indep",
            "self_report_protocol": _protocol_dict(scaffold_type="single_turn"),
            "independent_protocol": _protocol_dict(scaffold_type="tool_loop"),
        }
    )
    assert claim.replication_gap_pp == -9.5
    assert claim.severe_divergence_flag is False

    severe = ClaimVsReplicationRecord.model_validate(
        {
            "model_id": "alpha-model",
            "benchmark_slug": "healthadminbench",
            "self_reported_score": 45.0,
            "independent_score": 32.0,
            "self_report_url": "https://example.org/s",
            "independent_url": "https://example.org/i",
        }
    )
    assert severe.replication_gap_pp == -13.0
    assert severe.severe_divergence_flag is True

    with pytest.raises(ValidationError):
        ClaimVsReplicationRecord.model_validate(
            {
                "model_id": "Bad_Model",
                "benchmark_slug": "medhelm",
                "self_reported_score": 50.0,
                "independent_score": 50.0,
                "self_report_url": "https://example.org/s",
                "independent_url": "https://example.org/i",
            }
        )


def test_model_and_benchmark_v3_extensions_and_json_schemas() -> None:
    hw = HardwareSizingProfile.model_validate(
        {
            "params_total_b": 235.0,
            "params_active_b": 22.0,
            "min_ram_gb_quantized": 128.0,
            "min_vram_gb_bf16": 480.0,
            "recommended_gpu_count": 8,
            "throughput_tok_per_sec": 42.5,
        }
    )
    assert hw.params_active_b == 22.0

    with pytest.raises(ValidationError):
        HardwareSizingProfile.model_validate({"params_total_b": 27.0, "params_active_b": 70.0})

    m_ext = ModelV3Extension.model_validate(
        {
            "params_total_b": 27.0,
            "params_active_b": 27.0,
            "min_vram_gb_bf16": 64.0,
            "vision_capable": True,
            "tool_calling_capable": True,
            "deployment_profile": "single_gpu_hospital",
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
        }
    )
    assert m_ext.effective_from == datetime.date(2026, 1, 1)

    m_ext_none = ModelV3Extension.model_validate(
        {
            "deployment_profile": "api_baa",
            "effective_from": None,
            "effective_to": None,
        }
    )
    assert m_ext_none.effective_from is None

    with pytest.raises(ValidationError):
        ModelV3Extension.model_validate(
            {
                "deployment_profile": "api_baa",
                "effective_from": "2026-06-01",
                "effective_to": "2026-05-01",
            }
        )

    b_ext = BenchmarkV3Extension.model_validate(
        {
            "sample_size_n": 350,
            "public_release_date": "2026-05-15",
            "fhir_native": True,
            "sql_execution": False,
        }
    )
    assert b_ext.public_release_date == datetime.date(2026, 5, 15)

    b_ext_none = BenchmarkV3Extension.model_validate({"public_release_date": None})
    assert b_ext_none.public_release_date is None

    for cls in (
        ScoreRecordV3,
        ClaimVsReplicationRecord,
        ModelV3Extension,
        BenchmarkV3Extension,
    ):
        schema = cls.model_json_schema()
        assert "properties" in schema and "title" in schema


def test_live_registry_v3_and_claims_loading(tmp_path: Path) -> None:
    repo_reg = Path(__file__).resolve().parents[1] / "registry"
    reg = load_registry(repo_reg)
    assert find_v3_coverage_gaps(reg) == []
    assert len(reg.claims_vs_replications) >= 5
    assert cli.main(["--registry", str(repo_reg), "validate", "--strict", "--require-v3"]) == 0

    # Isolated copy testing missing v3 gaps and invalid claims_vs_replications rejection
    from tests.test_schemas import _benchmark_dict, _model_dict

    for d in ("benchmarks", "models", "scores", "claims_vs_replications"):
        (tmp_path / d).mkdir()

    b = _benchmark_dict(slug="b-one")
    (tmp_path / "benchmarks" / "b-one.yaml").write_text(
        yaml.safe_dump(b, sort_keys=False), encoding="utf-8"
    )
    m = _model_dict(id="m-one")
    (tmp_path / "models" / "m-one.yaml").write_text(
        yaml.safe_dump(m, sort_keys=False), encoding="utf-8"
    )
    assert cli.main(["--registry", str(tmp_path), "validate", "--require-v3"]) == 1

    bad_claim = {
        "model_id": "missing-model",
        "benchmark_slug": "missing-bench",
        "self_reported_score": 80.0,
        "independent_score": 65.0,
        "self_report_url": "https://example.org/self",
        "independent_url": "https://example.org/indep",
    }
    (tmp_path / "claims_vs_replications" / "missing-bench__missing-model.yaml").write_text(
        yaml.safe_dump(bad_claim, sort_keys=False), encoding="utf-8"
    )
    with pytest.raises(RegistryError):
        load_registry(tmp_path)

    # Duplicate claim pair rejection
    valid_claim = {
        "model_id": "m-one",
        "benchmark_slug": "b-one",
        "self_reported_score": 80.0,
        "independent_score": 65.0,
        "self_report_url": "https://example.org/self",
        "independent_url": "https://example.org/indep",
    }
    (tmp_path / "claims_vs_replications" / "missing-bench__missing-model.yaml").unlink()
    (tmp_path / "claims_vs_replications" / "c1.yaml").write_text(
        yaml.safe_dump(valid_claim, sort_keys=False), encoding="utf-8"
    )
    (tmp_path / "claims_vs_replications" / "c2.yaml").write_text(
        yaml.safe_dump(valid_claim, sort_keys=False), encoding="utf-8"
    )
    with pytest.raises(RegistryError):
        load_registry(tmp_path)


def test_decision_classifier_schema_and_calibration_fields() -> None:
    dc_ext = ModelV3Extension.model_validate(
        {
            "deployment_profile": "api_non_baa",
            "model_paradigm": "decision_classifier",
            "decision_primitives": ["choice", "score", "noul"],
            "output_tokens_free": True,
            "aa_decision_index_v2_1": 66.23,
        }
    )
    assert dc_ext.model_paradigm == "decision_classifier"
    assert dc_ext.output_tokens_free is True

    with pytest.raises(ValidationError):
        ModelV3Extension.model_validate(
            {
                "deployment_profile": "api_non_baa",
                "model_paradigm": "decision_classifier",
                "decision_primitives": ["choice", "choice"],
            }
        )

    with pytest.raises(ValidationError):
        ModelV3Extension.model_validate(
            {
                "deployment_profile": "api_non_baa",
                "aa_decision_index_v2_1": 105.0,
            }
        )

    rec = ScoreRecordV3.model_validate(
        _score_v3_dict(
            ece=0.009,
            brier_score=0.278,
            error_detection_auroc=0.899,
            overconfident_p1_pct=33.4,
            option_rotation_flip_pct=3.2,
            referral_20pct_error_capture_pct=71.6,
        )
    )
    assert rec.ece == 0.009
    assert rec.referral_20pct_error_capture_pct == 71.6
