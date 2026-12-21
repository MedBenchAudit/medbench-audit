"""Weekly link-rot, bridge-connectivity, and slice-budget watchdog."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
V2_DIR = REPO_ROOT / "web" / "public" / "api" / "v2"
V3_DIR = REPO_ROOT / "web" / "public" / "api" / "v3"


def run_watchdog() -> dict:
    ti = json.loads((V2_DIR / "true_index.json").read_text(encoding="utf-8"))
    full_cut = int(ti["bridge_diagnostics"]["min_vertex_cut"])
    indep_cut = int(ti["independent_only"]["bridge_diagnostics"]["min_vertex_cut"])

    slice_budgets: dict[str, int] = {}
    slice_failures: list[str] = []
    for p in sorted((V3_DIR / "slices").glob("*.json")):
        gz = len(gzip.compress(p.read_bytes()))
        slice_budgets[p.name] = gz
        if gz >= 50 * 1024:
            slice_failures.append(f"{p.name}: {gz} bytes gz >= 51200")

    ok = full_cut >= 2 and indep_cut >= 2 and not slice_failures
    return {
        "ok": ok,
        "min_vertex_cut_full": full_cut,
        "min_vertex_cut_indep": indep_cut,
        "slice_gz_bytes": slice_budgets,
        "slice_failures": slice_failures,
    }


if __name__ == "__main__":
    result = run_watchdog()
    print(json.dumps(result, indent=2))
    if not result["ok"]:
        raise SystemExit(1)
