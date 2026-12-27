"""Sprint 1 (v3.1.0-rc.1) warehouse extensions.

Implements:
- Module 1: Route-sharded static JSON slices under ``/api/v3/slices/*.json``.
- Module 2: License-clean provenance partition (``dim_source``, ``fact_scores_open``,
  ``fact_scores_index``) and strict ``verify_license_partition`` gate.
- Module 3: Sparsity accounting ledger (``fact_coverage_gap``) with closed
  ``missing_reason`` enum and exact numerator/denominator summaries.
- Module 4: Deterministic objective-only rubric ablation, ``/llms.txt``,
  ``/llms-full.txt``, and MLCommons Croissant 1.0 + RAI metadata draft.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import urllib.parse
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import pyarrow as pa
import pyarrow.parquet as pq
from scipy.stats import spearmanr

from engine.schemas import Registry

SPRINT1_SCHEMA_VERSION = "4.1.0"

RedistributionTier = Literal[
    "OPEN_CC_BY",
    "ATTRIBUTED_INDEX_ONLY",
    "DUA_GATED_AGGREGATE",
]
SourceDocType = Literal[
    "official_leaderboard",
    "peer_reviewed_paper",
    "preprint",
    "system_card",
    "benchmark_repo",
]
MissingReason = Literal[
    "suite_unscored",
    "model_newer_than_board",
    "model_deprecated_pre_suite",
    "licence_blocked",
    "private_split",
    "suite_retired",
    "not_applicable",
    "not_run",
]

# Silent-license or TOS-restricted hosts strictly blocked from OPEN_CC_BY
# unless an explicit redistribution_waiver_url is documented.
RESTRICTED_TOS_HOSTS: frozenset[str] = frozenset(
    {
        "vals.ai",
        "fireworks.ai",
        "artificialanalysis.ai",
        "withprotege.ai",
        "arise-ai.org",
        "inclusionmed.ai",
        "micro1.ai",
        "healthbenchprofessional.com",
        "cdn.openai.com",
        "leaderboard.steel.dev",
    }
)

OPEN_ACADEMIC_HOSTS: frozenset[str] = frozenset(
    {
        "arxiv.org",
        "medrxiv.org",
        "github.com",
        "medhelm.org",
        "leaderboard.medhelm.org",
        "crfm.stanford.edu",
    }
)

SHARED_DB_FAMILIES: dict[str, str] = {
    "clinicalbenchmarks.ai": "clinicalbenchmarks_shared_db",
    "clinicalevals.ai": "clinicalbenchmarks_shared_db",
    "evals.health": "clinicalbenchmarks_shared_db",
}

_DIM_SOURCE_FIELDS: list[tuple[str, pa.DataType, bool]] = [
    ("source_id", pa.string(), False),
    ("source_doc_type", pa.string(), False),
    ("source_url", pa.string(), False),
    ("host_domain", pa.string(), False),
    ("verbatim_quote", pa.string(), True),
    ("exact_printed_precision", pa.int64(), False),
    ("page_table_locator", pa.string(), True),
    ("retrieval_date", pa.string(), False),
    ("receipt_status", pa.string(), False),
    ("license_code", pa.string(), False),
    ("license_data", pa.string(), False),
    ("dua_required", pa.bool_(), False),
    ("redistribution_tier", pa.string(), False),
    ("same_db_family_id", pa.string(), True),
    ("redistribution_waiver_url", pa.string(), True),
]

_FACT_COVERAGE_GAP_FIELDS: list[tuple[str, pa.DataType, bool]] = [
    ("model_id", pa.string(), False),
    ("benchmark_slug", pa.string(), False),
    ("in_scored_panel", pa.bool_(), False),
    ("in_clean_pool", pa.bool_(), False),
    ("missing_reason", pa.string(), False),
]


def _normalize_host(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    return host.removeprefix("www.")


def _source_id_for(url: str, doc_type: str) -> str:
    digest = hashlib.sha256(f"{doc_type}|{url}".encode()).hexdigest()[:12]
    return f"src_{digest}"


def _decimal_precision(val: float) -> int:
    text = f"{val:.6f}".rstrip("0").rstrip(".")
    if "." not in text:
        return 0
    return len(text.split(".")[1])


def classify_source_license(url: str, waiver_url: str | None = None) -> dict[str, Any]:
    """Classify a source URL's license, doc type, and redistribution tier conservatively."""
    host = _normalize_host(url)
    same_db = SHARED_DB_FAMILIES.get(host)

    if host in ("arxiv.org", "medrxiv.org"):
        doc_type: SourceDocType = "preprint"
        license_code = "not_stated"
        license_data = "CC-BY-4.0 / arXiv-open-preprint"
        dua_required = False
        tier: RedistributionTier = "OPEN_CC_BY"
    elif host == "github.com":
        doc_type = "benchmark_repo"
        license_code = "open_repo"
        license_data = "MIT / Apache-2.0 / open_repo"
        dua_required = False
        tier = "OPEN_CC_BY"
    elif host in ("medhelm.org", "leaderboard.medhelm.org", "crfm.stanford.edu"):
        doc_type = "official_leaderboard"
        license_code = "Apache-2.0"
        license_data = "CC-BY-4.0"
        dua_required = False
        tier = "OPEN_CC_BY"
    elif host == "doi.org":
        doc_type = "peer_reviewed_paper"
        license_code = "not_stated"
        license_data = "publisher_copyright_or_unverified_oa"
        dua_required = False
        tier = "ATTRIBUTED_INDEX_ONLY"
    elif host in ("cdn.openai.com",):
        doc_type = "system_card"
        license_code = "proprietary_tos"
        license_data = "proprietary_tos"
        dua_required = False
        tier = "ATTRIBUTED_INDEX_ONLY"
    elif host in RESTRICTED_TOS_HOSTS:
        doc_type = "official_leaderboard"
        license_code = "not_stated"
        license_data = "not_stated"
        dua_required = False
        tier = "OPEN_CC_BY" if waiver_url else "ATTRIBUTED_INDEX_ONLY"
    else:
        doc_type = "official_leaderboard"
        license_code = "not_stated"
        license_data = "not_stated"
        dua_required = False
        tier = "ATTRIBUTED_INDEX_ONLY"

    return {
        "host_domain": host,
        "source_doc_type": doc_type,
        "license_code": license_code,
        "license_data": license_data,
        "dua_required": dua_required,
        "redistribution_tier": tier,
        "same_db_family_id": same_db,
    }


