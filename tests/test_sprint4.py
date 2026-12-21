"""Sprint 4 (v4.0.0-rc.1) unit, Croissant 1.0+RAI, clean-room blind & paper artifact tests."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import yaml

from engine.export_governance import (
    SCOPE_DISCLAIMER,
    UNKNOWN_UPSTREAM,
    build_governance_crosswalk,
    compile_governance_bundle,
    write_governance_artifacts,
)
from engine.irt_rasch import compute_cluster_robust_and_per_benchmark_did
from engine.ltt_certify import build_not_applicable_breakdown
from scripts.build_paper_figures import build_paper_artifacts
from scripts.export_blind_bundle import CC_BY_TABLES, export_blind_bundle

REPO_ROOT = Path(__file__).resolve().parent.parent
V3_DIR = REPO_ROOT / "web" / "public" / "api" / "v3"
WH_DIR = V3_DIR / "warehouse"


def test_governance_crosswalk_and_bundle_100pct(tmp_path: Path) -> None:
    rows = build_governance_crosswalk()
    assert len(rows) == 32
    pks = {(r["artifact_standard"], r["clause_id"]) for r in rows}
    assert len(pks) == len(rows)
    assert {r["pillar_id"] for r in rows} == {1, 2, 3, 4, 5, 6, 7}

    tmp_v3 = tmp_path / "v3"
    tmp_wh = tmp_v3 / "warehouse"
    tmp_v3.mkdir(parents=True)
    payload = write_governance_artifacts(
        v3_dir=tmp_v3,
        warehouse_dir=tmp_wh,
        registry_tree_sha256="abc123",
        data_as_of="2026-12-21",
    )
    assert payload["row_count"] == 32
    assert (tmp_wh / "dim_governance_crosswalk.parquet").exists()
    assert (tmp_wh / "dim_governance_crosswalk.csv").exists()
    assert len(gzip.compress((tmp_v3 / "governance_crosswalk.json").read_bytes())) < 30 * 1024

    with pytest.raises(ValueError):
        compile_governance_bundle(
            model_id="does-not-exist-xyz", warehouse_dir=WH_DIR, v3_dir=V3_DIR
        )

    bundle = compile_governance_bundle(
        model_id="claude-opus-5-5", warehouse_dir=WH_DIR, v3_dir=V3_DIR
    )
    amc = bundle["chai_applied_model_card_v02"]
    assert amc["scope_disclaimer"] == SCOPE_DISCLAIMER
    assert amc["ReleaseInfo"]["training_data_cutoff"] == UNKNOWN_UPSTREAM
    assert len(bundle["tripod_llm_checklist"]["items"]) == 19
    b10 = bundle["post_hti5_rfp_pack"]["block_b10_hospital_monitoring_template"]
    assert len(b10) == 11 and all(v is None for v in b10.values())
    assert SCOPE_DISCLAIMER in bundle["markdown_dossier"]


def test_cluster_robust_did_and_not_applicable_breakdown() -> None:
    # Underpowered arm
    under = compute_cluster_robust_and_per_benchmark_did(
        records=[
            {
                "model_id": "m1",
                "benchmark_slug": "b1",
                "contamination_window": "prospective",
                "raw_score": 60.0,
            }
        ],
        min_arm_n=8,
    )
    assert under["cluster_robust_did"]["status"] == "INSUFFICIENT_POWER"
    assert under["per_benchmark_did"]["b1"]["status"] == "INSUFFICIENT_POWER"

    # Full two-way demeaned cluster-robust DiD with >= 8 per arm
    recs = []
    for i in range(8):
        recs.append(
            {
                "model_id": f"m{i}",
                "benchmark_slug": "b1" if i % 2 == 0 else "b2",
                "contamination_window": "prospective",
                "raw_score": 50.0 + i,
            }
        )
        recs.append(
            {
                "model_id": f"m{i}",
                "benchmark_slug": "b1" if i % 2 == 0 else "b2",
                "contamination_window": "retrospective",
                "raw_score": 62.0 + i,
            }
        )
    res = compute_cluster_robust_and_per_benchmark_did(records=recs, min_arm_n=8)
    cr = res["cluster_robust_did"]
    assert cr["status"] == "OK"
    assert cr["conservative_cluster_se"] == max(cr["se_model_cluster"], cr["se_benchmark_cluster"])
    assert cr["ci95_low"] <= cr["lift_pp"] <= cr["ci95_high"]

    # Single-cluster SE edge case
    single_cluster = [
        {
            "model_id": "m_only",
            "benchmark_slug": "b_only",
            "contamination_window": "prospective" if i < 8 else "retrospective",
            "raw_score": 50.0 + (i % 8),
        }
        for i in range(16)
    ]
    sc_res = compute_cluster_robust_and_per_benchmark_did(records=single_cluster, min_arm_n=8)
    assert sc_res["cluster_robust_did"]["se_model_cluster"] == 0.0

    # Empty / single-record cluster branch
    import numpy as np

    from engine.irt_rasch import _cluster_se

    assert _cluster_se(np.array([1.0]), ["c1"]) == 0.0

    # NOT_APPLICABLE_METRIC breakdown
    na = build_not_applicable_breakdown(
        [
            {"benchmark_slug": "medqa-usmle", "metric_family": "binomial_proportion"},
            {"benchmark_slug": "healthbench", "metric_family": "rubric_score"},
            {"benchmark_slug": "medhelm", "metric_family": "pairwise_win_rate"},
        ]
    )
    assert na["total_not_applicable_pairs"] == 2
    assert na["by_metric_family"] == {"pairwise_win_rate": 1, "rubric_score": 1}


def test_croissant_v4_rai_and_hf_dataset_card() -> None:
    croissant = json.loads((V3_DIR / "croissant.json").read_text(encoding="utf-8"))
    assert croissant["conformsTo"] == "http://mlcommons.org/croissant/1.0"
    assert "rai" in croissant["@context"]
    for key in (
        "rai:dataCollection",
        "rai:dataCollectionType",
        "rai:dataPreprocessingProtocol",
        "rai:dataAnnotationProtocol",
        "rai:dataBiases",
        "rai:dataLimitations",
        "rai:dataUseCases",
        "rai:dataSocialImpact",
    ):
        assert key in croissant and croissant[key]

    dist = croissant["distribution"]
    assert len(dist) == 12
    assert len(croissant["recordSet"]) == 12
    names = {d["name"] for d in dist}
    assert "fact_scores_index.parquet" not in names
    assert "dim_governance_crosswalk.parquet" in names

    for d in dist:
        p = WH_DIR / d["name"]
        assert p.exists()
        actual_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        assert d["sha256"] == actual_sha

    hf_card = (REPO_ROOT / "docs" / "hf_dataset_card.md").read_text(encoding="utf-8")
    assert hf_card.startswith("---\n")
    fm = yaml.safe_load(hf_card.split("---")[1])
    assert fm["license"] == "cc-by-4.0"
    assert "fact_scores_index.parquet" not in hf_card


def test_double_blind_bundle_zero_leaks_and_paper_figures(tmp_path: Path) -> None:
    blind_dir = tmp_path / "blind_bundle"
    manifest = export_blind_bundle(repo_root=REPO_ROOT, out_dir=blind_dir)
    assert manifest["leaked_identifiers"] == 0, manifest["leak_samples"]
    assert manifest["has_fact_scores_index"] is False
    assert manifest["cc_by_tables_copied"] == len(CC_BY_TABLES) == 12
    blind_croissant = json.loads((blind_dir / "croissant_blind.json").read_text(encoding="utf-8"))
    assert blind_croissant["conformsTo"] == "http://mlcommons.org/croissant/1.0"
    import re as _re

    _strict_tokens = (
        "mal" + "hotra",
        "che" + "tanya",
        "medbench" + "audit",
        "2548" + "5733",
        "2544" + "8287",
        "2503" + "7360",
        "jz" + "dvn",
        "orc" + "id",
        "linke" + "din",
    )
    _strict_re = _re.compile("|".join(_strict_tokens), _re.I)
    _text_exts = {".py", ".md", ".json", ".toml", ".yml", ".yaml", ".txt", ".tex", ".csv"}
    for _p in blind_dir.rglob("*"):
        if _p.is_file() and _p.suffix.lower() in _text_exts:
            _txt = _p.read_text(encoding="utf-8", errors="ignore")
            _m = _strict_re.search(_txt)
            assert _m is None, f"Blind leak in {_p.relative_to(blind_dir)}: {_m.group(0)}"
        elif _p.is_file() and _p.suffix.lower() == ".parquet":
            _tbl = pq.read_table(_p)
            for _col in _tbl.column_names:
                for _v in _tbl[_col].to_pylist():
                    if isinstance(_v, str):
                        assert not _strict_re.search(_v), f"Parquet leak in {_p.name}[{_col}]"
    assert (
        pq.read_table(
            blind_dir / "data" / "warehouse" / "dim_governance_crosswalk.parquet"
        ).num_rows
        == 32
    )

    fig_dir = tmp_path / "paper_figs"
    figs = build_paper_artifacts(repo_root=REPO_ROOT, out_dir=fig_dir)
    assert len(figs["figures"]) == 5
    for fname in figs["figures"] + [figs["tables"], figs["numbers"]]:
        content = (fig_dir / fname).read_text(encoding="utf-8")
        assert len(content) > 100
        assert "NaN" not in content


def test_sprint4_size_budgets() -> None:
    compiled_gz = len(
        gzip.compress((REPO_ROOT / "web" / "src" / "data" / "compiled.json").read_bytes())
    )
    assert compiled_gz < 45 * 1024, f"compiled.json exceeded 45 KB gz: {compiled_gz}"
    gov_gz = len(gzip.compress((V3_DIR / "governance_crosswalk.json").read_bytes()))
    assert gov_gz < 30 * 1024, f"governance_crosswalk.json exceeded 30 KB gz: {gov_gz}"
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    assert idx["schema_version"] == "4.0.1"
