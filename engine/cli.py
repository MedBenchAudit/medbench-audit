"""CLI entry point for MedBench Audit: validate, build, new-audit, check-links."""

from __future__ import annotations

import argparse
import asyncio
import datetime
import re
import sys
from pathlib import Path
from typing import Any

import httpx
import yaml

from engine.exports import build_compiled, write_outputs
from engine.import_scores import ScoreImportError, import_scores_csv
from engine.ingest import (
    IngestError,
    ingest_inspect_file,
    ingest_medeval_file,
    ingest_receipt_file,
)
from engine.probe_metadata import probe_missing_metadata
from engine.schemas import (
    RegistryError,
    find_duplicate_scores,
    find_unverified,
    find_v2_schema_gaps,
    find_v3_coverage_gaps,
    load_registry,
)
from engine.signoff import generate_signoff
from engine.strict_gaps import generate_strict_gaps_report
from engine.verify_citations import verify_citations

_REPO_ROOT = Path(__file__).resolve().parents[1]
_HTTP_RE = re.compile(r"^https?://")


def _cmd_validate(
    registry_dir: Path,
    strict: bool,
    report_path: Path | None = None,
    require_v2: bool = False,
    require_v3: bool = False,
) -> int:
    try:
        reg = load_registry(registry_dir)
    except RegistryError as exc:
        print(f"VALIDATION FAILED ({len(exc.errors)} error(s)):", file=sys.stderr)
        for err in exc.errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    backlog_note = (
        f" ({len(reg.backlog_benchmarks)} backlog)" if reg.backlog_benchmarks else ""
    )
    print(
        f"OK: {len(reg.benchmarks)} benchmarks{backlog_note}, {len(reg.models)} models, "
        f"{len(reg.scores)} score records, {len(reg.discrepancies)} discrepancies, "
        f"{len(reg.disputes)} disputes, {len(reg.claims_vs_replications)} claims-vs-replications"
    )
    v3_benches = sum(1 for b in reg.benchmarks.values() if getattr(b, "v3", None) is not None)
    v3_models = sum(1 for m in reg.models.values() if getattr(m, "v3", None) is not None)
    v3_scores = sum(1 for _, s in reg.scores if getattr(s, "evidence_tier", None) is not None)
    print(
        f"V3 COVERAGE: benchmarks={v3_benches}/{len(reg.benchmarks)}, "
        f"models={v3_models}/{len(reg.models)}, "
        f"scores_with_tier={v3_scores}/{len(reg.scores)}, "
        f"claims_vs_replications={len(reg.claims_vs_replications)}"
    )
    has_any_v2 = any(
        isinstance(d, dict) and d.get("schema_version") == 2 for d in reg.raw.values()
    )
    if require_v2 or (strict and has_any_v2):
        v2_gaps = find_v2_schema_gaps(reg)
        if v2_gaps:
            print(
                f"SCHEMA V2 FAILED: {len(v2_gaps)} active file(s) missing schema_version: 2:",
                file=sys.stderr,
            )
            for item in v2_gaps[:50]:
                print(f"  - {item}", file=sys.stderr)
            return 1

    if require_v3:
        v3_gaps = find_v3_coverage_gaps(reg)
        if v3_gaps:
            print(
                f"SCHEMA V3 FAILED: {len(v3_gaps)} v3 coverage gap(s):",
                file=sys.stderr,
            )
            for item in v3_gaps[:50]:
                print(f"  - {item}", file=sys.stderr)
            if len(v3_gaps) > 50:
                print(f"  ... and {len(v3_gaps) - 50} more", file=sys.stderr)
            return 1

    if strict:
        dups = find_duplicate_scores(reg)
        if dups:
            print(
                f"STRICT FAILED: {len(dups)} duplicate score record(s) found:",
                file=sys.stderr,
            )
            for item in dups[:50]:
                print(f"  - {item}", file=sys.stderr)
            return 1
        unverified = find_unverified(reg)
        target_report = report_path
        if target_report is None and (registry_dir.parent / "reports").is_dir():
            target_report = registry_dir.parent / "reports" / "remaining_strict_gaps.md"
        if target_report is not None:
            gap_summary = generate_strict_gaps_report(registry_dir, target_report)
            print(
                f"STRICT GAP REPORT: {gap_summary['total']} paths "
                f"(benchmarks: {gap_summary['benchmarks']}, models: {gap_summary['models']}, "
                f"saturation: {gap_summary['saturation']}) -> {gap_summary['out_path']}"
            )
        if unverified:
            print(
                f"STRICT FAILED: {len(unverified)} unverified or TODO_VERIFY entries found:",
                file=sys.stderr,
            )
            for item in unverified[:50]:
                print(f"  - {item}", file=sys.stderr)
            if len(unverified) > 50:
                print(f"  ... and {len(unverified) - 50} more", file=sys.stderr)
            return 1
        from engine.sprint1 import verify_license_partition

        lic_errors = verify_license_partition(reg)
        if lic_errors:
            print(
                f"STRICT FAILED: {len(lic_errors)} license partition violation(s):",
                file=sys.stderr,
            )
            for err in lic_errors[:50]:
                print(f"  - {err}", file=sys.stderr)
            return 1
        scaffold_errors = verify_scaffold_isolation(reg)
        if scaffold_errors:
            print(
                f"STRICT FAILED: {len(scaffold_errors)} scaffold isolation violation(s):",
                file=sys.stderr,
            )
            for err in scaffold_errors[:50]:
                print(f"  - {err}", file=sys.stderr)
            return 1
        bare_errors = verify_no_bare_homepages(reg)
        if bare_errors:
            print(
                f"STRICT FAILED: {len(bare_errors)} bare homepage URL violation(s):",
                file=sys.stderr,
            )
            for err in bare_errors[:50]:
                print(f"  - {err}", file=sys.stderr)
            return 1
        date_errors = verify_eval_after_release(reg)
        if date_errors:
            print(
                f"STRICT FAILED: {len(date_errors)} pre-release evaluated_at violation(s):",
                file=sys.stderr,
            )
            for err in date_errors[:50]:
                print(f"  - {err}", file=sys.stderr)
            return 1
        q_scores = sum(
            1 for _, r in reg.scores if r.verification_status == "quarantined"
        )
        q_discs = sum(
            1 for d in reg.discrepancies if d.verification_status == "quarantined"
        )
        q_claims = sum(
            1
            for c in reg.claims_vs_replications
            if getattr(c, "verification_status", "verified") == "quarantined"
        )
        q_total = q_scores + q_discs + q_claims
        print(
            "STRICT OK: 0 unverified or TODO_VERIFY entries, 0 duplicate score records,"
            f" License & Scaffold Gates PASS (quarantined_count={q_total}:"
            f" scores={q_scores}, discrepancies={q_discs}, claims={q_claims})"
        )
    return 0