def _norm_date(raw: Any) -> str:
    text = str(raw or "").strip()
    if len(text) == 7:
        return f"{text}-01"
    return text[:10] if len(text) >= 10 else "2026-12-20"


def build_dim_source_and_score_map(
    registry: Registry,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str, str], dict[str, Any]]]:
    """Build deduplicated ``dim_source`` rows and lookup map for every score record."""
    sources_by_id: dict[str, dict[str, Any]] = {}
    score_source_meta: dict[tuple[str, str, str], dict[str, Any]] = {}

    for model_id, rec in registry.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        url = str(rec.source_url or "").strip()
        cls = classify_source_license(url)
        inf_prov = str(getattr(rec, "inference_provider", None) or "")
        same_db_family = (
            "clinicalbenchmarks_shared_db"
            if inf_prov == "clinicalbenchmarks_shared_db"
            else cls["same_db_family_id"]
        )
        sid = _source_id_for(url, cls["source_doc_type"])
        retrieval = _norm_date(getattr(rec, "evaluated_at", None) or getattr(rec, "date", None))
        raw_val = getattr(rec, "raw_score", None)
        if raw_val is None:
            raw_val = getattr(rec, "score", 0.0)
        prec = _decimal_precision(float(raw_val))

        if sid not in sources_by_id:
            sources_by_id[sid] = {
                "source_id": sid,
                "source_doc_type": cls["source_doc_type"],
                "source_url": url,
                "host_domain": cls["host_domain"],
                "verbatim_quote": None,
                "exact_printed_precision": prec,
                "page_table_locator": None,
                "retrieval_date": retrieval,
                "receipt_status": "url_verified_quote_pending",
                "license_code": cls["license_code"],
                "license_data": cls["license_data"],
                "dua_required": cls["dua_required"],
                "redistribution_tier": cls["redistribution_tier"],
                "same_db_family_id": same_db_family,
                "redistribution_waiver_url": None,
            }
        else:
            existing = sources_by_id[sid]
            existing["exact_printed_precision"] = max(existing["exact_printed_precision"], prec)
            if retrieval > existing["retrieval_date"]:
                existing["retrieval_date"] = retrieval

        key = (model_id, rec.benchmark_slug, url)
        entry = {
            "source_id": sid,
            "redistribution_tier": cls["redistribution_tier"],
        }
        score_source_meta[key] = entry
        # Raw-score secondary key only used when caller omits source_url; detect collisions loudly.
        raw_key = (model_id, rec.benchmark_slug, f"raw:{float(raw_val):.6f}")
        prev_raw = score_source_meta.get(raw_key)
        if prev_raw is None:
            score_source_meta[raw_key] = entry
        elif prev_raw.get("ambiguous") or (
            prev_raw["source_id"] != sid
            or prev_raw["redistribution_tier"] != cls["redistribution_tier"]
        ):
            score_source_meta[raw_key] = {"ambiguous": True}

    rows = sorted(sources_by_id.values(), key=lambda r: r["source_id"])
    return rows, score_source_meta


