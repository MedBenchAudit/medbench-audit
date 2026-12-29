"""Pipeline, Golden Core registry, badge determinism, sign-off, and end-to-end build tests."""

from __future__ import annotations

import gzip
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
import pytest

from engine.exports import build_compiled, write_outputs
from engine.pipelines import scan_literature, sync_open_sources
from engine.schemas import Registry, ScoreRecord, find_v2_schema_gaps, load_registry
from engine.schemas_v2 import BenchmarkV2, ModelV2, ScoreRecordV2
from engine.signoff import generate_signoff
from engine.verify_citations import verify_citations

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = REPO_ROOT / "registry"

GOLDEN_CORE_TIERS: dict[str, tuple[float, str]] = {
    "medhelm": (7.6, "A"),
    "mlcr-aa": (8.3, "A"),
    "shanghai-medbench-v4": (8.7, "S"),
    "healthbench": (7.2, "A"),
    "healthbench-hard": (7.1, "A"),
    "agentclinic": (4.7, "C"),
    "medcalc-bench": (4.9, "C"),
    "med-halt": (3.3, "C"),
    "medqa-usmle": (2.5, "D"),
    "medmcqa": (2.3, "D"),
    "pubmedqa": (2.2, "D"),
    "mmlu-professional-medicine": (1.9, "D"),
}


