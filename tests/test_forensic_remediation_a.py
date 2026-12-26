"""Forensic Remediation Pass A guardrail tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pyarrow.parquet as pq
import yaml

from engine import cli
from engine.schemas import find_duplicate_scores, load_registry

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_DIR = REPO_ROOT / "registry"
V3_DIR = REPO_ROOT / "web" / "public" / "api" / "v3"
WEB_DIST = REPO_ROOT / "web" / "dist"


def test_duplicate_score_detection_and_strict_rejection(tmp_path: Path) -> None:
    """find_duplicate_scores passes on live registry and catches synthetic duplicates."""
    reg = load_registry(REGISTRY_DIR)
    assert find_duplicate_scores(reg) == []

    # Copy minimal registry to tmp_path and inject a redundant same-evaluator duplicate
    tmp_reg = tmp_path / "registry"
    for sub in ("benchmarks", "models", "scores"):
        (tmp_reg / sub).mkdir(parents=True)
    for src in (REGISTRY_DIR / "benchmarks").glob("*.yaml"):
        (tmp_reg / "benchmarks" / src.name).write_text(
            src.read_text(encoding="utf-8"), encoding="utf-8"
        )
    for src in (REGISTRY_DIR / "models").glob("*.yaml"):
        (tmp_reg / "models" / src.name).write_text(
            src.read_text(encoding="utf-8"), encoding="utf-8"
        )
    for src in (REGISTRY_DIR / "scores").glob("*.yaml"):
        (tmp_reg / "scores" / src.name).write_text(
            src.read_text(encoding="utf-8"), encoding="utf-8"
        )

    target_score = tmp_reg / "scores" / "gemini-4-neon.yaml"
    doc = yaml.safe_load(target_score.read_text(encoding="utf-8"))
    doc["records"].append(dict(doc["records"][0]))
    target_score.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")

    dup_reg = load_registry(tmp_reg)
    dups = find_duplicate_scores(dup_reg)
    assert len(dups) >= 1
    rc = cli.main(["--registry", str(tmp_reg), "validate", "--strict"])
    assert rc == 1


def test_fact_scores_strict_sql_grain_and_workbench_queries() -> None:
    """fact_scores.parquet enforces unique run_id, source_id, and single is_canonical_run."""
    fs = pq.read_table(V3_DIR / "warehouse" / "fact_scores.parquet").to_pydict()
    n_rows = len(fs["run_id"])
    assert n_rows == 661
    assert all(isinstance(x, str) and x for x in fs["run_id"])
    assert len(set(fs["run_id"])) == n_rows
    assert all(isinstance(x, str) and x for x in fs["source_id"])

    canonical_by_pair: dict[tuple[str, str], int] = {}
    for i in range(n_rows):
        pair = (fs["model_id"][i], fs["benchmark_slug"][i])
        canonical_by_pair[pair] = (
            canonical_by_pair.get(pair, 0) + int(bool(fs["is_canonical_run"][i]))
        )

    assert len(canonical_by_pair) == 639
    assert all(cnt == 1 for cnt in canonical_by_pair.values())

    queries_ts = (REPO_ROOT / "web" / "src" / "lib" / "workbenchQueries.ts").read_text(
        encoding="utf-8"
    )
    blocks = re.findall(r"id:\s*'([^']+)'[\s\S]*?sql:\s*`([\s\S]*?)`", queries_ts)
    assert len(blocks) == 13
    for qid, sql in blocks:
        if "FROM fact_scores" in sql:
            assert "is_canonical_run" in sql or "run_id" in sql or "source_id" in sql, (
                f"Starter query {qid} must filter or group by canonical run grain"
            )


def test_zenodo_archival_separation_and_dq_report() -> None:
    """api/v3/index.json tracks v4.0.0 with evergreen Concept DOI and previous archives."""
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    dq = json.loads((V3_DIR / "dq_report.json").read_text(encoding="utf-8"))

    assert idx["live_build_version"] == "4.0.1"
    arch = idx["latest_zenodo_archive"]
    assert arch["version"] == "4.0.0"
    assert arch["version_doi"] == "10.5281/zenodo.25485733"
    assert arch["record_url"] == "https://zenodo.org/records/25485733"
    assert arch["concept_doi"] == "10.5281/zenodo.25037360"
    assert arch["archived_counts"] == {"benchmarks": 41, "models": 112, "scores": 664}
    prev_dois = {p["version"]: p["version_doi"] for p in arch["previous_versions"]}
    assert prev_dois["3.0.0"] == "10.5281/zenodo.25448287"

    sc_dist = dq["source_channel_distribution"]
    assert sum(sc_dist.values()) == 661
    assert "column_completeness" in dq
    assert dq["column_completeness"]["fact_scores"]["raw_score"]["fill_pct"] == 100.0
    rot_col = dq["column_completeness"]["fact_scores"]["option_rotation_flip_pct"]
    assert rot_col["non_null_count"] == 0


def test_remaining_strict_gaps_report_fresh_and_physicianbench_privacy() -> None:
    """reports/remaining_strict_gaps.md is current and synthetic FHIR is absent."""
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    gaps_md = (REPO_ROOT / "reports" / "remaining_strict_gaps.md").read_text(encoding="utf-8")
    assert "4.0.1" in gaps_md
    assert idx["registry_tree_sha256"] in gaps_md
    assert "`41` active benchmarks (`25` backlog)" in gaps_md
    assert "`112` models" in gaps_md
    assert "`661` score records (`639` canonical pairs, `3` quarantined excluded)" in gaps_md
    assert "`0` duplicate score rows" in gaps_md

    pb_text = (REGISTRY_DIR / "benchmarks" / "physicianbench.yaml").read_text(encoding="utf-8")
    assert "Stanford's" in pb_text and "STARR" in pb_text
    assert "Faker" in pb_text and "HIPAA Safe Harbor" in pb_text

    for folder in (REGISTRY_DIR, REPO_ROOT / "docs", REPO_ROOT / "web" / "src"):
        for path in folder.rglob("*"):
            if path.is_file() and path.suffix in {".yaml", ".md", ".astro", ".tsx", ".ts"}:
                assert "synthetic fhir" not in path.read_text(encoding="utf-8").lower(), (
                    f"Found 'synthetic FHIR' in {path}"
                )


def test_cross_page_count_parity_and_html_page_weight() -> None:
    """Single-source counts match across Parquet/JSON/HTML and heavy HTML routes stay < 350 KB."""
    if not WEB_DIST.exists():
        return

    db = pq.read_table(V3_DIR / "warehouse" / "dim_benchmarks.parquet").to_pydict()
    dq = json.loads((V3_DIR / "dq_report.json").read_text(encoding="utf-8"))
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    compiled = json.loads(
        (REPO_ROOT / "web" / "src" / "data" / "compiled.json").read_text(encoding="utf-8")
    )

    sc = dq["summary_counts"]
    assert sc == idx["summary_counts"] == compiled["summary_counts"]
    assert sc["active_benchmarks_total"] == len(db["benchmark_slug"]) == 41
    assert sc["clean_pool_count"] == sum(1 for x in db["clean_pool"] if x) == 24
    assert sc["graveyard_count"] == sum(1 for x in db["is_graveyard"] if x) == 9
    assert sc["scored_benchmarks_count"] == 37
    assert sc["backlog_count"] == 25
    assert sc["models_total"] == 112
    assert sc["scores_total"] == 661

    idx_html = (WEB_DIST / "index.html").read_text(encoding="utf-8")
    obs_html = (WEB_DIST / "observatory" / "index.html").read_text(encoding="utf-8")
    grav_html = (WEB_DIST / "graveyard" / "index.html").read_text(encoding="utf-8")

    assert re.search(
        rf'data-testid="hero-kpi-benchmarks"[^>]*>{sc["active_benchmarks_total"]}<', idx_html
    )
    assert re.search(rf'data-testid="hero-kpi-models"[^>]*>{sc["models_total"]}<', idx_html)
    assert re.search(rf'data-testid="hero-kpi-scores"[^>]*>{sc["scores_total"]}<', idx_html)
    assert re.search(
        rf"Graveyard \((?:<!-- -->)?{sc['graveyard_count']}(?:<!-- -->)?\)", idx_html
    )

    assert re.search(
        rf'data-testid="obs-benchmarks-total"[^>]*>\s*{sc["active_benchmarks_total"]}\s*<',
        obs_html,
    )
    assert re.search(
        rf'data-testid="obs-scored-count"[^>]*>\s*{sc["scored_benchmarks_count"]}\s*<',
        obs_html,
    )
    assert re.search(
        rf'data-testid="obs-clean-count"[^>]*>\s*{sc["clean_pool_count"]}\s*<', obs_html
    )
    assert re.search(
        rf'data-testid="obs-graveyard-count"[^>]*>\s*{sc["graveyard_count"]}\s*<', obs_html
    )
    assert f"+{sc['backlog_count']} queued" in obs_html

    assert re.search(
        rf'data-testid="graveyard-count"[^>]*>\s*{sc["graveyard_count"]}\s*<', grav_html
    )

    for rel in ("index.html", "observatory/index.html", "compare/index.html", "atlas/index.html"):
        size_bytes = (WEB_DIST / rel).stat().st_size
        assert size_bytes < 350 * 1024, f"{rel} is {size_bytes} bytes (>= 350 KB)"