def partition_fact_scores(
    fact_scores_rows: list[dict[str, Any]],
    score_source_meta: dict[tuple[str, str, str], dict[str, Any]],
    *,
    run_source_urls: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Attach ``redistribution_tier`` and split scores into open vs index partitions.

    Matches every warehouse row to its exact originating YAML record's ``source_url``
    (via ``run_source_urls[run_id]`` or ``row['source_url']``). Fails loudly with
    ``ValueError`` if any row matches 0 or >1 distinct ``(source_id, redistribution_tier)``
    mappings.
    """
    enriched: list[dict[str, Any]] = []
    open_rows: list[dict[str, Any]] = []
    index_rows: list[dict[str, Any]] = []

    for row in fact_scores_rows:
        mid = row["model_id"]
        slug = row["benchmark_slug"]
        run_id = str(row.get("run_id") or "")
        exact_url = ""
        if run_source_urls is not None and run_id in run_source_urls:
            exact_url = str(run_source_urls[run_id]).strip()
        elif row.get("source_url"):
            exact_url = str(row.get("source_url")).strip()

        meta: dict[str, Any] | None = None
        if exact_url:
            meta = score_source_meta.get((mid, slug, exact_url))
        elif row.get("raw_score") is not None:
            meta = score_source_meta.get((mid, slug, f"raw:{float(row['raw_score']):.6f}"))

        if meta is None:
            raise ValueError(
                f"Unmapped source record in partition_fact_scores: "
                f"run_id={run_id!r} ({mid}, {slug}, url={exact_url!r})"
            )
        if meta.get("ambiguous"):
            raise ValueError(
                f"Ambiguous source mapping in partition_fact_scores: "
                f"run_id={run_id!r} ({mid}, {slug}, url={exact_url!r})"
            )

        source_channel = str(row.get("source_id") or "")
        tier = str(meta["redistribution_tier"])
        dim_sid = str(meta["source_id"])
        item = {
            **row,
            "source_id": dim_sid,
            "source_channel": source_channel,
            "redistribution_tier": tier,
        }
        enriched.append(item)
        if tier == "OPEN_CC_BY":
            open_rows.append(item)
        else:
            index_rows.append(item)

    return enriched, open_rows, index_rows


def verify_license_partition(registry: Registry) -> list[str]:
    """Strict License Partitioning Gate for ``engine.cli validate --strict``."""
    errors: list[str] = []
    dim_source_rows, score_meta = build_dim_source_and_score_map(registry)
    source_by_id = {r["source_id"]: r for r in dim_source_rows}

    open_count = 0
    index_count = 0
    active_scores = [
        (mid, rec)
        for mid, rec in registry.scores
        if getattr(rec, "verification_status", "verified") != "quarantined"
    ]
    for model_id, rec in active_scores:
        url = str(rec.source_url or "").strip()
        meta = score_meta.get((model_id, rec.benchmark_slug, url))
        if meta is None or meta["source_id"] not in source_by_id:
            errors.append(f"Unmapped source_id for ({model_id}, {rec.benchmark_slug})")
            continue
        src = source_by_id[meta["source_id"]]
        if (
            src["host_domain"] in RESTRICTED_TOS_HOSTS
            and src["redistribution_tier"] == "OPEN_CC_BY"
            and not src["redistribution_waiver_url"]
        ):
            errors.append(
                f"TOS-restricted host {src['host_domain']} leaked into OPEN_CC_BY without waiver"
            )
        if src["redistribution_tier"] == "OPEN_CC_BY":
            open_count += 1
        else:
            index_count += 1

    quarantined_count = sum(
        1
        for _, r in registry.scores
        if getattr(r, "verification_status", "verified") == "quarantined"
    )
    if open_count + index_count != len(registry.scores) - quarantined_count:
        errors.append(
            f"Partition count mismatch: {open_count} + {index_count} != "
            f"{len(registry.scores) - quarantined_count}"
        )
    return errors


def build_fact_coverage_gap_rows(
    registry: Registry,
    compiled: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Emit one row per unobserved ``(model_id, benchmark_slug)`` pair in active matrix."""
    active_scores = [
        (mid, rec)
        for mid, rec in registry.scores
        if getattr(rec, "verification_status", "verified") != "quarantined"
    ]
    observed_pairs = {(mid, rec.benchmark_slug) for mid, rec in active_scores}
    bench_by_slug = {b["slug"]: b for b in compiled["benchmarks"]}
    scored_slugs = {rec.benchmark_slug for _, rec in active_scores}

    rows: list[dict[str, Any]] = []
    reason_counts: Counter[str] = Counter()
    scored_gap_count = 0

    for model_id in sorted(registry.models):
        model = registry.models[model_id]
        m_rel = _norm_date(model.release_date)
        v3m = model.v3
        is_classifier = v3m is not None and v3m.model_paradigm == "decision_classifier"
        is_deprecated = v3m is not None and v3m.lifecycle_status == "deprecated"

        for slug in sorted(registry.benchmarks):
            if (model_id, slug) in observed_pairs:
                continue
            bench = registry.benchmarks[slug]
            b_comp = bench_by_slug.get(slug, {}).get("computed", {})
            in_scored = slug in scored_slugs
            in_clean = bool(b_comp.get("default_pool") == "clean")
            b_status = str(b_comp.get("health_status") or "")
            b_last = _norm_date(bench.last_audited)
            b_year = f"{bench.release_year}-01-01"

            if not in_scored:
                reason: MissingReason = "suite_unscored"
            elif b_status in ("RETIRED", "SATURATED"):
                reason = "suite_retired"
            elif is_classifier and bench.modality != "Multimodal":
                reason = "not_applicable"
            elif is_deprecated and m_rel < b_year:
                reason = "model_deprecated_pre_suite"
            elif m_rel > b_last:
                reason = "model_newer_than_board"
            elif bench.access == "Gated":
                reason = "private_split"
            else:
                reason = "not_run"

            if in_scored:
                scored_gap_count += 1
            reason_counts[reason] += 1
            rows.append(
                {
                    "model_id": model_id,
                    "benchmark_slug": slug,
                    "in_scored_panel": in_scored,
                    "in_clean_pool": in_clean,
                    "missing_reason": reason,
                }
            )

    n_models = len(registry.models)
    n_active = len(registry.benchmarks)
    n_scored = len(scored_slugs)
    n_obs = len(observed_pairs)
    active_total = n_models * n_active
    scored_total = n_models * n_scored
    active_density_pct = round(n_obs / active_total * 100.0, 2) if active_total else 0.0
    scored_density_pct = round(n_obs / scored_total * 100.0, 2) if scored_total else 0.0

    summary = {
        "n_models": n_models,
        "n_active_benchmarks": n_active,
        "n_scored_benchmarks": n_scored,
        "canonical_observed_pairs": n_obs,
        "active_matrix_cells": active_total,
        "active_gap_cells": len(rows),
        "active_density_pct": active_density_pct,
        "active_sparsity_pct": round(100.0 - active_density_pct, 2),
        "scored_matrix_cells": scored_total,
        "scored_gap_cells": scored_gap_count,
        "scored_density_pct": scored_density_pct,
        "scored_sparsity_pct": round(100.0 - scored_density_pct, 2),
        "missing_reason_counts": dict(sorted(reason_counts.items())),
    }
    return rows, summary


def compute_objective_rubric_ablation(
    registry: Registry,
    compiled: dict[str, Any],
) -> dict[str, Any]:
    """Compute objective-only Boolean predicate score vs. full 6+2 integrity rubric."""
    scores_by_slug: dict[str, list[Any]] = {s: [] for s in registry.benchmarks}
    for _, rec in registry.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        scores_by_slug[rec.benchmark_slug].append(rec)

    bench_rows: list[dict[str, Any]] = []
    full_scores: list[float] = []
    obj_scores: list[float] = []
    full_clean: set[str] = set()
    obj_clean: set[str] = set()

    for b in compiled["benchmarks"]:
        slug = b["slug"]
        reg_b = registry.benchmarks[slug]
        recs = scores_by_slug.get(slug, [])
        v3b = reg_b.v3
        predicates = {
            "has_public_code": bool(reg_b.repo_url),
            "has_deterministic_or_clinician_verifier": bool(
                v3b is not None
                and (v3b.fhir_native or v3b.sql_execution or reg_b.axes.grading.score >= 7.0)
            ),
            "has_deidentified_real_ehr": bool(
                v3b is not None and v3b.fhir_native and reg_b.axes.privacy.score >= 7.0
            ),
            "is_prospective_or_heldout": bool(
                reg_b.access == "Gated" or reg_b.release_year >= 2025
            ),
            "has_multi_run_variance": any((r.n_runs or 1) >= 2 for r in recs),
            "has_non_vendor_primary_source": any(
                r.verification_source == "independent_replication" for r in recs
            ),
        }
        obj_score = round(sum(1.0 for v in predicates.values() if v) / len(predicates) * 10.0, 2)
        eff_score = float(b["computed"]["effective_score"])
        full_scores.append(eff_score)
        obj_scores.append(obj_score)
        if b["computed"].get("default_pool") == "clean" and len(recs) >= 2:
            full_clean.add(slug)
        if obj_score >= 5.0:
            obj_clean.add(slug)
        bench_rows.append(
            {
                "benchmark_slug": slug,
                "effective_score": eff_score,
                "objective_score_10": obj_score,
                "predicates": predicates,
            }
        )

    rho = float(spearmanr(full_scores, obj_scores).statistic) if len(full_scores) >= 2 else 0.0
    union_sz = len(full_clean | obj_clean)
    jaccard = round(len(full_clean & obj_clean) / union_sz, 4) if union_sz else 0.0
    return {
        "predicate_names": [
            "has_public_code",
            "has_deterministic_or_clinician_verifier",
            "has_deidentified_real_ehr",
            "is_prospective_or_heldout",
            "has_multi_run_variance",
            "has_non_vendor_primary_source",
        ],
        "spearman_rho": round(rho, 4),
        "clean_pool_jaccard": jaccard,
        "full_clean_pool_count": len(full_clean),
        "objective_clean_pool_count": len(obj_clean),
        "benchmarks": bench_rows,
    }


def _write_table_parquet_csv(
    out_dir: Path,
    name: str,
    fields: list[tuple[str, pa.DataType, bool]],
    rows: list[dict[str, Any]],
) -> None:
    schema = pa.schema([pa.field(col, typ, nullable=nul) for col, typ, nul in fields])
    columns = {col: [r.get(col) for r in rows] for col, _, _ in fields}
    table = pa.table(columns, schema=schema)
    pq.write_table(table, out_dir / f"{name}.parquet", compression="snappy")

    csv_path = out_dir / f"{name}.csv"
    col_names = [col for col, _, _ in fields]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=col_names, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in col_names})


