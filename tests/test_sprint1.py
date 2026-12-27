"""Sprint 1 (v3.1.0-rc.1) integration and artifact contract tests."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pyarrow.parquet as pq

from engine.schemas import load_registry
from engine.sprint1 import RESTRICTED_TOS_HOSTS, classify_source_license, verify_license_partition

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC = REPO_ROOT / "web" / "public"
V3_DIR = PUBLIC / "api" / "v3"
WH_DIR = V3_DIR / "warehouse"
SLICES_DIR = V3_DIR / "slices"


def test_route_slices_under_50kb_gzip() -> None:
    expected = {
        "home.json",
        "observatory.json",
        "compare.json",
        "atlas.json",
        "decide.json",
        "picker.json",
    }
    found = {p.name for p in SLICES_DIR.glob("*.json")}
    assert expected <= found
    for name in expected:
        raw = (SLICES_DIR / name).read_bytes()
        gz_len = len(gzip.compress(raw))
        assert gz_len < 50 * 1024, f"{name} exceeded 50 KB gz: {gz_len}"


def test_license_partition_parquet_and_gate() -> None:
    reg = load_registry(REPO_ROOT / "registry")
    assert verify_license_partition(reg) == []

    ds = pq.read_table(WH_DIR / "dim_source.parquet").to_pylist()
    fs = pq.read_table(WH_DIR / "fact_scores.parquet").to_pylist()
    f_open = pq.read_table(WH_DIR / "fact_scores_open.parquet").to_pylist()
    f_idx = pq.read_table(WH_DIR / "fact_scores_index.parquet").to_pylist()

    assert len(ds) > 0
    assert len(fs) == 664
    assert len(f_open) + len(f_idx) == len(fs) == 664
    assert all(r["redistribution_tier"] == "OPEN_CC_BY" for r in f_open)
    assert all(r["redistribution_tier"] != "OPEN_CC_BY" for r in f_idx)

    # Confirm every TOS-restricted host is blocked from OPEN_CC_BY without waiver
    for src in ds:
        if src["host_domain"] in RESTRICTED_TOS_HOSTS and not src["redistribution_waiver_url"]:
            assert src["redistribution_tier"] != "OPEN_CC_BY"

    vals_cls = classify_source_license("https://www.vals.ai/benchmarks/medscribe")
    assert vals_cls["redistribution_tier"] == "ATTRIBUTED_INDEX_ONLY"
    arxiv_cls = classify_source_license("https://arxiv.org/abs/2505.23802")
    assert arxiv_cls["redistribution_tier"] == "OPEN_CC_BY"
    cb_cls = classify_source_license("https://clinicalevals.ai/x")
    assert cb_cls["same_db_family_id"] == "clinicalbenchmarks_shared_db"


def test_coverage_gap_ledger_exact_denominators() -> None:
    gaps = pq.read_table(WH_DIR / "fact_coverage_gap.parquet").to_pylist()
    dq = json.loads((V3_DIR / "dq_report.json").read_text(encoding="utf-8"))
    sp = dq["sparsity_summary"]

    assert len(gaps) == 3951
    assert sp["active_matrix_cells"] == 112 * 41 == 4592
    assert sp["scored_matrix_cells"] == 112 * 37 == 4144
    assert sp["canonical_observed_pairs"] + len(gaps) == 4592
    assert sum(1 for g in gaps if g["in_scored_panel"]) == sp["scored_gap_cells"] == 3503
    assert sum(sp["missing_reason_counts"].values()) == len(gaps)


def test_llms_txt_croissant_and_objective_ablation() -> None:
    llms = (PUBLIC / "llms.txt").read_text(encoding="utf-8")
    llms_full = (PUBLIC / "llms-full.txt").read_text(encoding="utf-8")
    assert "10.5281/zenodo.25485733" in llms
    assert "fact_scores_open.parquet" in llms
    assert "fact_coverage_gap.parquet" in llms_full

    croissant = json.loads((V3_DIR / "croissant.json").read_text(encoding="utf-8"))
    assert croissant["conformsTo"] == "http://mlcommons.org/croissant/1.0"
    assert "cr" in croissant["@context"] and "rai" in croissant["@context"]
    dist_names = {d["name"] for d in croissant["distribution"]}
    assert "fact_scores_open.parquet" in dist_names
    assert "fact_scores_index.parquet" not in dist_names

    dq = json.loads((V3_DIR / "dq_report.json").read_text(encoding="utf-8"))
    ab = dq["objective_rubric_ablation"]
    assert -1.0 <= ab["spearman_rho"] <= 1.0
    assert 0.0 <= ab["clean_pool_jaccard"] <= 1.0
    assert len(ab["benchmarks"]) == 41


def test_sprint1_unit_branches_100pct(tmp_path: Path) -> None:
    """Exercise every helper and edge branch in engine.sprint1 for 100% line coverage."""
    from types import SimpleNamespace

    from engine.sprint1 import (
        _decimal_precision,
        _norm_date,
        build_dim_source_and_score_map,
        build_fact_coverage_gap_rows,
        compute_objective_rubric_ablation,
        partition_fact_scores,
        verify_license_partition,
        write_sprint1_outputs,
    )

    assert _decimal_precision(80.0) == 0
    assert _decimal_precision(80.25) == 2
    assert _norm_date("2026-05") == "2026-05-01"
    assert _norm_date("2026-05-12T00:00:00Z") == "2026-05-12"
    assert _norm_date("") == "2026-12-20"

    # Secondary / fallback branches in build_dim_source_and_score_map and partition_fact_scores
    mock_rec = SimpleNamespace(
        benchmark_slug="b1",
        source_url="https://example.org/board",
        evaluated_at=None,
        date="2026-03",
        raw_score=None,
        score=77.5,
    )
    mock_reg = SimpleNamespace(scores=[("m1", mock_rec)])
    _, smeta = build_dim_source_and_score_map(mock_reg)  # type: ignore[arg-type]
    import pytest

    # Secondary raw_score lookup succeeds when URL is omitted & unambiguous
    enriched, op, idx = partition_fact_scores(
        [
            {
                "model_id": "m1",
                "benchmark_slug": "b1",
                "source_url": None,
                "raw_score": 77.5,
            },
        ],
        smeta,
    )
    assert len(enriched) == 1 and len(op) == 0 and len(idx) == 1

    # Fail loudly on missing source record
    with pytest.raises(ValueError, match="Unmapped source record"):
        partition_fact_scores(
            [{"model_id": "mx", "benchmark_slug": "bx", "source_url": None, "raw_score": None}],
            smeta,
        )

    # Fail loudly on ambiguous multi-record collision (same raw_score, different source_url/tier)
    amb_rec_a = SimpleNamespace(
        benchmark_slug="b_amb",
        source_url="https://arxiv.org/abs/1",
        evaluated_at=None,
        date="2026-03",
        raw_score=50.0,
        score=50.0,
    )
    amb_rec_b = SimpleNamespace(
        benchmark_slug="b_amb",
        source_url="https://www.vals.ai/benchmarks/x",
        evaluated_at=None,
        date="2026-03",
        raw_score=50.0,
        score=50.0,
    )
    amb_reg = SimpleNamespace(scores=[("m1", amb_rec_a), ("m1", amb_rec_b)])
    _, amb_meta = build_dim_source_and_score_map(amb_reg)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Ambiguous source mapping"):
        partition_fact_scores(
            [{"model_id": "m1", "benchmark_slug": "b_amb", "source_url": None, "raw_score": 50.0}],
            amb_meta,
        )

    # Also cover OPEN_CC_BY branch in partition_fact_scores
    enriched2, op2, idx2 = partition_fact_scores(
        [{"model_id": "m1", "benchmark_slug": "b1", "source_url": "https://arxiv.org/abs/1"}],
        {
            ("m1", "b1", "https://arxiv.org/abs/1"): {
                "source_id": "s1",
                "redistribution_tier": "OPEN_CC_BY",
            }
        },
    )
    assert len(op2) == 1 and len(idx2) == 0 and enriched2[0]["redistribution_tier"] == "OPEN_CC_BY"

    # Cover verify_license_partition error branches via monkeypatching
    import engine.sprint1 as s1_mod

    orig_build = s1_mod.build_dim_source_and_score_map
    try:
        s1_mod.build_dim_source_and_score_map = lambda _r: ([], {})  # type: ignore[assignment]
        assert any("Unmapped source_id" in e for e in verify_license_partition(mock_reg))  # type: ignore[arg-type]

        s1_mod.build_dim_source_and_score_map = lambda _r: (  # type: ignore[assignment]
            [
                {
                    "source_id": "s_bad",
                    "host_domain": "vals.ai",
                    "redistribution_tier": "OPEN_CC_BY",
                    "redistribution_waiver_url": None,
                }
            ],
            {
                ("m1", "b1", "https://example.org/board"): {
                    "source_id": "s_bad",
                    "redistribution_tier": "OPEN_CC_BY",
                }
            },
        )
        assert any("TOS-restricted host" in e for e in verify_license_partition(mock_reg))  # type: ignore[arg-type]

        # Cover partition count mismatch guard (reachable only if list mutated mid-loop)
        class _FlipList(list):
            def __len__(self) -> int:
                return 999

        bad_reg = SimpleNamespace(scores=_FlipList([("m1", mock_rec)]))
        s1_mod.build_dim_source_and_score_map = orig_build
        assert any("Partition count mismatch" in e for e in verify_license_partition(bad_reg))  # type: ignore[arg-type]
    finally:
        s1_mod.build_dim_source_and_score_map = orig_build

    # Exercise build_fact_coverage_gap_rows + compute_objective_rubric_ablation on real registry
    reg = load_registry(REPO_ROOT / "registry")
    compiled_full = {
        "meta": {"data_as_of": "2026-12-20"},
        "summary_counts": json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))[
            "summary_counts"
        ],
        "benchmarks": json.loads((V3_DIR.parent / "v2" / "benchmarks.json").read_text("utf-8")),
        "models": json.loads((V3_DIR.parent / "v2" / "models.json").read_text("utf-8")),
        "true_index_default": json.loads(
            (V3_DIR.parent / "v2" / "true_index.json").read_text("utf-8")
        ),
        "graveyard_benchmarks": [],
    }
    gap_rows, sp = build_fact_coverage_gap_rows(reg, compiled_full)
    assert len(gap_rows) == sp["active_gap_cells"]
    assert "suite_unscored" in sp["missing_reason_counts"]
    ab = compute_objective_rubric_ablation(reg, compiled_full)
    assert ab["full_clean_pool_count"] == 24

    # Exercise write_sprint1_outputs end-to-end inside isolated tmp_path
    import shutil

    tmp_pub = tmp_path / "public"
    tmp_v3 = tmp_pub / "api" / "v3"
    tmp_wh = tmp_v3 / "warehouse"
    tmp_wh.mkdir(parents=True)
    for fn in (
        "dq_report.json",
        "index.json",
        "psychometrics.json",
        "judge_bias_audit.json",
        "upgrade_regressions.json",
        "workflow_open_vs_closed_gaps.json",
        "coverage_gaps.json",
        "frontier_velocity.json",
        "decision_classifiers.json",
    ):
        shutil.copy2(V3_DIR / fn, tmp_v3 / fn)
    shutil.copy2(WH_DIR / "fact_scores.parquet", tmp_wh / "fact_scores.parquet")
    import pyarrow.parquet as _pq

    _ft = _pq.read_table(tmp_wh / "fact_scores.parquet")
    if "redistribution_tier" in _ft.column_names:
        _ft = _ft.drop(["redistribution_tier"])
        _pq.write_table(_ft, tmp_wh / "fact_scores.parquet")

    dq_copy = json.loads((tmp_v3 / "dq_report.json").read_text(encoding="utf-8"))
    idx_copy = json.loads((tmp_v3 / "index.json").read_text(encoding="utf-8"))
    res = write_sprint1_outputs(
        registry=reg,
        compiled=compiled_full,
        v3_dir=tmp_v3,
        warehouse_dir=tmp_wh,
        public_dir=tmp_pub,
        index_payload=idx_copy,
        dq_report=dq_copy,
    )
    assert res["license_partition"]["total_scores"] == 664
    assert res["objective_rubric_ablation"]["full_clean_pool_count"] == 24
    assert (tmp_pub / "llms.txt").exists()
    assert (tmp_v3 / "croissant.json").exists()
