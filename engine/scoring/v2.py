"""Clinical True Index v2: scale-invariant Bradley-Terry, bridge diagnostics, LOBO & CIs."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.stats import kendalltau, spearmanr

from engine.scoring.v1 import COVERAGE_FLOOR, MIN_MODELS_FOR_NORM, TIER_WEIGHTS

MIN_CLEAN_SUITES_FOR_RANK: int = COVERAGE_FLOOR
BT_PRIOR_EPSILON: float = 0.5
BT_MAX_ITER: int = 500
BT_TOL: float = 1e-9
BOOTSTRAP_SEED: int = 42
V2_BOOTSTRAP_B: int = 1000


@dataclass(frozen=True)
class BenchmarkV2View:
    slug: str
    tier: str
    privacy: float
    health_status: str
    contaminated: bool
    verification_status: str
    exclude_from_true_index_pool: bool = False
    parent_benchmark: str | None = None


@dataclass(frozen=True)
class ModelV2View:
    id: str
    name: str
    open_weight: bool
    min_vram_gb: int | None


@dataclass(frozen=True)
class ScoreV2View:
    model_id: str
    benchmark_slug: str
    raw_score: float
    run_type: str
    verification_source: str
    evaluated_at: str
    n_runs: int
    verification_status: str
    length_adjusted_score: float | None = None
    harness_range_pp: float | None = None


@dataclass(frozen=True)
class RegistryV2View:
    benchmarks: dict[str, BenchmarkV2View]
    models: dict[str, ModelV2View]
    scores: list[ScoreV2View]


def _build_pairwise_matrices(
    model_ids: list[str],
    bench_scores: dict[str, dict[str, float]],
    bench_weights: dict[str, float],
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Build per-benchmark scale-invariant pairwise win and comparison matrices."""
    n = len(model_ids)
    idx_of = {mid: i for i, mid in enumerate(model_ids)}
    per_w: dict[str, np.ndarray] = {}
    per_n: dict[str, np.ndarray] = {}

    for slug in sorted(bench_scores.keys()):
        scores_b = {mid: val for mid, val in bench_scores[slug].items() if mid in idx_of}
        if len(scores_b) < MIN_MODELS_FOR_NORM:
            continue
        vals = np.asarray(list(scores_b.values()), dtype=np.float64)
        std_b = float(vals.std(ddof=0))
        weight = float(bench_weights[slug])

        w_mat = np.zeros((n, n), dtype=np.float64)
        n_mat = np.zeros((n, n), dtype=np.float64)
        mids_b = sorted(scores_b.keys())
        for i_pos, mi in enumerate(mids_b):
            idx_i = idx_of[mi]
            si = float(scores_b[mi])
            for mj in mids_b[i_pos + 1 :]:
                idx_j = idx_of[mj]
                sj = float(scores_b[mj])
                if std_b > 1e-12:
                    z = max(-40.0, min(40.0, (si - sj) / std_b))
                    y_ij = 1.0 / (1.0 + math.exp(-z))
                else:
                    y_ij = 0.5
                w_mat[idx_i, idx_j] += weight * y_ij
                w_mat[idx_j, idx_i] += weight * (1.0 - y_ij)
                n_mat[idx_i, idx_j] += weight
                n_mat[idx_j, idx_i] += weight

        per_w[slug] = w_mat
        per_n[slug] = n_mat

    return per_w, per_n


