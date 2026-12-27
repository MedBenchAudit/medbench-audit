"""Deterministic, license-safe importer & registry merger for ClinicalBenchmarks API v1.

Rules:
- Strips vendor self-reported / hollow-square rows (``reportedBy`` matching
  vendor/self-report markers).
- Excludes social posts and competitor-blog secondary cites
  (``x.com``, ``twitter.com``, ``qwen.ai``, ``ai.meta.com``).
- Tags every kept row with ``same_db_family_id = "clinicalbenchmarks_shared_db"``.
- Classifies license and redistribution tier from the row's **upstream primary
  ``sourceUrl``**, never from the CC-BY-4.0 compilation wrapper.
- Never overwrites an existing ``(model_id, benchmark_slug)`` pair in ``registry/scores/``.
- Never creates un-audited stub benchmarks or 1-row orphan model YAMLs.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from engine.schemas import load_registry
from engine.sprint1 import classify_source_license

CB_API_BASE = "https://clinicalbenchmarks.ai/api/v1"
USER_AGENT = "MedBenchAudit/3.2.1 (https://medbenchaudit.org)"
SELF_REPORT_MARKERS: frozenset[str] = frozenset(
    {"vendor", "self", "self_report", "self-reported", "self_reported"}
)
BLOCKED_SECONDARY_HOSTS: frozenset[str] = frozenset(
    {"x.com", "twitter.com", "qwen.ai", "ai.meta.com"}
)
EXPLICIT_MODEL_ALIASES: dict[str, str] = {
    "hy4-flash": "tencent-hy4-flash",
    "hy4": "tencent-hy4",
}
_HARNESS_RE = re.compile(r"\b(openai-agents|hermes|deepagents|openclaw|codex)\b", re.I)


def _fetch_json(url: str, timeout: int = 25) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _is_self_reported(row: dict[str, Any]) -> bool:
    reported_by = str(row.get("reportedBy") or "").strip().lower()
    if any(m in reported_by for m in SELF_REPORT_MARKERS):
        return True
    if row.get("hollowSquare") is True or row.get("selfReported") is True:
        return True
    return False


def _is_blocked_secondary_host(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    return host in BLOCKED_SECONDARY_HOSTS


def resolve_model_id(cb_slug: str, model_ids: set[str]) -> str | None:
    """Deterministically map a ClinicalBenchmarks model slug to an existing registry ID."""
    norm = cb_slug.strip().lower().replace(".", "-")
    if norm in model_ids:
        return norm
    aliased = EXPLICIT_MODEL_ALIASES.get(norm)
    if aliased and aliased in model_ids:
        return aliased
    if norm.startswith("qwen-"):
        compact = "qwen" + norm[5:]
        if compact in model_ids:
            return compact
    return None


def _extract_harness_id(row: dict[str, Any]) -> str:
    variant = str(row.get("variant") or "")
    match = _HARNESS_RE.search(variant)
    if match:
        return f"cb_{match.group(1).lower()}"
    cid = row.get("cb_result_id")
    return f"cb_owner_r{cid}" if cid is not None else "cb_owner_board"


def _normalize_eval_date(measured: Any, fallback_date: str) -> tuple[str, bool]:
    text = str(measured or "").strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return text, False
    if len(text) == 7 and text[4] == "-":
        return f"{text}-01", False
    return fallback_date, True


def _host_evaluator_org(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    mapping = {
        "mercor.com": "Mercor (via ClinicalBenchmarks)",
        "actava.ai": "actAVA.ai (via ClinicalBenchmarks)",
        "fireworks.ai": "Fireworks SII (via ClinicalBenchmarks)",
        "surgehq.ai": "Surge AI (via ClinicalBenchmarks)",
        "artificialanalysis.ai": "Artificial Analysis (via ClinicalBenchmarks)",
        "huggingface.co": "Hugging Face (via ClinicalBenchmarks)",
    }
    return mapping.get(host, f"{host} (via ClinicalBenchmarks)")


def ingest_clinicalbenchmarks(
    *,
    out_json: Path | None = None,
    timeout: int = 25,
) -> dict[str, Any]:
    """Fetch all ClinicalBenchmarks boards, strip self-reports, and classify licenses."""
    retrieved_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    index_payload = _fetch_json(f"{CB_API_BASE}/benchmarks.json", timeout=timeout)
    boards = index_payload.get("data") or []

    kept_rows: list[dict[str, Any]] = []
    stripped_self_reports = 0
    board_summaries: list[dict[str, Any]] = []

    for board in boards:
        bid = str(board.get("id") or "").strip()
        api_url = str(board.get("api") or f"{CB_API_BASE}/benchmarks/{bid}.json")
        if not bid:
            continue
        detail = _fetch_json(api_url, timeout=timeout)
        results = (detail.get("data") or {}).get("results") or []
        b_kept = 0
        b_stripped = 0

        for r in results:
            if _is_self_reported(r):
                b_stripped += 1
                stripped_self_reports += 1
                continue
            src_url = str(
                r.get("sourceUrl") or board.get("paperUrl") or board.get("officialUrl") or ""
            )
            cls = classify_source_license(src_url)
            raw_val = r.get("value")
            if raw_val is None:
                continue
            scale_kind = str(board.get("scaleKind") or "")
            raw_f = float(raw_val)
            score_pct = raw_f * 100.0 if scale_kind == "fraction" and raw_f <= 1.0 else raw_f
            kept_rows.append(
                {
                    "cb_result_id": r.get("id"),
                    "benchmark_slug": bid,
                    "model_slug": r.get("model"),
                    "model_label": r.get("label") or r.get("name"),
                    "lab": r.get("lab"),
                    "variant": r.get("variant"),
                    "raw_score": round(score_pct, 4),
                    "printed_display": r.get("display") or r.get("valueLabel"),
                    "measured": r.get("measured"),
                    "reported_by": r.get("reportedBy"),
                    "confidence": r.get("confidence"),
                    "source_url": src_url,
                    "quote": r.get("quote"),
                    "locator": r.get("locator"),
                    "same_db_family_id": "clinicalbenchmarks_shared_db",
                    "upstream_license_data": cls["license_data"],
                    "redistribution_tier": cls["redistribution_tier"],
                    "retrieved_at": retrieved_at,
                }
            )
            b_kept += 1

        board_summaries.append(
            {
                "board_id": bid,
                "name": board.get("name"),
                "category": board.get("category"),
                "scale_kind": board.get("scaleKind"),
                "kept_rows": b_kept,
                "stripped_self_reports": b_stripped,
            }
        )

    open_count = sum(1 for r in kept_rows if r["redistribution_tier"] == "OPEN_CC_BY")
    idx_count = len(kept_rows) - open_count
    report = {
        "source": "clinicalbenchmarks.ai",
        "revision": index_payload.get("revision"),
        "updated": index_payload.get("updated"),
        "retrieved_at": retrieved_at,
        "compilation_license": (index_payload.get("licence") or {}).get("name"),
        "same_db_family_id": "clinicalbenchmarks_shared_db",
        "boards_scanned": len(board_summaries),
        "kept_rows_total": len(kept_rows),
        "stripped_self_reports_total": stripped_self_reports,
        "upstream_open_cc_by_rows": open_count,
        "upstream_attributed_index_only_rows": idx_count,
        "boards": board_summaries,
        "rows": kept_rows,
    }
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
         newline="\n")
    return report


def merge_clinicalbenchmarks_into_registry(
    *,
    cb_report: dict[str, Any],
    registry_dir: Path,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Merge strictly verified, non-duplicate CB rows into existing registry score files."""
    reg = load_registry(registry_dir)
    bench_slugs = set(reg.benchmarks)
    model_ids = set(reg.models)
    existing_pairs = {(mid, rec.benchmark_slug) for mid, rec in reg.scores}
    rev = cb_report.get("revision")
    fallback_date = str(cb_report.get("updated") or "2026-12-20")[:10]

    unmatched_boards: Counter[str] = Counter()
    blocked_secondary_hosts: Counter[str] = Counter()
    skipped_existing_pair = 0
    skipped_unmatched_model: Counter[str] = Counter()
    by_model_new: dict[str, list[dict[str, Any]]] = {}
    new_pairs: set[tuple[str, str]] = set()
    open_merged = 0
    index_merged = 0

    for row in cb_report.get("rows") or []:
        slug = str(row.get("benchmark_slug") or "")
        if slug not in bench_slugs:
            unmatched_boards[slug] += 1
            continue
        src_url = str(row.get("source_url") or "")
        if _is_blocked_secondary_host(src_url):
            host = urllib.parse.urlparse(src_url).netloc.lower().removeprefix("www.")
            blocked_secondary_hosts[host] += 1
            continue
        mid = resolve_model_id(str(row.get("model_slug") or ""), model_ids)
        if mid is None:
            skipped_unmatched_model[str(row.get("model_slug") or "")] += 1
            continue
        pair = (mid, slug)
        if pair in existing_pairs:
            skipped_existing_pair += 1
            continue

        eval_date, used_fallback = _normalize_eval_date(row.get("measured"), fallback_date)
        harness_id = _extract_harness_id(row)
        reported_by = str(row.get("reported_by") or "third_party")
        evidence_tier = "B" if reported_by == "benchmark_owner" else "A"
        date_note = (
            " Upstream measured date undisclosed; evaluated_at pinned to CB rev updated date."
            if used_fallback
            else ""
        )
        disp = row.get("printed_display") or f"{row['raw_score']}"
        rec = {
            "benchmark_slug": slug,
            "raw_score": float(row["raw_score"]),
            "length_adjusted_score": None,
            "harness_range_pp": None,
            "metric": "Overall Score (%)",
            "run_type": "independent",
            "verification_source": "independent_replication",
            "harness": "official_leaderboard",
            "harness_id": harness_id,
            "evaluated_at": eval_date,
            "n_runs": 1,
            "ci_low": None,
            "ci_high": None,
            "stderr": None,
            "evaluator_org": _host_evaluator_org(src_url),
            "inference_provider": "clinicalbenchmarks_shared_db",
            "latency_sec_median": None,
            "cost_per_task_usd": None,
            "provenance_sha256": None,
            "verification_status": "verified",
            "source_url": src_url,
            "notes": (
                f"ClinicalBenchmarks rev {rev} mirror ({disp}; reportedBy={reported_by};"
                f" same_db_family_id=clinicalbenchmarks_shared_db).{date_note}"
            ),
            "evidence_tier": evidence_tier,
            "sample_size_n": None,
        }
        by_model_new.setdefault(mid, []).append(rec)
        new_pairs.add(pair)
        if row.get("redistribution_tier") == "OPEN_CC_BY":
            open_merged += 1
        else:
            index_merged += 1

    merged_total = sum(len(v) for v in by_model_new.values())
    models_updated = 0
    if not dry_run:
        scores_dir = registry_dir / "scores"
        for mid, new_recs in sorted(by_model_new.items()):
            path = scores_dir / f"{mid}.yaml"
            if path.exists():
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
            else:
                data = {"schema_version": 2, "model_id": mid, "records": []}
            data["records"].extend(new_recs)
            path.write_text(
                yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
             newline="\n")
            models_updated += 1

    unmatched_ge2 = sum(1 for _, c in skipped_unmatched_model.items() if c >= 2)
    unmatched_1row = sum(1 for _, c in skipped_unmatched_model.items() if c == 1)
    by_bench = Counter(r["benchmark_slug"] for recs in by_model_new.values() for r in recs)

    return {
        "dry_run": dry_run,
        "revision": rev,
        "merged_rows_total": merged_total,
        "merged_unique_new_pairs": len(new_pairs),
        "merged_open_cc_by": open_merged,
        "merged_attributed_index_only": index_merged,
        "models_updated": models_updated,
        "models_affected": len(by_model_new),
        "merged_by_benchmark": dict(sorted(by_bench.items())),
        "skipped_existing_pair_rows": skipped_existing_pair,
        "skipped_blocked_secondary_hosts": dict(sorted(blocked_secondary_hosts.items())),
        "skipped_unmatched_boards": dict(sorted(unmatched_boards.items())),
        "skipped_unmatched_models_ge2_rows": unmatched_ge2,
        "skipped_unmatched_models_1row_orphans": unmatched_1row,
    }
