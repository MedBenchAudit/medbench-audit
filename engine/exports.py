"""Build compiled JSON, static API endpoints, CSV exports, BibTeX, and SVG badges."""

from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import json
import os
import subprocess
from html import escape as _xml_escape
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from engine.badges import render_badge
from engine.exports_v3 import write_v3_outputs
from engine.schemas import Benchmark, Citation, Registry, find_unverified
from engine.schemas_v2 import BenchmarkV2, DisputeRecord, ModelV2, ScoreFileV2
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
    BenchmarkStabilityInput,
    BenchmarkV2View,
    BenchmarkView,
    ModelV2View,
    ModelView,
    RegistryV2View,
    RegistryView,
    Scenario,
    ScoreV2View,
    ScoreView,
    all_scenarios,
    compute_scenario,
    compute_stability_report,
    compute_true_index_v2,
    compute_v1_vs_v2_diff,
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
        if disc.verification_status == "quarantined":
            continue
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
        v3_ext = getattr(bench, "v3", None)
        bench_views[slug] = BenchmarkView(
            slug=slug,
            tier=bscore.tier,
            privacy=float(bench.axes.privacy.score),
            health_status=bscore.health_status,
            contaminated=bscore.contaminated,
            verification_status=bench.verification_status,
            exclude_from_true_index_pool=bench.exclude_from_true_index_pool,
            parent_benchmark=bench.parent_benchmark,
            metric_family=getattr(v3_ext, "metric_family", None),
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
            verification_source=getattr(rec, "verification_source", None),
        )
        for mid, rec in registry.scores
        if rec.score is not None and rec.verification_status != "quarantined"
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
    for _mid, s in registry.scores:
        if s.verification_status == "quarantined":
            continue
        ev = str(getattr(s, "evaluated_at", None) or getattr(s, "date", None) or "").strip()
        if ev:
            data_as_of_dates.append(f"{ev}-01" if len(ev) == 7 else ev[:10])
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
        if rec.score is None or rec.verification_status == "quarantined":
            continue
        r_dump = rec.model_dump(mode="json")
        r_dump.setdefault("score", rec.score)
        r_dump.setdefault("date", rec.date)
        scores_out.append({"model_id": mid, **r_dump})
    discrepancies_out = [
        {**disc.model_dump(mode="json"), "delta_pp": round(disc.delta_pp, 2)}
        for disc in registry.discrepancies
        if disc.verification_status != "quarantined"
    ]
    disputes_out = [disp.model_dump(mode="json") for disp in registry.disputes]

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
    scores_quarantined = sum(
        1 for _, r in registry.scores if r.verification_status == "quarantined"
    )
    discrepancies_quarantined = sum(
        1 for d in registry.discrepancies if d.verification_status == "quarantined"
    )
    claims_quarantined = sum(
        1
        for c in registry.claims_vs_replications
        if getattr(c, "verification_status", "verified") == "quarantined"
    )
    quarantined_count = scores_quarantined + discrepancies_quarantined + claims_quarantined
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
    scored_slugs = {str(s["benchmark_slug"]) for s in scores_out}
    unscored_slugs = sorted(str(b["slug"]) for b in benchmarks_out if b["slug"] not in scored_slugs)
    canonical_pairs_total = len(
        {(str(s["model_id"]), str(s["benchmark_slug"])) for s in scores_out}
    )
    graveyard_count = sum(
        1
        for b in benchmarks_out
        if is_graveyard_benchmark(b["computed"]["tier"], b["computed"]["health_status"])
    )
    summary_counts = {
        "active_benchmarks_total": n_benchmarks,
        "scored_benchmarks_count": len(scored_slugs),
        "unscored_benchmark_slugs": unscored_slugs,
        "backlog_count": len(backlog_out),
        "clean_pool_count": len(clean_set),
        "graveyard_count": graveyard_count,
        "models_total": len(models_out),
        "scores_total": len(scores_out),
        "canonical_pairs_total": canonical_pairs_total,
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
            "disputes": len(disputes_out),
        },
        "verification": {
            "unverified_count": needs_verification_count,
            "benchmarks_unverified": bench_unverified,
            "models_unverified": model_unverified,
            "scores_unverified": score_unverified,
            "todo_verify_fields": todo_count,
            "quarantined_count": quarantined_count,
            "scores_quarantined": scores_quarantined,
            "discrepancies_quarantined": discrepancies_quarantined,
            "claims_quarantined": claims_quarantined,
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
        "disputes": disputes_out,
        "stats": {
            "n_benchmarks": n_benchmarks,
            "n_models": len(models_out),
            "n_open_weight": sum(1 for m in registry.models.values() if m.open_weight),
            "tier_counts": tier_counts,
            "tier_sa_share": tier_sa_share,
            "saturated_or_exposed_count": len(sat_or_exposed),
            "median_exam_maxxing_gap_pp": default_scenario["median_boost_pp"],
        },
        "summary_counts": summary_counts,
        "true_index_default": default_scenario,
        "graveyard": sorted(graveyard_out, key=lambda g: (g["release_year"], g["slug"])),
    }

    scenarios_bundle = {
        "meta": meta,
        "default_key": default_key,
        "scenarios": scenarios_map,
    }
    return compiled, scenarios_bundle


