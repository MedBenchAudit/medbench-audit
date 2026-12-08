"""Shared validation, hashing, and atomic score upsert helpers for provenance importers."""

from __future__ import annotations

import datetime
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from engine.schemas import RegistryError, load_registry
from engine.schemas_v2 import ScoreFileV2, ScoreRecordV2


class IngestError(Exception):
    """Raised when an external evaluation artifact fails schema, digest, or slug validation."""


def sha256_file(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha256(payload: Any) -> str:
    """Compute canonical sorted-key compact JSON SHA-256 digest."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def load_json_object(path: Path) -> dict[str, Any]:
    """Load a JSON file and require a top-level mapping."""
    if not path.exists():
        raise IngestError(f"Input file does not exist: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IngestError(f"Invalid JSON in '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise IngestError(f"Expected top-level JSON object in '{path}'")
    return data


def parse_finite_score(
    value: Any,
    *,
    field: str = "score",
    scale_unit_interval: bool = False,
) -> float:
    """Validate finite numeric score within [0, 100] (optionally scaling [0, 1] -> [0, 100])."""
    if isinstance(value, bool) or value is None:
        raise IngestError(f"Missing or invalid numeric '{field}': {value!r}")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise IngestError(f"Invalid numeric '{field}': {value!r}") from exc
    if not math.isfinite(num):
        raise IngestError(f"Non-finite '{field}': {value!r}")
    if scale_unit_interval and 0.0 <= num <= 1.0:
        num = round(num * 100.0, 4)
    if num < 0.0 or num > 100.0:
        raise IngestError(f"Score '{field}'={num} out of bounds [0, 100]")
    return round(num, 4)


def parse_iso_date(value: Any, *, field: str = "evaluated_at") -> datetime.date:
    """Parse YYYY-MM-DD or ISO-8601 timestamp into datetime.date."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if not isinstance(value, str) or not value.strip():
        raise IngestError(f"Missing evaluation date '{field}'")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        if len(raw) == 10:
            return datetime.date.fromisoformat(raw)
        return datetime.datetime.fromisoformat(raw).date()
    except ValueError as exc:
        raise IngestError(f"Invalid ISO date for '{field}': {value!r}") from exc


def resolve_nonempty_str(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IngestError(f"Missing required string field '{field}'")
    return value.strip()


def _extract_leading_comments(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            lines.append(line)
        else:
            break
    return ("\n".join(lines) + "\n") if lines else ""


def upsert_v2_score(
    registry_dir: Path,
    model_id: str,
    record: ScoreRecordV2,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate target slugs against registry and atomically upsert a ScoreRecordV2."""
    try:
        reg = load_registry(registry_dir)
    except RegistryError as exc:
        raise IngestError(f"Registry invalid before ingest: {exc}") from exc

    if model_id not in reg.models:
        raise IngestError(f"Unknown model_id '{model_id}' in {registry_dir / 'models'}")
    if record.benchmark_slug not in reg.benchmarks:
        raise IngestError(
            f"Unknown benchmark_slug '{record.benchmark_slug}' in {registry_dir / 'benchmarks'}"
        )

    scores_dir = registry_dir / "scores"
    target = scores_dir / f"{model_id}.yaml"
    header = f"# MedBench Audit — Verified evaluation score records for {model_id}\n"
    existing_records: list[dict[str, Any]] = []

    if target.exists():
        raw_text = target.read_text(encoding="utf-8")
        extracted = _extract_leading_comments(raw_text)
        if extracted:
            header = extracted
        loaded = yaml.safe_load(raw_text) or {}
        if not isinstance(loaded, dict) or loaded.get("model_id") != model_id:
            raise IngestError(f"Corrupt or mismatched model_id in {target}")
        if loaded.get("schema_version") != 2:
            raise IngestError(f"Target score file {target} is not schema_version: 2")
        existing_records = list(loaded.get("records") or [])

    new_dict = record.model_dump(mode="json")
    dedup_key = (record.benchmark_slug, record.harness, record.date)
    replaced = False
    merged_records: list[dict[str, Any]] = []
    for item in existing_records:
        item_key = (
            str(item.get("benchmark_slug")),
            str(item.get("harness")),
            str(item.get("evaluated_at")),
        )
        if item_key == dedup_key:
            merged_records.append(new_dict)
            replaced = True
        else:
            merged_records.append(item)
    if not replaced:
        merged_records.append(new_dict)

    payload = {
        "schema_version": 2,
        "model_id": model_id,
        "records": merged_records,
    }
    try:
        ScoreFileV2.model_validate(payload)
    except ValidationError as exc:
        raise IngestError(f"Ingested score file failed schema_version 2 validation: {exc}") from exc

    if not dry_run:
        scores_dir.mkdir(parents=True, exist_ok=True)
        dumped = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True, width=100)
        tmp_path = target.with_suffix(".yaml.tmp")
        tmp_path.write_text(header + dumped, encoding="utf-8", newline="\n")
        tmp_path.replace(target)
        try:
            load_registry(registry_dir)
        except RegistryError as exc:
            raise IngestError(f"Post-write registry validation failed: {exc}") from exc

    return {
        "dry_run": dry_run,
        "model_id": model_id,
        "benchmark_slug": record.benchmark_slug,
        "provenance_sha256": record.provenance_sha256,
        "target_path": str(target),
        "record": new_dict,
    }
