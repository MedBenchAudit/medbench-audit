"""Clean-room double-blind peer-review bundler for MedBench Audit (Sprint 4).

Exports strictly the 12 CC-BY-clean Parquet tables (zero ``fact_scores_index``),
deterministic ``engine/``, ``tests/``, ``scripts/build_paper_figures.py``,
anonymized ``README_BLIND.md``, and anonymized ``croissant_blind.json``.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

CC_BY_TABLES: tuple[str, ...] = (
    "dim_models",
    "dim_benchmarks",
    "dim_source",
    "dim_aims_packages",
    "dim_governance_crosswalk",
    "fact_scores_open",
    "fact_coverage_gap",
    "fact_judge_calibration",
    "fact_item_telemetry",
    "fact_risk_control",
    "fact_safety_and_process",
    "fact_human_ai_trials",
)

FORBIDDEN_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"malhotra,\s*chetanya", "[ANONYMIZED_FOR_REVIEW]"),
    (r"chetanya\s+malhotra", "[ANONYMIZED_FOR_REVIEW]"),
    (r"chetanyamalhotra", "[ANONYMIZED_FOR_REVIEW]"),
    (r"malhotra\d{4}[a-z0-9_-]*", "anonymous2026benchmarkaudit"),
    (r"\bmalhotra\b", "[ANONYMIZED]"),
    (r"\bchetanya\b", "[ANONYMIZED]"),
    (r"medbenchaudit\.org", "example.invalid"),
    (r"medbenchaudit", "[ANONYMIZED_FOR_REVIEW]"),
    (r"orcid\.org/[^\s\"'<>)]*", "https://example.invalid/anonymized"),
    (r"linkedin\.com/[^\s\"'<>)]*", "https://example.invalid/anonymized"),
    (
        r"10\.5281/zenodo\.(?:25690437|25492189|25485733|25448287|25037360|25146446|25037361)",
        "10.0000/anonymized",
    ),
    (r"25690437|25492189|25485733|25448287|25037360|25146446|25037361", "00000000"),
    (r"10\.17605/osf\.io/jzdvn", "10.0000/anonymized"),
    (r"jzdvn", "ANON"),
    (r"[A-Za-z0-9._%+-]+@gmail\.com", "anon@example.invalid"),
)

_TEXT_EXTS = {".py", ".md", ".json", ".toml", ".yml", ".yaml", ".txt", ".tex", ".csv"}
FORBIDDEN_CHECK_RE = re.compile(
    r"(malhotra|chetanya|medbenchaudit|medbenchaudit\.org|"
    r"orcid\.org|linkedin\.com|25690437|25492189|25485733|25448287|"
    r"25037360|25146446|25037361|jzdvn|@gmail\.com)",
    re.I,
)


def _scrub_text(text: str) -> str:
    out = text
    for pat, repl in FORBIDDEN_PATTERNS:
        out = re.sub(pat, repl, out, flags=re.I)
    return out


def export_blind_bundle(*, repo_root: Path, out_dir: Path) -> dict[str, Any]:
    """Build anonymized double-blind review directory and verify zero leaks."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy core code & tests
    shutil.copytree(
        repo_root / "engine",
        out_dir / "engine",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copytree(
        repo_root / "tests",
        out_dir / "tests",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    (out_dir / "scripts").mkdir(exist_ok=True)
    fig_script = repo_root / "scripts" / "build_paper_figures.py"
    if fig_script.exists():
        shutil.copy2(fig_script, out_dir / "scripts" / "build_paper_figures.py")
    shutil.copy2(repo_root / "pyproject.toml", out_dir / "pyproject.toml")

    # Copy strictly the 12 CC-BY-clean Parquet files (zero fact_scores_index)
    v3_src = repo_root / "web" / "public" / "api" / "v3"
    wh_src = v3_src / "warehouse"
    wh_dst = out_dir / "data" / "warehouse"
    wh_dst.mkdir(parents=True, exist_ok=True)
    for tname in CC_BY_TABLES:
        shutil.copy2(wh_src / f"{tname}.parquet", wh_dst / f"{tname}.parquet")
    for jf in ("irt_rasch.json", "sprint3_telemetry.json", "governance_crosswalk.json"):
        shutil.copy2(v3_src / jf, out_dir / "data" / jf)

    # Anonymized Croissant 1.0 + RAI manifest
    croissant_src = json.loads((v3_src / "croissant.json").read_text(encoding="utf-8"))
    (out_dir / "croissant_blind.json").write_text(
        _scrub_text(json.dumps(croissant_src, indent=2, ensure_ascii=False) + "\n"),
        encoding="utf-8",
    )

    readme = (
        "# Anonymous Double-Blind Review Artifact\n\n"
        "Contains strictly the 12 CC-BY-4.0 redistributable Parquet tables "
        "(`fact_scores_index.parquet` is excluded), statistical engines (`engine/`), "
        "unit tests (`tests/`), and `scripts/build_paper_figures.py`.\n"
    )
    (out_dir / "README_BLIND.md").write_text(readme, encoding="utf-8")

    # Scrub all text files
    file_count = 0
    for path in out_dir.rglob("*"):
        if not path.is_file():
            continue
        file_count += 1
        if path.suffix.lower() in _TEXT_EXTS:
            raw = path.read_text(encoding="utf-8", errors="ignore")
            path.write_text(_scrub_text(raw), encoding="utf-8")

    # Clean-room verification scan (text files + Parquet string columns)
    leaks: list[str] = []
    has_index_parquet = any("fact_scores_index" in p.name for p in out_dir.rglob("*"))
    import pyarrow.parquet as pq

    for path in out_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in _TEXT_EXTS:
            txt = path.read_text(encoding="utf-8", errors="ignore")
            for m in FORBIDDEN_CHECK_RE.finditer(txt):
                leaks.append(f"{path.relative_to(out_dir)}: {m.group(0)}")
        elif path.suffix.lower() == ".parquet":
            tbl = pq.read_table(path)
            for col in tbl.column_names:
                for val in tbl[col].to_pylist():
                    if isinstance(val, str) and FORBIDDEN_CHECK_RE.search(val):
                        leaks.append(f"{path.relative_to(out_dir)}[{col}]: {val[:60]}")

    return {
        "out_dir": str(out_dir),
        "file_count": file_count,
        "cc_by_tables_copied": len(CC_BY_TABLES),
        "has_fact_scores_index": has_index_parquet,
        "leaked_identifiers": len(leaks),
        "leak_samples": leaks[:10],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Export clean-room double-blind review bundle")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("dist_blind/medbench-audit-blind-v4"),
        help="Target output directory",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    manifest = export_blind_bundle(repo_root=repo_root, out_dir=args.out)
    print(json.dumps(manifest, indent=2))
    return 0 if manifest["leaked_identifiers"] == 0 and not manifest["has_fact_scores_index"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
