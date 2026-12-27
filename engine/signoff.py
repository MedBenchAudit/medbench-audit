"""Generate reports/golden_core_signoff.md for human clinical sign-off of active benchmarks."""

from __future__ import annotations

import datetime
import difflib
from pathlib import Path
from typing import Any

import httpx

from engine.schemas import find_unverified, load_registry
from engine.scoring import WEIGHTS, effective_latest_sota, score_benchmark
from engine.verify_citations import (
    RepoRecord,
    _extract_arxiv_id,
    _norm_text,
    fetch_arxiv_batch,
    fetch_crossref,
    fetch_repo,
)

AXIS_LABELS: list[tuple[str, str]] = [
    ("privacy", "Privacy & Leak Resistance"),
    ("originality", "Originality & Clinical Realism"),
    ("freshness", "Freshness & Guideline Currency"),
    ("grading", "Grading & Judge Validity"),
    ("safety", "Safety & Harm Sensitivity"),
    ("scope", "Scope & Statistical Rigor"),
]


def _bold_if_todo(val: str) -> str:
    return f"**{val}**" if "TODO_VERIFY" in val else val


def _fmt_diff(current: str, fetched: str | None, mismatch: bool) -> tuple[str, str]:
    cur_fmt = _bold_if_todo(current)
    if fetched is None:
        return cur_fmt, "—"
    if mismatch:
        return f"**{current}**", f"**{fetched}**"
    return cur_fmt, fetched


def _fmt_evidence_urls(urls: list[str]) -> str:
    parts: list[str] = []
    for u in urls:
        if u == "TODO_VERIFY":
            parts.append("**TODO_VERIFY**")
        else:
            parts.append(f"`{u}`")
    return ", ".join(parts)


