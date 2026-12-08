"""Importer for evaluation-studio Portable Eval Receipt JSON artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError

from engine.ingest.common import (
    IngestError,
    canonical_sha256,
    load_json_object,
    parse_finite_score,
    parse_iso_date,
    resolve_nonempty_str,
    sha256_file,
    upsert_v2_score,
)
from engine.schemas_v2 import ScoreRecordV2


def _verify_receipt_digest(data: dict[str, Any]) -> None:
    if "payload_sha256" in data and data["payload_sha256"] is not None:
        if "payload" not in data:
            raise IngestError("Receipt declares payload_sha256 but lacks 'payload' object")
        expected = str(data["payload_sha256"]).lower()
        actual = canonical_sha256(data["payload"])
        if actual != expected:
            raise IngestError(
                f"Tampered receipt payload digest mismatch: expected {expected}, computed {actual}"
            )
    if "receipt_sha256" in data and data["receipt_sha256"] is not None:
        expected = str(data["receipt_sha256"]).lower()
        body = {k: v for k, v in data.items() if k != "receipt_sha256"}
        actual = canonical_sha256(body)
        if actual != expected:
            raise IngestError(
                f"Tampered receipt_sha256 mismatch: expected {expected}, computed {actual}"
            )


def ingest_receipt_file(
    file_path: Path,
    *,
    registry_dir: Path,
    benchmark_slug: str | None = None,
    model_id: str | None = None,
    source_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Verify and ingest an evaluation-studio Portable Eval Receipt into registry/scores."""
    data = load_json_object(file_path)
    _verify_receipt_digest(data)
    body = data["payload"] if isinstance(data.get("payload"), dict) else data

    resolved_bench = benchmark_slug or resolve_nonempty_str(
        body.get("benchmark_slug") or body.get("benchmark"),
        field="benchmark_slug",
    )
    resolved_model = model_id or resolve_nonempty_str(
        body.get("model_id") or body.get("model"),
        field="model_id",
    )
    raw_score = parse_finite_score(
        body.get("raw_score") if body.get("raw_score") is not None else body.get("score"),
        field="raw_score",
    )
    la_raw = body.get("length_adjusted_score")
    length_adjusted = (
        parse_finite_score(la_raw, field="length_adjusted_score") if la_raw is not None else None
    )
    metric = resolve_nonempty_str(body.get("metric") or "Score (%)", field="metric")
    evaluated_at = parse_iso_date(
        body.get("evaluated_at") or body.get("date") or body.get("created_at")
    )
    resolved_url = source_url or resolve_nonempty_str(
        body.get("source_url") or data.get("source_url"),
        field="source_url",
    )
    ci_low = (
        parse_finite_score(body["ci_low"], field="ci_low")
        if body.get("ci_low") is not None
        else None
    )
    ci_high = (
        parse_finite_score(body["ci_high"], field="ci_high")
        if body.get("ci_high") is not None
        else None
    )
    stderr_val = float(body["stderr"]) if body.get("stderr") is not None else None
    n_runs = int(body.get("n_runs") or 1)
    harness = str(body.get("harness") or "other")
    notes = body.get("notes") or f"Ingested from Portable Eval Receipt ({file_path.name})."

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
        raise IngestError(f"Receipt validation failed: {exc}") from exc

    return upsert_v2_score(registry_dir, resolved_model, record, dry_run=dry_run)