def test_query_builders_and_parsers() -> None:
    aq = scan_literature.build_arxiv_query("MedQA")
    assert 'all:"MedQA"' in aq and "all:contamination" in aq
    eq = scan_literature.build_epmc_query("MedHELM")
    assert '"MedHELM"' in eq and "saturation" in eq

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2501.00001v1</id>
        <title>Auditing Contamination in Medical Benchmarks</title>
        <published>2025-01-15T00:00:00Z</published>
        <author><name>Alice Researcher</name></author>
      </entry>
    </feed>"""
    parsed_ax = scan_literature.parse_arxiv_atom(atom_xml)
    assert len(parsed_ax) == 1
    assert parsed_ax[0]["title"] == "Auditing Contamination in Medical Benchmarks"
    assert parsed_ax[0]["published"] == "2025-01-15"

    epmc_obj = {
        "resultList": {
            "result": [
                {
                    "title": "Label Errors in Clinical QA",
                    "doi": "10.1000/test",
                    "firstPublicationDate": "2025-02-01",
                    "authorString": "Bob Clinician",
                }
            ]
        }
    }
    parsed_ep = scan_literature.parse_epmc_json(epmc_obj)
    assert len(parsed_ep) == 1
    assert parsed_ep[0]["url"] == "https://doi.org/10.1000/test"

    digest = scan_literature.render_digest({"medqa-usmle": parsed_ax + parsed_ep})
    assert "## `medqa-usmle` (2 candidate(s))" in digest
    assert "Label Errors in Clinical QA" in digest


def test_dry_run_pipelines_never_call_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("Network must not be called in --dry-run")

    monkeypatch.setattr(httpx.Client, "get", _boom)
    assert sync_open_sources.main(["--registry", str(REGISTRY_DIR), "--dry-run"]) == 0
    assert (
        scan_literature.main(
            ["--registry", str(REGISTRY_DIR), "--dry-run", "--limit-benchmarks", "2"]
        )
        == 0
    )


def test_real_registry_tiers_and_end_to_end_build(tmp_path: Path) -> None:
    from engine import cli

    reg = load_registry(REGISTRY_DIR)
    assert len(reg.benchmarks) == 41
    assert len(reg.backlog_benchmarks) == 25
    assert len(reg.models) == 114
    assert len(reg.scores) == 684
    assert len(reg.discrepancies) == 6
    assert len(reg.disputes) == 9
    assert len(reg.claims_vs_replications) == 9
    assert find_v2_schema_gaps(reg) == []
    assert all(isinstance(b, BenchmarkV2) for b in reg.benchmarks.values())
    assert all(isinstance(m, ModelV2) for m in reg.models.values())
    assert all(isinstance(rec, ScoreRecordV2) for _, rec in reg.scores)
    assert (
        cli.main(
            [
                "--registry",
                str(REGISTRY_DIR),
                "validate",
                "--strict",
                "--require-v2",
                "--require-v3",
            ]
        )
        == 0
    )

    compiled, scenarios_bundle = build_compiled(reg)
    assert len(scenarios_bundle["scenarios"]) == 80

    by_slug = {b["slug"]: b for b in compiled["benchmarks"]}
    all_rationales: list[str] = []
    for slug, (exp_score, exp_tier) in GOLDEN_CORE_TIERS.items():
        comp = by_slug[slug]["computed"]
        assert comp["effective_score"] == exp_score, f"{slug}: score mismatch"
        assert comp["tier"] == exp_tier, f"{slug}: tier mismatch"
    for b in compiled["benchmarks"]:
        for ax in b["axes"].values():
            all_rationales.append(ax["rationale"])
    assert len(all_rationales) == 246
    assert len(set(all_rationales)) == 246

    # healthbench-hard must never double-count in Clean Pool even when exclude_contaminated=False
    ec_off = scenarios_bundle["scenarios"]["es1-ec0-io0-iu1-ow-off"]
    assert "healthbench" in ec_off["clean_pool"]
    assert "healthbench-hard" not in ec_off["clean_pool"]

    # All 26 active benchmarks have verified SOTA & monotonic trajectories
    for b in compiled["benchmarks"]:
        if b["slug"] == "clinicare-bench":
            continue
        assert b["saturation"]["latest_sota"] is not None, f"{b['slug']}: missing latest_sota"
        assert len(b["saturation"]["trajectory"]) >= 1, f"{b['slug']}: empty trajectory"
        assert b["saturation"]["verification_status"] == "verified"
    for slug in ("medqa-usmle", "medmcqa", "pubmedqa", "mmlu-professional-medicine"):
        assert by_slug[slug]["saturation"]["noise_ceiling_low"] is None
        assert by_slug[slug]["computed"]["health_status"] == "SATURATED"
        assert "SATURATED_CEILING" in by_slug[slug]["computed"]["veto_flags"]
    assert by_slug["pubmedqa"]["saturation"]["human_baseline"] == 78.0
    assert by_slug["agentclinic"]["saturation"]["human_baseline"] == 54.0
    assert by_slug["healthbench-professional"]["saturation"]["human_baseline"] == 43.7
    assert by_slug["medhelm"]["saturation"]["human_baseline"] is None
    assert by_slug["medqa-usmle"]["saturation"]["human_baseline"] is None

    # Tightened Cochrane risk_level checks
    assert by_slug["medhelm"]["axes"]["privacy"]["risk_level"] == "moderate"
    assert by_slug["medhelm"]["axes"]["grading"]["risk_level"] == "moderate"
    assert by_slug["healthbench"]["axes"]["grading"]["risk_level"] == "moderate"
    assert by_slug["healthbench-hard"]["axes"]["grading"]["risk_level"] == "moderate"
    assert by_slug["shanghai-medbench-v4"]["axes"]["grading"]["risk_level"] == "moderate"
    assert by_slug["healthbench-professional"]["computed"]["max_harness_discrepancy_pp"] is None

    default_sc = compiled["true_index_default"]
    assert "healthbench" in default_sc["clean_pool"]
    assert "healthbench-professional" in default_sc["clean_pool"]
    assert "healthbench-hard" not in default_sc["clean_pool"]
    assert default_sc["mu_clean_bar"] is not None
    assert default_sc["median_boost_pp"] is not None
    assert default_sc["graph_connected"] is True
    partial_ids = {p["model_id"] for p in default_sc["partial_coverage_models"]}
    assert len(partial_ids) >= 1
    assert by_slug["mlcr-aa"]["computed"]["n_scored"] >= 8

    default_by_mid = {m["model_id"]: m for m in default_sc["models"]}
    for mid in (
        "gpt-5",
        "gemini-2-5-pro",
        "claude-fable-5-2",
        "claude-sonnet-5-5",
        "claude-opus-5-5",
        "gpt-6-2-astra",
        "gemini-4-neon",
        "deepseek-v4-1-flash",
        "muse-spark-open",
        "inkling-2-small",
        "kimi-k3-1-pro",
    ):
        assert default_by_mid[mid]["eligible"] is True
    assert default_by_mid["gemini-2-5-pro"]["exam_maxxing_boost_pp"] is not None
    assert default_by_mid["gemini-2-5-pro"]["cohort_relative_boost_pp"] is not None
    assert default_by_mid["gpt-5-4"]["exam_maxxing_boost_pp"] is not None
    assert default_by_mid["gpt-5-4"]["cohort_relative_boost_pp"] is not None
    # MedHELM is pairwise_win_rate and quarantined
    assert default_by_mid["deepseek-r1"]["pairwise_win_rate_scores"] == {"medhelm": 42.6}

    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    counts = write_outputs(compiled, scenarios_bundle, out1)
    write_outputs(compiled, scenarios_bundle, out2)

    assert counts == {"benchmarks": 41, "badges": 41, "scenarios": 80, "sitemap_urls": 53}
    compiled_path = out1 / "src" / "data" / "compiled.json"
    compiled_bytes = compiled_path.read_bytes()
    assert len(gzip.compress(compiled_bytes)) < 60 * 1024
    compiled_json = json.loads(compiled_bytes.decode("utf-8"))
    assert compiled_json["meta"]["site_url"] == "https://medbenchaudit.org"
    assert len(compiled_json["benchmarks"]) == 41
    assert len(compiled_json["backlog_benchmarks"]) == 25
    assert compiled_json["meta"]["data_status"] == "verified"
    assert compiled_json["meta"]["verification"]["benchmarks_unverified"] == 0
    assert compiled_json["meta"]["verification"]["models_unverified"] == 0
    assert compiled_json["meta"]["verification"]["unverified_count"] == 0
    assert (out1 / "public" / "api" / "v1" / "true_index.json").exists()

    # Verify inkling-2-small 594B metadata and exclusion from <= 80GB local hardware scenarios
    inkling = reg.models["inkling-2-small"]
    assert inkling.params_b == 594.0
    assert inkling.min_vram_gb is None
    scenarios_json = json.loads(
        (out1 / "public" / "api" / "v1" / "true_index_scenarios.json").read_text(encoding="utf-8")
    )
    for key, payload in scenarios_json["scenarios"].items():
        if key.endswith(("ow-8", "ow-24", "ow-80")):
            assert all(
                m["model_id"] not in ("inkling-2-small", "kimi-k3-1-pro")
                for m in payload["models"]
            )

    headers_text = (out1 / "public" / "_headers").read_text(encoding="utf-8")
    assert "X-Content-Type-Options: nosniff" in headers_text
    assert "X-Robots-Tag" not in headers_text
    assert "/badges/*" in headers_text
    assert "/api/v1/*" in headers_text
    assert "/exports/*" in headers_text
    assert "Cache-Control:" in headers_text

    sitemap1 = (out1 / "public" / "sitemap.xml").read_bytes()
    assert sitemap1 == (out2 / "public" / "sitemap.xml").read_bytes()
    sitemap_root = ET.fromstring(sitemap1)
    url_ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    locs = [
        elem.text
        for elem in sitemap_root.findall(f"{url_ns}url/{url_ns}loc")
    ]
    assert len(locs) == 53
    assert "https://medbenchaudit.org/" in locs
    assert "https://medbenchaudit.org/observatory/" in locs
    assert "https://medbenchaudit.org/compare/" in locs
    assert "https://medbenchaudit.org/data/" in locs
    assert "https://medbenchaudit.org/disputes/" in locs
    assert "https://medbenchaudit.org/atlas/" in locs
    assert "https://medbenchaudit.org/benchmarks/medhelm/" in locs
    assert all(loc and loc.startswith("https://medbenchaudit.org/") for loc in locs)

    badges1 = sorted((out1 / "public" / "badges").glob("*.svg"))
    assert len(badges1) == 41
    for bpath in badges1:
        svg_bytes = bpath.read_bytes()
        ET.fromstring(svg_bytes)
        assert svg_bytes == (out2 / "public" / "badges" / bpath.name).read_bytes()


def test_partial_and_zero_score_coverage_graceful() -> None:
    reg = load_registry(REGISTRY_DIR)
    sample_scores: list[tuple[str, ScoreRecord]] = [
        # gpt-5 covers all 3 clean benchmarks + 2 exposed -> eligible + exam boost
        (
            "gpt-5",
            ScoreRecord(
                benchmark_slug=slug,
                score=val,
                metric="Score (%)",
                run_type="independent",
                harness="helm",
                date="2026-01-15",
                n_runs=1,
                stderr=None,
                verification_status="verified",
                source_url="https://example.org/run",
                notes=None,
            ),
        )
        for slug, val in [
            ("medhelm", 72.0),
            ("mlcr-aa", 68.0),
            ("shanghai-medbench-v4", 74.0),
            ("medqa-usmle", 91.0),
            ("medmcqa", 85.0),
        ]
    ] + [
        # o3 has a null stub + only 1 clean score -> ineligible
        (
            "o3",
            ScoreRecord(
                benchmark_slug="medhelm",
                score=None,
                metric="Score (%)",
                run_type="independent",
                harness="helm",
                date="2026-01-15",
                n_runs=1,
                stderr=None,
                verification_status="needs_verification",
                source_url="TODO_VERIFY",
                notes=None,
            ),
        ),
        (
            "o3",
            ScoreRecord(
                benchmark_slug="mlcr-aa",
                score=66.0,
                metric="Score (%)",
                run_type="independent",
                harness="inspect_ai",
                date="2026-01-15",
                n_runs=1,
                stderr=None,
                verification_status="verified",
                source_url="https://example.org/run2",
                notes=None,
            ),
        ),
    ]
    partial_reg = Registry(
        benchmarks=reg.benchmarks,
        models=reg.models,
        scores=sample_scores,
        discrepancies=[],
        raw=reg.raw,
        backlog_benchmarks=reg.backlog_benchmarks,
    )
    compiled, _ = build_compiled(partial_reg)
    by_mid = {m["model_id"]: m for m in compiled["true_index_default"]["models"]}
    assert by_mid["gpt-5"]["eligible"] is True
    assert by_mid["gpt-5"]["exam_maxxing_boost_pp"] is not None
    assert by_mid["o3"]["eligible"] is False
    assert by_mid["o3"]["k_clean"] == 1
    assert by_mid["grok-4"]["k_clean"] == 0


def test_verify_citations_and_signoff_mock_transport_read_only(tmp_path: Path) -> None:
    yaml_before = {
        p: p.read_bytes()
        for p in sorted((REGISTRY_DIR / "benchmarks").glob("*.yaml"))
    }

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "export.arxiv.org" in url:
            xml = """<?xml version="1.0" encoding="UTF-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry>
                <id>http://arxiv.org/abs/2505.23802v1</id>
                <title>MedHELM: Holistic Evaluation of LLMs for Medical Tasks</title>
                <published>2025-05-26T00:00:00Z</published>
                <author><name>Suhana Bedi</name></author>
              </entry>
              <entry>
                <id>http://arxiv.org/abs/2405.00716v4</id>
                <title>Large Language Models in the Clinic: A Comprehensive Benchmark</title>
                <published>2024-04-25T00:00:00Z</published>
                <author><name>Fenglin Liu</name></author>
              </entry>
              <entry>
                <id>http://arxiv.org/abs/2411.06469v2</id>
                <title>ClinicalBench: Can LLMs Beat Traditional ML Models?</title>
                <published>2024-11-10T00:00:00Z</published>
                <author><name>Canyu Chen</name></author>
              </entry>
            </feed>"""
            return httpx.Response(200, text=xml)
        if "api.crossref.org" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Large language models encode clinical knowledge"],
                        "container-title": ["Nature"],
                        "published-print": {"date-parts": [[2023, 7, 12]]},
                        "author": [{"given": "Karan", "family": "Singhal"}],
                    }
                },
            )
        if "api.github.com" in url:
            return httpx.Response(
                200,
                json={
                    "full_name": "stanford-crfm/helm",
                    "license": {"spdx_id": "Apache-2.0"},
                    "archived": False,
                    "pushed_at": "2026-09-01T00:00:00Z",
                    "stargazers_count": 2986,
                },
            )
        return httpx.Response(200)

    out_cit = tmp_path / "citation_verification.md"
    out_sig = tmp_path / "golden_core_signoff.md"
    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_client:
        summary = verify_citations(REGISTRY_DIR, out_path=out_cit, client=mock_client)
        sig = generate_signoff(REGISTRY_DIR, out_path=out_sig, client=mock_client)

    assert out_cit.exists() and out_sig.exists()
    assert summary["benchmarks"] == 66
    assert summary["homonyms"] >= 1
    assert sig["benchmarks"] == 41
    assert sig["mismatches"] > 0

    sig_text = out_sig.read_text(encoding="utf-8")
    assert "Golden Core v1.0 Clinical Sign-Off Worksheet" in sig_text
    assert "`PUBLIC_LEAK_CAP`" in sig_text
    assert "Noise Ceiling:" in sig_text
    assert "| Axis | Weight | Score | Risk | Evidence URLs | Rationale |" in sig_text
    assert "## Flagship Model Metadata Sign-Off (114 Active Models)" in sig_text
    assert sig["strict_breakdown"]["benchmarks"] == 0
    assert sig["strict_breakdown"]["models"] == 0

    for p, raw in yaml_before.items():
        assert p.read_bytes() == raw


def test_signoff_handles_non200_repo_crossref_noassertion_and_discrepancy(tmp_path: Path) -> None:
    import yaml

    from tests.test_schemas import _benchmark_dict, _model_dict

    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "discrepancies").mkdir()

    # Crossref-only benchmark (no arXiv ID), non-200 repo (404), custom license + NOASSERTION on GH
    b1 = _benchmark_dict(
        slug="doi-only-bench",
        license="CC-BY-4.0",
        paper_url="https://doi.org/10.1038/example",
        repo_url="https://github.com/org/missing-repo",
    )
    b1["citation"]["arxiv_id"] = None
    b1["citation"]["doi"] = "10.1038/example"
    b1["axes"]["privacy"]["evidence_urls"] = ["TODO_VERIFY"]

    b2 = _benchmark_dict(
        slug="noassert-bench",
        license="Custom-Academic",
        paper_url="https://doi.org/10.1038/example",
        repo_url="https://github.com/org/noassert-repo",
    )
    b2["citation"]["arxiv_id"] = None
    b2["citation"]["doi"] = "10.1038/example"

    (tmp_path / "benchmarks" / "doi-only-bench.yaml").write_text(
        yaml.safe_dump(b1), encoding="utf-8"
    )
    (tmp_path / "benchmarks" / "noassert-bench.yaml").write_text(
        yaml.safe_dump(b2), encoding="utf-8"
    )
    (tmp_path / "models" / "sample-model.yaml").write_text(
        yaml.safe_dump(_model_dict()), encoding="utf-8"
    )
    (tmp_path / "discrepancies" / "doi-only-bench__sample-model.yaml").write_text(
        yaml.safe_dump(
            {
                "id": "doi-only-bench__sample-model",
                "benchmark_slug": "doi-only-bench",
                "model_id": "sample-model",
                "vendor_score": 82.0,
                "independent_score": 74.0,
                "independent_harness": "inspect_ai",
                "scaffold_notes": "Vendor used 5-shot CoT; independent harness used 0-shot.",
                "vendor_source_url": "https://example.org/v",
                "independent_source_url": "https://example.org/i",
                "date": "2026-01-01",
                "verification_status": "verified",
            }
        ),
        encoding="utf-8",
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.crossref.org" in url:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Sample Medical Benchmark"],
                        "container-title": ["Nature Medicine"],
                        "published-print": {"date-parts": [[2025, 5, 1]]},
                        "author": [{"given": "Jane", "family": "Doe"}],
                    }
                },
            )
        if "missing-repo" in url:
            return httpx.Response(404)
        if "noassert-repo" in url:
            return httpx.Response(
                200,
                json={
                    "full_name": "org/noassert-repo",
                    "license": {"spdx_id": "NOASSERTION"},
                    "archived": False,
                    "pushed_at": "2026-01-01T00:00:00Z",
                    "stargazers_count": 10,
                },
            )
        return httpx.Response(200)

    out_md = tmp_path / "signoff.md"
    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_client:
        res = generate_signoff(tmp_path, out_path=out_md, client=mock_client)

    text = out_md.read_text(encoding="utf-8")
    assert res["mismatches"] == 0
    assert "**Repo:HTTP 404**" in text
    assert "**HTTP 404**" in text
    assert "Crossref:200" in text
    assert "HTTP 200 (`DOI:10.1038/example`)" in text
    assert "`HIGH_HARNESS_VARIANCE`" in text
    assert "**TODO_VERIFY**" in text


def test_probe_metadata_mock_transport_and_read_only(tmp_path: Path) -> None:
    from engine.probe_metadata import probe_missing_metadata

    yaml_before = {
        p: p.read_bytes()
        for p in sorted((REGISTRY_DIR / "benchmarks").glob("*.yaml"))
    }

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "medbench.opencompass.org.cn" in url:
            raise httpx.ConnectTimeout("TLS handshake timed out")
        if "arxiv.org/abs/2406.12036" in url:
            html = (
                "<a href='https://github.com/ncbi-nlp/MedCalc-Bench'>code</a>"
                "<a href='https://huggingface.co/datasets/nsk7153/MedCalc-Bench'>data</a>"
                "<a href='https://huggingface.co/huggingface'>hf footer</a>"
                "<a href='https://huggingface.co/docs/hub/spaces'>hf spaces</a>"
                "<a href='https://github.com/Cornell-ArXiv/arxiv-browse'>arxiv</a>"
            )
            return httpx.Response(200, text=html)
        if "arxiv.org/abs/" in url:
            return httpx.Response(
                200,
                text="<a href='https://huggingface.co/huggingface'>footer</a>",
            )
        if "arxiv.org/html/2406.12036" in url:
            return httpx.Response(
                200,
                text="<p>See https://github.com/ncbi-nlp/MedCalc-Bench</p>",
            )
        if "arxiv.org/html/" in url:
            return httpx.Response(404)
        if "huggingface.co/api/datasets/ncbi/MedCalc-Bench-v1.0" in url:
            return httpx.Response(
                200,
                json={
                    "id": "ncbi/MedCalc-Bench-v1.0",
                    "cardData": {"license": "cc-by-4.0"},
                    "downloads": 5120,
                },
            )
        if "huggingface.co/api/datasets/" in url:
            return httpx.Response(
                200,
                json={
                    "id": url.split("/api/datasets/", 1)[1],
                    "cardData": {"license": ["mit"]},
                    "downloads": 1200,
                },
            )
        if "api.github.com/repos/ncbi-nlp/MedCalc-Bench" in url:
            return httpx.Response(
                200,
                json={
                    "full_name": "ncbi-nlp/MedCalc-Bench",
                    "html_url": "https://github.com/ncbi-nlp/MedCalc-Bench",
                    "license": {"spdx_id": "NOASSERTION"},
                    "stargazers_count": 210,
                    "archived": False,
                },
            )
        if "api.github.com/repos/" in url:
            owner_repo = url.split("/repos/", 1)[1]
            return httpx.Response(
                200,
                json={
                    "full_name": owner_repo,
                    "html_url": f"https://github.com/{owner_repo}",
                    "license": {"spdx_id": "MIT"},
                    "stargazers_count": 100,
                    "archived": False,
                },
            )
        return httpx.Response(404)

    out_probe = tmp_path / "missing_metadata_probe.md"
    with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_client:
        res = probe_missing_metadata(REGISTRY_DIR, out_path=out_probe, client=mock_client)

    assert out_probe.exists()
    assert res["benchmarks_probed"] == 6
    assert res["github_200"] == 6
    assert res["hf_200"] >= 6
    assert res["endpoint_status"] is None
    assert "ConnectTimeout" in (res["endpoint_error"] or "")

    text = out_probe.read_text(encoding="utf-8")
    assert "Read-only discovery report" in text
    assert "https://github.com/ncbi-nlp/MedCalc-Bench" in text
    assert "NOASSERTION (custom/see LICENSE file)" in text
    assert "cc-by-4.0" in text
    assert "**UNREACHABLE**" in text
    assert "huggingface.co/huggingface" not in text
    assert "Cornell-ArXiv" not in text

    for p, raw in yaml_before.items():
        assert p.read_bytes() == raw


def test_remaining_strict_gaps_report_counts_and_grouping(tmp_path: Path) -> None:
    from engine.strict_gaps import generate_strict_gaps_report

    out_md = tmp_path / "remaining_strict_gaps.md"
    res = generate_strict_gaps_report(REGISTRY_DIR, out_md)
    assert res["total"] == 0
    assert res["benchmarks"] == 0
    assert res["models"] == 0
    assert res["saturation"] == 0
    assert res["scores_discrepancies"] == 0
    assert res["todo_verify"] == 0

    text = out_md.read_text(encoding="utf-8")
    assert "## 1. `benchmarks` (Non-Saturation) — 0 Paths" in text
    assert "## 2. `models` (and `scores` / `discrepancies`) — 0 Paths" in text
    assert "## 3. `saturation` (`saturation.*`) — 0 Paths" in text
    assert "C:/Users/" not in text

    committed = REPO_ROOT / "reports" / "remaining_strict_gaps.md"
    assert committed.exists()
    committed_text = committed.read_text(encoding="utf-8")
    assert "**Total remaining strict gaps:** `0`" in committed_text
    assert "C:/Users/" not in committed_text


def test_import_scores_template_is_noop(tmp_path: Path) -> None:
    import yaml

    from engine import cli
    from tests.test_schemas import _benchmark_dict, _model_dict

    template_path = REPO_ROOT / "reports" / "scores_import_template.csv"
    assert template_path.exists()
    assert (
        cli.main(
            [
                "--registry",
                str(REGISTRY_DIR),
                "import-scores",
                str(template_path),
                "--dry-run",
            ]
        )
        == 0
    )

    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()
    (tmp_path / "benchmarks" / "sample-bench.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="sample-bench")), encoding="utf-8"
    )
    (tmp_path / "models" / "sample-model.yaml").write_text(
        yaml.safe_dump(_model_dict(model_id="sample-model")), encoding="utf-8"
    )
    assert cli.main(["--registry", str(tmp_path), "import-scores", str(template_path)]) == 0
    assert list((tmp_path / "scores").glob("*.yaml")) == []


def test_import_scores_happy_path_upsert_and_sync_sota(tmp_path: Path) -> None:
    import yaml

    from engine import cli
    from engine.schemas import find_unverified
    from tests.test_schemas import _benchmark_dict, _model_dict

    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()

    (tmp_path / "benchmarks" / "sample-bench.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="sample-bench")), encoding="utf-8"
    )
    (tmp_path / "models" / "sample-model.yaml").write_text(
        yaml.safe_dump(_model_dict(model_id="sample-model")), encoding="utf-8"
    )
    (tmp_path / "models" / "other-model.yaml").write_text(
        yaml.safe_dump(_model_dict(model_id="other-model", name="Other Model")),
        encoding="utf-8",
    )

    csv1 = tmp_path / "scores_v1.csv"
    csv1.write_text(
        "model_id,benchmark_slug,score,ci_low,ci_high,harness,run_type,eval_date,source_url,notes\n"
        "# commented header example should be skipped\n"
        "sample-model,sample-bench,72.5,70.1,74.9,helm,independent,2026-06-01,"
        'https://example.org/eval1,"Primary run"\n',
        encoding="utf-8",
    )
    assert cli.main(["--registry", str(tmp_path), "import-scores", str(csv1)]) == 0

    reg1 = load_registry(tmp_path)
    assert find_unverified(reg1) == []
    assert len(reg1.scores) == 1
    mid, rec = reg1.scores[0]
    assert mid == "sample-model"
    assert rec.score == 72.5
    assert rec.ci_low == 70.1
    assert rec.ci_high == 74.9
    assert rec.verification_status == "verified"
    assert rec.notes == "Primary run"
    # Without --sync-sota, latest_sota remains 65.0
    assert reg1.benchmarks["sample-bench"].saturation.latest_sota == 65.0

    # Re-import updated score with --sync-sota -> upserts same key & updates latest_sota
    csv2 = tmp_path / "scores_v2.csv"
    csv2.write_text(
        "model_id,benchmark_slug,score,ci_low,ci_high,harness,run_type,eval_date,source_url,notes\n"
        "sample-model,sample-bench,78.4,76.0,80.8,helm,independent,2026-06-15,https://example.org/eval2,\n",
        encoding="utf-8",
    )
    assert (
        cli.main(["--registry", str(tmp_path), "import-scores", str(csv2), "--sync-sota"]) == 0
    )
    reg2 = load_registry(tmp_path)
    assert len(reg2.scores) == 1
    assert reg2.scores[0][1].score == 78.4
    assert reg2.benchmarks["sample-bench"].saturation.latest_sota == 78.4

    # Importing a lower score for another model with --sync-sota must not downgrade SOTA
    csv3 = tmp_path / "scores_v3.csv"
    csv3.write_text(
        "model_id,benchmark_slug,score,ci_low,ci_high,harness,run_type,eval_date,source_url,notes\n"
        "other-model,sample-bench,70.0,,,inspect_ai,independent,2026-06-20,https://example.org/eval3,\n",
        encoding="utf-8",
    )
    assert (
        cli.main(["--registry", str(tmp_path), "import-scores", str(csv3), "--sync-sota"]) == 0
    )
    reg3 = load_registry(tmp_path)
    assert len(reg3.scores) == 2
    assert reg3.benchmarks["sample-bench"].saturation.latest_sota == 78.4


def test_import_scores_rejects_invalid_rows_atomically(tmp_path: Path) -> None:
    import yaml

    from engine import cli
    from tests.test_schemas import _benchmark_dict, _model_dict

    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()
    (tmp_path / "benchmarks" / "sample-bench.yaml").write_text(
        yaml.safe_dump(_benchmark_dict(slug="sample-bench")), encoding="utf-8"
    )
    (tmp_path / "models" / "sample-model.yaml").write_text(
        yaml.safe_dump(_model_dict(model_id="sample-model")), encoding="utf-8"
    )

    header = (
        "model_id,benchmark_slug,score,ci_low,ci_high,"
        "harness,run_type,eval_date,source_url,notes\n"
    )
    invalid_cases = [
        # Missing source_url
        header + "sample-model,sample-bench,75.0,,,helm,independent,2026-06-01,,\n",
        # TODO_VERIFY source_url
        header + "sample-model,sample-bench,75.0,,,helm,independent,2026-06-01,TODO_VERIFY,\n",
        # Non-HTTP source_url
        header + "sample-model,sample-bench,75.0,,,helm,independent,2026-06-01,ftp://example.org/a,\n",
        # Unknown model_id
        header + "ghost-model,sample-bench,75.0,,,helm,independent,2026-06-01,https://example.org/a,\n",
        # Unknown benchmark_slug
        header + "sample-model,ghost-bench,75.0,,,helm,independent,2026-06-01,https://example.org/a,\n",
        # Score > 100
        header + "sample-model,sample-bench,105.0,,,helm,independent,2026-06-01,https://example.org/a,\n",
        # Score < 0
        header + "sample-model,sample-bench,-1.0,,,helm,independent,2026-06-01,https://example.org/a,\n",
        # CI bounds invalid (ci_low > score)
        header + "sample-model,sample-bench,70.0,75.0,80.0,helm,independent,2026-06-01,https://example.org/a,\n",
        # Bad header
        "wrong_col,benchmark_slug,score\nsample-model,sample-bench,70.0\n",
    ]
    for idx, content in enumerate(invalid_cases):
        bad_csv = tmp_path / f"bad_{idx}.csv"
        bad_csv.write_text(content, encoding="utf-8")
        assert cli.main(["--registry", str(tmp_path), "import-scores", str(bad_csv)]) == 1
        assert list((tmp_path / "scores").glob("*.yaml")) == []


def test_import_scores_rebuilds_monotonic_sota_trajectory_and_passes_strict(
    tmp_path: Path,
) -> None:
    import yaml

    from engine import cli
    from tests.test_schemas import _benchmark_dict, _model_dict

    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "scores").mkdir()

    bench_data = _benchmark_dict(slug="sample-bench")
    bench_data["saturation"]["latest_sota"] = None
    bench_data["saturation"]["trajectory"] = []
    bench_data["saturation"]["verification_status"] = "needs_verification"
    (tmp_path / "benchmarks" / "sample-bench.yaml").write_text(
        yaml.safe_dump(bench_data, sort_keys=False), encoding="utf-8"
    )
    for mid, mname in [
        ("m1", "Model One"),
        ("m2", "Model Two"),
        ("m3", "Model Three"),
        ("m4", "Model Four"),
    ]:
        model_data = _model_dict(model_id=mid, name=mname)
        model_data["release_date"] = "2025-01"
        (tmp_path / "models" / f"{mid}.yaml").write_text(
            yaml.safe_dump(model_data, sort_keys=False),
            encoding="utf-8",
        )

    # Before import, strict validation fails because saturation.verification_status is unverified
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict"]) == 1

    csv_path = tmp_path / "verified_scores.csv"
    csv_path.write_text(
        "model_id,benchmark_slug,score,ci_low,ci_high,"
        "harness,run_type,eval_date,source_url,notes\n"
        "m1,sample-bench,61.0,,,helm,independent,2025-02-01,https://example.org/r1,\n"
        "m2,sample-bench,58.5,,,helm,independent,2025-05-01,https://example.org/r2,\n"
        "m3,sample-bench,70.2,,,helm,independent,2025-08-01,https://example.org/r3,\n"
        "m4,sample-bench,74.6,,,helm,independent,2025-08-01,https://example.org/r4,\n"
        "m1,sample-bench,82.1,,,inspect_ai,independent,2025-11-01,https://example.org/r5,\n",
        encoding="utf-8",
    )

    # Dry run detects 1 SOTA update without mutating disk
    assert (
        cli.main(
            [
                "--registry",
                str(tmp_path),
                "import-scores",
                str(csv_path),
                "--sync-sota",
                "--dry-run",
            ]
        )
        == 0
    )
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict"]) == 1

    # Real import with --sync-sota builds monotonic frontier and passes validate --strict
    assert (
        cli.main(
            [
                "--registry",
                str(tmp_path),
                "import-scores",
                str(csv_path),
                "--sync-sota",
            ]
        )
        == 0
    )
    reg = load_registry(tmp_path)
    sat = reg.benchmarks["sample-bench"].saturation
    assert sat.latest_sota == 82.1
    assert sat.verification_status == "verified"
    assert [(pt.date, pt.sota, pt.model, pt.source_url) for pt in sat.trajectory] == [
        ("2025-02-01", 61.0, "Model One", "https://example.org/r1"),
        ("2025-08-01", 74.6, "Model Four", "https://example.org/r4"),
        ("2025-11-01", 82.1, "Model One", "https://example.org/r5"),
    ]
    assert all(pt.verification_status == "verified" for pt in sat.trajectory)
    assert cli.main(["--registry", str(tmp_path), "validate", "--strict"]) == 0



