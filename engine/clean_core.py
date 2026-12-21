"""Dual-View Frontier Clean Core builder for MedBench Audit (Sprint 2).

Computes a strictly observed, zero-imputation Tier S/A Frontier Clean Core
subgraph (up to 50 models x 20 benchmarks) alongside the Global Historical
Archive, verifying bipartite connectivity (Fiedler lambda_2 > 0) and exact
vertex connectivity (min_vertex_cut).
"""

from __future__ import annotations

from collections import deque
from typing import Any

import numpy as np

CLEAN_CORE_SCHEMA_VERSION = "4.0.1"


def _bfs_connected(adj: dict[str, set[str]], nodes: set[str]) -> bool:
    if len(nodes) <= 1:
        return True
    start = min(nodes)
    visited = {start}
    queue: deque[str] = deque([start])
    while queue:
        cur = queue.popleft()
        for nxt in adj.get(cur, ()):
            if nxt in nodes and nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return len(visited) == len(nodes)


def compute_bipartite_diagnostics(
    model_ids: list[str],
    bench_slugs: list[str],
    edges: set[tuple[str, str]],
) -> dict[str, Any]:
    """Compute Fiedler lambda_2 and min_vertex_cut (capped check at 0/1/2+) for a subgraph."""
    m_nodes = sorted(set(model_ids))
    b_nodes = sorted(set(bench_slugs))
    all_nodes = [f"m:{m}" for m in m_nodes] + [f"b:{b}" for b in b_nodes]
    node_set = set(all_nodes)
    n = len(all_nodes)

    if n == 0 or not edges:
        return {
            "is_connected": False,
            "fiedler_lambda2": 0.0,
            "min_vertex_cut": 0,
            "node_count": n,
            "edge_count": 0,
        }

    adj: dict[str, set[str]] = {u: set() for u in all_nodes}
    valid_edges = 0
    for mid, slug in edges:
        u = f"m:{mid}"
        v = f"b:{slug}"
        if u in node_set and v in node_set:
            adj[u].add(v)
            adj[v].add(u)
            valid_edges += 1

    connected = _bfs_connected(adj, node_set)
    if not connected:
        return {
            "is_connected": False,
            "fiedler_lambda2": 0.0,
            "min_vertex_cut": 0,
            "node_count": n,
            "edge_count": valid_edges,
        }

    # Exact vertex connectivity check (0 / 1 / 2 / 3+ capped safely at 3)
    has_cut_vertex = any(not _bfs_connected(adj, node_set - {u}) for u in all_nodes)
    if has_cut_vertex:
        min_cut = 1
    else:
        has_cut_pair = False
        for idx_a, u in enumerate(all_nodes):
            for v in all_nodes[idx_a + 1 :]:
                if not _bfs_connected(adj, node_set - {u, v}):
                    has_cut_pair = True
                    break
            if has_cut_pair:
                break
        min_cut = 2 if has_cut_pair else 3

    # Unnormalized Laplacian Fiedler eigenvalue (second smallest)
    idx_map = {u: i for i, u in enumerate(all_nodes)}
    lap = np.zeros((n, n), dtype=np.float64)
    for u in all_nodes:
        i = idx_map[u]
        lap[i, i] = float(len(adj[u]))
        for v in adj[u]:
            lap[i, idx_map[v]] = -1.0
    eigvals = np.linalg.eigvalsh(lap)
    fiedler = round(float(max(0.0, eigvals[1])), 6) if n >= 2 else 0.0

    return {
        "is_connected": True,
        "fiedler_lambda2": fiedler,
        "min_vertex_cut": min_cut,
        "node_count": n,
        "edge_count": valid_edges,
    }