def _solve_bt_from_matrices(
    w_mat: np.ndarray,
    n_mat: np.ndarray,
    prior_epsilon: float = BT_PRIOR_EPSILON,
    max_iter: int = BT_MAX_ITER,
    tol: float = BT_TOL,
) -> tuple[list[float], int, bool]:
    """Solve regularized Bradley-Terry MM equations from pairwise matrices."""
    n = w_mat.shape[0]
    if n == 0:
        return [], 0, True
    if n == 1:
        return [0.0], 0, True

    wins = w_mat.sum(axis=1) + 0.5 * prior_epsilon
    p = np.ones(n, dtype=np.float64)
    prev_theta = np.zeros(n, dtype=np.float64)
    converged = False
    iterations = 0

    for it in range(1, max_iter + 1):
        iterations = it
        p_sum = p[:, None] + p[None, :]
        np.fill_diagonal(p_sum, 1.0)
        denom_mat = n_mat / p_sum
        np.fill_diagonal(denom_mat, 0.0)
        denom = denom_mat.sum(axis=1) + (prior_epsilon / (p + 1.0))
        p_new = wins / denom
        theta = np.log(p_new)
        theta -= float(theta.mean())
        p = np.exp(theta)
        delta = float(np.max(np.abs(theta - prev_theta)))
        prev_theta = theta
        if delta < tol:
            converged = True
            break

    return [float(x) for x in prev_theta], iterations, converged


def _theta_to_index(theta: float) -> float:
    return round(100.0 / (1.0 + math.exp(-theta)), 2)


def fit_bradley_terry(
    model_ids: list[str],
    bench_scores: dict[str, dict[str, float]],
    bench_weights: dict[str, float],
    prior_epsilon: float = BT_PRIOR_EPSILON,
    max_iter: int = BT_MAX_ITER,
    tol: float = BT_TOL,
) -> tuple[dict[str, float], dict[str, float], int, bool]:
    """Fit scale-invariant Bradley-Terry log-abilities and 0-100 Clinical True Index v2."""
    ordered = sorted(model_ids)
    n = len(ordered)
    if n == 0:
        return {}, {}, 0, True
    if n == 1:
        return {ordered[0]: 0.0}, {ordered[0]: 50.0}, 0, True

    per_w, per_n = _build_pairwise_matrices(ordered, bench_scores, bench_weights)
    w_total = sum(per_w.values(), start=np.zeros((n, n), dtype=np.float64))
    n_total = sum(per_n.values(), start=np.zeros((n, n), dtype=np.float64))
    thetas_list, iterations, converged = _solve_bt_from_matrices(
        w_total, n_total, prior_epsilon=prior_epsilon, max_iter=max_iter, tol=tol
    )
    thetas = {mid: round(th, 6) for mid, th in zip(ordered, thetas_list, strict=True)}
    indices = {mid: _theta_to_index(th) for mid, th in zip(ordered, thetas_list, strict=True)}
    return thetas, indices, iterations, converged


def _exact_vertex_connectivity(
    nodes: list[tuple[str, str]], adj: dict[tuple[str, str], set[tuple[str, str]]]
) -> int:
    """Compute exact vertex connectivity kappa(G) via unit-capacity node splitting."""
    n = len(nodes)
    idx_of = {node: idx for idx, node in enumerate(nodes)}
    best = n - 1
    found_non_adjacent = False

    for i in range(n):
        u = nodes[i]
        for j in range(i + 1, n):
            v = nodes[j]
            if v in adj[u]:
                continue
            found_non_adjacent = True
            source = 2 * i + 1
            sink = 2 * j
            cap: list[dict[int, int]] = [{} for _ in range(2 * n)]
            for k in range(n):
                c_in, c_out = 2 * k, 2 * k + 1
                node_cap = n if (k == i or k == j) else 1
                cap[c_in][c_out] = node_cap
                cap[c_out].setdefault(c_in, 0)
                for nbr in adj[nodes[k]]:
                    m_idx = idx_of[nbr]
                    cap[c_out][2 * m_idx] = n
                    cap[2 * m_idx].setdefault(c_out, 0)

            flow = 0
            while flow < best:
                parent = [-1] * (2 * n)
                parent[source] = source
                q: deque[int] = deque([source])
                while q and parent[sink] == -1:
                    cur = q.popleft()
                    for nxt, rem in cap[cur].items():
                        if rem > 0 and parent[nxt] == -1:
                            parent[nxt] = cur
                            q.append(nxt)
                if parent[sink] == -1:
                    break
                cur = sink
                while cur != source:
                    prev = parent[cur]
                    cap[prev][cur] -= 1
                    cap[cur][prev] += 1
                    cur = prev
                flow += 1
            if flow < best:
                best = flow

    return best if found_non_adjacent else n - 1


