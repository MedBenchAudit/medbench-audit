"""Deterministic 6-axis benchmark scoring, veto caps, Clinical True Index v1 & Exam-Maxxing math."""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

import numpy as np
from scipy.stats import spearmanr

WEIGHTS: dict[str, float] = {
    "privacy": 0.25,
    "originality": 0.20,
    "freshness": 0.15,
    "grading": 0.20,
    "safety": 0.10,
    "scope": 0.10,
}

TIER_THRESHOLDS: dict[str, float] = {
    "S": 8.5,
    "A": 7.0,
    "B": 5.0,
    "C": 3.0,
    "D": 0.0,
}

VETO_CAP: float = 4.9
VETO_THRESHOLD: float = 2.0
SATURATION_MARGIN: float = 1.5
HARNESS_VARIANCE_PP: float = 5.0
COVERAGE_FLOOR: int = 3
EXAM_MIN_CLEAN: int = 2
EXAM_MIN_EXPOSED: int = 2
SIGMA_FLOOR: float = 5.0
TIER_WEIGHTS: dict[str, float] = {"S": 1.25, "A": 1.0}
BOOTSTRAP_B: int = 1000
HIGH_EXAM_SIGNAL_PP: float = 8.0
STRONG_GEN_PP: float = 1.0
CONTAMINATION_PRIVACY_MAX: float = 2.0
MIN_MODELS_FOR_NORM: int = 2


def raw_composite(axis_scores: dict[str, float]) -> float:
    total = sum(WEIGHTS[axis] * float(axis_scores[axis]) for axis in WEIGHTS)
    return round(total, 4)


def round_half_up(x: float, nd: int = 1) -> float:
    quant = Decimal("1." + "0" * nd) if nd > 0 else Decimal("1")
    return float(Decimal(str(round(x, 6))).quantize(quant, rounding=ROUND_HALF_UP))


def tier_for(score: float) -> str:
    if score >= TIER_THRESHOLDS["S"]:
        return "S"
    if score >= TIER_THRESHOLDS["A"]:
        return "A"
    if score >= TIER_THRESHOLDS["B"]:
        return "B"
    if score >= TIER_THRESHOLDS["C"]:
        return "C"
    return "D"


@dataclass(frozen=True)
class BenchmarkScore:
    raw_composite: float
    base_tier: str
    effective_score: float
    tier: str
    veto_flags: list[str]
    health_status: Literal["ACTIVE", "SATURATED", "RETIRED"]
    contaminated: bool
    warning_chips: list[str]
    saturation_threshold: float | None


def score_benchmark(
    axis_scores: dict[str, float],
    status: str,
    latest_sota: float | None,
    noise_ceiling_low: float | None,
    max_harness_discrepancy_pp: float | None,
    has_contamination_event: bool,
    saturated_override: bool = False,
) -> BenchmarkScore:
    raw = raw_composite(axis_scores)
    base_tier = tier_for(round_half_up(raw, 1))

    veto_flags: list[str] = []
    cap_triggered = False

    if float(axis_scores["privacy"]) <= VETO_THRESHOLD:
        veto_flags.append("PUBLIC_LEAK_CAP")
        cap_triggered = True
    if float(axis_scores["grading"]) <= VETO_THRESHOLD:
        veto_flags.append("GRADING_VALIDITY_CAP")
        cap_triggered = True

    effective_raw = min(raw, VETO_CAP) if cap_triggered else raw
    effective_score = round_half_up(effective_raw, 1)
    tier = tier_for(effective_score)

    saturation_threshold = (
        round(noise_ceiling_low - SATURATION_MARGIN, 4) if noise_ceiling_low is not None else None
    )
    ceiling_saturated = (
        saturation_threshold is not None
        and latest_sota is not None
        and latest_sota >= saturation_threshold
    )

    if status == "retired":
        health_status: Literal["ACTIVE", "SATURATED", "RETIRED"] = "RETIRED"
        veto_flags.append("SATURATED_CEILING")
    elif status == "saturated" or saturated_override or ceiling_saturated:
        health_status = "SATURATED"
        veto_flags.append("SATURATED_CEILING")
    else:
        health_status = "ACTIVE"

    high_variance = (
        max_harness_discrepancy_pp is not None
        and abs(max_harness_discrepancy_pp) >= HARNESS_VARIANCE_PP
    )
    if high_variance:
        veto_flags.append("HIGH_HARNESS_VARIANCE")

    contaminated = (
        float(axis_scores["privacy"]) <= CONTAMINATION_PRIVACY_MAX or has_contamination_event
    )

    warning_chips: list[str] = []
    if cap_triggered:
        warning_chips.append("Vetoed")
    if health_status == "SATURATED":
        warning_chips.append("Saturated")
    if health_status == "RETIRED":
        warning_chips.append("Retired")
    if high_variance:
        warning_chips.append("High Variance")

    return BenchmarkScore(
        raw_composite=raw,
        base_tier=base_tier,
        effective_score=effective_score,
        tier=tier,
        veto_flags=veto_flags,
        health_status=health_status,
        contaminated=contaminated,
        warning_chips=warning_chips,
        saturation_threshold=saturation_threshold,
    )