def verify_eval_after_release(reg: Any) -> list[str]:
    """Fail strict validation if non-quarantined score evaluated_at predates model release_date."""
    errors: list[str] = []
    for model_id, rec in reg.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        notes = str(getattr(rec, "notes", "") or "")
        if "[verified pre-release preview]" in notes.lower():
            continue
        model = reg.models.get(model_id)
        if model is None:
            continue
        rel = str(getattr(model, "release_date", "") or "")
        ev = str(getattr(rec, "evaluated_at", None) or getattr(rec, "date", "") or "")
        if not rel or not ev:
            continue
        rel_cmp = f"{rel}-01" if len(rel) == 7 else rel
        ev_cmp = f"{ev}-01" if len(ev) == 7 else ev
        if ev_cmp < rel_cmp:
            slug = getattr(rec, "benchmark_slug", "?")
            errors.append(
                f"{model_id} / {slug}: evaluated_at '{ev}' < release_date '{rel}'"
            )
    return errors


def verify_no_bare_homepages(reg: Any) -> list[str]:
    """Fail strict validation if any non-quarantined score cites a bare-root homepage URL."""
    import urllib.parse

    errors: list[str] = []
    for model_id, rec in reg.scores:
        if getattr(rec, "verification_status", "verified") == "quarantined":
            continue
        url = str(getattr(rec, "source_url", "") or "").strip()
        if not url:
            continue
        parsed = urllib.parse.urlparse(url)
        if parsed.path in ("", "/") and not parsed.fragment and not parsed.query:
            slug = getattr(rec, "benchmark_slug", "?")
            errors.append(f"{model_id} / {slug}: bare homepage source_url '{url}'")
    return errors


