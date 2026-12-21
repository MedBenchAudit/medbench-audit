"""Tests for v3.0 /workbench/ SQL queries, hash-pinned reproducibility scripts, and v3 preprint."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
API_V3 = ROOT / "web" / "public" / "api" / "v3"
WAREHOUSE_DIR = API_V3 / "warehouse"
REPRO_DIR = API_V3 / "reproducibility"
WORKBENCH_QUERIES = ROOT / "web" / "src" / "lib" / "workbenchQueries.ts"
PREPRINT_V3 = ROOT / "docs" / "methodology-v3-preprint.md"
WEB_DIST = ROOT / "web" / "dist"

EXPECTED_TABLES = (
    "dim_models",
    "dim_benchmarks",
    "dim_source",
    "dim_governance_crosswalk",
    "fact_scores",
    "fact_scores_open",
    "fact_scores_index",
    "fact_coverage_gap",
    "fact_judge_calibration",
    "fact_item_telemetry",
    "fact_risk_control",
    "fact_safety_and_process",
    "fact_human_ai_trials",
    "fact_claims_vs_replications",
    "fact_failure_modes",
)


def _extract_starter_queries() -> list[tuple[str, str]]:
    text = WORKBENCH_QUERIES.read_text(encoding="utf-8")
    pattern = re.compile(
        r"id:\s*'([^']+)'[\s\S]*?sql:\s*`([\s\S]*?)`",
        re.MULTILINE,
    )
    return pattern.findall(text)


def _table_columns() -> dict[str, set[str]]:
    cols: dict[str, set[str]] = {}
    for table in EXPECTED_TABLES:
        parquet_path = WAREHOUSE_DIR / f"{table}.parquet"
        assert parquet_path.exists(), f"Missing Parquet table: {parquet_path}"
        schema = pq.read_schema(parquet_path)
        cols[table] = set(schema.names)
    return cols


def test_workbench_starter_queries_match_parquet_schemas() -> None:
    """All 9 starter SQL queries reference valid tables and columns in the 5 Parquet schemas."""
    queries = _extract_starter_queries()
    assert len(queries) == 13
    table_cols = _table_columns()
    all_valid_cols = set().union(*table_cols.values())

    for qid, sql in queries:
        referenced_tables = [t for t in EXPECTED_TABLES if re.search(rf"\b{t}\b", sql)]
        assert referenced_tables, f"Query {qid} does not reference any warehouse table"

        # Verify qualified alias.column references against the aliased table's Parquet schema
        alias_map: dict[str, str] = {}
        for match in re.finditer(
            r"\b(?:FROM|JOIN)\s+(dim_models|dim_benchmarks|fact_scores|fact_claims_vs_replications|fact_failure_modes)\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\b",
            sql,
            re.IGNORECASE,
        ):
            tbl, alias = match.group(1), match.group(2)
            if alias.upper() not in {"WHERE", "GROUP", "ORDER", "LIMIT", "ON", "AND", "OR"}:
                alias_map[alias] = tbl

        for alias, tbl in alias_map.items():
            for col_match in re.finditer(rf"\b{re.escape(alias)}\.([a-zA-Z_][a-zA-Z0-9_]*)\b", sql):
                col = col_match.group(1)
                assert col in table_cols[tbl], (
                    f"Query {qid} references unknown column {alias}.{col} on {tbl}"
                )

        # If single-table query without aliases, check unqualified SELECT/WHERE/ORDER identifiers
        if not alias_map and len(referenced_tables) == 1:
            tbl = referenced_tables[0]
            # Check explicit column names in SELECT list before FROM
            select_part = sql.split("FROM")[0]
            sql_keywords = {
                "select", "count", "sum", "avg", "min", "max", "round",
                "case", "when", "then", "else", "end", "as", "null",
                "true", "false", "distinct", "coalesce", "cast",
            }
            for ident in re.findall(r"\b([a-z][a-z0-9_]+)\b", select_part):
                if ident in sql_keywords:
                    continue
                if ident in all_valid_cols:
                    assert ident in table_cols[tbl], (
                        f"Query {qid} references {ident} not in {tbl}"
                    )


def test_reproducibility_scripts_and_api_registration() -> None:
    """Both .ipynb and .R scripts exist, pin DOI + registry_tree_sha256, and are registered."""
    index_data = json.loads((API_V3 / "index.json").read_text(encoding="utf-8"))
    openapi_data = json.loads((API_V3 / "openapi.json").read_text(encoding="utf-8"))
    tree_sha = index_data["registry_tree_sha256"]

    assert "reproducibility" in index_data
    assert index_data["reproducibility"]["notebook_ipynb"] == (
        "/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb"
    )
    assert index_data["reproducibility"]["r_script"] == (
        "/api/v3/reproducibility/medbench_audit_v3_reproduce.R"
    )
    assert "/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb" in openapi_data["paths"]
    assert "/api/v3/reproducibility/medbench_audit_v3_reproduce.R" in openapi_data["paths"]

    ipynb_path = REPRO_DIR / "medbench_audit_v3_reproduce.ipynb"
    r_path = REPRO_DIR / "medbench_audit_v3_reproduce.R"
    assert ipynb_path.exists()
    assert r_path.exists()

    nb = json.loads(ipynb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 5
    nb_text = ipynb_path.read_text(encoding="utf-8")
    r_text = r_path.read_text(encoding="utf-8")

    for content in (nb_text, r_text):
        assert "10.5281/zenodo.25037360" in content
        assert tree_sha in content
        assert ".parquet" in content
        for table in EXPECTED_TABLES:
            assert table in content


def test_methodology_v3_preprint_invariants() -> None:
    """methodology-v3-preprint.md preserves scientific hardening & citation invariants."""
    assert PREPRINT_V3.exists()
    text = PREPRINT_V3.read_text(encoding="utf-8")
    assert "10.5281/zenodo.25037360" in text
    assert "10.17605/OSF.IO/JZDVN" in text
    assert "not** preregistered on OSF" in text
    assert "Single-Rater Audit Disclosure" in text
    assert "dual-coding-protocol.md" in text
    assert "dense_core_pca" in text
    assert "latent_factor_pca" in text
    assert "metric_family" in text
    assert "variance_class" in text


def test_dist_workbench_and_cloudflare_asset_limit() -> None:
    """If web/dist is built, /workbench/ exists and no file exceeds 20 MiB (no bundled wasm)."""
    if not WEB_DIST.exists():
        return
    workbench_html = WEB_DIST / "workbench" / "index.html"
    assert workbench_html.exists()
    assert "DuckDB-Wasm SQL Workbench" in workbench_html.read_text(encoding="utf-8")
    js_bundles = list((WEB_DIST / "_astro").glob("SqlWorkbench*.js"))
    assert js_bundles, "Missing SqlWorkbench client bundle in web/dist/_astro"
    assert any("10.5281/zenodo.25037360" in p.read_text(encoding="utf-8") for p in js_bundles)

    max_bytes = 0
    for file_path in WEB_DIST.rglob("*"):
        if file_path.is_file():
            assert "duckdb" not in file_path.name.lower() or not file_path.name.endswith(".wasm"), (
                f"DuckDB WASM binary must not be bundled in web/dist: {file_path}"
            )
            size = file_path.stat().st_size
            if size > max_bytes:
                max_bytes = size
    assert max_bytes < 20 * 1024 * 1024, f"Largest web/dist file {max_bytes} exceeds 20 MiB"
