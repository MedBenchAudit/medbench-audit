"""Tests for canonical provenance importers (receipt, medeval-lab, Inspect AI)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml

from engine import cli
from engine.schemas import load_registry
from engine.schemas_v2 import ScoreFileV2
from tests.test_schemas_v2 import _v2_benchmark_dict, _v2_model_dict, _v2_score_record

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "ingest"


def _make_isolated_v2_registry(tmp_path: Path) -> Path:
    reg_dir = tmp_path / "reg"
    (reg_dir / "benchmarks").mkdir(parents=True)
    (reg_dir / "models").mkdir(parents=True)
    (reg_dir / "scores").mkdir(parents=True)
    (reg_dir / "disputes").mkdir(parents=True)

    (reg_dir / "benchmarks" / "sample-bench-v2.yaml").write_text(
        yaml.safe_dump(_v2_benchmark_dict(), sort_keys=False), encoding="utf-8"
    )
    (reg_dir / "models" / "sample-model-v2.yaml").write_text(
        yaml.safe_dump(_v2_model_dict(), sort_keys=False), encoding="utf-8"
    )
    (reg_dir / "scores" / "sample-model-v2.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 2,
                "model_id": "sample-model-v2",
                "records": [_v2_score_record(evaluated_at="2026-11-01")],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return reg_dir


def test_ingest_cli_dry_run_and_writes_all_three_importers(tmp_path: Path) -> None:
    reg_dir = _make_isolated_v2_registry(tmp_path)
    score_file = reg_dir / "scores" / "sample-model-v2.yaml"
    original_bytes = score_file.read_bytes()

    # 1. Dry-run leaves score file completely unchanged
    rc_dry = cli.main(
        [
            "ingest-receipt",
            str(FIXTURES_DIR / "receipt_valid.json"),
            "--registry-dir",
            str(reg_dir),
            "--dry-run",
        ]
    )
    assert rc_dry == 0
    assert score_file.read_bytes() == original_bytes

    # 2. Live receipt import
    rc_rec = cli.main(
        [
            "ingest-receipt",
            str(FIXTURES_DIR / "receipt_valid.json"),
            "--registry-dir",
            str(reg_dir),
        ]
    )
    assert rc_rec == 0

    # 3. Live medeval-lab import (with CLI override on source-url and benchmark)
    rc_med = cli.main(
        [
            "ingest-medeval",
            str(FIXTURES_DIR / "medeval_valid.json"),
            "--registry-dir",
            str(reg_dir),
            "--source-url",
            "https://example.org/override-medeval",
        ]
    )
    assert rc_med == 0

    # 4. Live Inspect AI import
    rc_ins = cli.main(
        [
            "ingest-inspect",
            str(FIXTURES_DIR / "inspect_success.json"),
            "--registry-dir",
            str(reg_dir),
        ]
    )
    assert rc_ins == 0

    # Validate updated registry cleanly under --strict --require-v2
    assert cli.main(["--registry", str(reg_dir), "validate", "--strict", "--require-v2"]) == 0
    reg = load_registry(reg_dir)
    assert len(reg.scores) == 4

    sf = ScoreFileV2.model_validate(yaml.safe_load(score_file.read_text(encoding="utf-8")))
    shas = [r.provenance_sha256 for r in sf.records[-3:]]
    assert all(isinstance(s, str) and len(s) == 64 for s in shas)
    assert sf.records[-1].harness == "inspect_ai"
    assert sf.records[-1].raw_score == 72.5
    assert sf.records[-1].stderr == 3.1


def test_ingest_failures_reject_atomically(tmp_path: Path) -> None:
    reg_dir = _make_isolated_v2_registry(tmp_path)
    score_file = reg_dir / "scores" / "sample-model-v2.yaml"
    original_bytes = score_file.read_bytes()

    # Tampered SHA-256 receipt
    assert (
        cli.main(
            [
                "ingest-receipt",
                str(FIXTURES_DIR / "receipt_tampered.json"),
                "--registry-dir",
                str(reg_dir),
            ]
        )
        == 1
    )

    # Failed Inspect AI run (status != success)
    assert (
        cli.main(
            [
                "ingest-inspect",
                str(FIXTURES_DIR / "inspect_failed.json"),
                "--registry-dir",
                str(reg_dir),
            ]
        )
        == 1
    )

    # Unknown model or benchmark slug
    assert (
        cli.main(
            [
                "ingest-receipt",
                str(FIXTURES_DIR / "receipt_valid.json"),
                "--registry-dir",
                str(reg_dir),
                "--model",
                "nonexistent-model",
            ]
        )
        == 1
    )
    assert (
        cli.main(
            [
                "ingest-medeval",
                str(FIXTURES_DIR / "medeval_valid.json"),
                "--registry-dir",
                str(reg_dir),
                "--benchmark",
                "nonexistent-benchmark",
            ]
        )
        == 1
    )

    # Out-of-range / NaN score
    bad_json = tmp_path / "bad_score.json"
    bad_data = json.loads((FIXTURES_DIR / "medeval_valid.json").read_text(encoding="utf-8"))
    bad_data["raw_score"] = 150.0
    bad_json.write_text(json.dumps(bad_data), encoding="utf-8")
    assert (
        cli.main(
            [
                "ingest-medeval",
                str(bad_json),
                "--registry-dir",
                str(reg_dir),
            ]
        )
        == 1
    )

    # Confirm score file remained completely untouched after all failures
    assert score_file.read_bytes() == original_bytes
    shutil.rmtree(tmp_path / "unused", ignore_errors=True)