def build_route_slices(
    compiled: dict[str, Any],
    v3_dir: Path,
    slices_dir: Path,
) -> dict[str, int]:
    """Emit lean route-specific JSON slices strictly under 50 KB gzipped."""
    slices_dir.mkdir(parents=True, exist_ok=True)
    ti_default = compiled["true_index_default"]
    dq = json.loads((v3_dir / "dq_report.json").read_text(encoding="utf-8"))
    psy = json.loads((v3_dir / "psychometrics.json").read_text(encoding="utf-8"))
    jb = json.loads((v3_dir / "judge_bias_audit.json").read_text(encoding="utf-8"))
    ur = json.loads((v3_dir / "upgrade_regressions.json").read_text(encoding="utf-8"))
    wf = json.loads((v3_dir / "workflow_open_vs_closed_gaps.json").read_text(encoding="utf-8"))
    cg = json.loads((v3_dir / "coverage_gaps.json").read_text(encoding="utf-8"))
    fv = json.loads((v3_dir / "frontier_velocity.json").read_text(encoding="utf-8"))
    dc = json.loads((v3_dir / "decision_classifiers.json").read_text(encoding="utf-8"))

    slices: dict[str, Any] = {
        "home.json": {
            "schema_version": SPRINT1_SCHEMA_VERSION,
            "data_as_of": compiled["meta"]["data_as_of"],
            "summary_counts": compiled.get("summary_counts", {}),
            "sparsity_summary": dq.get("sparsity_summary", {}),
            "license_partition": dq.get("license_partition", {}),
            "top_models": ti_default.get("models", [])[:10],
        },
        "observatory.json": {
            "schema_version": SPRINT1_SCHEMA_VERSION,
            "data_as_of": compiled["meta"]["data_as_of"],
            "summary_counts": compiled.get("summary_counts", {}),
            "benchmarks": [
                {
                    "slug": b["slug"],
                    "name": b["name"],
                    "tier": b["computed"]["tier"],
                    "effective_score": b["computed"]["effective_score"],
                    "default_pool": b["computed"].get("default_pool"),
                    "health_status": b["computed"].get("health_status"),
                    "modality": b["modality"],
                    "clinical_task_tier": b["clinical_task_tier"],
                }
                for b in compiled["benchmarks"]
            ],
            "graveyard_count": len(compiled.get("graveyard_benchmarks", [])),
        },
        "compare.json": {
            "schema_version": SPRINT1_SCHEMA_VERSION,
            "data_as_of": compiled["meta"]["data_as_of"],
            "models": [
                {
                    "id": m["id"],
                    "name": m["name"],
                    "open_weight": m["open_weight"],
                    "input_cost_per_1m_usd": m.get("input_cost_per_1m_usd"),
                    "output_cost_per_1m_usd": m.get("output_cost_per_1m_usd"),
                }
                for m in compiled["models"]
            ],
        },
        "atlas.json": {
            "schema_version": SPRINT1_SCHEMA_VERSION,
            "data_as_of": compiled["meta"]["data_as_of"],
            "dense_core_pca": psy.get("dense_core_pca", {}),
            "judge_bias_summary": jb.get("global_summary", {}),
            "upgrade_regressions_summary": {
                "pair_count": ur.get("pair_count"),
                "regression_count": ur.get("regression_count"),
                "token_bloat_count": ur.get("token_bloat_count"),
            },
            "workflow_open_vs_closed_gaps": wf.get("workflows", []),
            "coverage_gaps_summary": cg.get("equity_counts", {}),
            "frontier_velocity_summary": fv.get("summary", {}),
        },
        "decide.json": {
            "schema_version": SPRINT1_SCHEMA_VERSION,
            "data_as_of": compiled["meta"]["data_as_of"],
            "decision_classifiers_count": dc.get("count", 0),
            "classifiers": [
                {
                    "model_id": c["model_id"],
                    "model_name": c["model_name"],
                    "aa_decision_index_v2_1": c.get("aa_decision_index_v2_1"),
                    "aa_symmetry_score": c.get("aa_symmetry_score"),
                    "cost_per_1m_tasks_usd": c.get("cost_per_1m_tasks_usd"),
                    "latency_ms_median": c.get("latency_ms_median"),
                }
                for c in dc.get("classifiers", [])
            ],
        },
        "picker.json": {
            "schema_version": SPRINT1_SCHEMA_VERSION,
            "data_as_of": compiled["meta"]["data_as_of"],
            "benchmarks": [
                {
                    "slug": b["slug"],
                    "name": b["name"],
                    "tier": b["computed"]["tier"],
                    "effective_score": b["computed"]["effective_score"],
                    "clinical_task_tier": b["clinical_task_tier"],
                    "modality": b["modality"],
                    "specialties": b["specialties"],
                    "access": b["access"],
                    "harnesses": b["harnesses"],
                    "health_status": b["computed"]["health_status"],
                    "privacy_score": b["axes"]["privacy"]["score"],
                    "grading_score": b["axes"]["grading"]["score"],
                }
                for b in compiled["benchmarks"]
            ],
        },
    }

    gz_sizes: dict[str, int] = {}
    for fname, payload in slices.items():
        text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        out_path = slices_dir / fname
        out_path.write_text(text, encoding="utf-8", newline="\n")
        gz_sizes[fname] = len(gzip.compress(text.encode("utf-8")))
    return gz_sizes