def effective_latest_sota(saturation: Any) -> float | None:
    if saturation.latest_sota is not None:
        return float(saturation.latest_sota)
    if saturation.trajectory:
        return float(max(pt.sota for pt in saturation.trajectory))
    return None


def find_saturated_date(saturation: Any, threshold: float | None) -> str | None:
    if threshold is None or not saturation.trajectory:
        return None
    for pt in sorted(saturation.trajectory, key=lambda p: p.date):
        if pt.sota >= threshold:
            return str(pt.date)
    return None


@dataclass(frozen=True)
class Scenario:
    exclude_saturated: bool = True
    exclude_contaminated: bool = True
    independent_only: bool = False
    include_unverified: bool = True
    open_weight: None | Literal["all"] | Literal[8, 24, 80] = None

    def key(self) -> str:
        ow = "off" if self.open_weight is None else str(self.open_weight)
        return (
            f"es{int(self.exclude_saturated)}"
            f"-ec{int(self.exclude_contaminated)}"
            f"-io{int(self.independent_only)}"
            f"-iu{int(self.include_unverified)}"
            f"-ow-{ow}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "exclude_saturated": self.exclude_saturated,
            "exclude_contaminated": self.exclude_contaminated,
            "independent_only": self.independent_only,
            "include_unverified": self.include_unverified,
            "open_weight": self.open_weight,
        }


def all_scenarios() -> list[Scenario]:
    scenarios: list[Scenario] = []
    ow_values: list[None | Literal["all"] | Literal[8, 24, 80]] = [None, "all", 8, 24, 80]
    for es in (True, False):
        for ec in (True, False):
            for io in (False, True):
                for iu in (True, False):
                    for ow in ow_values:
                        scenarios.append(
                            Scenario(
                                exclude_saturated=es,
                                exclude_contaminated=ec,
                                independent_only=io,
                                include_unverified=iu,
                                open_weight=ow,
                            )
                        )
    return scenarios


@dataclass(frozen=True)
class BenchmarkView:
    slug: str
    tier: str
    privacy: float
    health_status: str
    contaminated: bool
    verification_status: str
    exclude_from_true_index_pool: bool = False
    parent_benchmark: str | None = None
    metric_family: str | None = None


@dataclass(frozen=True)
class ModelView:
    id: str
    name: str
    open_weight: bool
    min_vram_gb: int | None


@dataclass(frozen=True)
class ScoreView:
    model_id: str
    benchmark_slug: str
    score: float
    run_type: str
    date: str
    n_runs: int
    verification_status: str
    verification_source: str | None = None


@dataclass(frozen=True)
class RegistryView:
    benchmarks: dict[str, BenchmarkView]
    models: dict[str, ModelView]
    scores: list[ScoreView]


