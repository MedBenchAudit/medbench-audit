"""Pure deterministic clinical forensics analytics for MedBench Audit v3."""

from __future__ import annotations

import datetime
import statistics
from typing import Any

CLINICAL_DOMAINS: tuple[str, ...] = (
    "clinical_reasoning_diagnosis",
    "documentation_billing_ops",
    "agentic_ehr_fhir",
    "safety_ethics_hallucination",
    "multimodal_specialty",
    "static_exam_baseline",
)

GEOGRAPHIC_REGIONS: tuple[str, ...] = (
    "us_centric",
    "europe",
    "east_asia",
    "global_multiregion",
    "low_resource_global_south",
    "synthetic_unspecified",
)

REGULATORY_RISK_TIERS: tuple[str, ...] = (
    "admin_low_risk",
    "clinical_decision_support",
    "autonomous_order_high_risk",
)

_PROVIDER_ALIASES: dict[str, str] = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google",
    "google research": "Google",
    "google health ai": "Google",
    "google deepmind": "Google",
    "deepseek": "DeepSeek",
    "alibaba": "Alibaba",
    "alibaba qwen": "Alibaba",
    "qwen": "Alibaba",
    "meta": "Meta",
    "xai": "xAI",
    "z.ai": "Z.ai",
    "zai": "Z.ai",
    "zhipu": "Z.ai",
    "moonshot ai": "Moonshot AI",
    "moonshot": "Moonshot AI",
    "xiaomi": "Xiaomi",
    "minimax": "MiniMax",
    "tencent": "Tencent",
    "mistral": "Mistral",
}

_JUDGE_PREFIX_MAP: tuple[tuple[tuple[str, ...], str], ...] = (
    (("gpt-", "o1", "o3", "o4", "openai/"), "OpenAI"),
    (("claude-", "anthropic/"), "Anthropic"),
    (("gemini-", "gemma-", "medgemma-", "google/"), "Google"),
    (("deepseek-", "deepseek/"), "DeepSeek"),
    (("qwen", "alibaba/"), "Alibaba"),
    (("llama-", "muse-", "meta/"), "Meta"),
    (("grok-", "xai/"), "xAI"),
    (("glm-", "zai/"), "Z.ai"),
    (("kimi-", "moonshot/"), "Moonshot AI"),
    (("mimo-", "xiaomi/"), "Xiaomi"),
    (("minimax-", "minimax/"), "MiniMax"),
)


def normalize_provider(raw: str | None) -> str | None:
    """Normalize provider/developer strings to canonical organization names."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    return _PROVIDER_ALIASES.get(cleaned.lower(), cleaned)


def resolve_judge_provider(
    judge_model_id: str | None,
    models_by_id: dict[str, dict[str, Any]],
) -> str | None:
    """Resolve the provider of an LLM judge from model registry or canonical ID prefixes."""
    if judge_model_id is None:
        return None
    jid = judge_model_id.strip().lower()
    if not jid:
        return None
    if jid in models_by_id:
        return normalize_provider(models_by_id[jid].get("provider"))
    for prefixes, provider in _JUDGE_PREFIX_MAP:
        if jid.startswith(prefixes):
            return provider
    return None


def compute_judge_bias_audit(
    scores: list[dict[str, Any]],
    models_by_id: dict[str, dict[str, Any]],
    benchmarks_by_slug: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Audit LLM-judge same-provider conflict exposure across scores and benchmarks."""
    bench_meta = benchmarks_by_slug or {}
    per_score_flags: list[bool | None] = []
    llm_judged_count = 0
    same_provider_count = 0
    cross_provider_count = 0
    by_bench_acc: dict[str, dict[str, Any]] = {}

    for row in scores:
        slug = str(row["benchmark_slug"])
        mid = str(row["model_id"])
        raw_score = float(row["raw_score"])
        judge_id = row.get("protocol_judge_model_id")
        judge_prov = resolve_judge_provider(judge_id, models_by_id)
        model_prov = normalize_provider((models_by_id.get(mid) or {}).get("provider"))

        if judge_prov is None or model_prov is None:
            per_score_flags.append(None)
            continue

        llm_judged_count += 1
        same = judge_prov == model_prov
        per_score_flags.append(same)
        bucket = by_bench_acc.setdefault(
            slug,
            {
                "benchmark_slug": slug,
                "benchmark_name": str((bench_meta.get(slug) or {}).get("benchmark_name") or slug),
                "judge_providers": set(),
                "same_scores": [],
                "cross_scores": [],
            },
        )
        bucket["judge_providers"].add(judge_prov)
        if same:
            same_provider_count += 1
            bucket["same_scores"].append(raw_score)
        else:
            cross_provider_count += 1
            bucket["cross_scores"].append(raw_score)

    by_benchmark: list[dict[str, Any]] = []
    for slug in sorted(by_bench_acc):
        b = by_bench_acc[slug]
        s_scores = b["same_scores"]
        c_scores = b["cross_scores"]
        total_j = len(s_scores) + len(c_scores)
        s_mean = round(sum(s_scores) / len(s_scores), 2) if s_scores else None
        c_mean = round(sum(c_scores) / len(c_scores), 2) if c_scores else None
        delta_pp = (
            round(s_mean - c_mean, 2)
            if len(s_scores) >= 2
            and len(c_scores) >= 2
            and s_mean is not None
            and c_mean is not None
            else None
        )
        by_benchmark.append(
            {
                "benchmark_slug": slug,
                "benchmark_name": b["benchmark_name"],
                "judge_providers": sorted(b["judge_providers"]),
                "llm_judged_count": total_j,
                "same_provider_count": len(s_scores),
                "cross_provider_count": len(c_scores),
                "same_provider_exposure_pct": round((len(s_scores) / total_j) * 100.0, 2),
                "same_provider_mean": s_mean,
                "cross_provider_mean": c_mean,
                "mean_delta_pp": delta_pp,
            }
        )

    exposure_pct = (
        round((same_provider_count / llm_judged_count) * 100.0, 2) if llm_judged_count else 0.0
    )
    return {
        "per_score_flags": per_score_flags,
        "global_summary": {
            "total_scores": len(scores),
            "llm_judged_count": llm_judged_count,
            "same_provider_count": same_provider_count,
            "cross_provider_count": cross_provider_count,
            "same_provider_exposure_pct": exposure_pct,
        },
        "by_benchmark": by_benchmark,
    }


