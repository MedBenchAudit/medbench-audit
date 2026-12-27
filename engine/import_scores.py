"""Human-verified CSV-to-YAML score importer for MedBench Audit."""

from __future__ import annotations

import csv
import io
import math
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, ValidationError, field_validator, model_validator

from engine.schemas import (
    _SLUG_RE,
    _URL_RE,
    Benchmark,
    Model,
    RunType,
    ScoreFile,
    ScoreHarness,
    ScoreRecord,
    StrictModel,
    _validate_date_str,
    load_registry,
)

CSV_COLUMNS: tuple[str, ...] = (
    "model_id",
    "benchmark_slug",
    "score",
    "ci_low",
    "ci_high",
    "harness",
    "run_type",
    "eval_date",
    "source_url",
    "notes",
)

_HARNESS_ALIASES: dict[str, ScoreHarness] = {
    "stanford helm": "helm",
    "medbench v4 official portal": "official_leaderboard",
    "openai simple-evals": "vendor_reported",
    "openai simple-evals (medeqbench)": "other",
    "google medgemma eval": "vendor_reported",
    "medagentsbench": "other",
    "artificial analysis": "official_leaderboard",
    "fireworks sii": "other",
    "steel / stanford hai": "official_leaderboard",
    "surge ai": "official_leaderboard",
}