def analyze_bipartite_bridges(model_to_benchmarks: dict[str, list[str]]) -> dict[str, Any]:
    """Analyze bipartite connectivity, Fiedler lambda_2, articulation points & min vertex cut."""
    adj: dict[tuple[str, str], set[tuple[str, str]]] = {}
    edge_count = 0
    for mid in sorted(model_to_benchmarks.keys()):
        slugs = sorted(set(model_to_benchmarks[mid]))
        if not slugs:
            continue
        m_node = ("m", mid)
        adj.setdefault(m_node, set())
        for slug in slugs:
            b_node = ("b", slug)
            adj.setdefault(b_node, set())
            if b_node not in adj[m_node]:
                adj[m_node].add(b_node)
                adj[b_node].add(m_node)
                edge_count += 1

    if not adj:
        return {
            "n_models": 0,
            "n_benchmarks": 0,
            "n_edges": 0,
            "connected_components": 0,
            "graph_connected": False,
            "fiedler_value": 0.0,
            "min_vertex_cut": 0,
            "bridge_models": [],
            "bridge_benchmarks": [],
            "weak_bridge_warning": True,
            "diagnostic_note": "No ranked model-benchmark edges available in the Clean Pool.",
        }

    nodes = sorted(adj.keys())
    idx_of = {node: idx for idx, node in enumerate(nodes)}
    n_nodes = len(nodes)
    n_models = sum(1 for k, _ in nodes if k == "m")
    n_benchmarks = sum(1 for k, _ in nodes if k == "b")

    visited: set[tuple[str, str]] = set()
    components = 0
    for start in nodes:
        if start in visited:
            continue
        components += 1
        q: deque[tuple[str, str]] = deque([start])
        visited.add(start)
        while q:
            cur = q.popleft()
            for nxt in sorted(adj[cur]):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)

    graph_connected = components == 1
    if not graph_connected:
        fiedler_value = 0.0
    else:
        a_mat = np.zeros((n_nodes, n_nodes), dtype=np.float64)
        for u in nodes:
            ui = idx_of[u]
            for v in adj[u]:
                a_mat[ui, idx_of[v]] = 1.0
        deg = a_mat.sum(axis=1)
        inv_sqrt = np.diag(1.0 / np.sqrt(deg))
        l_sym = np.eye(n_nodes, dtype=np.float64) - inv_sqrt @ a_mat @ inv_sqrt
        eigvals = np.linalg.eigvalsh(l_sym)
        fiedler_value = round(max(0.0, float(eigvals[1])), 6)

    tin: dict[tuple[str, str], int] = {}
    low: dict[tuple[str, str], int] = {}
    articulation_points: set[tuple[str, str]] = set()
    timer = 0

    def _dfs(u: tuple[str, str], parent: tuple[str, str] | None) -> None:
        nonlocal timer
        timer += 1
        tin[u] = low[u] = timer
        children = 0
        for v in sorted(adj[u]):
            if v == parent:
                continue
            if v in tin:
                low[u] = min(low[u], tin[v])
            else:
                children += 1
                _dfs(v, u)
                low[u] = min(low[u], low[v])
                if parent is not None and low[v] >= tin[u]:
                    articulation_points.add(u)
        if parent is None and children > 1:
            articulation_points.add(u)

    for root in nodes:
        if root not in tin:
            _dfs(root, None)

    bridge_models = sorted(name for kind, name in articulation_points if kind == "m")
    bridge_benchmarks = sorted(name for kind, name in articulation_points if kind == "b")

    if not graph_connected:
        min_vertex_cut = 0
        note = (
            f"Clean Pool bipartite graph is disconnected ({components} components); "
            "cross-component calibration is unreliable."
        )
    elif bridge_models or bridge_benchmarks:
        min_vertex_cut = 1
        bridges = bridge_models + bridge_benchmarks
        note = (
            f"Single-vertex articulation bridge detected (min_vertex_cut = 1): "
            f"{', '.join(bridges)}. Removing any bridge disconnects the Clean Pool graph."
        )
    else:
        min_vertex_cut = _exact_vertex_connectivity(nodes, adj)
        note = (
            f"Clean Pool bipartite graph is {min_vertex_cut}-vertex-connected "
            f"(lambda_2 = {fiedler_value:.4f}) with zero articulation points."
        )

    weak_bridge_warning = (not graph_connected) or (min_vertex_cut <= 1)
    return {
        "n_models": n_models,
        "n_benchmarks": n_benchmarks,
        "n_edges": edge_count,
        "connected_components": components,
        "graph_connected": graph_connected,
        "fiedler_value": fiedler_value,
        "min_vertex_cut": min_vertex_cut,
        "bridge_models": bridge_models,
        "bridge_benchmarks": bridge_benchmarks,
        "weak_bridge_warning": weak_bridge_warning,
        "diagnostic_note": note,
    }