def verify_scaffold_isolation(reg: Any) -> list[str]:
    """Scaffold Isolation Gate ensuring composite run keys never collide or lose precision."""
    import math

    errors: list[str] = []
    seen_composite: dict[tuple[Any, ...], float] = {}
    for model_id, rec in reg.scores:
        raw = getattr(rec, "raw_score", None)
        if raw is None:
            raw = getattr(rec, "score", None)
        if raw is None or not math.isfinite(float(raw)) or not (0.0 <= float(raw) <= 100.0):
            errors.append(f"Invalid score value for ({model_id}, {rec.benchmark_slug}): {raw}")
            continue
        proto = getattr(rec, "eval_protocol", None)
        hid = getattr(rec, "harness_id", None) or getattr(rec, "harness", None)
        reff = getattr(rec, "reasoning_effort", None) or (
            getattr(proto, "reasoning_effort", None) if proto is not None else None
        )
        quant = getattr(rec, "quant_precision", None) or (
            getattr(proto, "quantization", None) if proto is not None else None
        )
        key = (
            model_id,
            rec.benchmark_slug,
            str(hid or ""),
            str(reff or ""),
            str(quant or ""),
            str(getattr(rec, "inference_provider", None) or ""),
            str(rec.source_url or ""),
            str(getattr(rec, "evaluated_at", None) or getattr(rec, "date", None) or ""),
        )
        if key in seen_composite:
            errors.append(
                f"Duplicate composite run key for ({model_id}, {rec.benchmark_slug}):"
                f" harness={hid}, reasoning={reff}, quant={quant}"
            )
        else:
            seen_composite[key] = float(raw)
    return errors


def _cmd_build(registry_dir: Path, web_dir: Path) -> int:
    try:
        reg = load_registry(registry_dir)
    except RegistryError as exc:
        print(f"BUILD FAILED during validation ({len(exc.errors)} error(s)):", file=sys.stderr)
        for err in exc.errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    compiled, scenarios_bundle = build_compiled(reg)
    counts = write_outputs(
        compiled,
        scenarios_bundle,
        web_dir,
        registry=reg,
        registry_dir=registry_dir,
    )
    if (registry_dir.parent / "reports").is_dir():
        generate_strict_gaps_report(
            registry_dir,
            registry_dir.parent / "reports" / "remaining_strict_gaps.md",
        )
    print(
        f"BUILT: {counts['benchmarks']} benchmarks, {counts['badges']} SVG badges, "
        f"{counts['scenarios']} True Index scenarios -> {web_dir}"
    )
    return 0