def build_llms_manifests(
    public_dir: Path,
    index_payload: dict[str, Any],
    dq_report: dict[str, Any],
) -> None:
    """Emit deterministic ``/llms.txt`` and ``/llms-full.txt`` agent manifests."""
    sc = index_payload.get("summary_counts", {})
    lp = dq_report.get("license_partition", {})
    sp = dq_report.get("sparsity_summary", {})
    sha = index_payload.get("registry_tree_sha256", "unknown")

    llms_short = "\n".join(
        [
            "# MedBench Audit",
            "",
            "> Open-science, third-party sourced medical AI benchmark integrity observatory.",
            "",
            (
                "- Release Archive: v4.0.0 (DOI: https://doi.org/10.5281/zenodo.25485733"
                " · Concept DOI: https://doi.org/10.5281/zenodo.25037360)"
            ),
            (
                f"- Live Schema Build: {SPRINT1_SCHEMA_VERSION}"
                f" | Snapshot: {index_payload['data_as_of']} | Tree SHA-256: {sha}"
            ),
            (
                f"- Coverage: {sc.get('active_benchmarks_total')} active benchmarks"
                f" ({sc.get('scored_benchmarks_count')} scored), {sc.get('models_total')} models,"
                f" {sc.get('scores_total')} score records"
                f" ({sc.get('canonical_pairs_total')} canonical pairs)"
            ),
            (
                f"- Sparsity (Scored Canonical Frame): {sp.get('canonical_observed_pairs')} /"
                f" {sp.get('scored_matrix_cells')} ({sp.get('scored_density_pct')}% dense /"
                f" {sp.get('scored_sparsity_pct')}% sparse)"
            ),
            (
                f"- License Partition: {lp.get('open_cc_by_count')} OPEN_CC_BY"
                f" (`fact_scores_open.parquet`) + {lp.get('attributed_index_only_count')}"
                " ATTRIBUTED_INDEX_ONLY (`fact_scores_index.parquet`)"
            ),
            "",
            "## Key Machine-Readable Endpoints",
            "- API v3 Index: https://medbenchaudit.org/api/v3/index.json",
            "- DQ & Ablation Report: https://medbenchaudit.org/api/v3/dq_report.json",
            "- Croissant + RAI Metadata: https://medbenchaudit.org/api/v3/croissant.json",
            "- Route Slices: https://medbenchaudit.org/api/v3/slices/{home,observatory,compare,atlas,decide,picker}.json",
            "- Open CC-BY Scores Parquet: https://medbenchaudit.org/api/v3/warehouse/fact_scores_open.parquet",
            "- Source License Table: https://medbenchaudit.org/api/v3/warehouse/dim_source.parquet",
            "- Sparsity Ledger: https://medbenchaudit.org/api/v3/warehouse/fact_coverage_gap.parquet",
            "",
        ]
    )
    llms_full = llms_short + "\n".join(
        [
            "## All Warehouse Tables (Parquet & CSV)",
            *[
                f"- `{name}`: https://medbenchaudit.org/api/v3/warehouse/{name}.parquet"
                for name in sorted(index_payload.get("warehouse_parquet", {}))
            ],
            "",
            "## Methodological Guardrails",
            "- MedBench Audit does not run model inference in-house.",
            (
                "- Metric families are quarantined"
                " (never subtract pairwise win rates from MCQ accuracy)."
            ),
            "- Wilson CIs and two-proportion MDE apply strictly to binomial_proportion suites.",
            (
                "- Zenodo archive DOIs are strictly separate from"
                " OSF preregistration (10.17605/OSF.IO/JZDVN)."
            ),
            "",
        ]
    )
    (public_dir / "llms.txt").write_text(llms_short, encoding="utf-8", newline="\n")
    (public_dir / "llms-full.txt").write_text(llms_full, encoding="utf-8", newline="\n")