def _clean_pool_slugs(benchmarks: dict[str, BenchmarkV2View]) -> list[str]:
    return [
        slug
        for slug in sorted(benchmarks.keys())
        if not benchmarks[slug].exclude_from_true_index_pool
        and benchmarks[slug].tier in ("S", "A")
        and benchmarks[slug].health_status not in ("SATURATED", "RETIRED")
        and not benchmarks[slug].contaminated
    ]


def _select_v2_scores(
    view: RegistryV2View, clean_slugs: set[str], *, independent_only: bool
) -> dict[tuple[str, str], ScoreV2View]:
    best: dict[tuple[str, str], ScoreV2View] = {}
    for rec in view.scores:
        if rec.model_id not in view.models or rec.benchmark_slug not in clean_slugs:
            continue
        if rec.verification_status == "quarantined":
            continue
        if independent_only and rec.verification_source != "independent_replication":
            continue
        pair = (rec.model_id, rec.benchmark_slug)
        prio = (
            2
            if rec.verification_source == "independent_replication"
            else (1 if rec.verification_source == "benchmark_owner_reported" else 0),
            1 if rec.run_type == "independent" else 0,
            1 if rec.verification_status == "verified" else 0,
            rec.evaluated_at,
            rec.n_runs,
            rec.raw_score,
        )
        prev = best.get(pair)
        if prev is None or prio > (
            2
            if prev.verification_source == "independent_replication"
            else (1 if prev.verification_source == "benchmark_owner_reported" else 0),
            1 if prev.run_type == "independent" else 0,
            1 if prev.verification_status == "verified" else 0,
            prev.evaluated_at,
            prev.n_runs,
            prev.raw_score,
        ):
            best[pair] = rec
    return best


def _rank_bt_vector(
    model_ids: list[str], thetas: list[float], indices: dict[str, float]
) -> dict[str, int]:
    ordered = sorted(
        zip(model_ids, thetas, strict=True),
        key=lambda item: (-indices[item[0]], -item[1], item[0]),
    )
    return {mid: rank for rank, (mid, _) in enumerate(ordered, start=1)}


