"""Importer for medeval-lab structured JSON evaluation report artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError

from engine.ingest.common import (
    IngestError,
    load_json_object,
    parse_finite_score,
    parse_iso_date,
    resolve_nonempty_str,
    sha256_file,
    upsert_v2_score,
)
from engine.schemas_v2 import ScoreRecordV2


def ingest_medeval_file(
    file_path: Path,
    *,
    registry_dir: Path,
    benchmark_slug: str | None = None,
    model_id: str | None = None,
    source_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate and ingest a medeval-lab JSON report artifact into registry/scores."""
    data = load_json_object(file_path)
    resolved_bench = benchmark_slug or resolve_nonempty_str(
        data.get("benchmark_slug") or data.get("benchmark"),
        field="benchmark_slug",
    )
    resolved_model = model_id or resolve_nonempty_str(
        data.get("model_id") or data.get("model"),
        field="model_id",
    )
    raw_val = (
        data.get("raw_score")
        if data.get("raw_score") is not None
        else (data.get("score") if data.get("score") is not None else data.get("point_estimate"))
    )
    raw_score = parse_finite_score(raw_val, field="raw_score")
    la_val = data.get("length_adjusted_score")
    length_adjusted = (
        parse_finite_score(la_val, field="length_adjusted_score") if la_val is not None else None
    )
    metric = resolve_nonempty_str(
        data.get("primary_metric") or data.get("metric") or "Score (%)",
        field="metric",
    )
    evaluated_at = parse_iso_date(
        data.get("evaluated_at") or data.get("date") or data.get("timestamp")
    )
    resolved_url = source_url or resolve_nonempty_str(
        data.get("source_url") or data.get("report_url"),
        field="source_url",
    )

    ci_obj = data.get("ci")
    ci_low_raw = data.get("ci_low")
    ci_high_raw = data.get("ci_high")
    if isinstance(ci_obj, (list, tuple)) and len(ci_obj) == 2:
        if ci_low_raw is None:
            ci_low_raw = ci_obj[0]
        if ci_high_raw is None:
            ci_high_raw = ci_obj[1]
    ci_low = parse_finite_score(ci_low_raw, field="ci_low") if ci_low_raw is not None else None
    ci_high = parse_finite_score(ci_high_raw, field="ci_high") if ci_high_raw is not None else None
    stderr_val = float(data["stderr"]) if data.get("stderr") is not None else None
    n_runs = int(data.get("n_runs") or 1)
    harness = str(data.get("harness") or "other")
    notes = data.get("notes") or f"Ingested from medeval-lab JSON report ({file_path.name})."

    file_sha = sha256_file(file_path)
    try:
        record = ScoreRecordV2(
            benchmark_slug=resolved_bench,
            raw_score=raw_score,
            length_adjusted_score=length_adjusted,
            harness_range_pp=None,
            metric=metric,
            run_type="independent",
            verification_source="independent_replication",
            harness=harness,  # type: ignore[arg-type]
            evaluated_at=evaluated_at,
            n_runs=n_runs,
            ci_low=ci_low,
            ci_high=ci_high,
            stderr=stderr_val,
            provenance_sha256=file_sha,
            verification_status="verified",
            source_url=resolved_url,
            notes=str(notes),
        )
    except ValidationError as exc:
        raise IngestError(f"medeval-lab artifact validation failed: {exc}") from exc

    return upsert_v2_score(registry_dir, resolved_model, record, dry_run=dry_run)