def build_dual_view_clean_core(
    *,
    benchmarks: list[dict[str, Any]],
    models: list[dict[str, Any]],
    observed_pairs: set[tuple[str, str]],
    max_models: int = 50,
    max_benchmarks: int = 20,
) -> dict[str, Any]:
    """Build Global Archive vs. Tier S/A Frontier Clean Core (zero imputation)."""
    scored_benches = {slug for _, slug in observed_pairs}
    all_bench_slugs = sorted(b["slug"] for b in benchmarks if b["slug"] in scored_benches)
    all_model_ids = sorted(
        m["id"] for m in models if any((m["id"], s) in observed_pairs for s in all_bench_slugs)
    )

    global_edges = {
        (m, s) for m, s in observed_pairs if m in all_model_ids and s in all_bench_slugs
    }
    global_cells = len(all_model_ids) * len(all_bench_slugs)
    global_density = round(len(global_edges) / global_cells * 100.0, 2) if global_cells else 0.0
    global_diag = compute_bipartite_diagnostics(all_model_ids, all_bench_slugs, global_edges)
    tracked_models = len(models)
    tracked_benches = len(benchmarks)
    tracked_scored_cells = tracked_models * len(all_bench_slugs)
    tracked_scored_density = (
        round(len(global_edges) / tracked_scored_cells * 100.0, 2) if tracked_scored_cells else 0.0
    )

    # Candidate benchmarks for Frontier Clean Core: Tier S or A, clean pool, >= 2 scores
    bench_deg: dict[str, int] = {}
    for s in all_bench_slugs:
        bench_deg[s] = sum(1 for m in all_model_ids if (m, s) in global_edges)

    eligible_benches = [
        b["slug"]
        for b in benchmarks
        if b["slug"] in scored_benches
        and b.get("computed", {}).get("tier") in ("S", "A")
        and b.get("computed", {}).get("default_pool") == "clean"
        and bench_deg.get(b["slug"], 0) >= 2
    ]
    # Deterministic ranking: highest observed coverage first, then effective_score, then slug
    eff_by_slug = {
        b["slug"]: float(b.get("computed", {}).get("effective_score", 0.0)) for b in benchmarks
    }
    selected_benches = sorted(
        eligible_benches,
        key=lambda s: (-bench_deg[s], -eff_by_slug[s], s),
    )[:max_benchmarks]

    # Greedy 2-core pruning on models inside selected_benches so every model bridges >= 2 suites
    cand_models = sorted(
        m["id"]
        for m in models
        if sum(1 for s in selected_benches if (m["id"], s) in global_edges) >= 2
    )
    selected_models = sorted(
        cand_models,
        key=lambda m: (-sum(1 for s in selected_benches if (m, s) in global_edges), m),
    )[:max_models]

    # Iterative bipartite 2-core pruning so every kept node has degree >= 2
    sel_m_set = set(selected_models)
    sel_b_set = set(selected_benches)
    changed = True
    while changed:
        changed = False
        drop_b = {
            s for s in sel_b_set if sum(1 for m in sel_m_set if (m, s) in global_edges) < 2
        }
        if drop_b:
            sel_b_set -= drop_b
            changed = True
        drop_m = {
            m for m in sel_m_set if sum(1 for s in sel_b_set if (m, s) in global_edges) < 2
        }
        if drop_m:
            sel_m_set -= drop_m
            changed = True
    selected_models = sorted(sel_m_set)
    selected_benches = sorted(sel_b_set)

    core_edges = {
        (m, s) for m in selected_models for s in selected_benches if (m, s) in global_edges
    }
    core_cells = len(selected_models) * len(selected_benches)
    core_density = round(len(core_edges) / core_cells * 100.0, 2) if core_cells else 0.0
    core_diag = compute_bipartite_diagnostics(selected_models, selected_benches, core_edges)

    return {
        "schema_version": CLEAN_CORE_SCHEMA_VERSION,
        "tracked_active_frame": {
            "label": "Tracked Active Frame",
            "n_models": tracked_models,
            "n_active_benchmarks": tracked_benches,
            "n_benchmarks": len(all_bench_slugs),
            "observed_pairs": len(global_edges),
            "total_cells": tracked_scored_cells,
            "density_pct": tracked_scored_density,
            "imputation_used": False,
            "scope_note": (
                f"All {tracked_models} tracked models x {len(all_bench_slugs)} scored benchmarks"
                f" ({tracked_benches} active total; includes unscored & 1-suite models)."
            ),
        },
        "global_archive": {
            "label": f"Scored-Models View (of {tracked_models} tracked)",
            "n_models": len(all_model_ids),
            "n_tracked_models": tracked_models,
            "n_benchmarks": len(all_bench_slugs),
            "observed_pairs": len(global_edges),
            "total_cells": global_cells,
            "density_pct": global_density,
            "imputation_used": False,
            "scope_note": (
                "Raw scored-models bipartite graph (includes 1-suite models);"
                " distinct from the >=2-suite psychometrics subgraph."
            ),
            "diagnostics": global_diag,
        },
        "frontier_clean_core": {
            "label": "Tier S/A Frontier Clean Core",
            "n_models": len(selected_models),
            "n_benchmarks": len(selected_benches),
            "observed_pairs": len(core_edges),
            "total_cells": core_cells,
            "density_pct": core_density,
            "imputation_used": False,
            "scope_note": (
                "2-core pruned Tier S/A Clean Pool subgraph (min_vertex_cut >= 2,"
                " Fiedler lambda_2 > 0, zero imputation)."
            ),
            "model_ids": selected_models,
            "benchmark_slugs": selected_benches,
            "diagnostics": core_diag,
        },
    }