def is_graveyard_benchmark(tier: str, health_status: str) -> bool:
    """Shared predicate for Benchmark Graveyard & Saturation Archive membership."""
    return tier in ("C", "D") or health_status in ("RETIRED", "SATURATED")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _engine_version() -> str:
    try:
        ver = importlib.metadata.version("medbench-audit")
        return ver.replace("rc", "-rc.") if "rc" in ver and "-rc." not in ver else ver
    except importlib.metadata.PackageNotFoundError:
        return "3.0.0"


def _resolve_git_commit(cwd: Path | None) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if proc.returncode == 0:
            sha = proc.stdout.strip()
            if sha:
                return sha
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def _sha256_normalized_yaml(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def build_audit_lockfile(
    registry_dir: Path | None,
    registry: Registry | None,
    compiled: dict[str, Any],
) -> dict[str, Any]:
    """Build deterministic audit-snapshot.lock.json payload across registry YAML files.

    ``registry_tree_sha256`` and ``files`` normalize CRLF to LF and are identical
    whether ``.git`` is present or absent; ``git_commit`` records ``HEAD`` when
    inside a Git checkout and ``"unknown"`` otherwise.
    """
    files: dict[str, str] = {}
    subdirs = (
        "benchmarks",
        "models",
        "scores",
        "discrepancies",
        "disputes",
        "claims_vs_replications",
    )
    if registry_dir is not None and registry_dir.exists():
        for sub in subdirs:
            sub_path = registry_dir / sub
            if sub_path.exists():
                for path in sorted(sub_path.glob("*.yaml")):
                    files[f"{sub}/{path.name}"] = _sha256_normalized_yaml(path)
    elif registry is not None:
        for path in sorted(registry.raw.keys()):
            if path.parent.name in subdirs and path.exists():
                files[f"{path.parent.name}/{path.name}"] = _sha256_normalized_yaml(path)

    files = dict(sorted(files.items()))
    manifest_text = "\n".join(f"{rel}:{digest}" for rel, digest in files.items())
    tree_sha = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()

    repo_cwd = (
        registry_dir.parent if registry_dir is not None else Path(__file__).resolve().parents[1]
    )
    return {
        "schema_version": 2,
        "engine_version": _engine_version(),
        "git_commit": _resolve_git_commit(repo_cwd),
        "counts": dict(compiled["meta"]["counts"]),
        "registry_tree_sha256": tree_sha,
        "files": files,
    }


def _v2_model_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k not in ("params_b", "min_vram_gb")}


def _v2_score_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k not in ("score", "date")}


def _build_v2_registry_view(compiled: dict[str, Any]) -> RegistryV2View:
    bench_views = {
        b["slug"]: BenchmarkV2View(
            slug=b["slug"],
            tier=b["computed"]["tier"],
            privacy=float(b["axes"]["privacy"]["score"]),
            health_status=b["computed"]["health_status"],
            contaminated=bool(b["computed"]["contaminated"]),
            verification_status=b["verification_status"],
            exclude_from_true_index_pool=bool(b.get("exclude_from_true_index_pool", False)),
            parent_benchmark=b.get("parent_benchmark"),
        )
        for b in compiled["benchmarks"]
    }
    model_views = {
        m["id"]: ModelV2View(
            id=m["id"],
            name=m["name"],
            open_weight=bool(m["open_weight"]),
            min_vram_gb=m.get("min_vram_gb"),
        )
        for m in compiled["models"]
    }
    score_views = [
        ScoreV2View(
            model_id=s["model_id"],
            benchmark_slug=s["benchmark_slug"],
            raw_score=float(s["raw_score"] if s.get("raw_score") is not None else s["score"]),
            run_type=s["run_type"],
            verification_source=s.get(
                "verification_source",
                "independent_replication" if s["run_type"] == "independent" else "self_reported",
            ),
            evaluated_at=str(s.get("evaluated_at") or s["date"]),
            n_runs=int(s.get("n_runs", 1)),
            verification_status=s["verification_status"],
            length_adjusted_score=(
                float(s["length_adjusted_score"])
                if s.get("length_adjusted_score") is not None
                else None
            ),
            harness_range_pp=(
                float(s["harness_range_pp"]) if s.get("harness_range_pp") is not None else None
            ),
        )
        for s in compiled["scores"]
    ]
    return RegistryV2View(benchmarks=bench_views, models=model_views, scores=score_views)


