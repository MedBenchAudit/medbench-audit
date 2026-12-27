"""Read-only repository, Hugging Face dataset, and endpoint discovery helper.

Inspects arXiv abstract/HTML pages, the Hugging Face Datasets API, GitHub repos,
and external benchmark endpoints for open Golden Core benchmarks missing repo or
license metadata, writing reports/missing_metadata_probe.md without modifying
any YAML files in registry/.
"""

from __future__ import annotations

import datetime
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from engine.schemas import Benchmark, load_registry
from engine.verify_citations import _extract_arxiv_id

DEFAULT_TARGET_SLUGS: tuple[str, ...] = (
    "medcalc-bench",
    "med-halt",
    "medqa-usmle",
    "medmcqa",
    "pubmedqa",
    "mmlu-professional-medicine",
)

OPENCOMPASS_URL = "https://medbench.opencompass.org.cn"

_CANDIDATE_HF_DATASETS: dict[str, list[str]] = {
    "medcalc-bench": ["ncbi/MedCalc-Bench-v1.0", "nsk7153/MedCalc-Bench"],
    "med-halt": ["openlifescienceai/Med-HALT"],
    "medqa-usmle": ["bigbio/med_qa", "GBaker/MedQA-USMLE-4-options"],
    "medmcqa": ["openlifescienceai/medmcqa"],
    "pubmedqa": ["qiaojin/PubMedQA"],
    "mmlu-professional-medicine": ["cais/mmlu"],
}

_CANDIDATE_GITHUB_REPOS: dict[str, list[str]] = {
    "medcalc-bench": ["ncbi-nlp/MedCalc-Bench"],
    "med-halt": ["medhalt/medhalt"],
    "medqa-usmle": ["jind11/MedQA"],
    "medmcqa": ["medmcqa/medmcqa"],
    "pubmedqa": ["pubmedqa/pubmedqa"],
    "mmlu-professional-medicine": ["hendrycks/test"],
}

_GITHUB_URL_RE = re.compile(
    r"https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"
)
_HF_DATASET_URL_RE = re.compile(
    r"https?://huggingface\.co/datasets/([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?)"
)

_IGNORED_GITHUB_OWNERS = {"cornell-arxiv", "arxiv", "brucemiller"}
_IGNORED_HF_PREFIXES = {"huggingface", "docs", "spaces", "join", "login", "pricing"}


