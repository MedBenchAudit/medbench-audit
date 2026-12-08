"""Build compiled JSON, static API endpoints, CSV exports, BibTeX, and SVG badges."""

from __future__ import annotations

import csv
import json
import os
from html import escape as _xml_escape
from pathlib import Path
from typing import Any

from engine.badges import render_badge
from engine.schemas import Benchmark, Citation, Registry, find_unverified
from engine.scoring import (
    BOOTSTRAP_B,
    COVERAGE_FLOOR,
    HARNESS_VARIANCE_PP,
    HIGH_EXAM_SIGNAL_PP,
    MIN_MODELS_FOR_NORM,
    SATURATION_MARGIN,
    SIGMA_FLOOR,
    STRONG_GEN_PP,
    TIER_THRESHOLDS,
    TIER_WEIGHTS,
    VETO_CAP,
    VETO_THRESHOLD,
    WEIGHTS,
    BenchmarkView,
    ModelView,
    RegistryView,
    Scenario,
    ScoreView,
    all_scenarios,
    compute_scenario,
    effective_latest_sota,
    find_saturated_date,
    score_benchmark,
)

DISAMBIGUATION_TEXT = (
    "MedBench Audit is an independent open-science meta-evaluation observatory auditing "
    "clinical AI benchmarks worldwide. It is not affiliated with Shanghai AI Lab's MedBench "
    "benchmark suite, Microsoft's healthcare-ai-model-evaluator, or any AI model developer."
)

DEFAULT_SITE_URL = "https://medbenchaudit.org"


def _escape_bibtex(value: str) -> str:
    return value.replace("{", "\\{").replace("}", "\\}")


def format_bibtex(citation: Citation) -> str:
    """Format a Citation into a clean BibTeX entry."""
    lines = [f"@{citation.entry_type}{{{citation.key},"]
    lines.append(f"  title = {{{_escape_bibtex(citation.title)}}},")
    authors = " and ".join(_escape_bibtex(a) for a in citation.authors)
    lines.append(f"  author = {{{authors}}},")
    lines.append(f"  year = {{{citation.year}}},")
    if citation.venue and citation.venue != "TODO_VERIFY":
        field = "journal" if citation.entry_type == "article" else "booktitle"
        lines.append(f"  {field} = {{{_escape_bibtex(citation.venue)}}},")
    if citation.arxiv_id:
        lines.append(f"  eprint = {{{citation.arxiv_id}}},")
        lines.append("  archivePrefix = {arXiv},")
    if citation.doi:
        lines.append(f"  doi = {{{citation.doi}}},")
    if citation.url and citation.url != "TODO_VERIFY":
        lines.append(f"  url = {{{citation.url}}},")
    if citation.verification_status == "needs_verification":
        lines.append("  note = {MedBench Audit: needs_verification},")
    lines.append("}")
    return "\n".join(lines)


def _years_between(release_year: int, date_str: str) -> float:
    parts = date_str.split("-")
    year = int(parts[0])
    month = int(parts[1]) if len(parts) > 1 else 6
    return round(max(0.0, (year + (month - 1) / 12.0) - float(release_year)), 2)


