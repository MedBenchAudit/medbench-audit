"""Regression tests for cross-OS LF line endings and deterministic rebuild parity."""

from __future__ import annotations

import hashlib
from pathlib import Path

from engine.exports import build_audit_lockfile, build_compiled, write_outputs
from engine.schemas import load_registry

REPO_ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".csv", ".json", ".md", ".svg", ".txt", ".xml", ".sql", ".yml", ".ipynb", ".r"}


def _sha256_tree(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES:
            rel = str(p.relative_to(root)).replace("\\", "/")
            hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def test_zero_crlf_in_public_and_reports() -> None:
    crlf_hits: list[str] = []
    for folder in ("web/public", "reports"):
        base = REPO_ROOT / folder
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES:
                if b"\r\n" in p.read_bytes():
                    crlf_hits.append(str(p.relative_to(REPO_ROOT)).replace("\\", "/"))
    assert crlf_hits == [], f"Found CRLF byte sequences in: {crlf_hits}"


def test_consecutive_builds_produce_identical_lf_sha256(tmp_path: Path) -> None:
    reg = load_registry(REPO_ROOT / "registry")
    compiled, scenarios_bundle = build_compiled(reg)

    out1 = tmp_path / "build1"
    out2 = tmp_path / "build2"
    write_outputs(
        compiled,
        scenarios_bundle,
        out1,
        registry=reg,
        registry_dir=REPO_ROOT / "registry",
    )
    write_outputs(
        compiled,
        scenarios_bundle,
        out2,
        registry=reg,
        registry_dir=REPO_ROOT / "registry",
    )

    h1 = _sha256_tree(out1)
    h2 = _sha256_tree(out2)
    assert h1 == h2

    # Ensure every newly written text/data file uses pure LF (no CRLF)
    crlf_new = [
        str(p.relative_to(out1)).replace("\\", "/")
        for p in sorted(out1.rglob("*"))
        if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES and b"\r\n" in p.read_bytes()
    ]
    assert crlf_new == [], f"Engine emitted CRLF in: {crlf_new}"


def test_lockfile_registry_hash_invariant_without_git(tmp_path: Path) -> None:
    import shutil

    reg_copy = tmp_path / "registry"
    shutil.copytree(REPO_ROOT / "registry", reg_copy)
    reg_real = load_registry(REPO_ROOT / "registry")
    compiled_real, _ = build_compiled(reg_real)

    lock_with_git = build_audit_lockfile(REPO_ROOT / "registry", reg_real, compiled_real)
    lock_no_git = build_audit_lockfile(reg_copy, reg_real, compiled_real)

    assert lock_no_git["git_commit"] == "unknown"
    assert lock_no_git["registry_tree_sha256"] == lock_with_git["registry_tree_sha256"]
    assert lock_no_git["files"] == lock_with_git["files"]