def assign_pools(
    benchmarks: dict[str, BenchmarkView], scenario: Scenario
) -> tuple[list[str], list[str]]:
    """Assign disjoint Clean and Exposed benchmark pools."""
    clean: list[str] = []
    exposed: list[str] = []

    for slug in sorted(benchmarks.keys()):
        b = benchmarks[slug]
        if b.exclude_from_true_index_pool:
            continue
        if not scenario.include_unverified and b.verification_status == "needs_verification":
            continue

        is_clean = b.tier in ("S", "A")
        if is_clean and scenario.exclude_saturated and b.health_status in ("SATURATED", "RETIRED"):
            is_clean = False
        if is_clean and scenario.exclude_contaminated and b.contaminated:
            is_clean = False

        if is_clean:
            clean.append(slug)
        elif b.tier in ("C", "D") or b.privacy <= CONTAMINATION_PRIVACY_MAX or b.contaminated:
            exposed.append(slug)

    return clean, exposed


def _model_matches_scenario(model: ModelView, scenario: Scenario) -> bool:
    if scenario.open_weight is None:
        return True
    if not model.open_weight:
        return False
    if scenario.open_weight == "all":
        return True
    return model.min_vram_gb is not None and model.min_vram_gb <= scenario.open_weight


def _record_priority(rec: ScoreView) -> tuple[int, int, int, str, int, float]:
    if rec.verification_source == "independent_replication":
        src_rank = 2
    elif rec.verification_source in (None, "benchmark_owner_reported"):
        src_rank = 1
    else:
        src_rank = 0
    return (
        1 if rec.run_type == "independent" else 0,
        src_rank,
        1 if rec.verification_status == "verified" else 0,
        rec.date,
        rec.n_runs,
        rec.score,
    )


def select_scores(
    view: RegistryView, scenario: Scenario
) -> tuple[dict[tuple[str, str], float], dict[tuple[str, str], bool]]:
    """Select the highest-priority score record per (model_id, benchmark_slug) pair."""
    best: dict[tuple[str, str], ScoreView] = {}

    for rec in view.scores:
        model = view.models.get(rec.model_id)
        bench = view.benchmarks.get(rec.benchmark_slug)
        if model is None or bench is None:
            continue
        if not _model_matches_scenario(model, scenario):
            continue
        if scenario.independent_only and (
            rec.run_type != "independent"
            or rec.verification_source not in (None, "independent_replication")
        ):
            continue
        if rec.verification_status == "quarantined":
            continue
        if not scenario.include_unverified:
            if (
                rec.verification_status == "needs_verification"
                or bench.verification_status == "needs_verification"
            ):
                continue

        pair = (rec.model_id, rec.benchmark_slug)
        if pair not in best or _record_priority(rec) > _record_priority(best[pair]):
            best[pair] = rec

    scores = {pair: float(rec.score) for pair, rec in best.items()}
    unverified = {
        pair: (rec.verification_status == "needs_verification") for pair, rec in best.items()
    }
    return scores, unverified


def _bootstrap_ci(
    values: list[float],
    weights: list[float] | None,
    seed_key: str,
) -> list[float]:
    arr = np.asarray(values, dtype=np.float64)
    k = len(arr)
    rng = np.random.default_rng(zlib.crc32(seed_key.encode("utf-8")))
    idx = rng.integers(0, k, size=(BOOTSTRAP_B, k))
    samples = arr[idx]
    if weights is None:
        means = samples.mean(axis=1)
    else:
        w = np.asarray(weights, dtype=np.float64)
        w_samples = w[idx]
        means = (samples * w_samples).sum(axis=1) / w_samples.sum(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(lo), 1), round(float(hi), 1)]


def _dense_ranks(items: list[tuple[str, float]]) -> dict[str, int]:
    ordered = sorted(items, key=lambda pair: (-pair[1], pair[0]))
    return {mid: rank for rank, (mid, _) in enumerate(ordered, start=1)}


