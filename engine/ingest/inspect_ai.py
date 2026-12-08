"""Importer for UK AISI Inspect AI JSON evaluation logs."""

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


def _extract_inspect_metrics(data: dict[str, Any]) -> tuple[float, float | None, str]:
    results = data.get("results")
    if not isinstance(results, dict) or not results.get("scores"):
        raise IngestError("Inspect AI log missing results.scores")
    scores_list = results["scores"]
    if not isinstance(scores_list, list) or not scores_list:
        raise IngestError("Inspect AI log has empty results.scores")

    primary = scores_list[0]
    metrics = primary.get("metrics") if isinstance(primary, dict) else None
    if not isinstance(metrics, dict) or not metrics:
        raise IngestError("Inspect AI log missing results.scores[0].metrics")

    chosen_key = None
    for candidate in ("accuracy", "mean", "score"):
        if candidate in metrics:
            chosen_key = candidate
            break
    if chosen_key is None:
        chosen_key = next(iter(metrics.keys()))

    metric_entry = metrics[chosen_key]
    raw_val = metric_entry.get("value") if isinstance(metric_entry, dict) else metric_entry
    was_unit = (
        isinstance(raw_val, (int, float))
        and not isinstance(raw_val, bool)
        and 0.0 <= float(raw_val) <= 1.0
    )
    score_pct = parse_finite_score(raw_val, field=chosen_key, scale_unit_interval=True)

    stderr_val: float | None = None
    stderr_entry = metrics.get("stderr")
    if isinstance(stderr_entry, dict) and stderr_entry.get("value") is not None:
        raw_se = float(stderr_entry["value"])
        stderr_val = round(raw_se * 100.0 if was_unit else raw_se, 4)
    elif isinstance(stderr_entry, (int, float)) and not isinstance(stderr_entry, bool):
        stderr_val = round(float(stderr_entry) * 100.0 if was_unit else float(stderr_entry), 4)

    metric_label = "Accuracy (%)" if chosen_key == "accuracy" else f"{chosen_key.title()} (%)"
    return score_pct, stderr_val, metric_label


def ingest_inspect_file(
    file_path: Path,
    *,
    registry_dir: Path,
    benchmark_slug: str | None = None,
    model_id: str | None = None,
    source_url: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Verify and ingest an Inspect AI JSON evaluation log into registry/scores."""
    data = load_json_object(file_path)
    status = data.get("status")
    if status != "success":
        raise IngestError(f"Inspect AI run did not succeed (status={status!r}); refusing ingest")

    eval_meta = data.get("eval") if isinstance(data.get("eval"), dict) else {}
    stats_meta = data.get("stats") if isinstance(data.get("stats"), dict) else {}

    task_raw = eval_meta.get("task")
    model_raw = eval_meta.get("model")
    resolved_bench = benchmark_slug or resolve_nonempty_str(
        str(task_raw).split("/")[-1] if task_raw else None,
        field="benchmark_slug",
    )
    resolved_model = model_id or resolve_nonempty_str(
        str(model_raw).split("/")[-1] if model_raw else None,
        field="model_id",
    )
    raw_score, stderr_val, metric_label = _extract_inspect_metrics(data)
    evaluated_at = parse_iso_date(stats_meta.get("completed_at") or eval_meta.get("created"))
    resolved_url = source_url or resolve_nonempty_str(
        eval_meta.get("source_url") or data.get("source_url") or "https://inspect.aisi.org.uk/",
        field="source_url",
    )
    n_runs = int(eval_meta.get("epochs") or 1)
    notes = (
        f"Ingested from Inspect AI evaluation log ({file_path.name}; "
        f"task={task_raw or resolved_bench})."
    )

    file_sha = sha256_file(file_path)
    try:
        record = ScoreRecordV2(
            benchmark_slug=resolved_bench,
            raw_score=raw_score,
            length_adjusted_score=None,
            harness_range_pp=None,
            metric=metric_label,
            run_type="independent",
            verification_source="independent_replication",
            harness="inspect_ai",
            evaluated_at=evaluated_at,
            n_runs=n_runs,
            ci_low=None,
            ci_high=None,
            stderr=stderr_val,
            provenance_sha256=file_sha,
            verification_status="verified",
            source_url=resolved_url,
            notes=notes,
        )
    except ValidationError as exc:
        raise IngestError(f"Inspect AI record validation failed: {exc}") from exc

    return upsert_v2_score(registry_dir, resolved_model, record, dry_run=dry_run)
