"""Fast Phase 4 guardrails: zero hardcoded homepage models + v3 claims & BibTeX catalogs."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
V3_DIR = REPO_ROOT / "web" / "public" / "api" / "v3"

_LEGACY_MODEL_PATTERNS = [
    re.compile(r"Gemini 2\.5", re.IGNORECASE),
    re.compile(r"gemini-2-5-pro", re.IGNORECASE),
    re.compile(r"GPT-4o", re.IGNORECASE),
    re.compile(r"GPT-4\.5", re.IGNORECASE),
    re.compile(r"Claude 3\.5", re.IGNORECASE),
    re.compile(r"Claude 3\.7", re.IGNORECASE),
    re.compile(r"Med-PaLM", re.IGNORECASE),
    re.compile(r"v1\.0\.0"),
    re.compile(r"MedBench Audit Contributors"),
    re.compile(r"10 Audited"),
    re.compile(r"15 Tracked"),
    re.compile(r"17 Audited"),
    re.compile(r"26 Benchmark Audits"),
]


def _has_balanced_braces(text: str) -> bool:
    depth = 0
    escaped = False
    for ch in text:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def test_homepage_zero_hardcoded_legacy_models() -> None:
    targets = [
        REPO_ROOT / "web" / "src" / "pages" / "index.astro",
        REPO_ROOT / "web" / "src" / "components" / "LandingGateway.tsx",
    ]
    for path in targets:
        content = path.read_text(encoding="utf-8")
        for pat in _LEGACY_MODEL_PATTERNS:
            matches = pat.findall(content)
            assert not matches, f"Hardcoded legacy model pattern {pat.pattern!r} found in {path}"


def test_v3_claims_vs_replications_json() -> None:
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    openapi = json.loads((V3_DIR / "openapi.json").read_text(encoding="utf-8"))
    assert idx["endpoints"]["claims_vs_replications"] == "/api/v3/claims_vs_replications.json"
    assert "/api/v3/claims_vs_replications.json" in openapi["paths"]

    payload = json.loads((V3_DIR / "claims_vs_replications.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == 3
    records = payload["records"]
    assert payload["count"] == len(records) == 1
    assert payload["severe_divergence_count"] == 0
    assert records[0]["model_id"] == "gpt-6-3-astra"
    assert records[0]["benchmark_slug"] == "healthbench-professional"


def test_claims_and_discrepancies_non_empty_fixture_sorting_and_schema() -> None:
    """Non-empty synthetic fixture verifies sorting, severe flags, URLs, and quarantine filter."""
    from types import SimpleNamespace

    from engine._v3_types import ClaimVsReplicationRecord
    from engine.exports import build_compiled
    from engine.exports_v3 import _build_claims_vs_replications_payload, _build_fact_claims
    from engine.schemas import Discrepancy, load_registry

    c_small = ClaimVsReplicationRecord(
        model_id="m-alpha",
        benchmark_slug="b-one",
        self_reported_score=70.0,
        independent_score=67.5,
        self_report_url="https://example.org/vendor-small",
        independent_url="https://example.org/indep-small",
        variance_class="harness_prompt_delta",
        verification_status="verified",
    )
    c_severe = ClaimVsReplicationRecord(
        model_id="m-beta",
        benchmark_slug="b-one",
        self_reported_score=80.0,
        independent_score=68.0,
        self_report_url="https://example.org/vendor-severe",
        independent_url="https://example.org/indep-severe",
        variance_class="vendor_vs_independent_audit",
        verification_status="verified",
    )
    c_quarantined = ClaimVsReplicationRecord(
        model_id="m-gamma",
        benchmark_slug="b-one",
        self_reported_score=95.0,
        independent_score=60.0,
        self_report_url="https://example.org/vendor-q",
        independent_url="https://example.org/indep-q",
        variance_class="metric_verbosity_adjustment",
        verification_status="quarantined",
    )
    fake_reg = SimpleNamespace(claims_vs_replications=[c_small, c_severe, c_quarantined])
    fact_rows = _build_fact_claims(fake_reg)  # type: ignore[arg-type]
    assert len(fact_rows) == 2

    payload = _build_claims_vs_replications_payload(
        registry=fake_reg,  # type: ignore[arg-type]
        fact_claims_rows=fact_rows,
        model_rows=[
            {"model_id": "m-alpha", "model_name": "Model Alpha"},
            {"model_id": "m-beta", "model_name": "Model Beta"},
        ],
        bench_rows=[{"benchmark_slug": "b-one", "benchmark_name": "Bench One"}],
        data_as_of="2026-12-26",
        engine_ver="4.0.1",
    )
    records = payload["records"]
    assert payload["count"] == len(records) == 2
    assert payload["severe_divergence_count"] == 1
    assert [r["model_id"] for r in records] == ["m-beta", "m-alpha"]
    abs_gaps = [abs(float(r["replication_gap_pp"])) for r in records]
    assert abs_gaps == [12.0, 2.5]
    assert abs_gaps == sorted(abs_gaps, reverse=True)
    for rec in records:
        assert rec["self_report_url"].startswith("https://")
        assert rec["independent_url"].startswith("https://")
        assert rec["model_name"] and rec["benchmark_name"]
        assert rec["variance_class"] in {
            "vendor_vs_independent_audit",
            "harness_prompt_delta",
            "metric_verbosity_adjustment",
            "cohort_pool_shift",
            "test_time_compute_delta",
            "third_party_cross_paper_delta",
        }

    # Discrepancy fixture: verified record flows through while quarantined is excluded
    reg = load_registry(REPO_ROOT / "registry")
    d_verified = Discrepancy(
        id="healthbench__synthetic-verified",
        benchmark_slug="healthbench",
        model_id="o3",
        vendor_score=65.0,
        independent_score=61.0,
        independent_harness="other",
        scaffold_notes="Synthetic verified discrepancy fixture for non-empty regression coverage.",
        vendor_source_url="https://example.org/vendor-disc",
        independent_source_url="https://example.org/indep-disc",
        date="2026-12-26",
        verification_status="verified",
        variance_class="vendor_vs_independent_audit",
    )
    d_quarantined = d_verified.model_copy(
        update={
            "id": "healthbench__synthetic-quarantined",
            "vendor_score": 90.0,
            "independent_score": 50.0,
            "verification_status": "quarantined",
        }
    )
    reg_syn = SimpleNamespace(
        **{
            **vars(reg),
            "discrepancies": [d_verified, d_quarantined],
        }
    )
    compiled_syn = build_compiled(reg_syn, site_url="https://medbenchaudit.org")[0]  # type: ignore[arg-type]
    assert [d["id"] for d in compiled_syn["discrepancies"]] == ["healthbench__synthetic-verified"]
    hb = next(b for b in compiled_syn["benchmarks"] if b["slug"] == "healthbench")
    assert hb["computed"]["max_harness_discrepancy_pp"] == 4.0


def test_v3_bibtex_catalog_json() -> None:
    idx = json.loads((V3_DIR / "index.json").read_text(encoding="utf-8"))
    openapi = json.loads((V3_DIR / "openapi.json").read_text(encoding="utf-8"))
    assert idx["endpoints"]["bibtex_catalog"] == "/api/v3/bibtex_catalog.json"
    assert "/api/v3/bibtex_catalog.json" in openapi["paths"]

    payload = json.loads((V3_DIR / "bibtex_catalog.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == 3
    mb = payload["medbench_audit"]
    assert mb["doi"] == "10.5281/zenodo.25037360"
    assert mb["url"] == "https://medbenchaudit.org"
    assert "10.5281/zenodo.25037360" in mb["bibtex"]
    assert _has_balanced_braces(mb["bibtex"])

    benches = payload["benchmarks"]
    assert len(benches) == 41

    benchmarks_v2 = json.loads(
        (REPO_ROOT / "web" / "public" / "api" / "v2" / "benchmarks.json").read_text(
            encoding="utf-8"
        )
    )
    expected_slugs = {b["slug"] for b in benchmarks_v2}
    assert set(benches.keys()) == expected_slugs

    for slug, entry in benches.items():
        assert entry["benchmark_slug"] == slug
        assert entry["cite_key"]
        assert entry["bibtex"].startswith("@")
        assert _has_balanced_braces(entry["bibtex"]), f"Unbalanced BibTeX braces for {slug}"


def test_citation_cff_valid_with_zenodo_doi() -> None:
    cff_path = REPO_ROOT / "CITATION.cff"
    doc = yaml.safe_load(cff_path.read_text(encoding="utf-8"))
    assert doc["doi"] == "10.5281/zenodo.25037360"
    assert doc["url"] == "https://medbenchaudit.org"


def test_discrepancy_ui_never_prints_vendor_reported_as_independent() -> None:
    diff_tsx = (REPO_ROOT / "web" / "src" / "components" / "DiscrepancyDiff.tsx").read_text(
        encoding="utf-8"
    )
    assert "Independent Audit ({d.independent_harness})" not in diff_tsx
    assert "variance_class" in diff_tsx


def test_built_dist_zero_legacy_strings_and_zenodo_doi() -> None:
    landing_tsx = (REPO_ROOT / "web" / "src" / "components" / "LandingGateway.tsx").read_text(
        encoding="utf-8"
    )
    assert "CountUpNumber" not in landing_tsx

    dist_dir = REPO_ROOT / "web" / "dist"
    if not (dist_dir / "index.html").exists():
        return
    idx_html = (dist_dir / "index.html").read_text(encoding="utf-8")
    for pat in _LEGACY_MODEL_PATTERNS:
        assert not pat.findall(idx_html), f"Legacy string {pat.pattern!r} in dist/index.html"
    assert re.search(r'data-testid="hero-kpi-benchmarks"[^>]*>41<', idx_html)
    assert re.search(r'data-testid="hero-kpi-models"[^>]*>114<', idx_html)
    assert re.search(r'data-testid="hero-kpi-scores"[^>]*>684<', idx_html)

    for route in (
        "index.html",
        "observatory/index.html",
        "compare/index.html",
        "decide/index.html",
        "atlas/index.html",
        "data/index.html",
    ):
        assert (dist_dir / route).exists(), f"Missing built route {route}"
        html_text = (dist_dir / route).read_text(encoding="utf-8")
        assert "10.5281/zenodo.25037360" in html_text, f"Zenodo DOI missing in {route}"

    data_html = (dist_dir / "data" / "index.html").read_text(encoding="utf-8")
    ld_matches = re.findall(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>', data_html, re.S
    )
    assert ld_matches, "Missing schema.org/Dataset JSON-LD on /data/"
    ld_obj = json.loads(ld_matches[0])
    assert ld_obj["@type"] == "Dataset"
    assert ld_obj["identifier"] == "https://doi.org/10.5281/zenodo.25037360"

    for slug in (
        "physicianbench",
        "healthbench-professional",
        "medhelm",
        "medqa-usmle",
        "meddm-bench",
    ):
        dossier_html = (dist_dir / "benchmarks" / slug / "index.html").read_text(encoding="utf-8")
        assert f'href="/decide/?benchmark={slug}"' in dossier_html, (
            f"Missing /decide/ handoff in {slug}"
        )
        assert "Single-Rater Audit" in dossier_html
        assert "10.5281/zenodo.25037360" in dossier_html
        assert "8-Axis Integrity Rubric Anatomy" in dossier_html
        d_ld = re.findall(
            r'<script type="application/ld\+json"[^>]*>(.*?)</script>', dossier_html, re.S
        )
        assert d_ld and json.loads(d_ld[0])["@type"] == "Dataset"


def test_v3_warehouse_canonical_sort_and_governance_coverage() -> None:
    import pyarrow.parquet as pq

    wh = V3_DIR / "warehouse"
    db = pq.read_table(wh / "dim_benchmarks.parquet").to_pydict()
    assert len(db["benchmark_slug"]) == 41
    assert all(db["clinical_domain"])
    assert all(db["languages"])
    assert all(db["geographic_region"])
    assert all(db["regulatory_risk_tier"])

    tier_ord = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}
    b_keys = [
        (
            -int(bool(db["clean_pool"][i])),
            tier_ord[db["tier"][i]],
            -float(db["effective_score"][i]),
            -(db["sample_size_n"][i] or 0),
            db["benchmark_slug"][i],
        )
        for i in range(len(db["benchmark_slug"]))
    ]
    assert b_keys == sorted(b_keys)

    dm = pq.read_table(wh / "dim_models.parquet").to_pydict()
    assert len(dm["model_id"]) == 114
    assert all(dm["model_segment"])
    assert all(dm["ranking_status"])

    fs = pq.read_table(wh / "fact_scores.parquet").to_pydict()
    assert len(fs["model_id"]) == 684
    ev_ord = {"A": 0, "B": 1, "C": 2, "D": 3}
    s_keys = [
        (
            fs["benchmark_slug"][i],
            -float(fs["raw_score"][i]),
            ev_ord.get(fs["evidence_tier"][i], 9),
            fs["model_id"][i],
        )
        for i in range(len(fs["model_id"]))
    ]
    assert s_keys == sorted(s_keys)