def generate_signoff(
    registry_dir: Path,
    out_path: Path,
    timeout: float = 15.0,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Generate Golden Core clinical sign-off worksheet without mutating YAML files."""
    reg = load_registry(registry_dir)
    unverified_paths = find_unverified(reg)
    bench_strict = sum(1 for p in unverified_paths if "/benchmarks/" in p)
    model_strict = sum(1 for p in unverified_paths if "/models/" in p)
    score_disc_strict = sum(
        1 for p in unverified_paths if "/scores/" in p or "/discrepancies/" in p
    )

    max_disc_by_bench: dict[str, float] = {}
    for disc in reg.discrepancies:
        val = abs(disc.delta_pp)
        prev = max_disc_by_bench.get(disc.benchmark_slug)
        if prev is None or val > prev:
            max_disc_by_bench[disc.benchmark_slug] = val

    scored = []
    for slug in sorted(reg.benchmarks.keys()):
        b = reg.benchmarks[slug]
        latest = effective_latest_sota(b.saturation)
        has_contam = any(ev.type == "contamination" for ev in b.timeline)
        bs = score_benchmark(
            axis_scores=b.axes.score_dict(),
            status=b.status,
            latest_sota=latest,
            noise_ceiling_low=b.saturation.noise_ceiling_low,
            max_harness_discrepancy_pp=max_disc_by_bench.get(slug),
            has_contamination_event=has_contam,
            saturated_override=b.saturation.saturated_override,
        )
        scored.append((b, bs, latest))
    scored.sort(key=lambda item: (-item[1].effective_score, -item[1].raw_composite, item[0].slug))

    arxiv_ids = [aid for b, _, _ in scored if (aid := _extract_arxiv_id(b))]
    dois = sorted({b.citation.doi for b, _, _ in scored if b.citation.doi})
    repos = sorted(
        {b.repo_url for b, _, _ in scored if b.repo_url and b.repo_url != "TODO_VERIFY"}
    )

    owns_client = client is None
    if client is None:
        client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "MedBenchAudit-SignoffWorksheet/1.0"},
        )
    try:
        _, arxiv_map = fetch_arxiv_batch(client, arxiv_ids)
        crossref_map = {doi: fetch_crossref(client, doi) for doi in dois}
        repo_map = {url: fetch_repo(client, url) for url in repos}
    finally:
        if owns_client:
            client.close()

    today = datetime.date.today().isoformat()
    lines: list[str] = [
        f"# MedBench Audit — Golden Core v1.0 Clinical Sign-Off Worksheet ({today})",
        "",
        "> **Read-only worksheet:** Compares active Golden Core YAMLs (`registry/benchmarks/`) "
        "against live arXiv, Crossref, and GitHub API metadata without modifying any YAML files. "
        "Every mismatch or `TODO_VERIFY` field is **bolded** for rapid clinical reviewer sign-off.",
        "",
        "## Executive Summary",
        "",
        f"- **Active Golden Core benchmarks:** {len(scored)}",
        f"- **Backlog queue benchmarks:** {len(reg.backlog_benchmarks)} "
        "(isolated from `validate --strict`)",
        f"- **Active flagship models:** {len(reg.models)} "
        f"(score records: {len(reg.scores)}, discrepancies: {len(reg.discrepancies)})",
        f"- **Remaining `validate --strict` unverified/TODO paths:** {len(unverified_paths)} "
        f"(benchmarks: {bench_strict}, models: {model_strict}, "
        f"scores/discrepancies: {score_disc_strict})",
        "",
        "| Rank | Slug | Name | Effective Score | Tier | Health | Veto Flags | Paper / Repo HTTP |",
        "|---:|---|---|---:|:---:|---|---|---|",
    ]

    mismatch_count = 0
    for rank, (b, bs, _latest) in enumerate(scored, start=1):
        aid = _extract_arxiv_id(b)
        ax = arxiv_map.get(aid) if aid else None
        cr = crossref_map.get(b.citation.doi) if b.citation.doi else None
        rp = (
            repo_map.get(b.repo_url)
            if b.repo_url and b.repo_url != "TODO_VERIFY"
            else None
        )

        if ax is not None:
            paper_s = (
                f"arXiv:{ax.http_status}"
                if ax.http_status == 200
                else f"**arXiv:HTTP {ax.http_status}**"
            )
        elif cr is not None:
            paper_s = (
                f"Crossref:{cr.http_status}"
                if cr.http_status == 200
                else f"**Crossref:{cr.http_status or 'ERR'}**"
            )
        elif b.paper_url != "TODO_VERIFY":
            paper_s = "Paper:Web"
        else:
            paper_s = "**Paper:none**"

        if b.repo_url is None:
            repo_s = "Repo:N/A"
        elif b.repo_url == "TODO_VERIFY":
            repo_s = "**Repo:TODO**"
        elif rp is not None and rp.http_status == 200:
            repo_s = "Repo:200"
        elif rp is not None and rp.http_status is not None:
            repo_s = f"**Repo:HTTP {rp.http_status}**"
        else:
            repo_s = "**Repo:ERR**"

        flags = ", ".join(bs.veto_flags) if bs.veto_flags else "None"
        lines.append(
            f"| {rank} | `{b.slug}` | {b.name} | {bs.effective_score:.1f} | {bs.tier} | "
            f"{bs.health_status} | {flags} | {paper_s} · {repo_s} |"
        )

    lines.append("")

    for rank, (b, bs, latest) in enumerate(scored, start=1):
        aid = _extract_arxiv_id(b)
        ax = arxiv_map.get(aid) if aid else None
        cr = crossref_map.get(b.citation.doi) if b.citation.doi else None
        if b.repo_url is None:
            rp = RepoRecord(url="none", note="N/A (private / portal-only)")
        elif b.repo_url in repo_map:
            rp = repo_map[b.repo_url]
        else:
            rp = RepoRecord(url="TODO_VERIFY", note="TODO_VERIFY")

        fetched_title = (ax.title if ax and ax.title else None) or (
            cr.title if cr and cr.title else None
        )
        fetched_authors_list = (ax.authors if ax and ax.authors else []) or (
            cr.authors if cr and cr.authors else []
        )
        fetched_authors = (
            ", ".join(fetched_authors_list[:5])
            + (" et al." if len(fetched_authors_list) > 5 else "")
            if fetched_authors_list
            else None
        )
        fetched_date = (ax.published if ax and ax.published else None) or (
            cr.published if cr and cr.published else None
        )
        fetched_license = (
            rp.license_spdx
            if rp.license_spdx and rp.license_spdx.upper() != "NOASSERTION"
            else None
        )

        title_mis = bool(
            fetched_title
            and difflib.SequenceMatcher(
                None, _norm_text(b.citation.title), _norm_text(fetched_title)
            ).ratio()
            < 0.85
        )
        yaml_authors = ", ".join(b.citation.authors)
        author_mis = any(a == "TODO_VERIFY" for a in b.citation.authors) or bool(
            fetched_authors_list
            and fetched_authors_list[0].split()[-1].lower() not in yaml_authors.lower()
        )
        date_mis = bool(
            fetched_date
            and fetched_date[:4].isdigit()
            and abs(b.release_year - int(fetched_date[:4])) >= 1
        )
        lic_mis = b.license == "TODO_VERIFY" or bool(
            fetched_license is not None and b.license.lower() != fetched_license.lower()
        )
        mismatch_count += sum([title_mis, author_mis, date_mis, lic_mis])

        cur_t, fet_t = _fmt_diff(b.citation.title, fetched_title, title_mis)
        cur_a, fet_a = _fmt_diff(yaml_authors, fetched_authors, author_mis)
        cur_d, fet_d = _fmt_diff(str(b.release_year), fetched_date, date_mis)
        cur_l, fet_l = _fmt_diff(b.license, fetched_license, lic_mis)

        if ax is not None:
            paper_cell = (
                f"HTTP {ax.http_status} (`arXiv:{ax.arxiv_id}`)"
                if ax.http_status == 200
                else f"**HTTP {ax.http_status} (`arXiv:{ax.arxiv_id}`)**"
            )
        elif cr is not None:
            paper_cell = (
                f"HTTP {cr.http_status} (`DOI:{cr.doi}`)"
                if cr.http_status == 200
                else f"**HTTP {cr.http_status or 'ERR'} (`DOI:{cr.doi}`)**"
            )
        elif b.paper_url != "TODO_VERIFY":
            paper_cell = "Web publication (non-arXiv/DOI)"
        else:
            paper_cell = "**No arXiv ID or DOI**"

        if b.repo_url is None:
            repo_cell = "N/A (private / portal-only)"
        elif b.repo_url == "TODO_VERIFY":
            repo_cell = "**TODO_VERIFY**"
        elif rp.http_status == 200:
            repo_cell = (
                f"HTTP 200 (`{rp.full_name}`, ★{rp.stars})"
                if rp.full_name
                else "HTTP 200"
            )
        elif rp.http_status is not None:
            detail = rp.error or rp.note
            repo_cell = f"**HTTP {rp.http_status}**" + (f" ({detail})" if detail else "")
        else:
            repo_cell = f"**ERROR ({rp.error or 'unreachable'})**"

        flags_str = ", ".join(f"`{f}`" for f in bs.veto_flags) if bs.veto_flags else "None"
        pool_note = (
            f" · **Pool:** Excluded (`parent_benchmark={b.parent_benchmark}`)"
            if b.exclude_from_true_index_pool
            else ""
        )
        repo_yaml_s = (
            "null (private / portal-only)" if b.repo_url is None else _bold_if_todo(b.repo_url)
        )
        lines.extend(
            [
                "---",
                "",
                f"## {rank}. `{b.slug}` — {b.name} "
                f"({bs.effective_score:.1f} · Tier {bs.tier} · {bs.health_status})",
                "",
                f"- **Steward:** {_bold_if_todo(b.steward)} · **Access:** {b.access} · "
                f"**Modality:** {b.modality} · **Task Tier:** {b.clinical_task_tier}{pool_note}",
                f"- **Raw Composite:** {bs.raw_composite:.2f} (Base Tier {bs.base_tier}) · "
                f"**Effective:** {bs.effective_score:.1f} (Tier {bs.tier}) · "
                f"**Veto Flags:** {flags_str}",
                "",
                "### Citation & Repository Metadata Check",
                "",
                "| Field | Current YAML | Fetched (arXiv / Crossref / GitHub) |",
                "|---|---|---|",
                f"| Title | {cur_t.replace('|', '/')} | {fet_t.replace('|', '/')} |",
                f"| Authors | {cur_a.replace('|', '/')} | {fet_a.replace('|', '/')} |",
                f"| Release Date / Year | {cur_d} | {fet_d} |",
                f"| License | {cur_l} | {fet_l} |",
                f"| Paper / arXiv / DOI | {_bold_if_todo(b.paper_url)} | {paper_cell} |",
                f"| Repository | {repo_yaml_s} | {repo_cell} |",
                "",
                "### 6-Axis Clinical Integrity Rubric",
                "",
                "| Axis | Weight | Score | Risk | Evidence URLs | Rationale |",
                "|---|---:|---:|---|---|---|",
            ]
        )

        for ax_key, ax_label in AXIS_LABELS:
            item = getattr(b.axes, ax_key)
            rat = item.rationale.replace("|", "/")
            ev_cell = _fmt_evidence_urls(item.evidence_urls).replace("|", "/")
            lines.append(
                f"| {ax_label} | {int(WEIGHTS[ax_key] * 100)}% | "
                f"{item.score:.1f}/10 | {item.risk_level} | {ev_cell} | {rat} |"
            )

        sat = b.saturation
        if sat.noise_ceiling_low is not None and sat.noise_ceiling_high is not None:
            ceil_s = f"{sat.noise_ceiling_low:.1f}% – {sat.noise_ceiling_high:.1f}%"
        else:
            ceil_s = "Not published"
        h_base = (
            f"{sat.human_baseline:.1f}% ({sat.human_baseline_label or 'unlabeled'})"
            if sat.human_baseline is not None
            else "Not published"
        )
        sota_s = f"{latest:.1f}%" if latest is not None else "Not published"
        thresh_s = (
            f"{bs.saturation_threshold:.1f}%" if bs.saturation_threshold is not None else "—"
        )

        lines.extend(
            [
                "",
                "### Saturation & Label-Noise Ceiling",
                "",
                f"- **Metric:** {sat.metric} · **Latest SOTA:** {sota_s} · "
                f"**Noise Ceiling:** {ceil_s} (Auto-Saturation Threshold: {thresh_s}) · "
                f"**Human Baseline:** {h_base} · "
                f"**Status:** **{sat.verification_status}**",
                "",
                "### Clinical Sign-Off",
                "",
                f"- [ ] Citation title, authors, year, and license verified for `{b.slug}`",
                "- [ ] All 6 axis scores, risk levels, rationales, and veto flags signed off",
                "- [ ] Saturation ceiling (`noise_ceiling_low`/`high`, `human_baseline`) verified",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            f"## Flagship Model Metadata Sign-Off ({len(reg.models)} Active Models)",
            "",
            "| model_id | name | provider | open_weight | release_date | params_b | "
            "license | min_vram_gb | homepage_url | verification_status |",
            "|---|---|---|---:|---|---:|---|---:|---|---|",
        ]
    )
    for mid in sorted(reg.models.keys()):
        m = reg.models[mid]
        params_s = f"{m.params_b:g}B" if m.params_b is not None else "—"
        vram_s = f"{m.min_vram_gb} GB" if m.min_vram_gb is not None else "—"
        home_s = "**TODO_VERIFY**" if m.homepage_url == "TODO_VERIFY" else f"`{m.homepage_url}`"
        ver_s = (
            "**needs_verification**"
            if m.verification_status == "needs_verification"
            else m.verification_status
        )
        lines.append(
            f"| `{m.id}` | {m.name} | {_bold_if_todo(m.developer)} | "
            f"{str(m.open_weight).lower()} | {m.release_date} | {params_s} | "
            f"{_bold_if_todo(m.license)} | {vram_s} | {home_s} | {ver_s} |"
        )
    lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
    return {
        "benchmarks": len(scored),
        "models": len(reg.models),
        "mismatches": mismatch_count,
        "strict_unverified": len(unverified_paths),
        "strict_breakdown": {
            "benchmarks": bench_strict,
            "models": model_strict,
            "scores_discrepancies": score_disc_strict,
        },
        "out_path": str(out_path),
    }