def _bipartite_components(
    elig_rows: list[dict[str, Any]],
) -> tuple[bool, list[dict[str, list[str]]]]:
    if len(elig_rows) <= 1:
        return True, []
    by_mid = {r["model_id"]: r for r in elig_rows}
    bench_to_models: dict[str, list[str]] = {}
    for mid, row in by_mid.items():
        for bslug in row["clean_benchmarks"]:
            bench_to_models.setdefault(bslug, []).append(mid)

    visited: set[str] = set()
    components: list[dict[str, list[str]]] = []
    for start in sorted(by_mid.keys()):
        if start in visited:
            continue
        queue = [start]
        visited.add(start)
        comp_models: list[str] = []
        comp_benches: set[str] = set()
        while queue:
            cur = queue.pop(0)
            comp_models.append(cur)
            for bslug in by_mid[cur]["clean_benchmarks"]:
                comp_benches.add(bslug)
                for nxt in bench_to_models[bslug]:
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
        components.append(
            {
                "models": sorted(comp_models),
                "benchmarks": sorted(comp_benches),
            }
        )

    if len(components) <= 1:
        return True, []
    components.sort(key=lambda c: (-len(c["models"]), c["models"][0]))
    return False, components


def compute_scenario(view: RegistryView, scenario: Scenario) -> dict[str, Any]:
    """Compute Clinical True Index v1 and Exam-Maxxing metrics for a scenario."""
    clean_pool, exposed_pool = assign_pools(view.benchmarks, scenario)
    selected_scores, selected_unverified = select_scores(view, scenario)

    bench_values: dict[str, list[float]] = {}
    for (_mid, bslug), val in selected_scores.items():
        bench_values.setdefault(bslug, []).append(val)

    benchmark_stats: dict[str, dict[str, Any]] = {}
    for bslug in sorted(bench_values.keys()):
        vals = np.asarray(bench_values[bslug], dtype=np.float64)
        mu = float(vals.mean())
        sigma = float(max(vals.std(ddof=0), SIGMA_FLOOR))
        benchmark_stats[bslug] = {
            "mu": round(mu, 2),
            "sigma": round(sigma, 2),
            "n": int(len(vals)),
            "normalized": bool(len(vals) >= MIN_MODELS_FOR_NORM),
        }

    clean_mus = [
        float(np.mean(bench_values[b]))
        for b in clean_pool
        if b in bench_values and len(bench_values[b]) >= MIN_MODELS_FOR_NORM
    ]
    mu_clean_bar = float(np.mean(clean_mus)) if clean_mus else None

    eligible_models = [
        m for m in view.models.values() if _model_matches_scenario(m, scenario)
    ]
    eligible_models.sort(key=lambda m: m.id)

    rows: list[dict[str, Any]] = []
    for model in eligible_models:
        mid = model.id
        model_all = [
            (bslug, val)
            for (m_id, bslug), val in selected_scores.items()
            if m_id == mid
        ]
        raw_model_clean = [
            (bslug, selected_scores[(mid, bslug)])
            for bslug in clean_pool
            if (mid, bslug) in selected_scores
        ]
        # Prevent parent/subset double-counting toward the >=3 Clean Pool floor
        clean_by_family: dict[str, tuple[str, float]] = {}
        for bslug, val in raw_model_clean:
            parent = view.benchmarks[bslug].parent_benchmark
            root = parent if parent is not None else bslug
            if root not in clean_by_family or bslug == root:
                clean_by_family[root] = (bslug, val)
        model_clean = [clean_by_family[k] for k in sorted(clean_by_family.keys())]
        model_exposed = [
            (bslug, selected_scores[(mid, bslug)])
            for bslug in exposed_pool
            if (mid, bslug) in selected_scores
        ]

        k_clean = len(model_clean)
        k_exposed = len(model_exposed)
        is_eligible = k_clean >= COVERAGE_FLOOR

        raw_unfiltered = (
            round(float(np.mean([v for _, v in model_all])), 2) if model_all else None
        )

        adjusted_index: float | None = None
        adjusted_ci: list[float] | None = None
        raw_clean_mean: float | None = None
        raw_clean_ci: list[float] | None = None

        if k_clean > 0:
            adj_vals: list[float] = []
            adj_weights: list[float] = []
            raw_vals: list[float] = []
            for bslug, score_val in model_clean:
                if mu_clean_bar is not None and len(bench_values[bslug]) >= MIN_MODELS_FOR_NORM:
                    mu_b = float(np.mean(bench_values[bslug]))
                    adj = float(np.clip(score_val - (mu_b - mu_clean_bar), 0.0, 100.0))
                else:
                    adj = float(np.clip(score_val, 0.0, 100.0))
                adj_vals.append(adj)
                adj_weights.append(TIER_WEIGHTS[view.benchmarks[bslug].tier])
                raw_vals.append(score_val)

            raw_clean_mean = round(float(np.mean(raw_vals)), 2)
            w_arr = np.asarray(adj_weights, dtype=np.float64)
            a_arr = np.asarray(adj_vals, dtype=np.float64)
            adjusted_index = round(float((a_arr * w_arr).sum() / w_arr.sum()), 2)

            if is_eligible:
                adjusted_ci = _bootstrap_ci(adj_vals, adj_weights, mid)
                raw_clean_ci = _bootstrap_ci(raw_vals, None, mid)

        exposed_bounded = [
            (bslug, val)
            for bslug, val in model_exposed
            if view.benchmarks[bslug].metric_family != "pairwise_win_rate"
        ]
        clean_bounded = [
            (bslug, val)
            for bslug, val in model_clean
            if view.benchmarks[bslug].metric_family != "pairwise_win_rate"
        ]
        pairwise_scores = {
            bslug: round(float(val), 2)
            for bslug, val in model_clean
            if view.benchmarks[bslug].metric_family == "pairwise_win_rate"
        }

        exposed_mean = (
            round(float(np.mean([v for _, v in exposed_bounded])), 2) if exposed_bounded else None
        )
        clean_mean = (
            round(float(np.mean([v for _, v in clean_bounded])), 2) if clean_bounded else None
        )

        exam_boost: float | None = None
        if len(clean_bounded) >= EXAM_MIN_CLEAN and len(exposed_bounded) >= EXAM_MIN_EXPOSED:
            raw_exp = float(np.mean([v for _, v in exposed_bounded]))
            raw_cln = float(np.mean([v for _, v in clean_bounded]))
            exam_boost = round(raw_exp - raw_cln, 2)

        includes_unverified = any(
            selected_unverified[(mid, bslug)] for bslug, _ in model_all
        )

        rows.append(
            {
                "model_id": mid,
                "name": model.name,
                "open_weight": model.open_weight,
                "min_vram_gb": model.min_vram_gb,
                "k_clean": k_clean,
                "k_exposed": k_exposed,
                "eligible": is_eligible,
                "clean_benchmarks": [b for b, _ in model_clean],
                "raw_unfiltered_mean": raw_unfiltered,
                "adjusted_index": adjusted_index,
                "adjusted_ci": adjusted_ci,
                "raw_clean_mean": raw_clean_mean,
                "raw_clean_ci": raw_clean_ci,
                "raw_rank": None,
                "adjusted_rank": None,
                "raw_clean_rank": None,
                "rank_shift_adjusted": None,
                "rank_shift_raw_clean": None,
                "exposed_mean": exposed_mean,
                "clean_mean": clean_mean,
                "exam_maxxing_boost_pp": exam_boost,
                "cohort_relative_boost_pp": None,
                "exam_signal": None,
                "pairwise_win_rate_scores": pairwise_scores,
                "includes_unverified": includes_unverified,
            }
        )

    elig_rows = [r for r in rows if r["eligible"]]
    if elig_rows:
        raw_ranks = _dense_ranks([(r["model_id"], r["raw_unfiltered_mean"]) for r in elig_rows])
        adj_ranks = _dense_ranks([(r["model_id"], r["adjusted_index"]) for r in elig_rows])
        rcl_ranks = _dense_ranks([(r["model_id"], r["raw_clean_mean"]) for r in elig_rows])
        for r in elig_rows:
            mid = r["model_id"]
            r["raw_rank"] = raw_ranks[mid]
            r["adjusted_rank"] = adj_ranks[mid]
            r["raw_clean_rank"] = rcl_ranks[mid]
            r["rank_shift_adjusted"] = raw_ranks[mid] - adj_ranks[mid]
            r["rank_shift_raw_clean"] = raw_ranks[mid] - rcl_ranks[mid]

    defined_boosts = [
        r["exam_maxxing_boost_pp"] for r in rows if r["exam_maxxing_boost_pp"] is not None
    ]
    median_boost = round(float(np.median(defined_boosts)), 2) if defined_boosts else None
    if median_boost is not None:
        for r in rows:
            if r["exam_maxxing_boost_pp"] is not None:
                rel = round(float(r["exam_maxxing_boost_pp"] - median_boost), 2)
                r["cohort_relative_boost_pp"] = rel
                if rel >= HIGH_EXAM_SIGNAL_PP:
                    r["exam_signal"] = "high"
                elif rel <= STRONG_GEN_PP:
                    r["exam_signal"] = "strong_generalization"
                else:
                    r["exam_signal"] = "normal"

    spearman_val: float | None = None
    if len(elig_rows) >= 3:
        raw_vec = [r["raw_unfiltered_mean"] for r in elig_rows]
        adj_vec = [r["adjusted_index"] for r in elig_rows]
        rho, _ = spearmanr(raw_vec, adj_vec)
        if not np.isnan(rho):
            spearman_val = round(float(rho), 4)

    rows.sort(
        key=lambda r: (
            0 if r["eligible"] else 1,
            r["adjusted_rank"] if r["adjusted_rank"] is not None else 9999,
            -r["k_clean"],
            r["model_id"],
        )
    )

    graph_connected, disconnected_components = _bipartite_components(elig_rows)

    partial_coverage_models = sorted(
        [
            {
                "model_id": r["model_id"],
                "name": r["name"],
                "open_weight": r["open_weight"],
                "min_vram_gb": r["min_vram_gb"],
                "k_clean": r["k_clean"],
                "clean_benchmarks": r["clean_benchmarks"],
                "clean_scores": {
                    bslug: round(float(selected_scores[(r["model_id"], bslug)]), 2)
                    for bslug in r["clean_benchmarks"]
                },
                "raw_clean_mean": r["raw_clean_mean"],
                "includes_unverified": r["includes_unverified"],
            }
            for r in rows
            if 1 <= r["k_clean"] < COVERAGE_FLOOR
        ],
        key=lambda m: (-m["k_clean"], -(m["raw_clean_mean"] or 0.0), m["model_id"]),
    )

    pairwise_clean_benchmarks = sorted(
        b for b in clean_pool if view.benchmarks[b].metric_family == "pairwise_win_rate"
    )

    return {
        "key": scenario.key(),
        "scenario": scenario.to_dict(),
        "clean_pool": clean_pool,
        "exposed_pool": exposed_pool,
        "pairwise_win_rate_benchmarks": pairwise_clean_benchmarks,
        "benchmark_stats": benchmark_stats,
        "mu_clean_bar": round(mu_clean_bar, 2) if mu_clean_bar is not None else None,
        "median_boost_pp": median_boost,
        "spearman_raw_vs_adjusted": spearman_val,
        "graph_connected": graph_connected,
        "disconnected_components": disconnected_components,
        "partial_coverage_models": partial_coverage_models,
        "models": rows,
    }
