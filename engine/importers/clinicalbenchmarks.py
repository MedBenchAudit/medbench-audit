"""Deterministic, license-safe importer for ClinicalBenchmarks API v1.

Rules:
- Strips vendor self-reported / hollow-square rows (``reportedBy`` matching
  vendor/self-report markers).
- Tags every kept row with ``same_db_family_id = "clinicalbenchmarks_shared_db"``.
- Classifies license and redistribution tier from the row's **upstream primary
  ``sourceUrl``**, never from the CC-BY-4.0 compilation wrapper.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from engine.sprint1 import classify_source_license

CB_API_BASE = "https://clinicalbenchmarks.ai/api/v1"
USER_AGENT = "MedBenchAudit/3.2 (https://medbenchaudit.org)"
SELF_REPORT_MARKERS: frozenset[str] = frozenset(
    {"vendor", "self", "self_report", "self-reported", "self_reported"}
)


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
        )
    return report