@dataclass
class ArxivPageProbe:
    arxiv_id: str
    abs_status: int | None = None
    html_status: int | None = None
    github_repos: list[tuple[str, str]] = field(default_factory=list)
    hf_datasets: list[tuple[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class GitHubRepoProbe:
    owner_repo: str
    url: str
    sources: list[str] = field(default_factory=list)
    http_status: int | None = None
    full_name: str | None = None
    license_spdx: str | None = None
    stars: int | None = None
    archived: bool | None = None
    note: str | None = None
    error: str | None = None


@dataclass
class HFDatasetProbe:
    dataset_id: str
    url: str
    sources: list[str] = field(default_factory=list)
    http_status: int | None = None
    license: str | None = None
    downloads: int | None = None
    error: str | None = None


@dataclass
class EndpointProbe:
    url: str
    http_status: int | None = None
    final_url: str | None = None
    elapsed_ms: int = 0
    error: str | None = None


def _clean_slug_token(token: str) -> str:
    cleaned = token.rstrip(".,;:)'\"]>}")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    return cleaned


def _extract_links_from_text(
    text: str, source_label: str
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    gh_found: list[tuple[str, str]] = []
    hf_found: list[tuple[str, str]] = []
    seen_gh: set[str] = set()
    seen_hf: set[str] = set()

    for match in _GITHUB_URL_RE.finditer(text):
        owner = _clean_slug_token(match.group(1))
        repo = _clean_slug_token(match.group(2))
        if not owner or not repo:
            continue
        if owner.lower() in _IGNORED_GITHUB_OWNERS:
            continue
        key = f"{owner}/{repo}"
        if key.lower() not in seen_gh:
            seen_gh.add(key.lower())
            gh_found.append((key, source_label))

    for match in _HF_DATASET_URL_RE.finditer(text):
        ds_id = _clean_slug_token(match.group(1))
        if not ds_id:
            continue
        first_seg = ds_id.split("/", 1)[0].lower()
        if first_seg in _IGNORED_HF_PREFIXES:
            continue
        if ds_id.lower() not in seen_hf:
            seen_hf.add(ds_id.lower())
            hf_found.append((ds_id, source_label))

    return gh_found, hf_found


def probe_arxiv_pages(client: httpx.Client, arxiv_id: str) -> ArxivPageProbe:
    """Fetch arXiv /abs and /html pages and extract non-boilerplate GH/HF links."""
    result = ArxivPageProbe(arxiv_id=arxiv_id)
    seen_gh: set[str] = set()
    seen_hf: set[str] = set()

    for kind, label in (("abs", "arXiv /abs"), ("html", "arXiv /html")):
        url = f"https://arxiv.org/{kind}/{arxiv_id}"
        try:
            resp = client.get(url)
            if kind == "abs":
                result.abs_status = resp.status_code
            else:
                result.html_status = resp.status_code
            if resp.status_code == 200:
                snippet = resp.text[:400_000] if kind == "html" else resp.text
                gh_links, hf_links = _extract_links_from_text(snippet, label)
                for repo, src in gh_links:
                    if repo.lower() not in seen_gh:
                        seen_gh.add(repo.lower())
                        result.github_repos.append((repo, src))
                for ds_id, src in hf_links:
                    if ds_id.lower() not in seen_hf:
                        seen_hf.add(ds_id.lower())
                        result.hf_datasets.append((ds_id, src))
        except httpx.HTTPError as exc:
            result.errors.append(f"{label}: {exc}")

    return result


def _parse_hf_license(data: dict[str, Any]) -> str:
    card = data.get("cardData")
    if isinstance(card, dict):
        lic = card.get("license")
        if isinstance(lic, str) and lic.strip():
            return lic.strip()
        if isinstance(lic, list):
            parts = [str(x).strip() for x in lic if str(x).strip()]
            if parts:
                return ", ".join(parts)
    tags = data.get("tags")
    if isinstance(tags, list):
        lic_tags = [
            t.split(":", 1)[1].strip()
            for t in tags
            if isinstance(t, str) and t.startswith("license:") and ":" in t
        ]
        if lic_tags:
            return ", ".join(lic_tags)
    return "not declared"


def probe_hf_dataset(
    client: httpx.Client, dataset_id: str, sources: list[str] | None = None
) -> HFDatasetProbe:
    """Query the Hugging Face Datasets API for a single dataset ID."""
    url = f"https://huggingface.co/datasets/{dataset_id}"
    api_url = f"https://huggingface.co/api/datasets/{dataset_id}"
    src_list = list(sources or [])
    try:
        resp = client.get(api_url)
        if resp.status_code != 200:
            return HFDatasetProbe(
                dataset_id=dataset_id,
                url=url,
                sources=src_list,
                http_status=resp.status_code,
                error=f"HTTP {resp.status_code}",
            )
        data = resp.json()
        return HFDatasetProbe(
            dataset_id=data.get("id") or dataset_id,
            url=url,
            sources=src_list,
            http_status=200,
            license=_parse_hf_license(data),
            downloads=data.get("downloads"),
        )
    except (httpx.HTTPError, ValueError) as exc:
        return HFDatasetProbe(
            dataset_id=dataset_id,
            url=url,
            sources=src_list,
            error=str(exc),
        )


def _search_hf_datasets(client: httpx.Client, query: str, limit: int = 3) -> list[str]:
    try:
        resp = client.get(
            "https://huggingface.co/api/datasets",
            params={"search": query, "limit": limit},
        )
        if resp.status_code != 200:
            return []
        items = resp.json()
        if not isinstance(items, list):
            return []
        return [str(it["id"]) for it in items if isinstance(it, dict) and it.get("id")]
    except (httpx.HTTPError, ValueError):
        return []


def probe_github_repo(
    client: httpx.Client, owner_repo: str, sources: list[str] | None = None
) -> GitHubRepoProbe:
    """Query the GitHub REST API for repository existence and SPDX license."""
    url = f"https://github.com/{owner_repo}"
    api_url = f"https://api.github.com/repos/{owner_repo}"
    src_list = list(sources or [])
    headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        resp = client.get(api_url, headers=headers)
        if resp.status_code == 200:
            data = resp.json()
            raw_spdx = (data.get("license") or {}).get("spdx_id")
            if raw_spdx == "NOASSERTION":
                lic_str = "NOASSERTION (custom/see LICENSE file)"
            elif raw_spdx:
                lic_str = str(raw_spdx)
            else:
                lic_str = "not declared"
            return GitHubRepoProbe(
                owner_repo=owner_repo,
                url=data.get("html_url") or url,
                sources=src_list,
                http_status=200,
                full_name=data.get("full_name"),
                license_spdx=lic_str,
                stars=data.get("stargazers_count"),
                archived=data.get("archived"),
            )
        if resp.status_code == 403:
            fb = client.head(url)
            if fb.status_code in (400, 405):
                fb = client.get(url)
            return GitHubRepoProbe(
                owner_repo=owner_repo,
                url=url,
                sources=src_list,
                http_status=fb.status_code,
                note="GitHub API 403 rate-limited; verified via direct URL probe",
            )
        return GitHubRepoProbe(
            owner_repo=owner_repo,
            url=url,
            sources=src_list,
            http_status=resp.status_code,
            error=f"GitHub API HTTP {resp.status_code}",
        )
    except (httpx.HTTPError, ValueError) as exc:
        return GitHubRepoProbe(
            owner_repo=owner_repo,
            url=url,
            sources=src_list,
            error=str(exc),
        )


def probe_endpoint(client: httpx.Client, url: str) -> EndpointProbe:
    """Check HTTP reachability of an external endpoint without crashing on timeouts."""
    t0 = time.perf_counter()
    try:
        resp = client.get(url)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return EndpointProbe(
            url=url,
            http_status=resp.status_code,
            final_url=str(resp.url),
            elapsed_ms=elapsed_ms,
        )
    except httpx.HTTPError as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return EndpointProbe(
            url=url,
            elapsed_ms=elapsed_ms,
            error=f"{type(exc).__name__}: {exc}",
        )


def _merge_ordered(
    discovered: list[tuple[str, str]], candidates: list[str]
) -> list[tuple[str, list[str]]]:
    order: list[str] = []
    sources_by_key: dict[str, list[str]] = {}
    canonical_by_key: dict[str, str] = {}

    for item, src in discovered:
        k = item.lower()
        if k not in canonical_by_key:
            canonical_by_key[k] = item
            order.append(k)
            sources_by_key[k] = [src]
        elif src not in sources_by_key[k]:
            sources_by_key[k].append(src)

    for item in candidates:
        k = item.lower()
        if k not in canonical_by_key:
            canonical_by_key[k] = item
            order.append(k)
            sources_by_key[k] = ["candidate"]
        elif "candidate" not in sources_by_key[k]:
            sources_by_key[k].append("candidate")

    return [(canonical_by_key[k], sources_by_key[k]) for k in order]


def _pick_best_github(probes: list[GitHubRepoProbe]) -> GitHubRepoProbe | None:
    ok = [p for p in probes if p.http_status == 200]
    if ok:
        return ok[0]
    return probes[0] if probes else None


def _pick_best_hf(probes: list[HFDatasetProbe]) -> HFDatasetProbe | None:
    ok_with_lic = [
        p for p in probes if p.http_status == 200 and p.license and p.license != "not declared"
    ]
    if ok_with_lic:
        return ok_with_lic[0]
    ok = [p for p in probes if p.http_status == 200]
    if ok:
        return ok[0]
    return probes[0] if probes else None


def probe_missing_metadata(
    registry_dir: Path,
    out_path: Path,
    timeout: float = 12.0,
    client: httpx.Client | None = None,
    target_slugs: tuple[str, ...] = DEFAULT_TARGET_SLUGS,
    endpoint_url: str = OPENCOMPASS_URL,
) -> dict[str, Any]:
    """Run read-only metadata discovery and write reports/missing_metadata_probe.md."""
    reg = load_registry(registry_dir)
    benchmarks: list[Benchmark] = [
        reg.benchmarks[slug] for slug in target_slugs if slug in reg.benchmarks
    ]

    owns_client = client is None
    if client is None:
        client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "MedBenchAudit-MetadataProbe/1.0"},
        )

    records: list[dict[str, Any]] = []
    github_200 = 0
    hf_200 = 0

    try:
        for bench in benchmarks:
            arxiv_id = _extract_arxiv_id(bench)
            ax_probe = probe_arxiv_pages(client, arxiv_id) if arxiv_id else None

            gh_targets = _merge_ordered(
                ax_probe.github_repos if ax_probe else [],
                _CANDIDATE_GITHUB_REPOS.get(bench.slug, []),
            )
            hf_candidates = list(_CANDIDATE_HF_DATASETS.get(bench.slug, []))
            if not hf_candidates and not (ax_probe and ax_probe.hf_datasets):
                hf_candidates = _search_hf_datasets(client, bench.name, limit=3)
            hf_targets = _merge_ordered(
                ax_probe.hf_datasets if ax_probe else [],
                hf_candidates,
            )

            gh_probes = [probe_github_repo(client, repo, srcs) for repo, srcs in gh_targets]
            hf_probes = [probe_hf_dataset(client, ds_id, srcs) for ds_id, srcs in hf_targets]

            github_200 += sum(1 for p in gh_probes if p.http_status == 200)
            hf_200 += sum(1 for p in hf_probes if p.http_status == 200)

            records.append(
                {
                    "bench": bench,
                    "arxiv": ax_probe,
                    "github": gh_probes,
                    "hf": hf_probes,
                }
            )

        endpoint_probe = probe_endpoint(client, endpoint_url)
    finally:
        if owns_client:
            client.close()

    today = datetime.date.today().isoformat()
    lines: list[str] = [
        f"# MedBench Audit — Missing Repo & License Metadata Probe ({today})",
        "",
        "> **Read-only discovery report:** Generated by `python -m engine.cli probe-metadata` "
        "without modifying any YAML files in `registry/`.",
        "",
        "## 1. Summary Matrix (6 Open Golden Core Benchmarks)",
        "",
        "| Slug | YAML `repo_url` | YAML `license` | arXiv `/abs` · `/html` | "
        "Best Discovered GitHub Repo (HTTP · License) | "
        "Best Discovered HF Dataset (HTTP · License) |",
        "|---|---|---|---|---|---|",
    ]

    for rec in records:
        b: Benchmark = rec["bench"]
        ax: ArxivPageProbe | None = rec["arxiv"]
        best_gh = _pick_best_github(rec["github"])
        best_hf = _pick_best_hf(rec["hf"])

        if ax:
            abs_s = str(ax.abs_status) if ax.abs_status is not None else "err"
            html_s = str(ax.html_status) if ax.html_status is not None else "err"
            ax_col = f"`{abs_s}` · `{html_s}`"
        else:
            ax_col = "—"

        if best_gh:
            gh_st = best_gh.http_status if best_gh.http_status is not None else "err"
            gh_lic = best_gh.license_spdx or best_gh.note or best_gh.error or "n/a"
            gh_col = f"`{best_gh.url}` (`{gh_st}` · {gh_lic})"
        else:
            gh_col = "None discovered"

        if best_hf:
            hf_st = best_hf.http_status if best_hf.http_status is not None else "err"
            hf_lic = best_hf.license or best_hf.error or "n/a"
            hf_col = f"`{best_hf.url}` (`{hf_st}` · {hf_lic})"
        else:
            hf_col = "None discovered"

        lines.append(
            f"| `{b.slug}` | `{b.repo_url}` | `{b.license}` | {ax_col} | {gh_col} | {hf_col} |"
        )

    lines.extend(
        [
            "",
            f"## 2. Endpoint Reachability Check: `{endpoint_probe.url}`",
            "",
            "| URL | HTTP Status | Elapsed (ms) | Final URL / Error |",
            "|---|---:|---:|---|",
        ]
    )
    ep_status = (
        f"`{endpoint_probe.http_status}`" if endpoint_probe.http_status else "**UNREACHABLE**"
    )
    ep_detail = endpoint_probe.final_url or endpoint_probe.error or "—"
    lines.append(
        f"| `{endpoint_probe.url}` | {ep_status} | {endpoint_probe.elapsed_ms} | "
        f"{ep_detail.replace('|', '/')} |"
    )

    lines.extend(["", "## 3. Per-Benchmark Discovery Details", ""])
    for rec in records:
        b = rec["bench"]
        ax = rec["arxiv"]
        lines.append(f"### `{b.slug}` — {b.name}")
        lines.append(
            f"- **Current YAML:** `repo_url={b.repo_url}` · `license={b.license}` · "
            f"`paper_url={b.paper_url}`"
        )
        if ax:
            lines.append(
                f"- **arXiv (`{ax.arxiv_id}`):** `/abs` HTTP `{ax.abs_status}` · "
                f"`/html` HTTP `{ax.html_status}` · "
                f"Extracted links: {len(ax.github_repos)} GitHub, {len(ax.hf_datasets)} HF"
            )
            for err in ax.errors:
                lines.append(f"  - _arXiv error:_ {err}")

        if rec["github"]:
            lines.append("- **GitHub Repositories Probed:**")
            for gh in rec["github"]:
                src_s = ", ".join(gh.sources)
                st_s = f"HTTP {gh.http_status}" if gh.http_status is not None else "error"
                stars_s = f", stars={gh.stars}" if gh.stars is not None else ""
                lic_s = gh.license_spdx or "n/a"
                extra = f" ({gh.note})" if gh.note else (f" ({gh.error})" if gh.error else "")
                lines.append(
                    f"  - `{gh.url}` [{src_s}] -> `{st_s}`, license=`{lic_s}`{stars_s}{extra}"
                )
        else:
            lines.append("- **GitHub Repositories Probed:** _None_")

        if rec["hf"]:
            lines.append("- **Hugging Face Datasets Probed:**")
            for hf in rec["hf"]:
                src_s = ", ".join(hf.sources)
                st_s = f"HTTP {hf.http_status}" if hf.http_status is not None else "error"
                dl_s = f", downloads={hf.downloads}" if hf.downloads is not None else ""
                lic_s = hf.license or "n/a"
                extra = f" ({hf.error})" if hf.error else ""
                lines.append(
                    f"  - `{hf.url}` [{src_s}] -> `{st_s}`, license=`{lic_s}`{dl_s}{extra}"
                )
        else:
            lines.append("- **Hugging Face Datasets Probed:** _None_")
        lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")

    return {
        "benchmarks_probed": len(records),
        "github_200": github_200,
        "hf_200": hf_200,
        "endpoint_status": endpoint_probe.http_status,
        "endpoint_error": endpoint_probe.error,
        "out_path": str(out_path),
    }