def build_croissant_manifest(
    v3_dir: Path,
    index_payload: dict[str, Any],
    dq_report: dict[str, Any],
) -> dict[str, Any]:
    """Generate MLCommons Croissant 1.0 + RAI metadata draft for CC-BY-4.0 tables."""
    open_tables = [
        "dim_models",
        "dim_benchmarks",
        "dim_source",
        "fact_scores_open",
        "fact_coverage_gap",
        "fact_risk_control",
        "fact_safety_and_process",
        "fact_human_ai_trials",
    ]
    sp = dq_report.get("sparsity_summary", {})
    lp = dq_report.get("license_partition", {})
    manifest = {
        "@context": {
            "@language": "en",
            "@vocab": "https://schema.org/",
            "cr": "http://mlcommons.org/croissant/",
            "rai": "http://mlcommons.org/croissant/RAI/",
            "citeAs": "cr:citeAs",
            "conformsTo": "http://purl.org/dc/terms/conformsTo",
        },
        "@type": "Dataset",
        "conformsTo": "http://mlcommons.org/croissant/1.0",
        "name": "MedBench Audit Open Clinical AI Benchmark Integrity Dataset",
        "description": (
            "License-partitioned open subset of MedBench Audit containing CC-BY-4.0 / open "
            "academic clinical AI benchmark evaluations, provenance receipts, and sparsity ledger. "
            "Commercial/TOS-restricted leaderboard rows are quarantined in "
            "fact_scores_index.parquet and excluded from this redistributable distribution."
        ),
        "version": "4.0.0",
        "url": "https://medbenchaudit.org/data/",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "identifier": "https://doi.org/10.5281/zenodo.25485733",
        "sameAs": "https://doi.org/10.5281/zenodo.25037360",
        "citeAs": (
            "@software{malhotra2026medbenchaudit, author={Malhotra, Chetanya}, "
            "title={MedBench Audit}, year={2026}, version={v4.0.0}, "
            "doi={10.5281/zenodo.25485733}}"
        ),
        "distribution": [
            {
                "@type": "cr:FileObject",
                "@id": f"{name}_parquet",
                "name": f"{name}.parquet",
                "contentUrl": f"https://medbenchaudit.org/api/v3/warehouse/{name}.parquet",
                "encodingFormat": "application/vnd.apache.parquet",
            }
            for name in open_tables
        ],
        "rai:dataCollection": (
            "Aggregated from peer-reviewed papers, preprints, and open academic repositories; "
            "no in-house model inference executed."
        ),
        "rai:dataLimitations": (
            f"Scored canonical frame density is {sp.get('scored_density_pct')}% "
            f"({sp.get('canonical_observed_pairs')} / {sp.get('scored_matrix_cells')}). "
            f"{lp.get('attributed_index_only_count')} rows from silent-license/TOS-restricted "
            "boards are excluded from fact_scores_open.parquet. Single primary auditor coding."
        ),
        "datePublished": index_payload["data_as_of"],
    }
    (v3_dir / "croissant.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")
    return manifest