def select_canonical_scores(
    scores: list[dict[str, Any]],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Select one canonical score row per (model_id, benchmark_slug), favoring independent runs."""
    best: dict[tuple[str, str], tuple[tuple[int, int, str, int, float], dict[str, Any]]] = {}
    for row in scores:
        mid = str(row["model_id"])
        slug = str(row["benchmark_slug"])
        raw = float(row["raw_score"])
        prio = (
            2
            if row.get("verification_source") == "independent_replication"
            else (1 if row.get("verification_source") == "benchmark_owner_reported" else 0),
            1 if row.get("run_type") == "independent" else 0,
            str(row.get("evaluated_at") or ""),
            int(row.get("n_runs") or 1),
            raw,
        )
        pair = (mid, slug)
        if pair not in best or prio > best[pair][0]:
            best[pair] = (prio, row)
    return {pair: item[1] for pair, item in best.items()}


def _total_tokens_for_row(row: dict[str, Any]) -> int | None:
    tot = row.get("tokens_per_task_median")
    if tot is not None:
        return int(tot)
    rt = row.get("reasoning_tokens_median")
    at = row.get("answer_tokens_median")
    if rt is not None and at is not None:
        return int(rt) + int(at)
    if rt is not None:
        return int(rt)
    return None


def _safe_ratio(new_val: float | int | None, old_val: float | int | None) -> float | None:
    if new_val is None or old_val is None or float(old_val) <= 0.0:
        return None
    return round(float(new_val) / float(old_val), 3)


def compute_upgrade_regressions(
    models_by_id: dict[str, dict[str, Any]],
    scores: list[dict[str, Any]],
    benchmarks_by_slug: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compare superseded vs. successor models across shared verified benchmarks."""
    canonical = select_canonical_scores(scores)
    by_model: dict[str, dict[str, dict[str, Any]]] = {}
    for (mid, slug), row in canonical.items():
        by_model.setdefault(mid, {})[slug] = row

    comparisons: list[dict[str, Any]] = []
    for new_id in sorted(models_by_id):
        new_m = models_by_id[new_id]
        old_id = new_m.get("supersedes_model_id")
        if not old_id or old_id not in models_by_id:
            continue
        old_m = models_by_id[old_id]
        new_scores = by_model.get(new_id, {})
        old_scores = by_model.get(old_id, {})
        shared_slugs = sorted(set(new_scores) & set(old_scores))
        for slug in shared_slugs:
            b_meta = benchmarks_by_slug.get(slug, {})
            new_row = new_scores[slug]
            old_row = old_scores[slug]
            new_val = float(new_row["raw_score"])
            old_val = float(old_row["raw_score"])
            delta_pp = round(new_val - old_val, 2)
            tok_ratio = _safe_ratio(
                _total_tokens_for_row(new_row),
                _total_tokens_for_row(old_row),
            )
            lat_ratio = _safe_ratio(
                new_row.get("latency_sec_median"),
                old_row.get("latency_sec_median"),
            )
            cost_ratio = _safe_ratio(
                new_row.get("cost_per_task_usd"),
                old_row.get("cost_per_task_usd"),
            )
            reg_flag = delta_pp <= -1.0
            bloat_flag = tok_ratio is not None and tok_ratio >= 2.0
            comparisons.append(
                {
                    "new_model_id": new_id,
                    "new_model_name": str(new_m.get("model_name") or new_id),
                    "old_model_id": old_id,
                    "old_model_name": str(old_m.get("model_name") or old_id),
                    "model_family": new_m.get("model_family"),
                    "benchmark_slug": slug,
                    "benchmark_name": str(b_meta.get("benchmark_name") or slug),
                    "metric_family": b_meta.get("metric_family"),
                    "old_score": round(old_val, 2),
                    "new_score": round(new_val, 2),
                    "score_delta_pp": delta_pp,
                    "tokens_ratio": tok_ratio,
                    "latency_ratio": lat_ratio,
                    "cost_ratio": cost_ratio,
                    "regression_flag": reg_flag,
                    "token_bloat_flag": bloat_flag,
                }
            )

    comparisons.sort(
        key=lambda c: (
            not c["regression_flag"],
            c["score_delta_pp"],
            c["new_model_id"],
            c["benchmark_slug"],
        )
    )
    return {
        "pair_count": len(comparisons),
        "regression_count": sum(1 for c in comparisons if c["regression_flag"]),
        "token_bloat_count": sum(1 for c in comparisons if c["token_bloat_flag"]),
        "comparisons": comparisons,
    }


def compute_workflow_open_vs_closed_gaps(
    scores: list[dict[str, Any]],
    models_by_id: dict[str, dict[str, Any]],
    benchmarks_by_slug: dict[str, dict[str, Any]],
    mde_by_benchmark: dict[str, float | None],
) -> dict[str, Any]:
    """Compute Best Proprietary vs. Best Open-Weight gaps within each benchmark & domain."""
    canonical = select_canonical_scores(scores)
    by_bench: dict[str, list[tuple[str, float]]] = {}
    for (mid, slug), row in canonical.items():
        if mid in models_by_id:
            by_bench.setdefault(slug, []).append((mid, float(row["raw_score"])))

    domain_buckets: dict[str, list[dict[str, Any]]] = {d: [] for d in CLINICAL_DOMAINS}
    for slug in sorted(benchmarks_by_slug):
        b_meta = benchmarks_by_slug[slug]
        domain = str(b_meta.get("clinical_domain") or "static_exam_baseline")
        if domain not in domain_buckets:
            domain_buckets[domain] = []

        entries = by_bench.get(slug, [])
        prop_best: tuple[str, float] | None = None
        open_best: tuple[str, float] | None = None
        for mid, val in entries:
            is_open = bool(models_by_id[mid].get("open_weight"))
            if is_open:
                if open_best is None or val > open_best[1]:
                    open_best = (mid, val)
            else:
                if prop_best is None or val > prop_best[1]:
                    prop_best = (mid, val)

        gap_pp = (
            round(prop_best[1] - open_best[1], 2)
            if prop_best is not None and open_best is not None
            else None
        )
        mde = mde_by_benchmark.get(slug)
        exceeds_mde = abs(gap_pp) >= float(mde) if gap_pp is not None and mde is not None else None
        domain_buckets[domain].append(
            {
                "benchmark_slug": slug,
                "benchmark_name": str(b_meta.get("benchmark_name") or slug),
                "metric_family": b_meta.get("metric_family"),
                "best_proprietary": (
                    {
                        "model_id": prop_best[0],
                        "model_name": str(
                            models_by_id[prop_best[0]].get("model_name") or prop_best[0]
                        ),
                        "score": round(prop_best[1], 2),
                    }
                    if prop_best is not None
                    else None
                ),
                "best_open_weight": (
                    {
                        "model_id": open_best[0],
                        "model_name": str(
                            models_by_id[open_best[0]].get("model_name") or open_best[0]
                        ),
                        "score": round(open_best[1], 2),
                    }
                    if open_best is not None
                    else None
                ),
                "gap_pp": gap_pp,
                "mde_80_pp": mde,
                "exceeds_binomial_mde": exceeds_mde,
            }
        )

    domains_out: list[dict[str, Any]] = []
    for domain, rows in domain_buckets.items():
        paired_gaps = [float(r["gap_pp"]) for r in rows if r["gap_pp"] is not None]
        med_gap = round(float(statistics.median(paired_gaps)), 2) if paired_gaps else None
        parity_cnt = sum(1 for g in paired_gaps if g <= 2.0)
        domains_out.append(
            {
                "clinical_domain": domain,
                "n_benchmarks": len(rows),
                "n_paired_benchmarks": len(paired_gaps),
                "median_gap_pp": med_gap,
                "open_weight_parity_count": parity_cnt,
                "benchmarks": rows,
            }
        )

    return {"domains": domains_out}


def compute_coverage_gaps(benchmarks: list[dict[str, Any]]) -> dict[str, Any]:
    """Cross-tabulate active benchmarks across domain, region, risk tier, and equity flags."""
    domain_by_region: dict[str, dict[str, int]] = {
        d: {r: 0 for r in GEOGRAPHIC_REGIONS} for d in CLINICAL_DOMAINS
    }
    domain_by_risk: dict[str, dict[str, int]] = {
        d: {rt: 0 for rt in REGULATORY_RISK_TIERS} for d in CLINICAL_DOMAINS
    }

    demo_cnt = 0
    syco_cnt = 0
    ped_cnt = 0
    non_en_cnt = 0
    en_only_cnt = 0

    for b in benchmarks:
        dom = str(b.get("clinical_domain") or "static_exam_baseline")
        reg = str(b.get("geographic_region") or "us_centric")
        rsk = str(b.get("regulatory_risk_tier") or "clinical_decision_support")
        if dom in domain_by_region and reg in domain_by_region[dom]:
            domain_by_region[dom][reg] += 1
        if dom in domain_by_risk and rsk in domain_by_risk[dom]:
            domain_by_risk[dom][rsk] += 1

        if b.get("has_demographic_subgroups"):
            demo_cnt += 1
        if b.get("has_adversarial_sycophancy"):
            syco_cnt += 1
        if b.get("pediatric_included"):
            ped_cnt += 1

        langs_raw = b.get("languages") or ""
        langs = (
            [x.strip() for x in langs_raw.split(",") if x.strip()]
            if isinstance(langs_raw, str)
            else [str(x) for x in langs_raw]
        )
        if any(code != "en" for code in langs):
            non_en_cnt += 1
        else:
            en_only_cnt += 1

    white_space_gaps: list[dict[str, Any]] = []
    for dom in CLINICAL_DOMAINS:
        if domain_by_risk[dom]["autonomous_order_high_risk"] == 0:
            white_space_gaps.append(
                {
                    "gap_id": f"risk::{dom}::autonomous_order_high_risk",
                    "category": "regulatory_risk",
                    "severity": "high",
                    "clinical_domain": dom,
                    "dimension": "autonomous_order_high_risk",
                    "active_count": 0,
                    "summary": (
                        f"Zero active suites cover autonomous high-risk ordering in {dom}."
                    ),
                }
            )
        for reg in ("low_resource_global_south", "europe", "east_asia"):
            if domain_by_region[dom][reg] == 0:
                white_space_gaps.append(
                    {
                        "gap_id": f"region::{dom}::{reg}",
                        "category": "geographic_region",
                        "severity": "high" if reg == "low_resource_global_south" else "moderate",
                        "clinical_domain": dom,
                        "dimension": reg,
                        "active_count": 0,
                        "summary": f"Zero active suites in {dom} cover {reg}.",
                    }
                )

    for flag_id, cnt, desc in (
        (
            "equity::demographic_subgroups",
            demo_cnt,
            "Active suites reporting disaggregated demographic equity subgroups",
        ),
        (
            "equity::adversarial_sycophancy",
            syco_cnt,
            "Active suites testing adversarial clinical sycophancy / pushback",
        ),
        (
            "equity::pediatric_included",
            ped_cnt,
            "Active suites covering pediatric or adolescent clinical scenarios",
        ),
        (
            "equity::non_english",
            non_en_cnt,
            "Active suites evaluating non-English clinical languages",
        ),
    ):
        white_space_gaps.append(
            {
                "gap_id": flag_id,
                "category": "equity_coverage",
                "severity": "high" if cnt <= 3 else "moderate",
                "clinical_domain": "all",
                "dimension": flag_id.split("::")[1],
                "active_count": cnt,
                "summary": f"{desc}: {cnt} / {len(benchmarks)} active suites.",
            }
        )

    severity_rank = {"high": 0, "moderate": 1, "low": 2}
    white_space_gaps.sort(
        key=lambda g: (severity_rank[g["severity"]], g["active_count"], g["gap_id"])
    )

    return {
        "total_active_benchmarks": len(benchmarks),
        "domain_by_region": domain_by_region,
        "domain_by_risk": domain_by_risk,
        "equity_counts": {
            "has_demographic_subgroups": demo_cnt,
            "has_adversarial_sycophancy": syco_cnt,
            "pediatric_included": ped_cnt,
            "non_english_count": non_en_cnt,
            "english_only_count": en_only_cnt,
        },
        "white_space_gaps": white_space_gaps,
    }


def _parse_iso_date(value: Any) -> datetime.date | None:
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    if len(raw) == 7:
        raw = f"{raw}-01"
    try:
        return datetime.date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _ols_pp_per_quarter(points: list[tuple[datetime.date, float]]) -> float | None:
    if len(points) < 4:
        return None
    base = points[0][0]
    xs = [(dt - base).days / 91.25 for dt, _ in points]
    ys = [val for _, val in points]
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    if denom <= 0.0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / denom
    return round(slope, 3)


def _frontier_envelope(
    entries: list[tuple[datetime.date, str, float]],
) -> tuple[list[dict[str, Any]], float | None]:
    if not entries:
        return [], None
    ordered = sorted(entries, key=lambda item: (item[0], -item[2], item[1]))
    envelope: list[tuple[datetime.date, str, float]] = []
    best_so_far = -1.0
    for dt, mid, val in ordered:
        if val > best_so_far:
            best_so_far = val
            envelope.append((dt, mid, val))
    vel = _ols_pp_per_quarter([(dt, val) for dt, _, val in envelope])
    out = [
        {"date": dt.isoformat(), "model_id": mid, "score": round(val, 2)}
        for dt, mid, val in envelope
    ]
    return out, vel


def compute_frontier_velocity(
    models_by_id: dict[str, dict[str, Any]],
    scores: list[dict[str, Any]],
    benchmarks_by_slug: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build chronological SOTA envelopes for proprietary vs open-weight models per benchmark."""
    canonical = select_canonical_scores(scores)
    grouped: dict[str, dict[str, list[tuple[datetime.date, str, float]]]] = {}
    for (mid, slug), row in canonical.items():
        if mid not in models_by_id:
            continue
        dt = _parse_iso_date(row.get("evaluated_at")) or _parse_iso_date(
            models_by_id[mid].get("release_date")
        )
        if dt is None:
            continue
        cohort_key = "open_weight" if models_by_id[mid].get("open_weight") else "proprietary"
        grouped.setdefault(slug, {"proprietary": [], "open_weight": []})[cohort_key].append(
            (dt, mid, float(row["raw_score"]))
        )

    bench_rows: list[dict[str, Any]] = []
    for slug in sorted(benchmarks_by_slug):
        b_meta = benchmarks_by_slug[slug]
        prop_env, prop_vel = _frontier_envelope(grouped.get(slug, {}).get("proprietary", []))
        open_env, open_vel = _frontier_envelope(grouped.get(slug, {}).get("open_weight", []))
        bench_rows.append(
            {
                "benchmark_slug": slug,
                "benchmark_name": str(b_meta.get("benchmark_name") or slug),
                "proprietary_sota_latest": prop_env[-1]["score"] if prop_env else None,
                "open_weight_sota_latest": open_env[-1]["score"] if open_env else None,
                "proprietary_velocity_pp_per_quarter": prop_vel,
                "open_weight_velocity_pp_per_quarter": open_vel,
                "proprietary_envelope": prop_env,
                "open_weight_envelope": open_env,
            }
        )

    return {"benchmarks": bench_rows}


def classify_retirement_status(
    ceiling_headroom_pp: float | None,
    top_k_iqr: float | None,
) -> str:
    """Classify benchmark discrimination status from ceiling headroom and top-k IQR."""
    if (ceiling_headroom_pp is not None and ceiling_headroom_pp <= 5.0) or (
        top_k_iqr is not None and top_k_iqr <= 2.0
    ):
        return "saturated_baseline_only"
    if ceiling_headroom_pp is not None and ceiling_headroom_pp <= 10.0:
        return "approaching_ceiling"
    return "active_discriminating"
