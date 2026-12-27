"""Regression tests verifying exact YAML-to-warehouse source_url and license_tier join."""

from __future__ import annotations

from pathlib import Path

import pyarrow.parquet as pq

from engine.schemas import load_registry
from engine.sprint1 import classify_source_license

REPO_ROOT = Path(__file__).resolve().parent.parent
WH_DIR = REPO_ROOT / "web" / "public" / "api" / "v3" / "warehouse"


def test_all_active_warehouse_rows_match_exact_yaml_source_and_license() -> None:
    """Every active row in fact_scores must match its originating YAML source_url & tier."""
    reg = load_registry(REPO_ROOT / "registry")
    ds = {r["source_id"]: r for r in pq.read_table(WH_DIR / "dim_source.parquet").to_pylist()}
    fs = pq.read_table(WH_DIR / "fact_scores.parquet").to_pylist()
    f_open = pq.read_table(WH_DIR / "fact_scores_open.parquet").to_pylist()

    active_by_pair: dict[tuple[str, str], list[dict[str, object]]] = {}
    for mid, rec in reg.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        url = str(rec.source_url).strip()
        cls = classify_source_license(url)
        raw_val = float(rec.raw_score if rec.raw_score is not None else rec.score or 0.0)
        ev = str(getattr(rec, "evaluated_at", None) or rec.date)
        active_by_pair.setdefault((mid, rec.benchmark_slug), []).append(
            {
                "raw_score": raw_val,
                "evaluated_at": ev,
                "source_url": url,
                "license_tier": cls["redistribution_tier"],
            }
        )

    assert len(fs) == sum(len(v) for v in active_by_pair.values())
    for row in fs:
        cands = active_by_pair[(row["model_id"], row["benchmark_slug"])]
        d_url = ds[row["source_id"]]["source_url"]
        d_tier = row["redistribution_tier"]
        exact = [
            c
            for c in cands
            if abs(float(c["raw_score"]) - float(row["raw_score"])) < 1e-6
            and str(c["evaluated_at"])[:10] == str(row.get("evaluated_at") or "")[:10]
        ] or [c for c in cands if abs(float(c["raw_score"]) - float(row["raw_score"])) < 1e-6]
        msg = (
            f"Source/tier mismatch on {row['model_id']} / "
            f"{row['benchmark_slug']} ({row['raw_score']})"
        )
        assert any(c["source_url"] == d_url and c["license_tier"] == d_tier for c in exact), msg

    # Explicit checks for formerly leaked / misclassified rows
    assert not any(
        r["model_id"] == "gpt-6-2-astra" and abs(float(r["raw_score"]) - 66.15) < 1e-6
        for r in f_open
    )
    assert any(
        r["model_id"] == "deepseek-v4-pro" and abs(float(r["raw_score"]) - 18.7) < 1e-6
        for r in f_open
    )

    # Bare homepages replaced with deep routes (0 bare, 42 live + 1 Wayback InclMed, 10 MedHELM)
    bare_inc = sum(1 for r in fs if ds[r["source_id"]]["source_url"] == "https://inclusionmed.ai/")
    bare_med = sum(1 for r in fs if ds[r["source_id"]]["source_url"] == "https://medhelm.org/")
    deep_inc = sum(
        1
        for r in fs
        if ds[r["source_id"]]["source_url"].startswith("https://inclusionmed.ai/#/benchmarks/")
        or ds[r["source_id"]]["source_url"].startswith(
            "https://web.archive.org/web/20261126004401/https://inclusionmed.ai/#/benchmarks/"
        )
    )
    deep_med = sum(
        1
        for r in fs
        if ds[r["source_id"]]["source_url"] == "https://leaderboard.medhelm.org/#/leaderboard"
    )
    assert bare_inc == 0
    assert bare_med == 0
    assert deep_inc == 43
    assert deep_med == 10