def _cmd_new_audit(registry_dir: Path, slug: str, name: str, backlog: bool = False) -> int:
    base_dir = registry_dir / "backlog" / "benchmarks" if backlog else registry_dir / "benchmarks"
    target = base_dir / f"{slug}.yaml"
    if target.exists():
        print(f"ERROR: {target} already exists; refusing to overwrite.", file=sys.stderr)
        return 1

    today = datetime.date.today().isoformat()
    bib_key = slug.replace("-", "_")
    axis_tpl = {
        "score": 0.0,
        "risk_level": "high",
        "rationale": "TODO_VERIFY: pending editorial audit of this axis.",
        "evidence_urls": ["TODO_VERIFY"],
    }
    doc = {
        "slug": slug,
        "name": name,
        "full_name": name,
        "aliases": [],
        "steward": "TODO_VERIFY",
        "release_year": datetime.date.today().year,
        "version": None,
        "license": "TODO_VERIFY",
        "homepage_url": "TODO_VERIFY",
        "paper_url": "TODO_VERIFY",
        "repo_url": "TODO_VERIFY",
        "clinical_task_tier": "Detect/Interpret",
        "modality": "Text",
        "specialties": ["General Medicine"],
        "access": "Open",
        "status": "active",
        "jurisdiction": "TODO_VERIFY",
        "languages": ["en"],
        "n_items": None,
        "grading_method": "TODO_VERIFY",
        "harnesses": [],
        "reproduce": [],
        "axes": {
            "privacy": dict(axis_tpl),
            "originality": dict(axis_tpl),
            "freshness": dict(axis_tpl),
            "grading": dict(axis_tpl),
            "safety": dict(axis_tpl),
            "scope": dict(axis_tpl),
        },
        "saturation": {
            "metric": "Accuracy (%)",
            "noise_ceiling_low": None,
            "noise_ceiling_high": None,
            "human_baseline": None,
            "human_baseline_label": None,
            "latest_sota": None,
            "trajectory": [],
            "verification_status": "needs_verification",
        },
        "timeline": [
            {
                "date": today[:7],
                "type": "release",
                "title": f"Initial draft audit created for {name}",
                "url": "TODO_VERIFY",
                "verification_status": "needs_verification",
            }
        ],
        "citation": {
            "key": bib_key,
            "entry_type": "misc",
            "title": name,
            "authors": ["TODO_VERIFY"],
            "year": datetime.date.today().year,
            "venue": None,
            "arxiv_id": None,
            "doi": None,
            "url": "TODO_VERIFY",
            "verification_status": "needs_verification",
        },
        "graveyard_note": None,
        "verification_status": "needs_verification",
        "source_url": "TODO_VERIFY",
        "last_audited": today,
        "auditors": ["MedBench Audit Editorial Team"],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    header = "# MedBench Audit audit record — editorial draft pending human clinical sign-off\n"
    body = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100)
    target.write_text(header + body, encoding="utf-8", newline="\n")
    print(f"CREATED: {target}")
    return 0