class ScoreImportError(Exception):
    """Raised when CSV header, row schema, or registry cross-references fail."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("\n".join(errors))


def _check_finite(val: float | None, name: str) -> float | None:
    if val is not None and (math.isnan(val) or math.isinf(val)):
        raise ValueError(f"{name} must be a finite number")
    return val


class CsvScoreRow(StrictModel):
    model_id: str
    benchmark_slug: str
    score: float = Field(ge=0.0, le=100.0)
    ci_low: float | None = Field(default=None, ge=0.0, le=100.0)
    ci_high: float | None = Field(default=None, ge=0.0, le=100.0)
    harness: ScoreHarness
    run_type: RunType
    eval_date: str
    source_url: str
    notes: str | None = None

    @field_validator("harness", mode="before")
    @classmethod
    def _normalize_harness_alias(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            return _HARNESS_ALIASES.get(stripped.lower(), stripped)
        return v

    @field_validator("model_id", "benchmark_slug")
    @classmethod
    def _check_slugs(cls, v: str) -> str:
        if not _SLUG_RE.match(v):
            raise ValueError(f"Invalid identifier '{v}'; expected ^[a-z0-9-]+$")
        return v

    @field_validator("score", "ci_low", "ci_high")
    @classmethod
    def _check_numbers(cls, v: float | None) -> float | None:
        return _check_finite(v, "numeric score/CI field")

    @field_validator("eval_date")
    @classmethod
    def _check_eval_date(cls, v: str) -> str:
        return _validate_date_str(v)

    @field_validator("source_url")
    @classmethod
    def _check_strict_http_url(cls, v: str) -> str:
        if not v or v == "TODO_VERIFY" or not _URL_RE.match(v):
            raise ValueError(
                f"Invalid source_url '{v}'; verified score imports require a valid http(s):// URL"
            )
        return v

    @model_validator(mode="after")
    def _check_ci_bounds(self) -> CsvScoreRow:
        if self.ci_low is not None and self.ci_high is not None and self.ci_low > self.ci_high:
            raise ValueError("ci_low must be <= ci_high")
        if self.ci_low is not None and self.ci_low > self.score:
            raise ValueError("ci_low must be <= score")
        if self.ci_high is not None and self.score > self.ci_high:
            raise ValueError("score must be <= ci_high")
        return self


def _parse_csv_rows(csv_path: Path) -> list[tuple[int, dict[str, Any]]]:
    if not csv_path.exists():
        raise ScoreImportError([f"CSV file not found: {csv_path}"])

    raw_text = csv_path.read_text(encoding="utf-8-sig")
    non_comment_lines: list[tuple[int, str]] = []
    for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        non_comment_lines.append((line_no, raw_line))

    if not non_comment_lines:
        raise ScoreImportError([f"CSV file is empty or contains only comments: {csv_path}"])

    header_line_no, header_line = non_comment_lines[0]
    header_reader = csv.reader(io.StringIO(header_line))
    header_cols = [c.strip() for c in next(header_reader, [])]
    if tuple(header_cols) != CSV_COLUMNS:
        raise ScoreImportError(
            [
                f"line {header_line_no}: invalid CSV header {header_cols}; "
                f"expected exact columns {list(CSV_COLUMNS)}"
            ]
        )

    parsed: list[tuple[int, dict[str, Any]]] = []
    errors: list[str] = []
    for line_no, raw_line in non_comment_lines[1:]:
        row_reader = csv.reader(io.StringIO(raw_line))
        cells = next(row_reader, [])
        if len(cells) != len(CSV_COLUMNS):
            errors.append(
                f"line {line_no}: expected {len(CSV_COLUMNS)} columns, got {len(cells)}"
            )
            continue
        row_dict: dict[str, Any] = {}
        for col, cell in zip(CSV_COLUMNS, cells, strict=True):
            val = cell.strip()
            if col in ("ci_low", "ci_high", "notes"):
                row_dict[col] = val if val != "" else None
            else:
                row_dict[col] = val
        parsed.append((line_no, row_dict))

    if errors:
        raise ScoreImportError(errors)
    return parsed


def _leading_comments(path: Path) -> str:
    if not path.exists():
        return ""
    comment_lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            comment_lines.append(line)
        else:
            break
    return ("\n".join(comment_lines) + "\n") if comment_lines else ""


def _derive_verified_sota(
    slug: str,
    scores: list[tuple[str, ScoreRecord]],
    models: dict[str, Model],
) -> tuple[float | None, list[dict[str, Any]], str]:
    """Derive latest_sota, monotonic chronological trajectory, and status from verified scores."""
    candidates = [
        (mid, rec)
        for mid, rec in scores
        if rec.benchmark_slug == slug
        and rec.verification_status == "verified"
        and rec.score is not None
        and rec.source_url != "TODO_VERIFY"
    ]
    if not candidates:
        return None, [], "needs_verification"

    candidates.sort(
        key=lambda item: (
            item[1].date,
            -float(item[1].score),  # type: ignore[arg-type]
            0 if item[1].run_type == "independent" else 1,
            item[0],
        )
    )

    best_by_date: list[tuple[str, ScoreRecord]] = []
    seen_dates: set[str] = set()
    for mid, rec in candidates:
        if rec.date not in seen_dates:
            seen_dates.add(rec.date)
            best_by_date.append((mid, rec))

    running_max: float | None = None
    trajectory: list[dict[str, Any]] = []
    for mid, rec in best_by_date:
        val = round(float(rec.score), 4)  # type: ignore[arg-type]
        if running_max is None or val > running_max:
            running_max = val
            model_name = models[mid].name if mid in models else mid
            trajectory.append(
                {
                    "date": rec.date,
                    "sota": running_max,
                    "model": model_name,
                    "verification_status": "verified",
                    "source_url": rec.source_url,
                }
            )
    return running_max, trajectory, "verified"


def _row_to_score_record(row: CsvScoreRow, metric: str) -> ScoreRecord:
    return ScoreRecord(
        benchmark_slug=row.benchmark_slug,
        score=round(float(row.score), 4),
        ci_low=round(float(row.ci_low), 4) if row.ci_low is not None else None,
        ci_high=round(float(row.ci_high), 4) if row.ci_high is not None else None,
        metric=metric,
        run_type=row.run_type,
        harness=row.harness,
        date=row.eval_date,
        n_runs=1,
        stderr=None,
        verification_status="verified",
        source_url=row.source_url,
        notes=row.notes,
    )


def import_scores_csv(
    registry_dir: Path,
    csv_path: Path,
    sync_sota: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate a human-verified scores CSV and upsert registry/scores/<model_id>.yaml."""
    reg = load_registry(registry_dir)
    raw_rows = _parse_csv_rows(csv_path)

    if not raw_rows:
        return {"imported": 0, "models_updated": 0, "sota_updated": 0, "dry_run": dry_run}

    validated_rows: list[CsvScoreRow] = []
    errors: list[str] = []
    seen_keys: dict[tuple[str, str, str, str], int] = {}

    for line_no, raw_dict in raw_rows:
        try:
            row = CsvScoreRow.model_validate(raw_dict)
        except ValidationError as exc:
            first_msg = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
            )
            errors.append(f"line {line_no}: {first_msg}")
            continue

        row_errors: list[str] = []
        if row.model_id not in reg.models:
            row_errors.append(f"line {line_no}: unknown model_id '{row.model_id}'")
        if row.benchmark_slug not in reg.benchmarks:
            row_errors.append(f"line {line_no}: unknown benchmark_slug '{row.benchmark_slug}'")

        dup_key = (row.model_id, row.benchmark_slug, row.run_type, row.harness)
        if dup_key in seen_keys:
            row_errors.append(
                f"line {line_no}: duplicate (model_id, benchmark_slug, run_type, harness) "
                f"{dup_key} already seen on line {seen_keys[dup_key]}"
            )
        else:
            seen_keys[dup_key] = line_no

        if row_errors:
            errors.extend(row_errors)
        else:
            validated_rows.append(row)

    if errors:
        raise ScoreImportError(errors)

    by_model: dict[str, list[CsvScoreRow]] = {}
    by_bench: dict[str, list[CsvScoreRow]] = {}
    for row in validated_rows:
        by_model.setdefault(row.model_id, []).append(row)
        by_bench.setdefault(row.benchmark_slug, []).append(row)

    if dry_run:
        sota_candidates = 0
        if sync_sota:
            merged: dict[tuple[str, str, str, str], tuple[str, ScoreRecord]] = {
                (mid, r.benchmark_slug, r.run_type, r.harness): (mid, r)
                for mid, r in reg.scores
            }
            for row in validated_rows:
                rec = _row_to_score_record(
                    row, reg.benchmarks[row.benchmark_slug].saturation.metric
                )
                merged[(row.model_id, rec.benchmark_slug, rec.run_type, rec.harness)] = (
                    row.model_id,
                    rec,
                )
            sim_scores = list(merged.values())
            for slug in sorted(by_bench.keys()):
                new_latest, new_traj, new_vs = _derive_verified_sota(
                    slug, sim_scores, reg.models
                )
                sat = reg.benchmarks[slug].saturation
                old_traj = [pt.model_dump(mode="json") for pt in sat.trajectory]
                if (
                    sat.latest_sota != new_latest
                    or old_traj != new_traj
                    or sat.verification_status != new_vs
                ):
                    sota_candidates += 1
        return {
            "imported": len(validated_rows),
            "models_updated": len(by_model),
            "sota_updated": sota_candidates,
            "dry_run": True,
        }

    scores_dir = registry_dir / "scores"
    scores_dir.mkdir(parents=True, exist_ok=True)

    for model_id in sorted(by_model.keys()):
        score_path = scores_dir / f"{model_id}.yaml"
        if score_path.exists():
            existing_sf = ScoreFile.model_validate(
                yaml.safe_load(score_path.read_text(encoding="utf-8"))
            )
            records_by_key: dict[tuple[str, str, str], ScoreRecord] = {
                (r.benchmark_slug, r.run_type, r.harness): r for r in existing_sf.records
            }
        else:
            records_by_key = {}

        for row in by_model[model_id]:
            rec = _row_to_score_record(
                row, reg.benchmarks[row.benchmark_slug].saturation.metric
            )
            records_by_key[(rec.benchmark_slug, rec.run_type, rec.harness)] = rec

        sorted_records = sorted(
            records_by_key.values(),
            key=lambda r: (r.benchmark_slug, r.run_type, r.harness, r.date),
        )
        updated_sf = ScoreFile.model_validate({"model_id": model_id, "records": sorted_records})
        header = f"# MedBench Audit — Verified evaluation score records for {model_id}\n"
        body = yaml.safe_dump(
            updated_sf.model_dump(mode="json"),
            sort_keys=False,
            allow_unicode=True,
            width=100,
        )
        score_path.write_text(header + body, encoding="utf-8", newline="\n")

    sota_updated = 0
    if sync_sota:
        post_scores_reg = load_registry(registry_dir)
        for slug in sorted(by_bench.keys()):
            new_latest, new_traj, new_vs = _derive_verified_sota(
                slug, post_scores_reg.scores, post_scores_reg.models
            )
            bench_path = registry_dir / "benchmarks" / f"{slug}.yaml"
            raw_bench = yaml.safe_load(bench_path.read_text(encoding="utf-8"))
            sat_raw = raw_bench["saturation"]
            changed = (
                sat_raw.get("latest_sota") != new_latest
                or sat_raw.get("trajectory") != new_traj
                or sat_raw.get("verification_status") != new_vs
            )
            if changed:
                sat_raw["latest_sota"] = new_latest
                sat_raw["trajectory"] = new_traj
                sat_raw["verification_status"] = new_vs
                Benchmark.model_validate(raw_bench)
                header = _leading_comments(bench_path)
                body = yaml.safe_dump(
                    raw_bench,
                    sort_keys=False,
                    allow_unicode=True,
                    width=100,
                )
                bench_path.write_text(header + body, encoding="utf-8", newline="\n")
                sota_updated += 1

    load_registry(registry_dir)

    return {
        "imported": len(validated_rows),
        "models_updated": len(by_model),
        "sota_updated": sota_updated,
        "dry_run": False,
    }
