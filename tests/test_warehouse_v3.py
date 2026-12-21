"""Contract, Parquet round-trip, referential integrity, and manifest tests for /api/v3/."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pyarrow.parquet as pq
import yaml

from engine.exports import build_compiled, write_outputs
from engine.schemas import load_registry

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = REPO_ROOT / "registry"


def test_v3_star_schema_warehouse_psychometrics_dq_and_manifests(tmp_path: Path) -> None:
    reg = load_registry(REGISTRY_DIR)
    compiled, scenarios_bundle = build_compiled(reg)

    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    write_outputs(compiled, scenarios_bundle, out1, registry=reg, registry_dir=REGISTRY_DIR)
    write_outputs(compiled, scenarios_bundle, out2, registry=reg, registry_dir=REGISTRY_DIR)

    v3 = out1 / "public" / "api" / "v3"
    wh = v3 / "warehouse"
    manifests = v3 / "manifests"

    expected_counts = {
        "dim_benchmarks": 41,
        "dim_models": 112,
        "fact_scores": 664,
        "fact_claims_vs_replications": 8,
    }
    tables_csv: dict[str, list[dict[str, str]]] = {}
    tables_pq = {}

    for tname in (
        "dim_benchmarks",
        "dim_models",
        "fact_scores",
        "fact_claims_vs_replications",
        "fact_failure_modes",
    ):
        pq_path = wh / f"{tname}.parquet"
        csv_path = wh / f"{tname}.csv"
        assert pq_path.exists() and csv_path.exists(), f"Missing {tname} export"

        tbl = pq.read_table(pq_path)
        tables_pq[tname] = tbl
        with csv_path.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        tables_csv[tname] = rows

        assert tbl.num_rows == len(rows)
        if tname in expected_counts:
            assert tbl.num_rows == expected_counts[tname]
        else:
            assert tbl.num_rows >= 6

    # Strict referential integrity across foreign keys
    valid_models = {r["model_id"] for r in tables_csv["dim_models"]}
    valid_benches = {r["benchmark_slug"] for r in tables_csv["dim_benchmarks"]}
    assert len(valid_models) == 112
    assert len(valid_benches) == 41

    for tname in ("fact_scores", "fact_claims_vs_replications", "fact_failure_modes"):
        for row in tables_csv[tname]:
            assert row["model_id"] in valid_models, f"{tname}: unknown model_id {row['model_id']}"
            assert row["benchmark_slug"] in valid_benches, (
                f"{tname}: unknown benchmark_slug {row['benchmark_slug']}"
            )

    # Wilson CI bounds & contamination timing check on fact_scores
    fs_dict = tables_pq["fact_scores"].to_pydict()
    for idx in range(tables_pq["fact_scores"].num_rows):
        raw = fs_dict["raw_score"][idx]
        w_lo = fs_dict["wilson_ci_low"][idx]
        w_hi = fs_dict["wilson_ci_high"][idx]
        m_fam = fs_dict["metric_family"][idx]
        ci_app = fs_dict["ci_applicability"][idx]
        if m_fam != "binomial_proportion":
            assert w_lo is None and w_hi is None
            assert ci_app == "non_binomial_metric_excluded"
        else:
            assert ci_app == "binomial_wilson_valid"
        if w_lo is not None and w_hi is not None:
            assert 0.0 <= w_lo <= raw <= w_hi <= 100.0
        assert fs_dict["contamination_window"][idx] in ("prospective", "retrospective", "unknown")

    db_dict = tables_pq["dim_benchmarks"].to_pydict()
    for idx in range(tables_pq["dim_benchmarks"].num_rows):
        if db_dict["metric_family"][idx] != "binomial_proportion":
            assert db_dict["mde_80_pp"][idx] is None
            assert db_dict["power_tier"][idx] is None
            assert db_dict["ci_applicability"][idx] == "non_binomial_metric_excluded"

    # Analytical integrity: psychometrics.json
    psy = json.loads((v3 / "psychometrics.json").read_text(encoding="utf-8"))
    assert psy["schema_version"] == 3
    assert len(psy["benchmarks"]) == 41
    for brow in psy["benchmarks"]:
        mde = brow["mde_80_pp"]
        if mde is not None:
            assert math.isfinite(mde) and mde > 0.0
            assert brow["power_tier"] in ("high_power", "moderate_power", "low_power")

    spearman = psy["inter_benchmark_spearman"]
    for si, row in spearman.items():
        assert row[si] == 1.0
        for val in row.values():
            if val is not None:
                assert -1.0 <= val <= 1.0

    pca = psy["latent_factor_pca"]
    assert pca["pca_status"] == "insufficient_density"
    assert pca["explained_variance_ratio"] == []
    assert pca["loadings"] == {}
    assert pca["imputed_cell_fraction"] > 0.30

    dc_pca = psy["dense_core_pca"]
    assert dc_pca["pca_status"] == "ok"
    assert dc_pca["imputed_cell_fraction"] <= 0.30
    assert len(dc_pca["explained_variance_ratio"]) == 2
    assert sum(dc_pca["explained_variance_ratio"]) <= 1.0001

    # Decision inputs integrity: decision_inputs.json
    dec = json.loads((v3 / "decision_inputs.json").read_text(encoding="utf-8"))
    assert len(dec["candidates"]) == 112
    assert len(dec["fixed_ideal_defaults"]) == 5
    for win_map in dec["bootstrap_win_probabilities"].values():
        assert len(win_map) >= 40
        for row in win_map.values():
            assert 0.0 <= row["p_beats_baseline"] <= 1.0
            assert row["minimax_regret"] >= 0.0

    # Data quality report, snapshot diff, OpenAPI, index & manifests
    dq = json.loads((v3 / "dq_report.json").read_text(encoding="utf-8"))
    assert dq["dq_passed"] is True
    assert all(
        chk["passed"] and chk["violations"] == 0 for chk in dq["foreign_key_checks"].values()
    )
    assert sum(dq["evidence_tier_distribution"].values()) == 664

    sdiff = json.loads((v3 / "snapshot_diff.json").read_text(encoding="utf-8"))
    assert sdiff["baseline_version"] == "2.0.1"
    assert len(sdiff["benchmarks_added"]) == 15
    assert len(sdiff["models_added"]) == 73
    assert sdiff["score_delta"] == 464
    assert sdiff["open_weight_ranked_delta"] >= 5
    assert sdiff["claims_vs_replications_added"] == 8

    openapi = json.loads((v3 / "openapi.json").read_text(encoding="utf-8"))
    assert openapi["openapi"] == "3.1.0"
    assert "/api/v3/warehouse/fact_scores.parquet" in openapi["paths"]
    assert "/api/v3/decision_classifiers.json" in openapi["paths"]

    idx_v3 = json.loads((v3 / "index.json").read_text(encoding="utf-8"))
    assert idx_v3["endpoints"]["decision_classifiers"] == "/api/v3/decision_classifiers.json"

    dc_payload = json.loads((v3 / "decision_classifiers.json").read_text(encoding="utf-8"))
    assert dc_payload["count"] == 24
    assert len(dc_payload["classifiers"]) == 24
    assert len(dc_payload["verified_cascade_studies"]) == 2

    dm_dict = tables_pq["dim_models"].to_pydict()
    assert {"model_paradigm", "output_tokens_free", "aa_decision_index_v2_1"} <= set(dm_dict.keys())
    assert dm_dict["model_paradigm"].count("decision_classifier") == 24
    assert {
        "ece",
        "brier_score",
        "error_detection_auroc",
        "overconfident_p1_pct",
        "option_rotation_flip_pct",
        "referral_20pct_error_capture_pct",
    } <= set(fs_dict.keys())
    meddm_rows = [
        i for i, slug in enumerate(fs_dict["benchmark_slug"]) if slug == "meddm-bench"
    ]
    assert len(meddm_rows) == 6
    assert all(fs_dict["wilson_ci_low"][i] is None for i in meddm_rows)
    assert all(fs_dict["ci_applicability"][i] == "non_binomial_metric_excluded" for i in meddm_rows)

    dbt_doc = yaml.safe_load((manifests / "dbt_sources.yml").read_text(encoding="utf-8"))
    assert dbt_doc["version"] == 2
    assert len(dbt_doc["sources"][0]["tables"]) == 5

    for sql_name in ("duckdb_init.sql", "snowflake_ddl.sql", "bigquery_ddl.sql"):
        txt = (manifests / sql_name).read_text(encoding="utf-8")
        assert "fact_scores" in txt and "dim_models" in txt

    headers = (out1 / "public" / "_headers").read_text(encoding="utf-8")
    assert "/api/v3/*" in headers

    # Deterministic JSON & manifest generation across consecutive runs
    v3_2 = out2 / "public" / "api" / "v3"
    for fname in (
        "index.json",
        "psychometrics.json",
        "decision_inputs.json",
        "dq_report.json",
        "snapshot_diff.json",
        "claims_vs_replications.json",
        "bibtex_catalog.json",
        "openapi.json",
    ):
        assert (v3 / fname).read_bytes() == (v3_2 / fname).read_bytes()
    assert (manifests / "dbt_sources.yml").read_bytes() == (
        v3_2 / "manifests" / "dbt_sources.yml"
    ).read_bytes()

    # F-02 hard foreign-key conservation check: fact_scores* -> dim_source.source_id
    ds_ids = set(pq.read_table(wh / "dim_source.parquet")["source_id"].to_pylist())
    for tbl_name, expected_n in (
        ("fact_scores", 664),
        ("fact_scores_open", 140),
        ("fact_scores_index", 524),
    ):
        tbl = pq.read_table(wh / f"{tbl_name}.parquet")
        sids = tbl["source_id"].to_pylist()
        assert len(sids) == expected_n
        assert all(sid in ds_ids for sid in sids), f"Orphan source_id in {tbl_name}"
        assert "source_channel" in tbl.column_names