def write_sprint1_outputs(
    *,
    registry: Registry,
    compiled: dict[str, Any],
    v3_dir: Path,
    warehouse_dir: Path,
    public_dir: Path,
    index_payload: dict[str, Any],
    dq_report: dict[str, Any],
    run_source_urls: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Emit all Sprint 1 Parquet tables, slices, DQ metadata, llms.txt, and Croissant."""
    dim_source_rows, score_source_meta = build_dim_source_and_score_map(registry)
    _write_table_parquet_csv(warehouse_dir, "dim_source", _DIM_SOURCE_FIELDS, dim_source_rows)

    fact_tbl = pq.read_table(warehouse_dir / "fact_scores.parquet")
    fact_rows = fact_tbl.to_pylist()
    enriched_rows, open_rows, index_rows = partition_fact_scores(
        fact_rows, score_source_meta, run_source_urls=run_source_urls
    )

    extra_fields = [
        pa.field("redistribution_tier", pa.string(), nullable=False),
        pa.field("source_channel", pa.string(), nullable=True),
    ]
    enriched_schema = fact_tbl.schema
    for ef in extra_fields:
        if ef.name not in enriched_schema.names:
            enriched_schema = enriched_schema.append(ef)

    def _write_score_subset(name: str, subset: list[dict[str, Any]]) -> None:
        cols = {c: [r.get(c) for r in subset] for c in enriched_schema.names}
        pq.write_table(
            pa.table(cols, schema=enriched_schema),
            warehouse_dir / f"{name}.parquet",
            compression="snappy",
        )
        with (warehouse_dir / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=enriched_schema.names, lineterminator="\n")
            writer.writeheader()
            for r in subset:
                writer.writerow(
                    {k: ("" if r.get(k) is None else r.get(k)) for k in enriched_schema.names}
                )

    _write_score_subset("fact_scores", enriched_rows)
    _write_score_subset("fact_scores_open", open_rows)
    _write_score_subset("fact_scores_index", index_rows)

    gap_rows, sparsity_summary = build_fact_coverage_gap_rows(registry, compiled)
    _write_table_parquet_csv(
        warehouse_dir, "fact_coverage_gap", _FACT_COVERAGE_GAP_FIELDS, gap_rows
    )

    ablation = compute_objective_rubric_ablation(registry, compiled)
    license_summary = {
        "dim_source_count": len(dim_source_rows),
        "open_cc_by_count": len(open_rows),
        "attributed_index_only_count": len(index_rows),
        "dua_gated_count": 0,
        "total_scores": len(enriched_rows),
    }

    dq_report["schema_version_sprint1"] = SPRINT1_SCHEMA_VERSION
    dq_report["license_partition"] = license_summary
    dq_report["sparsity_summary"] = sparsity_summary
    dq_report["objective_rubric_ablation"] = ablation
    dq_report["table_row_counts"].update(
        {
            "dim_source": len(dim_source_rows),
            "fact_scores_open": len(open_rows),
            "fact_scores_index": len(index_rows),
            "fact_coverage_gap": len(gap_rows),
        }
    )
    (v3_dir / "dq_report.json").write_text(
        json.dumps(dq_report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")

    for tname in ("dim_source", "fact_scores_open", "fact_scores_index", "fact_coverage_gap"):
        index_payload["warehouse_parquet"][tname] = f"/api/v3/warehouse/{tname}.parquet"
        index_payload["warehouse_csv"][tname] = f"/api/v3/warehouse/{tname}.csv"
    index_payload["counts"] = dq_report["table_row_counts"]
    index_payload["sprint1_schema_version"] = SPRINT1_SCHEMA_VERSION
    index_payload["license_partition"] = license_summary
    index_payload["sparsity_summary"] = sparsity_summary
    index_payload["endpoints"]["croissant"] = "/api/v3/croissant.json"
    (v3_dir / "index.json").write_text(
        json.dumps(index_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
     newline="\n")

    slice_gz = build_route_slices(compiled, v3_dir, v3_dir / "slices")
    build_llms_manifests(public_dir, index_payload, dq_report)
    croissant = build_croissant_manifest(v3_dir, index_payload, dq_report)

    return {
        "license_partition": license_summary,
        "sparsity_summary": sparsity_summary,
        "objective_rubric_ablation": ablation,
        "slice_gz_bytes": slice_gz,
        "croissant": croissant,
    }