def _build_stability_inputs(compiled: dict[str, Any]) -> list[BenchmarkStabilityInput]:
    return [
        BenchmarkStabilityInput(
            slug=b["slug"],
            name=b["name"],
            axis_scores={ax: float(b["axes"][ax]["score"]) for ax in WEIGHTS},
            status=b["status"],
            latest_sota=b["computed"].get("latest_sota"),
            noise_ceiling_low=b["saturation"].get("noise_ceiling_low"),
            max_harness_discrepancy_pp=b["computed"].get("max_harness_discrepancy_pp"),
            has_contamination_event=any(
                ev.get("type") == "contamination" for ev in b.get("timeline", [])
            ),
            saturated_override=bool(b["saturation"].get("saturated_override", False)),
            exclude_from_true_index_pool=bool(b.get("exclude_from_true_index_pool", False)),
        )
        for b in compiled["benchmarks"]
    ]


def _write_v2_outputs(
    compiled: dict[str, Any],
    web_dir: Path,
    *,
    registry: Registry | None = None,
    registry_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    v2_dir = web_dir / "public" / "api" / "v2"
    v2_dir.mkdir(parents=True, exist_ok=True)
    schema_dir = v2_dir / "schema"
    schema_dir.mkdir(parents=True, exist_ok=True)
    exports_v2_dir = v2_dir / "exports"
    exports_v2_dir.mkdir(parents=True, exist_ok=True)

    engine_ver = _engine_version()
    v2_models = [_v2_model_payload(m) for m in compiled["models"]]
    v2_scores = [_v2_score_payload(s) for s in compiled["scores"]]
    v2_disputes = list(compiled.get("disputes", []))
    lockfile = build_audit_lockfile(registry_dir, registry, compiled)

    v2_view = _build_v2_registry_view(compiled)
    true_index_v2 = compute_true_index_v2(v2_view)
    v1_vs_v2_diff = compute_v1_vs_v2_diff(compiled["true_index_default"], true_index_v2)
    stability_report = compute_stability_report(_build_stability_inputs(compiled))
    v2_meta = {
        "schema_version": 2,
        "engine_version": engine_ver,
        "data_as_of": compiled["meta"]["data_as_of"],
    }
    true_index_v2 = {"meta": v2_meta, **true_index_v2}
    v1_vs_v2_diff = {"meta": v2_meta, **v1_vs_v2_diff}
    stability_report = {"meta": v2_meta, **stability_report}

    _write_json(
        v2_dir / "index.json",
        {
            "schema_version": 2,
            "engine_version": engine_ver,
            "data_as_of": compiled["meta"]["data_as_of"],
            "data_status": compiled["meta"]["data_status"],
            "counts": compiled["meta"]["counts"],
            "endpoints": {
                "benchmarks": "/api/v2/benchmarks.json",
                "models": "/api/v2/models.json",
                "scores": "/api/v2/scores.json",
                "discrepancies": "/api/v2/discrepancies.json",
                "disputes": "/api/v2/disputes.json",
                "true_index": "/api/v2/true_index.json",
                "v1_vs_v2_diff": "/api/v2/v1_vs_v2_diff.json",
                "stability": "/api/v2/stability.json",
                "lockfile": "/api/v2/audit-snapshot.lock.json",
                "data_dictionary": "/api/v2/data-dictionary.json",
            },
            "schemas": {
                "benchmark": "/api/v2/schema/benchmark.schema.json",
                "model": "/api/v2/schema/model.schema.json",
                "score_file": "/api/v2/schema/score-file.schema.json",
                "dispute": "/api/v2/schema/dispute.schema.json",
            },
            "exports": {
                "benchmarks_csv": "/api/v2/exports/medbench-audit-v2-benchmarks.csv",
                "scores_csv": "/api/v2/exports/medbench-audit-v2-scores.csv",
                "scores_parquet": "/api/v2/exports/medbench-audit-v2-scores.parquet",
                "analytical_csv": "/api/v2/exports/medbench-audit-v2-analytical.csv",
                "analytical_parquet": "/api/v2/exports/medbench-audit-v2-analytical.parquet",
                "matrix_csv": "/api/v2/exports/medbench-audit-v2-matrix.csv",
                "matrix_parquet": "/api/v2/exports/medbench-audit-v2-matrix.parquet",
            },
        },
    )
    _write_json(v2_dir / "benchmarks.json", compiled["benchmarks"])
    _write_json(v2_dir / "models.json", v2_models)
    _write_json(v2_dir / "scores.json", v2_scores)
    _write_json(v2_dir / "discrepancies.json", compiled["discrepancies"])
    _write_json(v2_dir / "disputes.json", v2_disputes)
    _write_json(v2_dir / "true_index.json", true_index_v2)
    _write_json(v2_dir / "v1_vs_v2_diff.json", v1_vs_v2_diff)
    _write_json(v2_dir / "stability.json", stability_report)
    _write_json(v2_dir / "audit-snapshot.lock.json", lockfile)

    _write_json(schema_dir / "benchmark.schema.json", BenchmarkV2.model_json_schema())
    _write_json(schema_dir / "model.schema.json", ModelV2.model_json_schema())
    _write_json(schema_dir / "score-file.schema.json", ScoreFileV2.model_json_schema())
    _write_json(schema_dir / "dispute.schema.json", DisputeRecord.model_json_schema())

    bench_csv_path = exports_v2_dir / "medbench-audit-v2-benchmarks.csv"
    with bench_csv_path.open("w", encoding="utf-8", newline="") as fh:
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
                "construct_modality",
                "construct_risk_tier",
                "failure_modes",
                "rubric_type",
                "grader_method",
                "physician_baseline_pct",
                "chai_assurance_pillars",
                "n_evidence",
                "n_saturation_points",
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
            construct = b.get("construct") or {}
            rubric = b.get("clinical_rubric_profile") or {}
            writer.writerow(
                [
                    c["rank"],
                    b["slug"],
                    b["name"],
                    b["steward"],
                    b["release_year"],
                    b["clinical_task_tier"],
                    b["modality"],
                    construct.get("modality", ""),
                    construct.get("risk_tier", ""),
                    "|".join(construct.get("failure_modes", [])),
                    rubric.get("rubric_type", ""),
                    rubric.get("grader_method", ""),
                    rubric.get("physician_baseline_pct")
                    if rubric.get("physician_baseline_pct") is not None
                    else "",
                    "|".join(rubric.get("chai_assurance_pillars", [])),
                    len(b.get("evidence", [])),
                    len(b.get("saturation_history", [])),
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

    score_cols = [
        "model_id",
        "benchmark_slug",
        "raw_score",
        "length_adjusted_score",
        "harness_range_pp",
        "metric",
        "run_type",
        "verification_source",
        "harness",
        "evaluated_at",
        "n_runs",
        "ci_low",
        "ci_high",
        "stderr",
        "evaluator_org",
        "latency_sec_median",
        "cost_per_task_usd",
        "provenance_sha256",
        "verification_status",
        "source_url",
        "notes",
    ]
    scores_csv_path = exports_v2_dir / "medbench-audit-v2-scores.csv"
    with scores_csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(score_cols)
        for s in v2_scores:
            writer.writerow([s.get(col) if s.get(col) is not None else "" for col in score_cols])

    arrow_schema = pa.schema(
        [
            ("model_id", pa.string()),
            ("benchmark_slug", pa.string()),
            ("raw_score", pa.float64()),
            ("length_adjusted_score", pa.float64()),
            ("harness_range_pp", pa.float64()),
            ("metric", pa.string()),
            ("run_type", pa.string()),
            ("verification_source", pa.string()),
            ("harness", pa.string()),
            ("evaluated_at", pa.string()),
            ("n_runs", pa.int64()),
            ("ci_low", pa.float64()),
            ("ci_high", pa.float64()),
            ("stderr", pa.float64()),
            ("evaluator_org", pa.string()),
            ("latency_sec_median", pa.float64()),
            ("cost_per_task_usd", pa.float64()),
            ("provenance_sha256", pa.string()),
            ("verification_status", pa.string()),
            ("source_url", pa.string()),
            ("notes", pa.string()),
        ]
    )
    pa_cols = {col: [s.get(col) for s in v2_scores] for col in score_cols}
    table = pa.table(pa_cols, schema=arrow_schema)
    pq.write_table(table, exports_v2_dir / "medbench-audit-v2-scores.parquet", compression="snappy")

    _write_v2_analyst_exports(
        compiled=compiled,
        v2_models=v2_models,
        v2_scores=v2_scores,
        clean_pool=set(true_index_v2["clean_pool"]),
        v2_dir=v2_dir,
        exports_v2_dir=exports_v2_dir,
        engine_ver=engine_ver,
    )
    return true_index_v2, lockfile


def _col_doc(
    name: str, dtype: str, unit: str | None, nullable: bool, description: str
) -> dict[str, Any]:
    return {
        "name": name,
        "type": dtype,
        "unit": unit,
        "nullable": nullable,
        "description": description,
    }


def _write_v2_analyst_exports(
    *,
    compiled: dict[str, Any],
    v2_models: list[dict[str, Any]],
    v2_scores: list[dict[str, Any]],
    clean_pool: set[str],
    v2_dir: Path,
    exports_v2_dir: Path,
    engine_ver: str,
) -> None:
    bench_by_slug = {b["slug"]: b for b in compiled["benchmarks"]}
    model_by_id = {m["id"]: m for m in v2_models}
    sorted_slugs = sorted(bench_by_slug.keys())

    analytical_schema_fields = [
        ("model_id", pa.string(), "slug", False, "Canonical model slug identifier."),
        ("model_name", pa.string(), "text", False, "Human-readable model display name."),
        ("cohort", pa.string(), "enum", False, "Model release cohort (2025-baseline or 2026)."),
        ("open_weight", pa.bool_(), "boolean", False, "Whether weights are publicly downloadable."),
        ("vram_gb", pa.float64(), "GB", True, "Minimum BF16/FP8 GPU VRAM in gigabytes."),
        (
            "input_cost_per_1m_usd",
            pa.float64(),
            "USD / 1M tokens",
            True,
            "Verified API list price per 1M input tokens.",
        ),
        (
            "output_cost_per_1m_usd",
            pa.float64(),
            "USD / 1M tokens",
            True,
            "Verified API list price per 1M output tokens.",
        ),
        (
            "hipaa_baa_posture",
            pa.string(),
            "enum",
            False,
            "HIPAA BAA availability posture (enterprise_api, self_host_only, none, unknown).",
        ),
        (
            "deployment_tier",
            pa.string(),
            "enum",
            True,
            "Hosting footprint class (api_only, open_weights_enterprise_gpu, or single GPU).",
        ),
        ("license_spdx", pa.string(), "SPDX", True, "SPDX or standardized license identifier."),
        ("benchmark_slug", pa.string(), "slug", False, "Active benchmark slug identifier."),
        ("benchmark_name", pa.string(), "text", False, "Benchmark display name."),
        ("tier", pa.string(), "enum", False, "Effective audit tier (S, A, B, C, D)."),
        (
            "effective_score",
            pa.float64(),
            "0-10",
            False,
            "6-axis integrity score after mandatory veto caps.",
        ),
        ("clean_pool", pa.bool_(), "boolean", False, "Whether included in Clean Pool v2."),
        ("modality", pa.string(), "enum", False, "Construct modality taxonomy classification."),
        ("risk_tier", pa.string(), "enum", True, "Clinical decision risk tier classification."),
        (
            "physician_baseline_pct",
            pa.float64(),
            "percent (0-100)",
            True,
            "Published clinician baseline accuracy on matching tasks.",
        ),
        ("specialties", pa.string(), "comma-separated", False, "Clinical specialties covered."),
        (
            "raw_score",
            pa.float64(),
            "percent (0-100)",
            False,
            "Primary unadjusted benchmark score.",
        ),
        (
            "length_adjusted_score",
            pa.float64(),
            "percent (0-100)",
            True,
            "Verbosity-controlled score when reported separately.",
        ),
        (
            "harness_range_pp",
            pa.float64(),
            "percentage points",
            True,
            "Max spread across evaluation harnesses on this benchmark.",
        ),
        (
            "verification_source",
            pa.string(),
            "enum",
            False,
            "Provenance source class (self_reported, independent_replication, etc.).",
        ),
        ("evaluator_org", pa.string(), "text", True, "Organization operating the evaluation run."),
        (
            "latency_sec_median",
            pa.float64(),
            "seconds",
            True,
            "Median per-task inference latency when reported.",
        ),
        (
            "cost_per_task_usd",
            pa.float64(),
            "USD",
            True,
            "Measured API inference cost per benchmark item.",
        ),
        ("evaluated_at", pa.string(), "ISO-8601 date", False, "Evaluation publication date."),
    ]

    analytical_rows: list[dict[str, Any]] = []
    for s in v2_scores:
        m = model_by_id[s["model_id"]]
        b = bench_by_slug[s["benchmark_slug"]]
        construct = b.get("construct") or {}
        rubric = b.get("clinical_rubric_profile") or {}
        specs = rubric.get("specialties") or b.get("specialties") or []
        analytical_rows.append(
            {
                "model_id": m["id"],
                "model_name": m["name"],
                "cohort": m["cohort"],
                "open_weight": bool(m["open_weight"]),
                "vram_gb": m.get("vram_gb"),
                "input_cost_per_1m_usd": m.get("input_cost_per_1m_usd"),
                "output_cost_per_1m_usd": m.get("output_cost_per_1m_usd"),
                "hipaa_baa_posture": m.get("hipaa_baa_posture", "unknown"),
                "deployment_tier": m.get("deployment_tier"),
                "license_spdx": m.get("license_spdx"),
                "benchmark_slug": b["slug"],
                "benchmark_name": b["name"],
                "tier": b["computed"]["tier"],
                "effective_score": float(b["computed"]["effective_score"]),
                "clean_pool": b["slug"] in clean_pool,
                "modality": construct.get("modality") or b["modality"],
                "risk_tier": construct.get("risk_tier"),
                "physician_baseline_pct": rubric.get("physician_baseline_pct"),
                "specialties": ", ".join(str(x) for x in specs),
                "raw_score": float(s["raw_score"]),
                "length_adjusted_score": s.get("length_adjusted_score"),
                "harness_range_pp": s.get("harness_range_pp"),
                "verification_source": s["verification_source"],
                "evaluator_org": s.get("evaluator_org"),
                "latency_sec_median": s.get("latency_sec_median"),
                "cost_per_task_usd": s.get("cost_per_task_usd"),
                "evaluated_at": s["evaluated_at"],
            }
        )

    an_cols = [f[0] for f in analytical_schema_fields]
    with (exports_v2_dir / "medbench-audit-v2-analytical.csv").open(
        "w", encoding="utf-8", newline=""
    ) as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(an_cols)
        for row in analytical_rows:
            writer.writerow([row[c] if row[c] is not None else "" for c in an_cols])

    an_arrow = pa.schema([(name, pa_type) for name, pa_type, _, _, _ in analytical_schema_fields])
    an_table = pa.table({c: [r[c] for r in analytical_rows] for c in an_cols}, schema=an_arrow)
    pq.write_table(
        an_table,
        exports_v2_dir / "medbench-audit-v2-analytical.parquet",
        compression="snappy",
    )

    # Canonical score selector matching v2 primary metric priority
    best_cell: dict[tuple[str, str], tuple[tuple[int, str], float]] = {}
    for s in v2_scores:
        la = s.get("length_adjusted_score")
        primary = (
            float(la)
            if la is not None and "length-adjusted" in str(s.get("metric", "")).lower()
            else float(s["raw_score"])
        )
        prio = (1 if s["run_type"] == "independent" else 0, str(s["evaluated_at"]))
        key = (s["model_id"], s["benchmark_slug"])
        if key not in best_cell or prio > best_cell[key][0]:
            best_cell[key] = (prio, primary)

    matrix_cols = ["model_id", "open_weight", "cohort", *sorted_slugs]
    matrix_rows: list[dict[str, Any]] = []
    for mid in sorted(model_by_id):
        m = model_by_id[mid]
        row: dict[str, Any] = {
            "model_id": m["id"],
            "open_weight": bool(m["open_weight"]),
            "cohort": m["cohort"],
        }
        for slug in sorted_slugs:
            cell = best_cell.get((mid, slug))
            row[slug] = cell[1] if cell is not None else None
        matrix_rows.append(row)

    with (exports_v2_dir / "medbench-audit-v2-matrix.csv").open(
        "w", encoding="utf-8", newline=""
    ) as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(matrix_cols)
        for row in matrix_rows:
            writer.writerow([row[c] if row[c] is not None else "" for c in matrix_cols])

    matrix_arrow = pa.schema(
        [
            ("model_id", pa.string()),
            ("open_weight", pa.bool_()),
            ("cohort", pa.string()),
            *[(slug, pa.float64()) for slug in sorted_slugs],
        ]
    )
    matrix_table = pa.table(
        {c: [r[c] for r in matrix_rows] for c in matrix_cols},
        schema=matrix_arrow,
    )
    pq.write_table(
        matrix_table,
        exports_v2_dir / "medbench-audit-v2-matrix.parquet",
        compression="snappy",
    )

    benchmarks_dict = [
        _col_doc("rank", "int64", "1-N", False, "Observatory integrity rank (1 = highest)."),
        _col_doc("slug", "string", "slug", False, "Unique benchmark slug."),
        _col_doc("name", "string", "text", False, "Benchmark display name."),
        _col_doc("steward", "string", "text", False, "Maintainer organization."),
        _col_doc("release_year", "int64", "year", False, "Initial benchmark publication year."),
        _col_doc("clinical_task_tier", "string", "enum", False, "Clinical workflow tier."),
        _col_doc("modality", "string", "enum", False, "Top-level interaction modality."),
        _col_doc("construct_modality", "string", "enum", False, "Granular construct modality."),
        _col_doc("construct_risk_tier", "string", "enum", False, "Clinical decision risk tier."),
        _col_doc("failure_modes", "string", "pipe-delimited", False, "Primary failure modes."),
        _col_doc("rubric_type", "string", "enum", True, "Clinical rubric structure type."),
        _col_doc("grader_method", "string", "enum", True, "Scoring / judge implementation method."),
        _col_doc("physician_baseline_pct", "float64", "percent", True, "Physician baseline score."),
        _col_doc("chai_assurance_pillars", "string", "pipe-delimited", False, "CHAI pillars."),
        _col_doc("n_evidence", "int64", "count", False, "Number of cited audit evidence records."),
        _col_doc("n_saturation_points", "int64", "count", False, "Historical SOTA datapoints."),
        _col_doc("access", "string", "enum", False, "Dataset access tier (Private/Gated/Open)."),
        _col_doc("health_status", "string", "enum", False, "Lifecycle state (ACTIVE/SATURATED)."),
        _col_doc("tier", "string", "enum", False, "Effective audit tier (S/A/B/C/D)."),
        _col_doc("effective_score", "float64", "0-10", False, "Capped 6-axis composite score."),
        _col_doc("raw_composite", "float64", "0-10", False, "Uncapped 6-axis weighted composite."),
        _col_doc("privacy", "float64", "0-10", False, "Privacy & leak resistance score."),
        _col_doc("originality", "float64", "0-10", False, "Originality & clinical realism score."),
        _col_doc("freshness", "float64", "0-10", False, "Freshness & guideline currency score."),
        _col_doc("grading", "float64", "0-10", False, "Grading & judge validity score."),
        _col_doc("safety", "float64", "0-10", False, "Safety & harm sensitivity score."),
        _col_doc("scope", "float64", "0-10", False, "Scope & statistical rigor score."),
        _col_doc("veto_flags", "string", "pipe-delimited", False, "Active veto/warning flags."),
        _col_doc("verification_status", "string", "enum", False, "Strict verification state."),
    ]
    scores_dict = [
        _col_doc("model_id", "string", "slug", False, "Canonical model slug."),
        _col_doc("benchmark_slug", "string", "slug", False, "Evaluated benchmark slug."),
        _col_doc("raw_score", "float64", "percent (0-100)", False, "Unadjusted primary score."),
        _col_doc(
            "length_adjusted_score",
            "float64",
            "percent (0-100)",
            True,
            "Length/verbosity-controlled score.",
        ),
        _col_doc("harness_range_pp", "float64", "pp", True, "Cross-harness score range."),
        _col_doc("metric", "string", "text", False, "Published benchmark scoring metric name."),
        _col_doc("run_type", "string", "enum", False, "Independent vs vendor_reported run type."),
        _col_doc("verification_source", "string", "enum", False, "Primary verification class."),
        _col_doc("harness", "string", "enum", False, "Evaluation harness identifier."),
        _col_doc("evaluated_at", "string", "ISO-8601 date", False, "Evaluation date."),
        _col_doc("n_runs", "int64", "count", False, "Repeated evaluation runs."),
        _col_doc("ci_low", "float64", "percent (0-100)", True, "Lower 95% confidence bound."),
        _col_doc("ci_high", "float64", "percent (0-100)", True, "Upper 95% confidence bound."),
        _col_doc("stderr", "float64", "percent", True, "Reported standard error."),
        _col_doc("evaluator_org", "string", "text", True, "Evaluating organization name."),
        _col_doc("latency_sec_median", "float64", "seconds", True, "Median per-task latency."),
        _col_doc("cost_per_task_usd", "float64", "USD", True, "Measured USD cost per task."),
        _col_doc("provenance_sha256", "string", "hex-64", True, "Optional receipt SHA-256 digest."),
        _col_doc("verification_status", "string", "enum", False, "Strict verification state."),
        _col_doc("source_url", "string", "URL", False, "Primary source citation URL."),
        _col_doc("notes", "string", "text", True, "Methodological extraction notes."),
    ]
    matrix_dict = [
        _col_doc("model_id", "string", "slug", False, "Canonical model slug."),
        _col_doc("open_weight", "bool", "boolean", False, "Open-weight availability."),
        _col_doc("cohort", "string", "enum", False, "Model release cohort."),
        *[
            _col_doc(
                slug,
                "float64",
                "percent (0-100)",
                True,
                f"Canonical primary score on {bench_by_slug[slug]['name']} ({slug}).",
            )
            for slug in sorted_slugs
        ],
    ]
    _write_json(
        v2_dir / "data-dictionary.json",
        {
            "schema_version": 2,
            "engine_version": engine_ver,
            "data_as_of": compiled["meta"]["data_as_of"],
            "datasets": {
                "analytical": [
                    _col_doc(name, str(pa_type), unit, nullable, desc)
                    for name, pa_type, unit, nullable, desc in analytical_schema_fields
                ],
                "matrix": matrix_dict,
                "benchmarks": benchmarks_dict,
                "scores": scores_dict,
            },
        },
    )


def write_outputs(
    compiled: dict[str, Any],
    scenarios_bundle: dict[str, Any],
    web_dir: Path,
    *,
    registry: Registry | None = None,
    registry_dir: Path | None = None,
) -> dict[str, int]:
    """Write compiled JSON, static API endpoints, CSV/BibTeX exports, and SVG badges."""
    true_index_v2, lockfile = _write_v2_outputs(
        compiled, web_dir, registry=registry, registry_dir=registry_dir
    )
    if "summary_counts" in compiled:
        compiled["summary_counts"]["clean_pool_count"] = len(
            true_index_v2.get("clean_pool") or []
        )
    _SLIM_BENCH_KEYS = (
        "slug",
        "name",
        "full_name",
        "steward",
        "computed",
        "modality",
        "clinical_task_tier",
        "access",
        "specialties",
        "parent_benchmark",
        "exclude_from_true_index_pool",
        "release_year",
        "license",
        "status",
        "saturation",
        "v3",
    )
    slim_benches = [
        {k: b[k] for k in _SLIM_BENCH_KEYS if k in b} for b in compiled.get("benchmarks", [])
    ]
    compiled_web = {
        k: (slim_benches if k == "benchmarks" else v)
        for k, v in compiled.items()
        if k not in ("scores", "true_index_default", "models")
    }
    _write_json(web_dir / "src" / "data" / "compiled.json", compiled_web)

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
    write_v3_outputs(
        compiled,
        web_dir,
        registry=registry,
        registry_dir=registry_dir,
        true_index_v2=true_index_v2,
        lockfile=lockfile,
    )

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
        (badges_dir / f"{slug}.svg").write_text(svg, encoding="utf-8", newline="\n")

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
        newline="\n",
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
            "/api/v2/*",
            "  Cache-Control: public, max-age=300, stale-while-revalidate=3600",
            "  Access-Control-Allow-Origin: *",
            "",
            "/api/v3/*",
            "  Cache-Control: public, max-age=300, stale-while-revalidate=3600",
            "  Access-Control-Allow-Origin: *",
            "",
            "/exports/*",
            "  Cache-Control: public, max-age=3600, stale-while-revalidate=86400",
            "  Access-Control-Allow-Origin: *",
        ]
    )
    (web_dir / "public" / "_headers").write_text(
        "\n".join(headers_lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    site_origin = compiled["meta"]["site_url"].rstrip("/")
    lastmod = compiled["meta"]["data_as_of"]
    sorted_benchmarks = sorted(compiled["benchmarks"], key=lambda x: x["slug"])
    sitemap_paths = [
        "/",
        "/observatory/",
        "/compare/",
        "/decide/",
        "/disputes/",
        "/atlas/",
        "/data/",
        "/workbench/",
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
    (web_dir / "public" / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8", newline="\n")

    return {
        "benchmarks": len(compiled["benchmarks"]),
        "badges": len(compiled["benchmarks"]),
        "scenarios": len(scenarios_bundle["scenarios"]),
        "sitemap_urls": len(sitemap_paths),
    }