def _collect_urls(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_urls(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_urls(item, out)
    elif isinstance(obj, str) and _HTTP_RE.match(obj):
        out.add(obj)


async def _check_urls_async(
    urls: list[str], timeout: float, concurrency: int
) -> list[tuple[str, str]]:
    sem = asyncio.Semaphore(concurrency)
    failures: list[tuple[str, str]] = []

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": "MedBenchAudit-LinkChecker/1.0"},
    ) as client:

        async def _probe(url: str) -> None:
            async with sem:
                try:
                    resp = await client.head(url)
                    if resp.status_code in (405, 403, 400):
                        resp = await client.get(url)
                    if resp.status_code >= 400:
                        failures.append((url, f"HTTP {resp.status_code}"))
                except httpx.HTTPError as exc:
                    failures.append((url, str(exc)))

        await asyncio.gather(*(_probe(u) for u in urls))
    return failures


def _cmd_check_links(
    registry_dir: Path, timeout: float, concurrency: int, warn_only: bool
) -> int:
    try:
        reg = load_registry(registry_dir)
    except RegistryError as exc:
        print(f"ERROR loading registry: {exc}", file=sys.stderr)
        return 1

    url_set: set[str] = set()
    for data in reg.raw.values():
        _collect_urls(data, url_set)
    urls = sorted(url_set)
    print(f"Checking {len(urls)} unique HTTP(S) URLs...")
    failures = asyncio.run(_check_urls_async(urls, timeout=timeout, concurrency=concurrency))
    if failures:
        for url, reason in sorted(failures):
            print(f"  FAIL: {url} -> {reason}", file=sys.stderr)
        if warn_only:
            print(f"WARN: {len(failures)} URL(s) failed (--warn-only set)")
            return 0
        return 1
    print(f"OK: all {len(urls)} URLs reachable")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="medbench-audit", description="MedBench Audit CLI")
    parser.add_argument(
        "--registry",
        type=Path,
        default=_REPO_ROOT / "registry",
        help="Path to registry directory",
    )
    parser.add_argument(
        "--web-dir",
        type=Path,
        default=_REPO_ROOT / "web",
        help="Path to web directory",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate all registry YAML files")
    p_val.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any needs_verification or TODO_VERIFY entry exists",
    )
    p_val.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Optional Markdown output path for grouped strict-gap checklist (used with --strict)",
    )
    p_val.add_argument(
        "--require-v2",
        action="store_true",
        help="Fail if any active benchmark, model, or score file lacks schema_version: 2",
    )
    p_val.add_argument(
        "--require-v3",
        action="store_true",
        help="Fail if active benchmarks/models lack v3 metadata or claims_vs_replications is empty",
    )

    sub.add_parser("build", help="Compile registry into JSON, CSV, BibTeX, and SVG badges")

    p_new = sub.add_parser("new-audit", help="Scaffold a new benchmark YAML audit template")
    p_new.add_argument("slug", help="Benchmark slug (lowercase alphanumeric + hyphens)")
    p_new.add_argument("--name", required=True, help="Display name of the benchmark")
    p_new.add_argument(
        "--backlog",
        action="store_true",
        help="Write template into registry/backlog/benchmarks/ instead of active benchmarks/",
    )

    p_links = sub.add_parser("check-links", help="Check all HTTP(S) URLs in the registry")
    p_links.add_argument("--timeout", type=float, default=10.0)
    p_links.add_argument("--concurrency", type=int, default=8)
    p_links.add_argument("--warn-only", action="store_true")

    p_cit = sub.add_parser(
        "verify-citations",
        help="Query arXiv, Crossref, and GitHub APIs and write reports/citation_verification.md",
    )
    p_cit.add_argument(
        "--out",
        type=Path,
        default=_REPO_ROOT / "reports" / "citation_verification.md",
        help="Output Markdown report path",
    )
    p_cit.add_argument("--timeout", type=float, default=15.0)

    p_sig = sub.add_parser(
        "generate-signoff",
        help="Generate reports/golden_core_signoff.md clinical sign-off worksheet",
    )
    p_sig.add_argument(
        "--out",
        type=Path,
        default=_REPO_ROOT / "reports" / "golden_core_signoff.md",
        help="Output Markdown sign-off worksheet path",
    )
    p_sig.add_argument("--timeout", type=float, default=15.0)

    p_probe = sub.add_parser(
        "probe-metadata",
        help="Read-only discovery of missing repo/license metadata via arXiv, HF, and GitHub",
    )
    p_probe.add_argument(
        "--out",
        type=Path,
        default=_REPO_ROOT / "reports" / "missing_metadata_probe.md",
        help="Output Markdown probe report path",
    )
    p_probe.add_argument("--timeout", type=float, default=12.0)

    p_imp = sub.add_parser(
        "import-scores",
        help="Validate and import human-verified evaluation scores from CSV into registry/scores/",
    )
    p_imp.add_argument("csv_path", type=Path, help="Path to human-verified scores CSV")
    p_imp.add_argument(
        "--sync-sota",
        action="store_true",
        help="Update saturation.latest_sota when imported score exceeds current latest_sota",
    )
    p_imp.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate CSV against registry without modifying any YAML files",
    )

    p_cb = sub.add_parser(
        "ingest-clinicalbenchmarks",
        help="Fetch ClinicalBenchmarks API v1, strip vendor self-reports, and classify licenses",
    )
    p_cb.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional JSON output path for verified ClinicalBenchmarks snapshot",
    )
    p_cb.add_argument(
        "--input-json",
        type=Path,
        default=None,
        help="Optional cached ClinicalBenchmarks JSON snapshot (skips network fetch)",
    )
    p_cb.add_argument(
        "--merge",
        action="store_true",
        help="Merge verified non-duplicate rows into existing registry/scores/*.yaml files",
    )
    p_cb.add_argument(
        "--write",
        action="store_true",
        help="Persist merged YAML changes (default is dry-run when --merge is set)",
    )
    p_cb.add_argument("--timeout", type=int, default=25)

    p_aims = sub.add_parser(
        "ingest-aims-parquet",
        help="Fetch Stanford AIMS index and write compact dim_aims_packages manifest",
    )
    p_aims.add_argument(
        "--warehouse-dir",
        type=Path,
        default=_REPO_ROOT / "web" / "public" / "api" / "v3" / "warehouse",
        help="Output warehouse directory for dim_aims_packages.parquet/csv",
    )
    p_aims.add_argument("--timeout", type=int, default=25)

    p_gov = sub.add_parser(
        "export-governance",
        help="Compile CHAI AMC v0.2, TRIPOD-LLM checklist, Post-HTI-5 RFP pack & Markdown dossier",
    )
    p_gov.add_argument("--model", required=True, help="Canonical model_id in dim_models.parquet")
    p_gov.add_argument("--out", type=Path, required=True, help="Output directory for bundle files")

    for cmd_name, cmd_help in (
        ("ingest-receipt", "Ingest an evaluation-studio Portable Eval Receipt JSON"),
        ("ingest-medeval", "Ingest a medeval-lab JSON evaluation report"),
        ("ingest-inspect", "Ingest an Inspect AI JSON evaluation log"),
    ):
        p_ing = sub.add_parser(cmd_name, help=cmd_help)
        p_ing.add_argument("file_path", type=Path, help="Path to evaluation JSON artifact")
        p_ing.add_argument("--benchmark", default=None, help="Override benchmark slug")
        p_ing.add_argument("--model", default=None, help="Override model slug")
        p_ing.add_argument("--source-url", default=None, help="Override primary source URL")
        p_ing.add_argument(
            "--registry-dir",
            type=Path,
            default=None,
            help="Override registry directory path (defaults to --registry)",
        )
        p_ing.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and print YAML record without modifying registry/scores",
        )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        return _cmd_validate(
            args.registry,
            strict=args.strict,
            report_path=args.report,
            require_v2=args.require_v2,
            require_v3=args.require_v3,
        )
    if args.command == "build":
        return _cmd_build(args.registry, args.web_dir)
    if args.command == "new-audit":
        return _cmd_new_audit(args.registry, slug=args.slug, name=args.name, backlog=args.backlog)
    if args.command == "check-links":
        return _cmd_check_links(
            args.registry,
            timeout=args.timeout,
            concurrency=args.concurrency,
            warn_only=args.warn_only,
        )
    if args.command == "verify-citations":
        try:
            summary = verify_citations(args.registry, out_path=args.out, timeout=args.timeout)
        except RegistryError as exc:
            print(f"ERROR loading registry: {exc}", file=sys.stderr)
            return 1
        print(
            f"VERIFIED: {summary['benchmarks']} benchmarks | "
            f"arXiv {summary['arxiv_ok']}/{summary['arxiv_total']} | "
            f"Crossref {summary['crossref_ok']}/{summary['crossref_total']} | "
            f"Repos {summary['repo_ok']}/{summary['repo_total']} | "
            f"{summary['warnings']} warnings, {summary['homonyms']} homonym pairs "
            f"-> {summary['out_path']}"
        )
        return 0
    if args.command == "generate-signoff":
        try:
            res = generate_signoff(args.registry, out_path=args.out, timeout=args.timeout)
        except RegistryError as exc:
            print(f"ERROR loading registry: {exc}", file=sys.stderr)
            return 1
        bd = res["strict_breakdown"]
        print(
            f"SIGNOFF WORKSHEET: {res['benchmarks']} Golden Core benchmarks, "
            f"{res['models']} flagship models | {res['mismatches']} citation/license mismatches | "
            f"{res['strict_unverified']} strict unverified paths "
            f"(benchmarks: {bd['benchmarks']}, models: {bd['models']}, "
            f"scores/discrepancies: {bd['scores_discrepancies']}) -> {res['out_path']}"
        )
        return 0
    if args.command == "probe-metadata":
        try:
            res = probe_missing_metadata(args.registry, out_path=args.out, timeout=args.timeout)
        except RegistryError as exc:
            print(f"ERROR loading registry: {exc}", file=sys.stderr)
            return 1
        ep = (
            f"HTTP {res['endpoint_status']}"
            if res["endpoint_status"] is not None
            else f"UNREACHABLE ({res['endpoint_error']})"
        )
        print(
            f"PROBED: {res['benchmarks_probed']} benchmarks | "
            f"GitHub 200: {res['github_200']} | HF 200: {res['hf_200']} | "
            f"OpenCompass: {ep} -> {res['out_path']}"
        )
        return 0
    if args.command == "import-scores":
        try:
            res = import_scores_csv(
                args.registry,
                csv_path=args.csv_path,
                sync_sota=args.sync_sota,
                dry_run=args.dry_run,
            )
        except (RegistryError, ScoreImportError) as exc:
            print(f"IMPORT FAILED ({len(exc.errors)} error(s)):", file=sys.stderr)
            for err in exc.errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        mode = "DRY-RUN" if res["dry_run"] else "IMPORTED"
        print(
            f"{mode}: {res['imported']} verified score row(s) across "
            f"{res['models_updated']} model file(s) ({res['sota_updated']} SOTA update(s))"
        )
        return 0
    if args.command == "ingest-clinicalbenchmarks":
        import json as _json

        from engine.importers import (
            ingest_clinicalbenchmarks,
            merge_clinicalbenchmarks_into_registry,
        )

        if args.input_json is not None:
            res = _json.loads(args.input_json.read_text(encoding="utf-8"))
        else:
            res = ingest_clinicalbenchmarks(out_json=args.out, timeout=args.timeout)
        print(
            f"CLINICALBENCHMARKS: {res['boards_scanned']} boards | "
            f"{res['kept_rows_total']} kept | {res['stripped_self_reports_total']} stripped | "
            f"open={res['upstream_open_cc_by_rows']} "
            f"index={res['upstream_attributed_index_only_rows']}"
        )
        if args.merge:
            mres = merge_clinicalbenchmarks_into_registry(
                cb_report=res,
                registry_dir=args.registry,
                dry_run=not args.write,
            )
            mode = "DRY-RUN MERGE" if mres["dry_run"] else "MERGED"
            print(
                f"{mode}: +{mres['merged_rows_total']} rows "
                f"({mres['merged_unique_new_pairs']} unique pairs, "
                f"open={mres['merged_open_cc_by']}, "
                f"index={mres['merged_attributed_index_only']}) "
                f"across {mres['models_affected']} models"
            )
        return 0
    if args.command == "ingest-aims-parquet":
        from engine.importers import ingest_aims_packages

        res = ingest_aims_packages(warehouse_dir=args.warehouse_dir, timeout=args.timeout)
        print(
            f"AIMS PACKAGES: {res['total_packages']} total | "
            f"{res['clinical_candidate_packages']} clinical candidates | "
            f"sha={res['hf_revision_sha'][:12]}"
        )
        return 0
    if args.command == "export-governance":
        import json as _json

        from engine.export_governance import compile_governance_bundle

        v3_dir = args.web_dir / "public" / "api" / "v3"
        wh_dir = v3_dir / "warehouse"
        bundle = compile_governance_bundle(
            model_id=args.model, warehouse_dir=wh_dir, v3_dir=v3_dir
        )
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "chai_amc_v02.json").write_text(
            _json.dumps(bundle["chai_applied_model_card_v02"], indent=2) + "\n", encoding="utf-8"
        , newline="\n")
        (args.out / "tripod_llm_checklist.json").write_text(
            _json.dumps(bundle["tripod_llm_checklist"], indent=2) + "\n", encoding="utf-8"
        , newline="\n")
        (args.out / "post_hti5_rfp_pack.json").write_text(
            _json.dumps(bundle["post_hti5_rfp_pack"], indent=2) + "\n", encoding="utf-8"
        , newline="\n")
        (args.out / "governance_dossier.md").write_text(
            bundle["markdown_dossier"], encoding="utf-8"
        , newline="\n")
        print(f"GOVERNANCE BUNDLE: {args.model} -> {args.out}")
        return 0
    if args.command in ("ingest-receipt", "ingest-medeval", "ingest-inspect"):
        reg_dir = args.registry_dir or args.registry
        handlers = {
            "ingest-receipt": ingest_receipt_file,
            "ingest-medeval": ingest_medeval_file,
            "ingest-inspect": ingest_inspect_file,
        }
        try:
            res = handlers[args.command](
                args.file_path,
                registry_dir=reg_dir,
                benchmark_slug=args.benchmark,
                model_id=args.model,
                source_url=args.source_url,
                dry_run=args.dry_run,
            )
        except IngestError as exc:
            print(f"INGEST FAILED: {exc}", file=sys.stderr)
            return 1
        mode = "DRY-RUN" if res["dry_run"] else "INGESTED"
        print(
            f"{mode}: {res['model_id']} / {res['benchmark_slug']} "
            f"(sha256={res['provenance_sha256'][:12]}...) -> {res['target_path']}"
        )
        if res["dry_run"]:
            print(yaml.safe_dump(res["record"], sort_keys=False, allow_unicode=True))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
