"""Idempotent v1 -> schema_version: 2 registry migration script for MedBench Audit."""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engine.schemas import _coerce_date  # noqa: E402
from engine.schemas_v2 import (  # noqa: E402
    BenchmarkV2,
    ConstructTaxonomy,
    EvidenceRecord,
    ModelV2,
    SaturationPoint,
    ScoreFileV2,
)

CONSTRUCT_MAP: dict[str, dict[str, Any]] = {
    "agentclinic": {
        "modality": "multi_turn_dialogue",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "sycophancy", "demographic_equity"],
    },
    "apex-1-gp": {
        "modality": "multi_turn_dialogue",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "over_treatment", "hallucination"],
    },
    "bedside-bench": {
        "modality": "multi_turn_dialogue",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["hallucination", "sycophancy", "demographic_equity", "omission"],
    },
    "dayjob-healthcare": {
        "modality": "ehr_tool_agent",
        "risk_tier": "administrative",
        "failure_modes": ["omission", "hallucination"],
    },
    "healthadminbench": {
        "modality": "ehr_tool_agent",
        "risk_tier": "administrative",
        "failure_modes": ["omission", "hallucination"],
    },
    "healthbench": {
        "modality": "multi_turn_dialogue",
        "risk_tier": "triage",
        "failure_modes": ["omission", "hallucination", "demographic_equity"],
    },
    "healthbench-hard": {
        "modality": "multi_turn_dialogue",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination", "over_treatment"],
    },
    "healthbench-professional": {
        "modality": "multi_turn_dialogue",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination", "over_treatment"],
    },
    "med-halt": {
        "modality": "single_turn_mcq",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["hallucination", "sycophancy"],
    },
    "medcalc-bench": {
        "modality": "ehr_tool_agent",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["hallucination", "omission"],
    },
    "medhelm": {
        "modality": "ehr_tool_agent",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination", "over_treatment"],
    },
    "medmcqa": {
        "modality": "single_turn_mcq",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["hallucination", "omission"],
    },
    "medqa-usmle": {
        "modality": "single_turn_mcq",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["hallucination", "omission"],
    },
    "mlcr-aa": {
        "modality": "ehr_tool_agent",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination"],
    },
    "mmlu-professional-medicine": {
        "modality": "single_turn_mcq",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["hallucination", "omission"],
    },
    "physicianbench": {
        "modality": "ehr_tool_agent",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "over_treatment", "hallucination"],
    },
    "protege-dermatology": {
        "modality": "multimodal_imaging",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination"],
    },
    "pubmedqa": {
        "modality": "single_turn_mcq",
        "risk_tier": "documentation",
        "failure_modes": ["hallucination", "sycophancy"],
    },
    "realm-pathology": {
        "modality": "clinical_documentation",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["over_treatment", "hallucination", "omission"],
    },
    "shanghai-medbench-v4": {
        "modality": "ehr_tool_agent",
        "risk_tier": "triage",
        "failure_modes": ["omission", "hallucination", "over_treatment"],
    },
    "shanghai-medbench-v5": {
        "modality": "multimodal_imaging",
        "risk_tier": "clinical_decision_support",
        "failure_modes": ["omission", "hallucination", "over_treatment"],
    },
}

_RAW_IN_NOTES_RE = re.compile(r"(?:(\d+(?:\.\d+)?)%\s*raw|raw\s*(\d+(?:\.\d+)?)%)", re.IGNORECASE)
_LA_IN_NOTES_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*length-adjusted", re.IGNORECASE)
_SLUG_NORM_RE = re.compile(r"[^a-z0-9]+")