def _rank_cohort(
    view: RegistryV2View,
    clean_pool: list[str],
    selected: dict[tuple[str, str], ScoreV2View],
    *,
    bootstrap_b: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, list[str]], int, bool, list[str]]:
    """Compute ranked Bradley-Terry models, emerging models, CIs and LOBO diagnostics."""
    # Deduplicate parent vs subset benchmarks per model first
    model_clean_records: dict[str, list[ScoreV2View]] = {}
    for mid in sorted(view.models.keys()):
        raw_recs = [selected[(mid, slug)] for slug in clean_pool if (mid, slug) in selected]
        by_family: dict[str, ScoreV2View] = {}
        for rec in raw_recs:
            parent = view.benchmarks[rec.benchmark_slug].parent_benchmark
            root = parent if parent is not None else rec.benchmark_slug
            if root not in by_family or rec.benchmark_slug == root:
                by_family[root] = rec
        if by_family:
            model_clean_records[mid] = [by_family[k] for k in sorted(by_family.keys())]

    eligible_ids = sorted(
        mid
        for mid, recs in model_clean_records.items()
        if len(recs) >= MIN_CLEAN_SUITES_FOR_RANK
    )

    bench_scores: dict[str, dict[str, float]] = {}
    for mid in eligible_ids:
        for rec in model_clean_records[mid]:
            bench_scores.setdefault(rec.benchmark_slug, {})[mid] = float(rec.raw_score)

    active_benches = sorted(
        slug for slug, mscores in bench_scores.items() if len(mscores) >= MIN_MODELS_FOR_NORM
    )
    bench_weights = {slug: TIER_WEIGHTS[view.benchmarks[slug].tier] for slug in active_benches}

    thetas, indices, iterations, converged = fit_bradley_terry(
        eligible_ids, bench_scores, bench_weights
    )
    base_ranks = _rank_bt_vector(
        eligible_ids, [thetas[mid] for mid in eligible_ids], indices
    )

    n_elig = len(eligible_ids)
    elig_model_to_benches = {
        mid: [r.benchmark_slug for r in model_clean_records[mid]] for mid in eligible_ids
    }

    ci_map: dict[str, tuple[float, float]] = {}
    lobo_map: dict[str, tuple[int, int, int, str | None]] = {}

    if n_elig >= 2 and active_benches:
        per_w, per_n = _build_pairwise_matrices(eligible_ids, bench_scores, bench_weights)
        w_list = [per_w[b] for b in active_benches]
        n_list = [per_n[b] for b in active_benches]
        m_b = len(active_benches)

        rng = np.random.default_rng(BOOTSTRAP_SEED)
        boot_indices = np.zeros((bootstrap_b, n_elig), dtype=np.float64)
        for draw in range(bootstrap_b):
            counts = np.bincount(rng.integers(0, m_b, size=m_b), minlength=m_b)
            w_boot = np.zeros((n_elig, n_elig), dtype=np.float64)
            n_boot = np.zeros((n_elig, n_elig), dtype=np.float64)
            for k, c in enumerate(counts):
                if c > 0:
                    w_boot += float(c) * w_list[k]
                    n_boot += float(c) * n_list[k]
            th_b, _, _ = _solve_bt_from_matrices(w_boot, n_boot)
            boot_indices[draw] = [_theta_to_index(th) for th in th_b]

        for pos, mid in enumerate(eligible_ids):
            lo, hi = np.percentile(boot_indices[:, pos], [2.5, 97.5])
            ci_map[mid] = (round(float(lo), 2), round(float(hi), 2))

        w_total = sum(w_list, start=np.zeros((n_elig, n_elig), dtype=np.float64))
        n_total = sum(n_list, start=np.zeros((n_elig, n_elig), dtype=np.float64))
        lobo_ranks_by_model: dict[str, list[int]] = {mid: [] for mid in eligible_ids}
        best_influence: dict[str, tuple[tuple[int, float], str]] = {}

        for b_idx, drop_slug in enumerate(active_benches):
            th_drop, _, _ = _solve_bt_from_matrices(
                w_total - w_list[b_idx], n_total - n_list[b_idx]
            )
            idx_drop = {
                mid: _theta_to_index(th) for mid, th in zip(eligible_ids, th_drop, strict=True)
            }
            ranks_drop = _rank_bt_vector(eligible_ids, th_drop, idx_drop)
            for mid in eligible_ids:
                r_d = ranks_drop[mid]
                lobo_ranks_by_model[mid].append(r_d)
                r_shift = abs(r_d - base_ranks[mid])
                idx_shift = round(abs(idx_drop[mid] - indices[mid]), 6)
                cand_key = (r_shift, idx_shift)
                if mid not in best_influence or cand_key > best_influence[mid][0]:
                    best_influence[mid] = (cand_key, drop_slug)

        for mid in eligible_ids:
            all_r = lobo_ranks_by_model[mid]
            max_shift = max(abs(r - base_ranks[mid]) for r in all_r)
            lobo_map[mid] = (min(all_r), max(all_r), max_shift, best_influence[mid][1])
    elif n_elig == 1:
        mid = eligible_ids[0]
        ci_map[mid] = (50.0, 50.0)
        lobo_map[mid] = (1, 1, 0, None)

    ranked_rows: list[dict[str, Any]] = []
    for mid in eligible_ids:
        m = view.models[mid]
        recs = model_clean_records[mid]
        harness_ranges = [r.harness_range_pp for r in recs if r.harness_range_pp is not None]
        len_penalties = [
            round(float(r.raw_score - r.length_adjusted_score), 2)
            for r in recs
            if r.length_adjusted_score is not None
        ]
        ci_lo, ci_hi = ci_map[mid]
        l_best, l_worst, l_shift, l_bench = lobo_map[mid]
        ranked_rows.append(
            {
                "model_id": mid,
                "name": m.name,
                "open_weight": m.open_weight,
                "min_vram_gb": m.min_vram_gb,
                "bt_rank": base_ranks[mid],
                "bt_index": indices[mid],
                "theta": thetas[mid],
                "ci_low": ci_lo,
                "ci_high": ci_hi,
                "lobo_best_rank": l_best,
                "lobo_worst_rank": l_worst,
                "lobo_max_rank_shift": l_shift,
                "most_influential_benchmark": l_bench,
                "k_clean": len(recs),
                "independent_clean_count": sum(
                    1 for r in recs if r.verification_source == "independent_replication"
                ),
                "max_harness_range_pp": (
                    round(float(max(harness_ranges)), 2) if harness_ranges else None
                ),
                "length_penalty_observed_pp": (
                    round(float(max(len_penalties)), 2) if len_penalties else None
                ),
                "clean_benchmarks": [r.benchmark_slug for r in recs],
            }
        )
    ranked_rows.sort(key=lambda r: (r["bt_rank"], r["model_id"]))

    emerging_rows = [
        {
            "model_id": mid,
            "name": view.models[mid].name,
            "open_weight": view.models[mid].open_weight,
            "min_vram_gb": view.models[mid].min_vram_gb,
            "k_clean": len(recs),
            "clean_benchmarks": [r.benchmark_slug for r in recs],
            "raw_clean_mean": round(float(np.mean([r.raw_score for r in recs])), 2),
        }
        for mid, recs in sorted(model_clean_records.items())
        if 1 <= len(recs) < MIN_CLEAN_SUITES_FOR_RANK
    ]
    emerging_rows.sort(key=lambda r: (-r["k_clean"], -r["raw_clean_mean"], r["model_id"]))

    return (
        ranked_rows,
        emerging_rows,
        elig_model_to_benches,
        iterations,
        converged,
        active_benches,
    )


