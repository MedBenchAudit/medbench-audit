"""1-command deterministic paper figure (SVG) & LaTeX table generator (Sprint 4).

Reads strictly from ``web/public/api/v3/`` artifacts (zero hardcoded numbers,
zero heavy plotting deps, deterministic pure-Python vector SVGs outside ``web/dist/``).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq


def _bar_svg(title: str, subtitle: str, items: list[tuple[str, float, str]]) -> str:
    w, h = 680, 290
    pad_l, pad_r, pad_t, pad_b = 200, 70, 56, 32
    max_v = max((v for _, v, _ in items), default=1.0) or 1.0
    row_h = max(24, min(38, (h - pad_t - pad_b) // max(len(items), 1)))
    bars: list[str] = []
    for i, (label, val, color) in enumerate(items):
        y = pad_t + i * row_h
        bw = (val / max_v) * (w - pad_l - pad_r)
        bars.append(
            f'<text x="{pad_l - 10}" y="{y + row_h * 0.62:.1f}" text-anchor="end"'
            f' font-family="sans-serif" font-size="11" fill="#1E293B">{label}</text>'
            f'<rect x="{pad_l}" y="{y + 4}" width="{bw:.1f}" height="{row_h - 10}"'
            f' rx="3" fill="{color}"/>'
            f'<text x="{pad_l + bw + 6:.1f}" y="{y + row_h * 0.62:.1f}"'
            f' font-family="monospace" font-size="11" fill="#0F172A">{val:g}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
        f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>'
        f'<text x="20" y="24" font-family="sans-serif" font-size="14" font-weight="700"'
        f' fill="#08131A">{title}</text>'
        f'<text x="20" y="42" font-family="sans-serif" font-size="11"'
        f' fill="#475569">{subtitle}</text>' + "".join(bars) + "</svg>\n"
    )


def build_paper_artifacts(*, repo_root: Path, out_dir: Path) -> dict[str, Any]:
    """Generate 5 deterministic SVG figures, ``tables.tex``, and ``paper_numbers.json``."""
    v3_dir = repo_root / "web" / "public" / "api" / "v3"
    wh_dir = v3_dir / "warehouse"
    out_dir.mkdir(parents=True, exist_ok=True)

    idx = json.loads((v3_dir / "index.json").read_text(encoding="utf-8"))
    dq = json.loads((v3_dir / "dq_report.json").read_text(encoding="utf-8"))
    cc = json.loads((v3_dir / "clean_core.json").read_text(encoding="utf-8"))
    irt = json.loads((v3_dir / "irt_rasch.json").read_text(encoding="utf-8"))
    s3 = json.loads((v3_dir / "sprint3_telemetry.json").read_text(encoding="utf-8"))
    sp = dq["sparsity_summary"]
    lp = dq["license_partition"]
    sc = idx["summary_counts"]

    # Fig 1: Matrix Sparsity & Density Across 3 Scopes
    fig1 = _bar_svg(
        "Fig 1. Clinical AI Matrix Density (% Observed, Zero Imputation)",
        (
            f"Snapshot {idx['data_as_of']} · {sc['models_total']} tracked models · "
            f"{sc['active_benchmarks_total']} active suites"
        ),
        [
            (
                "Tracked Active (112x35)",
                float(cc["tracked_active_frame"]["density_pct"]),
                "#64748B",
            ),
            ("Scored Models (Nx35)", float(cc["global_archive"]["density_pct"]), "#0EA5E9"),
            ("Frontier Clean Core", float(cc["frontier_clean_core"]["density_pct"]), "#0A8A7E"),
        ],
    )
    (out_dir / "fig1_sparsity_coverage.svg").write_text(fig1, encoding="utf-8")

    # Fig 2: 1PL MAP-IRT Placement & MNAR Uncertainty Summary
    m_irt = irt["irt_1pl_map"]
    fig2 = _bar_svg(
        "Fig 2. 1PL MAP-IRT Placement Gate (Observed-Only, Laplace SE)",
        (
            f"Spearman rho vs Bradley-Terry v2 = {m_irt['spearman_vs_bt_v2']} · "
            f"median SE = {m_irt['median_theta_se']}"
        ),
        [
            ("PLACED (2-core)", float(m_irt["placed_count"]), "#0A8A7E"),
            ("UNPLACED (sparse)", float(m_irt["unplaced_count"]), "#D97706"),
            ("Observed Cells", float(m_irt["n_observed_cells"]), "#0284C7"),
        ],
    )
    (out_dir / "fig2_irt_vs_bt_mnar.svg").write_text(fig2, encoding="utf-8")

    # Fig 3: Kotte LTT Deferral Feasibility at alpha=0.05
    k05 = s3["kotte_verdicts"]["alpha_0.05"]
    fig3 = _bar_svg(
        "Fig 3. Kotte Deferral Feasibility Verdicts (alpha=0.05, beta=0.20)",
        f"Canonical pairs evaluated = {sum(k05.values())}",
        [
            ("ANSWERING_ALL_MEETS", float(k05.get("ANSWERING_ALL_MEETS_ALPHA", 0)), "#059669"),
            ("NEEDS_CALIBRATION", float(k05.get("NEEDS_ITEM_CALIBRATION", 0)), "#D97706"),
            ("PROVABLY_IMPOSSIBLE", float(k05.get("PROVABLY_IMPOSSIBLE", 0)), "#DC2626"),
            ("NOT_APPLICABLE", float(k05.get("NOT_APPLICABLE_METRIC", 0)), "#64748B"),
        ],
    )
    (out_dir / "fig3_kotte_ltt_feasibility.svg").write_text(fig3, encoding="utf-8")

    # Fig 4: Judge Debiasing & License Partition Status
    jc = s3["judge_calibration_status_counts"]
    fig4 = _bar_svg(
        "Fig 4. Autorater Calibration & License Partition Counts",
        "Zero fabricated clinician confusion counts; TOS boards quarantined",
        [
            ("UNCALIBRATED_JUDGE", float(jc.get("UNCALIBRATED_JUDGE_OBSERVED", 0)), "#DC2626"),
            ("OPEN_CC_BY Scores", float(lp["open_cc_by_count"]), "#059669"),
            ("INDEX_ONLY Scores", float(lp["attributed_index_only_count"]), "#64748B"),
        ],
    )
    (out_dir / "fig4_judge_debiasing_crisis.svg").write_text(fig4, encoding="utf-8")

    # Fig 5: Quarantined Safety, Telemetry & Governance Tables
    n_gov = pq.read_table(wh_dir / "dim_governance_crosswalk.parquet").num_rows
    fig5 = _bar_svg(
        "Fig 5. Non-Scalar Telemetry & Governance Warehouse Rows",
        "Safety & Human-AI RCT tables strictly quarantined from composite index",
        [
            (
                "fact_item_telemetry",
                float(s3["table_row_counts"]["fact_item_telemetry"]),
                "#0EA5E9",
            ),
            ("dim_governance_xwalk", float(n_gov), "#0A8A7E"),
            (
                "fact_safety_process",
                float(s3["table_row_counts"]["fact_safety_and_process"]),
                "#D97706",
            ),
            (
                "fact_human_ai_trials",
                float(s3["table_row_counts"]["fact_human_ai_trials"]),
                "#7C3AED",
            ),
        ],
    )
    (out_dir / "fig5_safety_process_teaming.svg").write_text(fig5, encoding="utf-8")

    cr_did = irt["cluster_robust_did"]
    tables_tex = "\n".join(
        [
            "% Auto-generated by scripts/build_paper_figures.py — do not hand-edit.",
            "\\begin{tabular}{lr}",
            "\\hline",
            "Metric & Value \\\\",
            "\\hline",
            (
                f"Active Benchmarks (Scored) & {sc['active_benchmarks_total']}"
                f" ({sc['scored_benchmarks_count']}) \\\\"
            ),
            f"Tracked Models & {sc['models_total']} \\\\",
            (
                f"Score Records (Canonical Pairs) & {sc['scores_total']}"
                f" ({sc['canonical_pairs_total']}) \\\\"
            ),
            f"Scored Frame Density (\\%) & {sp['scored_density_pct']:.2f} \\\\",
            (
                "Frontier Clean Core Density (\\%) & "
                f"{cc['frontier_clean_core']['density_pct']:.2f} \\\\"
            ),
            f"1PL MAP-IRT vs BT v2 Spearman $\\rho$ & {m_irt['spearman_vs_bt_v2']} \\\\",
            f"Cluster-Robust DiD Lift (pp) & {cr_did['lift_pp']} \\\\",
            f"Cluster-Robust DiD SE (pp) & {cr_did['conservative_cluster_se']} \\\\",
            (
                "Kotte Provably Impossible ($\\alpha=0.05$) & "
                f"{k05.get('PROVABLY_IMPOSSIBLE', 0)} \\\\"
            ),
            f"Uncalibrated LLM-Judged Suites & {jc.get('UNCALIBRATED_JUDGE_OBSERVED', 0)} \\\\",
            f"Governance Crosswalk Clauses & {n_gov} \\\\",
            "\\hline",
            "\\end{tabular}",
            "",
        ]
    )
    (out_dir / "tables.tex").write_text(tables_tex, encoding="utf-8")

    numbers = {
        "schema_version": idx["schema_version"],
        "data_as_of": idx["data_as_of"],
        "registry_tree_sha256": idx["registry_tree_sha256"],
        "summary_counts": sc,
        "license_partition": lp,
        "sparsity_summary": sp,
        "irt_spearman_vs_bt_v2": m_irt["spearman_vs_bt_v2"],
        "cluster_robust_did": cr_did,
        "kotte_alpha_0_05": k05,
        "governance_crosswalk_rows": n_gov,
    }
    (out_dir / "paper_numbers.json").write_text(
        json.dumps(numbers, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return {
        "out_dir": str(out_dir),
        "figures": [
            "fig1_sparsity_coverage.svg",
            "fig2_irt_vs_bt_mnar.svg",
            "fig3_kotte_ltt_feasibility.svg",
            "fig4_judge_debiasing_crisis.svg",
            "fig5_safety_process_teaming.svg",
        ],
        "tables": "tables.tex",
        "numbers": "paper_numbers.json",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build deterministic paper SVGs and LaTeX tables")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("reports/paper_artifacts_v4"),
        help="Output directory outside web/dist/",
    )
    args = parser.parse_args()
    res = build_paper_artifacts(repo_root=Path(__file__).resolve().parent.parent, out_dir=args.out)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