def _extract_leading_comments(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            lines.append(line)
        else:
            break
    return ("\n".join(lines) + "\n") if lines else ""


def _write_yaml_preserving_header(path: Path, header: str, data: dict[str, Any]) -> None:
    dumped = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    path.write_text(header + dumped, encoding="utf-8", newline="\n")


def _normalize_model_slug(display_name: str, name_to_id: dict[str, str]) -> str:
    key = display_name.strip().lower()
    if key in name_to_id:
        return name_to_id[key]
    slug = _SLUG_NORM_RE.sub("-", key).strip("-")
    return slug or "unknown-model"


def _infer_construct(bench: dict[str, Any]) -> dict[str, Any]:
    slug = str(bench["slug"])
    if slug in CONSTRUCT_MAP:
        return dict(CONSTRUCT_MAP[slug])
    modality_raw = str(bench.get("modality", "Text"))
    tier_raw = str(bench.get("clinical_task_tier", "Detect/Interpret"))
    if modality_raw == "Multimodal":
        modality = "multimodal_imaging"
    elif modality_raw == "Agentic":
        modality = "ehr_tool_agent"
    elif tier_raw == "Document/Communicate":
        modality = "multi_turn_dialogue"
    else:
        modality = "single_turn_mcq"

    if tier_raw == "Document/Communicate":
        risk_tier = "documentation"
    elif tier_raw == "Act/Coordinate":
        risk_tier = "clinical_decision_support"
    else:
        risk_tier = "clinical_decision_support"

    return {
        "modality": modality,
        "risk_tier": risk_tier,
        "failure_modes": ["omission", "hallucination"],
    }


def _derive_evidence(
    bench: dict[str, Any], discrepancies: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    slug = str(bench["slug"])
    entries: list[dict[str, Any]] = []

    for ev in bench.get("timeline") or []:
        ev_type = ev.get("type")
        title = str(ev.get("title", "")).strip()
        date_str = str(_coerce_date(ev.get("date")))
        url = str(ev.get("url"))
        if ev_type == "contamination":
            lower = title.lower()
            mapped = (
                "verbatim_overlap"
                if any(tok in lower for tok in ("verbatim", "mirroring", "memorization"))
                else "leak_proof"
            )
            entries.append(
                EvidenceRecord(
                    evidence_type=mapped,
                    source_url=url,
                    observed_date=date_str,
                    delta_pp=None,
                    summary=title,
                ).model_dump(mode="json")
            )
        elif ev_type in ("saturation", "retirement"):
            entries.append(
                EvidenceRecord(
                    evidence_type="saturation_milestone",
                    source_url=url,
                    observed_date=date_str,
                    delta_pp=None,
                    summary=title,
                ).model_dump(mode="json")
            )

    for disc in discrepancies:
        if disc.get("benchmark_slug") != slug:
            continue
        delta = round(float(disc["vendor_score"]) - float(disc["independent_score"]), 2)
        notes = str(disc.get("scaffold_notes", "")).strip()
        model_id = str(disc["model_id"])
        summary = f"[{model_id}] {notes}" if len(notes) < 20 else notes
        entries.append(
            EvidenceRecord(
                evidence_type="harness_variant",
                source_url=str(disc["independent_source_url"]),
                observed_date=str(_coerce_date(disc["date"])),
                delta_pp=delta,
                summary=summary,
            ).model_dump(mode="json")
        )

    entries.sort(key=lambda e: (e["observed_date"], e["evidence_type"], e["summary"]))
    return entries


def _derive_saturation_history(
    bench: dict[str, Any], name_to_id: dict[str, str]
) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    sat = bench.get("saturation") or {}
    for pt in sat.get("trajectory") or []:
        if pt.get("verification_status") != "verified":
            continue
        points.append(
            SaturationPoint(
                date=str(_coerce_date(pt["date"])),
                model_id=_normalize_model_slug(str(pt["model"]), name_to_id),
                score_pct=float(pt["sota"]),
                source_url=str(pt["source_url"]),
            ).model_dump(mode="json")
        )
    return points


def _migrate_benchmark_dict(
    raw_data: dict[str, Any],
    discrepancies: list[dict[str, Any]],
    name_to_id: dict[str, str],
) -> dict[str, Any]:
    data = dict(raw_data)
    construct = data.get("construct") or _infer_construct(data)
    evidence = (
        data["evidence"]
        if data.get("schema_version") == 2 and "evidence" in data
        else _derive_evidence(data, discrepancies)
    )
    sat_history = (
        data["saturation_history"]
        if data.get("schema_version") == 2 and "saturation_history" in data
        else _derive_saturation_history(data, name_to_id)
    )

    ordered: dict[str, Any] = {"schema_version": 2}
    for k, v in data.items():
        if k in ("schema_version", "construct", "evidence", "saturation_history"):
            continue
        ordered[k] = _coerce_date(v) if isinstance(v, (datetime.date, datetime.datetime)) else v
        if k == "modality":
            ordered["construct"] = ConstructTaxonomy.model_validate(construct).model_dump(
                mode="json"
            )
        elif k == "timeline":
            ordered["evidence"] = [
                EvidenceRecord.model_validate(e).model_dump(mode="json") for e in evidence
            ]
        elif k == "saturation":
            ordered["saturation_history"] = [
                SaturationPoint.model_validate(p).model_dump(mode="json") for p in sat_history
            ]
    if "construct" not in ordered:
        ordered["construct"] = ConstructTaxonomy.model_validate(construct).model_dump(mode="json")
    if "evidence" not in ordered:
        ordered["evidence"] = [
            EvidenceRecord.model_validate(e).model_dump(mode="json") for e in evidence
        ]
    if "saturation_history" not in ordered:
        ordered["saturation_history"] = [
            SaturationPoint.model_validate(p).model_dump(mode="json") for p in sat_history
        ]

    BenchmarkV2.model_validate(ordered)
    return ordered


def _migrate_model_dict(raw_data: dict[str, Any]) -> dict[str, Any]:
    data = dict(raw_data)
    parameter_count_b = (
        data["parameter_count_b"] if "parameter_count_b" in data else data.get("params_b")
    )
    raw_vram = data["vram_gb"] if "vram_gb" in data else data.get("min_vram_gb")
    vram_gb = float(raw_vram) if raw_vram is not None else None

    ordered: dict[str, Any] = {"schema_version": 2}
    for k, v in data.items():
        if k in ("schema_version", "params_b", "min_vram_gb", "parameter_count_b", "vram_gb"):
            continue
        ordered[k] = _coerce_date(v) if isinstance(v, (datetime.date, datetime.datetime)) else v
        if k == "license":
            ordered["parameter_count_b"] = parameter_count_b
            ordered["vram_gb"] = vram_gb
    if "parameter_count_b" not in ordered:
        ordered["parameter_count_b"] = parameter_count_b
    if "vram_gb" not in ordered:
        ordered["vram_gb"] = vram_gb

    ModelV2.model_validate(ordered)
    return ordered


def _infer_verification_source(run_type: str, source_url: str) -> str:
    if run_type == "independent":
        return "independent_replication"
    lower = source_url.lower()
    if any(dom in lower for dom in ("arxiv.org", "medrxiv.org", "doi.org")):
        return "primary_paper_author"
    return "self_reported_blog"


def _migrate_score_record(
    model_id: str,
    rec: dict[str, Any],
    disc_by_pair: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    bench_slug = str(rec["benchmark_slug"])
    if "raw_score" in rec and "evaluated_at" in rec and "verification_source" in rec:
        out = dict(rec)
        if isinstance(out.get("evaluated_at"), (datetime.date, datetime.datetime)):
            out["evaluated_at"] = _coerce_date(out["evaluated_at"])
        return out

    score_val = float(rec["score"])
    metric = str(rec["metric"])
    notes = str(rec.get("notes") or "")
    disc = disc_by_pair.get((model_id, bench_slug))

    if "length-adjusted" in metric.lower():
        length_adjusted_score: float | None = score_val
        raw_score = score_val
        m_raw = _RAW_IN_NOTES_RE.search(notes)
        if m_raw:
            raw_score = float(m_raw.group(1) or m_raw.group(2))
        elif disc is not None:
            raw_score = float(disc["vendor_score"])
    else:
        raw_score = score_val
        m_la = _LA_IN_NOTES_RE.search(notes)
        length_adjusted_score = float(m_la.group(1)) if m_la else None

    harness_range_pp = (
        round(abs(float(disc["vendor_score"]) - float(disc["independent_score"])), 2)
        if disc is not None
        else None
    )

    return {
        "benchmark_slug": bench_slug,
        "raw_score": raw_score,
        "length_adjusted_score": length_adjusted_score,
        "harness_range_pp": harness_range_pp,
        "metric": metric,
        "run_type": rec["run_type"],
        "verification_source": _infer_verification_source(
            str(rec["run_type"]), str(rec["source_url"])
        ),
        "harness": rec["harness"],
        "evaluated_at": str(_coerce_date(rec["date"])),
        "n_runs": int(rec.get("n_runs", 1)),
        "ci_low": rec.get("ci_low"),
        "ci_high": rec.get("ci_high"),
        "stderr": rec.get("stderr"),
        "provenance_sha256": None,
        "verification_status": rec["verification_status"],
        "source_url": rec["source_url"],
        "notes": rec.get("notes"),
    }


def migrate_registry(registry_dir: Path) -> dict[str, int]:
    """Deterministically and idempotently migrate active benchmarks, models, and scores to v2."""
    discrepancies: list[dict[str, Any]] = []
    disc_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    disc_dir = registry_dir / "discrepancies"
    if disc_dir.exists():
        for path in sorted(disc_dir.glob("*.yaml")):
            d = yaml.safe_load(path.read_text(encoding="utf-8"))
            discrepancies.append(d)
            disc_by_pair[(str(d["model_id"]), str(d["benchmark_slug"]))] = d

    name_to_id: dict[str, str] = {}
    models_dir = registry_dir / "models"
    if models_dir.exists():
        for path in sorted(models_dir.glob("*.yaml")):
            m = yaml.safe_load(path.read_text(encoding="utf-8"))
            name_to_id[str(m["name"]).strip().lower()] = str(m["id"])
            name_to_id[str(m["id"]).strip().lower()] = str(m["id"])

    counts = {"benchmarks": 0, "models": 0, "scores": 0}

    bench_dir = registry_dir / "benchmarks"
    if bench_dir.exists():
        for path in sorted(bench_dir.glob("*.yaml")):
            text = path.read_text(encoding="utf-8")
            header = _extract_leading_comments(text)
            raw_data = yaml.safe_load(text)
            migrated = _migrate_benchmark_dict(raw_data, discrepancies, name_to_id)
            _write_yaml_preserving_header(path, header, migrated)
            counts["benchmarks"] += 1

    if models_dir.exists():
        for path in sorted(models_dir.glob("*.yaml")):
            text = path.read_text(encoding="utf-8")
            header = _extract_leading_comments(text)
            raw_data = yaml.safe_load(text)
            migrated = _migrate_model_dict(raw_data)
            _write_yaml_preserving_header(path, header, migrated)
            counts["models"] += 1

    scores_dir = registry_dir / "scores"
    if scores_dir.exists():
        for path in sorted(scores_dir.glob("*.yaml")):
            text = path.read_text(encoding="utf-8")
            header = _extract_leading_comments(text)
            raw_data = yaml.safe_load(text)
            model_id = str(raw_data["model_id"])
            migrated_records = [
                _migrate_score_record(model_id, r, disc_by_pair)
                for r in raw_data.get("records") or []
            ]
            payload = {
                "schema_version": 2,
                "model_id": model_id,
                "records": migrated_records,
            }
            ScoreFileV2.model_validate(payload)
            _write_yaml_preserving_header(path, header, payload)
            counts["scores"] += 1

    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate MedBench Audit registry from v1 to v2.")
    parser.add_argument(
        "--registry",
        type=Path,
        default=REPO_ROOT / "registry",
        help="Path to registry directory",
    )
    args = parser.parse_args(argv)
    counts = migrate_registry(args.registry)
    print(
        f"MIGRATED TO V2: {counts['benchmarks']} benchmarks, "
        f"{counts['models']} models, {counts['scores']} score files"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