def compute_true_index_v2(
    view: RegistryV2View, *, bootstrap_b: int = V2_BOOTSTRAP_B
) -> dict[str, Any]:
    """Compute Clinical True Index v2 rankings, CIs, LOBO bounds & bridge diagnostics."""
    clean_pool = _clean_pool_slugs(view.benchmarks)
    clean_set = set(clean_pool)

    all_selected = _select_v2_scores(view, clean_set, independent_only=False)
    (
        ranked_models,
        emerging_models,
        elig_graph,
        iterations,
        converged,
        active_benches,
    ) = _rank_cohort(view, clean_pool, all_selected, bootstrap_b=bootstrap_b)

    indep_selected = _select_v2_scores(view, clean_set, independent_only=True)
    indep_ranked, indep_emerging, indep_graph, _, _, indep_benches = _rank_cohort(
        view, clean_pool, indep_selected, bootstrap_b=bootstrap_b
    )

    bridge_diagnostics = analyze_bipartite_bridges(elig_graph)

    return {
        "schema_version": 2,
        "method": "scale_invariant_bradley_terry_mm",
        "config": {
            "min_models_for_norm": MIN_MODELS_FOR_NORM,
            "min_clean_suites_for_rank": MIN_CLEAN_SUITES_FOR_RANK,
            "prior_epsilon": BT_PRIOR_EPSILON,
            "tol": BT_TOL,
            "bootstrap_draws": bootstrap_b,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
        "clean_pool": active_benches,
        "convergence": {
            "iterations": iterations,
            "converged": converged,
        },
        "bridge_diagnostics": bridge_diagnostics,
        "ranked_models": ranked_models,
        "emerging_models": emerging_models,
        "independent_only": {
            "clean_pool": indep_benches,
            "ranked_models": indep_ranked,
            "emerging_models": indep_emerging,
            "bridge_diagnostics": analyze_bipartite_bridges(indep_graph),
        },
    }


def compute_v1_vs_v2_diff(
    v1_default_scenario: dict[str, Any], v2_result: dict[str, Any]
) -> dict[str, Any]:
    """Compute Spearman rho, Kendall tau-b, and per-model rank deltas between v1 and v2."""
    v1_ranked = {
        m["model_id"]: m
        for m in v1_default_scenario.get("models", [])
        if m.get("eligible") and m.get("adjusted_rank") is not None
    }
    v2_ranked = {m["model_id"]: m for m in v2_result.get("ranked_models", [])}

    overlap = sorted(set(v1_ranked.keys()) & set(v2_ranked.keys()))
    rows: list[dict[str, Any]] = []
    for mid in overlap:
        r1 = int(v1_ranked[mid]["adjusted_rank"])
        r2 = int(v2_ranked[mid]["bt_rank"])
        rows.append(
            {
                "model_id": mid,
                "name": v2_ranked[mid]["name"],
                "v1_rank": r1,
                "v2_rank": r2,
                "rank_delta": r1 - r2,
                "v1_score": round(float(v1_ranked[mid]["adjusted_index"]), 2),
                "v2_score": round(float(v2_ranked[mid]["bt_index"]), 2),
                "k_clean": int(v2_ranked[mid]["k_clean"]),
            }
        )
    rows.sort(key=lambda r: (r["v2_rank"], r["model_id"]))

    spearman_rho: float | None = None
    kendall_tau_b: float | None = None
    if len(overlap) >= 2:
        v1_ranks = [r["v1_rank"] for r in rows]
        v2_ranks = [r["v2_rank"] for r in rows]
        rho_val = float(spearmanr(v1_ranks, v2_ranks).statistic)
        tau_val = float(kendalltau(v1_ranks, v2_ranks, variant="b").statistic)
        if not math.isnan(rho_val):
            spearman_rho = round(rho_val, 4)
        if not math.isnan(tau_val):
            kendall_tau_b = round(tau_val, 4)

    max_abs_shift = max((abs(r["rank_delta"]) for r in rows), default=0)
    return {
        "schema_version": 2,
        "n_overlap": len(overlap),
        "spearman_rho": spearman_rho,
        "kendall_tau_b": kendall_tau_b,
        "max_abs_rank_shift": max_abs_shift,
        "v1_only_models": sorted(set(v1_ranked.keys()) - set(v2_ranked.keys())),
        "v2_only_models": sorted(set(v2_ranked.keys()) - set(v1_ranked.keys())),
        "models": rows,
    }