def build_compiled(
    registry: Registry, site_url: str | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compile the full registry, all 80 True Index scenarios, and metadata."""
    resolved_site = (site_url or os.environ.get("PUBLIC_SITE_URL") or DEFAULT_SITE_URL).rstrip("/")

    max_disc_by_bench: dict[str, float] = {}
    for disc in registry.discrepancies:
        val = abs(disc.delta_pp)
        prev = max_disc_by_bench.get(disc.benchmark_slug)
        if prev is None or val > prev:
            max_disc_by_bench[disc.benchmark_slug] = val

    scored_entries: list[tuple[Benchmark, Any, float | None, str | None, float | None]] = []
    bench_views: dict[str, BenchmarkView] = {}

    for slug in sorted(registry.benchmarks.keys()):
        bench = registry.benchmarks[slug]
        latest = effective_latest_sota(bench.saturation)
        has_contam = any(ev.type == "contamination" for ev in bench.timeline)
        max_disc = max_disc_by_bench.get(slug)
        bscore = score_benchmark(
            axis_scores=bench.axes.score_dict(),
            status=bench.status,
            latest_sota=latest,
            noise_ceiling_low=bench.saturation.noise_ceiling_low,
            max_harness_discrepancy_pp=max_disc,
            has_contamination_event=has_contam,
            saturated_override=bench.saturation.saturated_override,
        )
        sat_date = find_saturated_date(bench.saturation, bscore.saturation_threshold)
        if sat_date is None and bscore.health_status in ("SATURATED", "RETIRED"):
            sat_events = sorted(
                ev.date for ev in bench.timeline if ev.type in ("saturation", "retirement")
            )
            if sat_events:
                sat_date = sat_events[0]
        scored_entries.append((bench, bscore, latest, sat_date, max_disc))
        bench_views[slug] = BenchmarkView(
            slug=slug,
            tier=bscore.tier,
            privacy=float(bench.axes.privacy.score),
            health_status=bscore.health_status,
            contaminated=bscore.contaminated,
            verification_status=bench.verification_status,
            exclude_from_true_index_pool=bench.exclude_from_true_index_pool,
            parent_benchmark=bench.parent_benchmark,
        )

    scored_entries.sort(
        key=lambda item: (-item[1].effective_score, -item[1].raw_composite, item[0].slug)
    )

    model_views = {
        mid: ModelView(
            id=m.id,
            name=m.name,
            open_weight=m.open_weight,
            min_vram_gb=m.min_vram_gb,
        )
        for mid, m in registry.models.items()
    }
    score_views = [
        ScoreView(
            model_id=mid,
            benchmark_slug=rec.benchmark_slug,
            score=float(rec.score),
            run_type=rec.run_type,
            date=rec.date,
            n_runs=rec.n_runs,
            verification_status=rec.verification_status,
        )
        for mid, rec in registry.scores
        if rec.score is not None
    ]
    view = RegistryView(benchmarks=bench_views, models=model_views, scores=score_views)

    scenarios_map: dict[str, dict[str, Any]] = {}
    for sc in all_scenarios():
        scenarios_map[sc.key()] = compute_scenario(view, sc)

    default_key = Scenario().key()
    default_scenario = scenarios_map[default_key]
    clean_set = set(default_scenario["clean_pool"])
    exposed_set = set(default_scenario["exposed_pool"])

    benchmarks_out: list[dict[str, Any]] = []
    tier_counts = {"S": 0, "A": 0, "B": 0, "C": 0, "D": 0}
    graveyard_out: list[dict[str, Any]] = []
    data_as_of_dates = [b.last_audited for b in registry.benchmarks.values()]
    data_as_of = max(data_as_of_dates) if data_as_of_dates else "2026-12-01"
    as_of_year = int(data_as_of.split("-")[0])

    for rank, (bench, bscore, latest, sat_date, max_disc) in enumerate(scored_entries, start=1):
        tier_counts[bscore.tier] += 1
        if bench.slug in clean_set:
            default_pool = "clean"
        elif bench.slug in exposed_set:
            default_pool = "exposed"
        else:
            default_pool = "none"

        entry = bench.model_dump(mode="json")
        entry["computed"] = {
            "raw_composite": bscore.raw_composite,
            "effective_score": bscore.effective_score,
            "tier": bscore.tier,
            "base_tier": bscore.base_tier,
            "veto_flags": bscore.veto_flags,
            "health_status": bscore.health_status,
            "contaminated": bscore.contaminated,
            "latest_sota": latest,
            "saturation_threshold": bscore.saturation_threshold,
            "saturated_date": sat_date,
            "max_harness_discrepancy_pp": round(max_disc, 2) if max_disc is not None else None,
            "warning_chips": bscore.warning_chips,
            "rank": rank,
            "default_pool": default_pool,
            "n_scored": int(default_scenario["benchmark_stats"].get(bench.slug, {}).get("n", 0)),
        }
        entry["bibtex"] = format_bibtex(bench.citation)
        benchmarks_out.append(entry)

        y_to_sat = _years_between(bench.release_year, sat_date) if sat_date else None
        graveyard_out.append(
            {
                "slug": bench.slug,
                "name": bench.name,
                "release_year": bench.release_year,
                "saturated_date": sat_date,
                "years_to_saturation": y_to_sat,
                "years_active": max(0, as_of_year - bench.release_year),
                "health_status": bscore.health_status,
                "tier": bscore.tier,
            }
        )

    models_out: list[dict[str, Any]] = []
    for mid in sorted(registry.models):
        m = registry.models[mid]
        m_dump = m.model_dump(mode="json")
        m_dump.setdefault("params_b", m.params_b)
        m_dump.setdefault("min_vram_gb", m.min_vram_gb)
        models_out.append(m_dump)

    scores_out: list[dict[str, Any]] = []
    for mid, rec in registry.scores:
        if rec.score is None:
            continue
        r_dump = rec.model_dump(mode="json")
        r_dump.setdefault("score", rec.score)
        r_dump.setdefault("date", rec.date)
        scores_out.append({"model_id": mid, **r_dump})
    discrepancies_out = [
        {**disc.model_dump(mode="json"), "delta_pp": round(disc.delta_pp, 2)}
        for disc in registry.discrepancies
    ]

    unverified_paths = find_unverified(registry)
    needs_verification_count = sum(
        1 for p in unverified_paths if p.endswith("=needs_verification")
    )
    todo_count = sum(1 for p in unverified_paths if p.endswith("=TODO_VERIFY"))
    bench_unverified = sum(
        1 for b in registry.benchmarks.values() if b.verification_status == "needs_verification"
    )
    model_unverified = sum(
        1 for m in registry.models.values() if m.verification_status == "needs_verification"
    )
    score_unverified = sum(
        1 for _, r in registry.scores if r.verification_status == "needs_verification"
    )
    data_status = "draft" if unverified_paths else "verified"

    backlog_out: list[dict[str, Any]] = []
    for slug in sorted(registry.backlog_benchmarks.keys()):
        b = registry.backlog_benchmarks[slug]
        latest_b = effective_latest_sota(b.saturation)
        has_contam_b = any(ev.type == "contamination" for ev in b.timeline)
        bscore_b = score_benchmark(
            axis_scores=b.axes.score_dict(),
            status=b.status,
            latest_sota=latest_b,
            noise_ceiling_low=b.saturation.noise_ceiling_low,
            max_harness_discrepancy_pp=None,
            has_contamination_event=has_contam_b,
            saturated_override=b.saturation.saturated_override,
        )
        sat_date_b = find_saturated_date(b.saturation, bscore_b.saturation_threshold)
        entry_b = b.model_dump(mode="json")
        entry_b["computed"] = {
            "raw_composite": bscore_b.raw_composite,
            "effective_score": bscore_b.effective_score,
            "tier": bscore_b.tier,
            "base_tier": bscore_b.base_tier,
            "veto_flags": bscore_b.veto_flags,
            "health_status": bscore_b.health_status,
            "contaminated": bscore_b.contaminated,
            "latest_sota": latest_b,
            "saturation_threshold": bscore_b.saturation_threshold,
            "saturated_date": sat_date_b,
            "max_harness_discrepancy_pp": None,
            "warning_chips": bscore_b.warning_chips,
            "rank": 0,
            "default_pool": "none",
            "n_scored": 0,
        }
        entry_b["bibtex"] = format_bibtex(b.citation)
        backlog_out.append(entry_b)

    n_benchmarks = len(benchmarks_out)
    tier_sa_share = (
        round((tier_counts["S"] + tier_counts["A"]) / n_benchmarks, 4) if n_benchmarks else 0.0
    )
    sat_or_exposed = {
        b["slug"]
        for b in benchmarks_out
        if b["computed"]["health_status"] in ("SATURATED", "RETIRED")
        or b["computed"]["default_pool"] == "exposed"
    }

    meta = {
        "name": "MedBench Audit",
        "schema_version": "1.0",
        "data_as_of": data_as_of,
        "data_status": data_status,
        "counts": {
            "benchmarks": n_benchmarks,
            "backlog_benchmarks": len(backlog_out),
            "models": len(models_out),
            "score_records": len(scores_out),
            "discrepancies": len(discrepancies_out),
        },
        "verification": {
            "unverified_count": needs_verification_count,
            "benchmarks_unverified": bench_unverified,
            "models_unverified": model_unverified,
            "scores_unverified": score_unverified,
            "todo_verify_fields": todo_count,
        },
        "disambiguation": DISAMBIGUATION_TEXT,
        "site_url": resolved_site,
    }

    compiled = {
        "meta": meta,
        "config": {
            "weights": WEIGHTS,
            "tier_thresholds": TIER_THRESHOLDS,
            "veto_cap": VETO_CAP,
            "veto_threshold": VETO_THRESHOLD,
            "saturation_margin": SATURATION_MARGIN,
            "harness_variance_pp": HARNESS_VARIANCE_PP,
            "coverage_floor": COVERAGE_FLOOR,
            "tier_weights": TIER_WEIGHTS,
            "bootstrap_b": BOOTSTRAP_B,
            "sigma_floor": SIGMA_FLOOR,
            "high_exam_signal_pp": HIGH_EXAM_SIGNAL_PP,
            "strong_generalization_pp": STRONG_GEN_PP,
            "min_models_for_norm": MIN_MODELS_FOR_NORM,
        },
        "benchmarks": benchmarks_out,
        "backlog_benchmarks": backlog_out,
        "models": models_out,
        "scores": scores_out,
        "discrepancies": discrepancies_out,
        "stats": {
            "n_benchmarks": n_benchmarks,
            "n_models": len(models_out),
            "n_open_weight": sum(1 for m in registry.models.values() if m.open_weight),
            "tier_counts": tier_counts,
            "tier_sa_share": tier_sa_share,
            "saturated_or_exposed_count": len(sat_or_exposed),
            "median_exam_maxxing_gap_pp": default_scenario["median_boost_pp"],
        },
        "true_index_default": default_scenario,
        "graveyard": sorted(graveyard_out, key=lambda g: (g["release_year"], g["slug"])),
    }

    scenarios_bundle = {
        "meta": meta,
        "default_key": default_key,
        "scenarios": scenarios_map,
    }
    return compiled, scenarios_bundle


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.write_text(text, encoding="utf-8")


def write_outputs(
    compiled: dict[str, Any], scenarios_bundle: dict[str, Any], web_dir: Path
) -> dict[str, int]:
    """Write compiled JSON, static API endpoints, CSV/BibTeX exports, and SVG badges."""
    _write_json(web_dir / "src" / "data" / "compiled.json", compiled)

    api_dir = web_dir / "public" / "api" / "v1"
    api_dir.mkdir(parents=True, exist_ok=True)
    _write_json(
        api_dir / "index.json",
        {
            "meta": compiled["meta"],
            "endpoints": {
                "benchmarks": "/api/v1/benchmarks.json",
                "benchmark_card": "/api/v1/benchmarks/<slug>.json",
                "models": "/api/v1/models.json",
                "scores": "/api/v1/scores.json",
                "stats": "/api/v1/stats.json",
                "true_index": "/api/v1/true_index.json",
                "true_index_scenarios": "/api/v1/true_index_scenarios.json",
                "benchmarks_csv": "/exports/benchmarks.csv",
                "true_index_csv": "/exports/true_index.csv",
                "bibtex": "/exports/medbench_audit.bib",
                "badge_svg": "/badges/<slug>.svg",
            },
        },
    )
    _write_json(api_dir / "benchmarks.json", compiled["benchmarks"])
    _write_json(api_dir / "models.json", compiled["models"])
    _write_json(api_dir / "scores.json", compiled["scores"])
    _write_json(api_dir / "stats.json", compiled["stats"])
    _write_json(api_dir / "true_index.json", scenarios_bundle)
    _write_json(api_dir / "true_index_scenarios.json", scenarios_bundle)

    cards_dir = api_dir / "benchmarks"
    cards_dir.mkdir(parents=True, exist_ok=True)
    for stale in cards_dir.glob("*.json"):
        stale.unlink()
    badges_dir = web_dir / "public" / "badges"
    badges_dir.mkdir(parents=True, exist_ok=True)
    for stale in badges_dir.glob("*.svg"):
        stale.unlink()

    for bench in compiled["benchmarks"]:
        slug = bench["slug"]
        _write_json(cards_dir / f"{slug}.json", bench)
        svg = render_badge(
            slug=slug,
            score=bench["computed"]["effective_score"],
            tier=bench["computed"]["tier"],
            flags=bench["computed"]["veto_flags"],
        )
        (badges_dir / f"{slug}.svg").write_text(svg, encoding="utf-8")

    exports_dir = web_dir / "public" / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    with (exports_dir / "benchmarks.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "rank",
                "slug",
                "name",
                "steward",
                "release_year",
                "clinical_task_tier",
                "modality",
                "access",
                "health_status",
                "tier",
                "effective_score",
                "raw_composite",
                "privacy",
                "originality",
                "freshness",
                "grading",
                "safety",
                "scope",
                "veto_flags",
                "verification_status",
            ]
        )
        for b in compiled["benchmarks"]:
            c = b["computed"]
            ax = b["axes"]
            writer.writerow(
                [
                    c["rank"],
                    b["slug"],
                    b["name"],
                    b["steward"],
                    b["release_year"],
                    b["clinical_task_tier"],
                    b["modality"],
                    b["access"],
                    c["health_status"],
                    c["tier"],
                    c["effective_score"],
                    c["raw_composite"],
                    ax["privacy"]["score"],
                    ax["originality"]["score"],
                    ax["freshness"]["score"],
                    ax["grading"]["score"],
                    ax["safety"]["score"],
                    ax["scope"]["score"],
                    "|".join(c["veto_flags"]),
                    b["verification_status"],
                ]
            )

    with (exports_dir / "true_index.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "model_id",
                "name",
                "open_weight",
                "min_vram_gb",
                "eligible",
                "k_clean",
                "k_exposed",
                "adjusted_rank",
                "adjusted_index",
                "raw_clean_mean",
                "raw_unfiltered_mean",
                "raw_rank",
                "rank_shift_adjusted",
                "exam_maxxing_boost_pp",
                "cohort_relative_boost_pp",
                "exam_signal",
            ]
        )
        for row in compiled["true_index_default"]["models"]:
            writer.writerow(
                [
                    row["model_id"],
                    row["name"],
                    row["open_weight"],
                    row["min_vram_gb"] if row["min_vram_gb"] is not None else "",
                    row["eligible"],
                    row["k_clean"],
                    row["k_exposed"],
                    row["adjusted_rank"] if row["adjusted_rank"] is not None else "",
                    row["adjusted_index"] if row["adjusted_index"] is not None else "",
                    row["raw_clean_mean"] if row["raw_clean_mean"] is not None else "",
                    row["raw_unfiltered_mean"] if row["raw_unfiltered_mean"] is not None else "",
                    row["raw_rank"] if row["raw_rank"] is not None else "",
                    row["rank_shift_adjusted"] if row["rank_shift_adjusted"] is not None else "",
                    row["exam_maxxing_boost_pp"]
                    if row["exam_maxxing_boost_pp"] is not None
                    else "",
                    row["cohort_relative_boost_pp"]
                    if row["cohort_relative_boost_pp"] is not None
                    else "",
                    row["exam_signal"] if row["exam_signal"] is not None else "",
                ]
            )

    bib_entries = [b["bibtex"] for b in compiled["benchmarks"]]
    (exports_dir / "medbench_audit.bib").write_text(
        "\n\n".join(bib_entries) + ("\n" if bib_entries else ""),
        encoding="utf-8",
    )

    headers_lines = ["/*"]
    if compiled["meta"]["verification"]["unverified_count"] > 0:
        headers_lines.append("  X-Robots-Tag: noindex, nofollow")
    headers_lines.extend(
        [
            "  X-Content-Type-Options: nosniff",
            "",
            "/badges/*",
            "  Cache-Control: public, max-age=3600, stale-while-revalidate=86400",
            "  Access-Control-Allow-Origin: *",
            "",
            "/api/v1/*",
            "  Cache-Control: public, max-age=300, stale-while-revalidate=3600",
            "  Access-Control-Allow-Origin: *",
            "",
            "/exports/*",
            "  Cache-Control: public, max-age=3600, stale-while-revalidate=86400",
            "  Access-Control-Allow-Origin: *",
        ]
    )
    (web_dir / "public" / "_headers").write_text(
        "\n".join(headers_lines) + "\n", encoding="utf-8"
    )

    site_origin = compiled["meta"]["site_url"].rstrip("/")
    lastmod = compiled["meta"]["data_as_of"]
    sorted_benchmarks = sorted(compiled["benchmarks"], key=lambda x: x["slug"])
    sitemap_paths = [
        "/",
        "/observatory/",
        "/picker/",
        "/graveyard/",
        "/methodology/",
        "/api/",
        *[f"/benchmarks/{b['slug']}/" for b in sorted_benchmarks],
    ]
    sitemap_entries = [
        "  <url>\n"
        f"    <loc>{_xml_escape(site_origin + path)}</loc>\n"
        f"    <lastmod>{_xml_escape(lastmod)}</lastmod>\n"
        "  </url>"
        for path in sitemap_paths
    ]
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(sitemap_entries)
        + "\n</urlset>\n"
    )
    (web_dir / "public" / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    return {
        "benchmarks": len(compiled["benchmarks"]),
        "badges": len(compiled["benchmarks"]),
        "scenarios": len(scenarios_bundle["scenarios"]),
        "sitemap_urls": len(sitemap_paths),
    }
