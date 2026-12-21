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
    assert len(fs) == 528
    assert len(f_open) + len(f_idx) == len(fs) == 528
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

    assert len(gaps) == 3742
    assert sp["active_matrix_cells"] == 112 * 38 == 4256
    assert sp["scored_matrix_cells"] == 112 * 35 == 3920
    assert sp["canonical_observed_pairs"] + len(gaps) == 4256
    assert sum(1 for g in gaps if g["in_scored_panel"]) == sp["scored_gap_cells"] == 3406
    assert sum(sp["missing_reason_counts"].values()) == len(gaps)


def test_llms_txt_croissant_and_objective_ablation() -> None:
    llms = (PUBLIC / "llms.txt").read_text(encoding="utf-8")
    llms_full = (PUBLIC / "llms-full.txt").read_text(encoding="utf-8")
    assert "10.5281/zenodo.25448287" in llms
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
    assert len(ab["benchmarks"]) == 38
