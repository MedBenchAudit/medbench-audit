"""Grouped strict-validation gap reporter for MedBench Audit."""

from __future__ import annotations

import datetime
import hashlib
import importlib.metadata
from collections import defaultdict
from pathlib import Path
from typing import Any

from engine.schemas import find_duplicate_scores, find_unverified, load_registry


def _to_portable_path(raw_entry: str, registry_dir: Path) -> str:
    """Replace machine-local registry directory prefix with portable 'registry/'."""
    reg_posix = registry_dir.resolve().as_posix().rstrip("/")
    orig_posix = registry_dir.as_posix().rstrip("/")
    for prefix in (reg_posix, orig_posix):
        if raw_entry.startswith(prefix + "/"):
            return "registry/" + raw_entry[len(prefix) + 1 :]
    return raw_entry


def generate_strict_gaps_report(registry_dir: Path, out_path: Path) -> dict[str, Any]:
    """Run strict unverified scan and write a grouped Markdown checklist."""
    reg = load_registry(registry_dir)
    raw_items = find_unverified(reg)
    portable_items = [_to_portable_path(item, registry_dir) for item in raw_items]

    benchmarks_non_sat: dict[str, list[str]] = defaultdict(list)
    saturation_by_bench: dict[str, list[str]] = defaultdict(list)
    models_gaps: list[str] = []
    other_gaps: list[str] = []

    for item in portable_items:
        if item.startswith("registry/benchmarks/"):
            after_dir = item[len("registry/benchmarks/") :]
            slug = after_dir.split(".yaml", 1)[0]
            field_part = after_dir.split(".yaml.", 1)[1] if ".yaml." in after_dir else ""
            if field_part.startswith("saturation.") or field_part == "saturation":
                saturation_by_bench[slug].append(item)
            else:
                benchmarks_non_sat[slug].append(item)
        elif item.startswith("registry/models/"):
            models_gaps.append(item)
        else:
            other_gaps.append(item)

    n_bench = sum(len(v) for v in benchmarks_non_sat.values())
    n_models = len(models_gaps)
    n_sat = sum(len(v) for v in saturation_by_bench.values())
    n_other = len(other_gaps)
    n_total = len(portable_items)
    n_needs = sum(1 for p in portable_items if p.endswith("=needs_verification"))
    n_todo = sum(1 for p in portable_items if p.endswith("=TODO_VERIFY"))

    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    try:
        ver = importlib.metadata.version("medbench-audit")
        engine_ver = ver.replace("rc", "-rc.") if "rc" in ver and "-rc." not in ver else ver
    except importlib.metadata.PackageNotFoundError:
        engine_ver = "3.0.0"

    # Deterministic registry tree SHA-256 matching engine/exports.py
    files_sha: dict[str, str] = {}
    for sub in (
        "benchmarks",
        "models",
        "scores",
        "discrepancies",
        "disputes",
        "claims_vs_replications",
    ):
        sub_path = registry_dir / sub
        if sub_path.exists():
            for p in sorted(sub_path.glob("*.yaml")):
                files_sha[f"{sub}/{p.name}"] = hashlib.sha256(
                    p.read_bytes().replace(b"\r\n", b"\n")
                ).hexdigest()
    manifest_text = "\n".join(f"{rel}:{digest}" for rel, digest in sorted(files_sha.items()))
    tree_sha = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()

    n_dups = len(find_duplicate_scores(reg))
    active_scores = [
        (mid, rec)
        for mid, rec in reg.scores
        if getattr(rec, "verification_status", "verified") != "quarantined"
    ]
    n_q_scores = len(reg.scores) - len(active_scores)
    canonical_pairs = len(
        {
            (mid, str(getattr(rec, "benchmark_slug", None) or getattr(rec, "benchmark", "")))
            for mid, rec in active_scores
        }
    )
    n_axes = len(reg.benchmarks) * 6
    n_cits = len(reg.benchmarks)
    bench_status = (
        f"Pending editorial sign-off across remaining benchmark paths ({n_cits} active suites)"
        if n_bench > 0
        else "Verified (0 gaps)"
    )
    total_status = (
        "`DRAFT` (`validate --strict` fails)"
        if n_total > 0 or n_dups > 0
        else "`VERIFIED` (`validate --strict` passes)"
    )
    lines: list[str] = [
        f"# MedBench Audit — Remaining `validate --strict` Gaps ({today})",
        "",
        "> Auto-generated from `uv run python -m engine.cli validate --strict`.",
        f"> **Engine Version:** `{engine_ver}` · **Registry Tree SHA-256:** `{tree_sha}`",
        f"> **Registry Counts:** `{len(reg.benchmarks)}` active benchmarks "
        f"(`{len(reg.backlog_benchmarks)}` backlog) · `{len(reg.models)}` models · "
        f"`{len(active_scores)}` score records (`{canonical_pairs}` canonical pairs"
        + (f", `{n_q_scores}` quarantined excluded" if n_q_scores else "")
        + ") · "
        f"`{n_dups}` duplicate score rows.",
        f"> **Total remaining strict gaps:** `{n_total}` "
        f"(`{n_needs}` `needs_verification` · `{n_todo}` `TODO_VERIFY`).",
        "",
        "## Summary by Group",
        "",
        "| Group | Remaining Paths | Status |",
        "|---|---:|---|",
        f"| `benchmarks` (non-saturation metadata, axes, citations, timeline) "
        f"| **{n_bench}** | {bench_status} |",
        f"| `models` ({len(reg.models)} active models) | **{n_models}** | "
        + ("Pending verification" if n_models > 0 else "Verified (0 gaps)")
        + " |",
        f"| `saturation` (`saturation.*` status & SOTA trajectory points) | **{n_sat}** | "
        + ("Pending primary-source SOTA ingestion" if n_sat > 0 else "Verified (0 gaps)")
        + " |",
        f"| `scores` / `discrepancies` | **{n_other}** | "
        + ("Pending verification" if n_other > 0 else "Verified (0 gaps)")
        + " |",
        f"| **Total** | **{n_total}** | {total_status} |",
        "",
        f"## 1. `benchmarks` (Non-Saturation) — {n_bench} Paths",
        "",
    ]

    if n_bench == 0:
        lines.append(
            f"- [x] All {len(reg.benchmarks)} active benchmark metadata, {n_axes} axis rubrics, "
            f"{n_cits} citations, and timelines verified (0 remaining paths)."
        )
    else:
        clean_bench_count = len(reg.benchmarks) - len(benchmarks_non_sat)
        lines.append(
            f"{clean_bench_count}/{len(reg.benchmarks)} active benchmarks have **0** "
            "non-saturation strict gaps."
        )
        lines.append("")
        for slug in sorted(benchmarks_non_sat.keys()):
            items = benchmarks_non_sat[slug]
            lines.append(f"### `{slug}` ({len(items)} paths)")
            for item in items:
                lines.append(f"- [ ] `{item}`")
            lines.append("")

    lines.extend(
        [
            f"## 2. `models` (and `scores` / `discrepancies`) — {n_models + n_other} Paths",
            "",
        ]
    )
    if n_models == 0:
        lines.append(
            f"- [x] All {len(reg.models)} active flagship models in `registry/models/*.yaml` "
            "are verified (**0** remaining paths)."
        )
    else:
        for item in models_gaps:
            lines.append(f"- [ ] `{item}`")
    if n_other == 0:
        lines.append(
            "- [x] `registry/scores/*.yaml` and `registry/discrepancies/*.yaml` "
            "have **0** remaining strict gaps."
        )
    else:
        for item in other_gaps:
            lines.append(f"- [ ] `{item}`")

    lines.extend(
        [
            "",
            f"## 3. `saturation` (`saturation.*`) — {n_sat} Paths",
            "",
        ]
    )
    if n_sat == 0:
        lines.append(
            "- [x] All benchmark saturation blocks and SOTA trajectory points are "
            "verified (0 remaining paths)."
        )
    else:
        lines.extend(
            [
                "| Benchmark Slug | `saturation.verification_status` | "
                "Unverified Trajectory Points | Total Paths |",
                "|---|---|---:|---:|",
            ]
        )
        for slug in sorted(saturation_by_bench.keys()):
            items = saturation_by_bench[slug]
            has_unverified_sat = any(
                p.endswith(".saturation.verification_status=needs_verification") for p in items
            )
            sat_flag = "`needs_verification`" if has_unverified_sat else "`verified`"
            traj_pts = sum(
                1
                for p in items
                if ".saturation.trajectory[" in p
                and p.endswith(".verification_status=needs_verification")
            )
            lines.append(f"| `{slug}` | {sat_flag} | {traj_pts} | {len(items)} |")
        lines.append("")
        for slug in sorted(saturation_by_bench.keys()):
            items = saturation_by_bench[slug]
            lines.append(f"### `{slug}` ({len(items)} paths)")
            for item in items:
                lines.append(f"- [ ] `{item}`")
            lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")

    return {
        "total": n_total,
        "benchmarks": n_bench,
        "models": n_models,
        "saturation": n_sat,
        "scores_discrepancies": n_other,
        "needs_verification": n_needs,
        "todo_verify": n_todo,
        "out_path": str(out_path),
    }
