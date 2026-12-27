"""Read-only citation, DOI, and repository verification helper for MedBench Audit.

Queries public arXiv, Crossref, and GitHub APIs and writes a Markdown report
without modifying any YAML files in registry/.
"""

from __future__ import annotations

import datetime
import difflib
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from engine.schemas import Benchmark, load_registry

ARXIV_API_URL = "https://export.arxiv.org/api/query"
CROSSREF_API_URL = "https://api.crossref.org/works"
GITHUB_API_URL = "https://api.github.com/repos"

_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
_GITHUB_RE = re.compile(r"^https?://github\.com/([^/]+)/([^/#?]+?)(?:\.git)?/?$")
_ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})")


def _norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _extract_arxiv_id(bench: Benchmark) -> str | None:
    if bench.citation.arxiv_id:
        return bench.citation.arxiv_id
    m = _ARXIV_URL_RE.search(bench.paper_url)
    return m.group(1) if m else None


@dataclass
class ArxivRecord:
    arxiv_id: str
    http_status: int
    title: str | None = None
    published: str | None = None
    authors: list[str] = field(default_factory=list)
    url: str | None = None
    error: str | None = None


@dataclass
class CrossrefRecord:
    doi: str
    http_status: int | None = None
    title: str | None = None
    published: str | None = None
    venue: str | None = None
    authors: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class RepoRecord:
    url: str
    http_status: int | None = None
    full_name: str | None = None
    license_spdx: str | None = None
    archived: bool | None = None
    pushed_at: str | None = None
    stars: int | None = None
    note: str | None = None
    error: str | None = None


def _parse_arxiv_batch(xml_text: str, status_code: int) -> dict[str, ArxivRecord]:
    out: dict[str, ArxivRecord] = {}
    root = ET.fromstring(xml_text)
    for entry in root.findall("atom:entry", _ATOM_NS):
        id_el = entry.find("atom:id", _ATOM_NS)
        title_el = entry.find("atom:title", _ATOM_NS)
        pub_el = entry.find("atom:published", _ATOM_NS)
        id_text = (id_el.text or "").strip() if id_el is not None else ""
        m = _ARXIV_URL_RE.search(id_text)
        if not m:
            continue
        aid = m.group(1)
        title = " ".join((title_el.text or "").split()) if title_el is not None else ""
        published = (pub_el.text or "")[:10] if pub_el is not None else None
        authors = [
            a.text.strip()
            for a in entry.findall("atom:author/atom:name", _ATOM_NS)
            if a.text
        ]
        if not published or title.lower() == "error":
            out[aid] = ArxivRecord(
                arxiv_id=aid, http_status=status_code, error="Not found in arXiv Atom response"
            )
        else:
            out[aid] = ArxivRecord(
                arxiv_id=aid,
                http_status=status_code,
                title=title,
                published=published,
                authors=authors,
                url=id_text,
            )
    return out


def fetch_arxiv_batch(
    client: httpx.Client, arxiv_ids: list[str]
) -> tuple[int | None, dict[str, ArxivRecord]]:
    unique_ids = sorted(set(arxiv_ids))
    if not unique_ids:
        return None, {}
    try:
        resp = client.get(
            ARXIV_API_URL,
            params={"id_list": ",".join(unique_ids), "max_results": max(50, len(unique_ids))},
        )
        status = resp.status_code
        if status != 200:
            return status, {
                aid: ArxivRecord(arxiv_id=aid, http_status=status, error=f"HTTP {status}")
                for aid in unique_ids
            }
        parsed = _parse_arxiv_batch(resp.text, status)
        for aid in unique_ids:
            if aid not in parsed:
                parsed[aid] = ArxivRecord(
                    arxiv_id=aid, http_status=status, error="Missing from arXiv response"
                )
        return status, parsed
    except (httpx.HTTPError, ET.ParseError) as exc:
        return None, {
            aid: ArxivRecord(arxiv_id=aid, http_status=0, error=str(exc)) for aid in unique_ids
        }


def fetch_crossref(client: httpx.Client, doi: str) -> CrossrefRecord:
    try:
        resp = client.get(f"{CROSSREF_API_URL}/{doi}")
        if resp.status_code != 200:
            return CrossrefRecord(
                doi=doi, http_status=resp.status_code, error=f"HTTP {resp.status_code}"
            )
        msg = resp.json().get("message", {})
        titles = msg.get("title") or []
        title = titles[0] if titles else None
        venues = msg.get("container-title") or []
        venue = venues[0] if venues else None
        pub = None
        for key in ("published-print", "published-online", "issued"):
            parts = (msg.get(key) or {}).get("date-parts") or []
            if parts and parts[0]:
                pub = "-".join(f"{int(p):02d}" for p in parts[0])
                break
        authors: list[str] = []
        for a in msg.get("author") or []:
            name = " ".join(x for x in (a.get("given"), a.get("family")) if x).strip()
            if name:
                authors.append(name)
        return CrossrefRecord(
            doi=doi,
            http_status=resp.status_code,
            title=title,
            published=pub,
            venue=venue,
            authors=authors,
        )
    except (httpx.HTTPError, ValueError) as exc:
        return CrossrefRecord(doi=doi, http_status=None, error=str(exc))


def fetch_repo(client: httpx.Client, repo_url: str | None) -> RepoRecord:
    if repo_url is None:
        return RepoRecord(url="none", note="N/A (private / portal-only)")
    if repo_url == "TODO_VERIFY":
        return RepoRecord(url=repo_url, note="MISSING (TODO_VERIFY)")
    m = _GITHUB_RE.match(repo_url)
    if m:
        owner, repo = m.group(1), m.group(2)
        headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            resp = client.get(f"{GITHUB_API_URL}/{owner}/{repo}", headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                lic = (data.get("license") or {}).get("spdx_id")
                return RepoRecord(
                    url=repo_url,
                    http_status=200,
                    full_name=data.get("full_name"),
                    license_spdx=lic if lic and lic != "NOASSERTION" else None,
                    archived=data.get("archived"),
                    pushed_at=(data.get("pushed_at") or "")[:10] or None,
                    stars=data.get("stargazers_count"),
                )
            if resp.status_code == 403:
                # Fallback to direct HEAD/GET on github.com when unauthenticated rate-limited
                fallback = client.head(repo_url)
                return RepoRecord(
                    url=repo_url,
                    http_status=fallback.status_code,
                    note="GitHub API 403 rate-limited; verified via direct URL HEAD",
                )
            return RepoRecord(
                url=repo_url,
                http_status=resp.status_code,
                error=f"GitHub API HTTP {resp.status_code}",
            )
        except (httpx.HTTPError, ValueError) as exc:
            return RepoRecord(url=repo_url, error=str(exc))

    try:
        resp = client.head(repo_url)
        if resp.status_code in (400, 403, 405):
            resp = client.get(repo_url)
        return RepoRecord(
            url=repo_url,
            http_status=resp.status_code,
            error=None if resp.status_code < 400 else f"HTTP {resp.status_code}",
        )
    except httpx.HTTPError as exc:
        return RepoRecord(url=repo_url, error=str(exc))


def detect_homonyms_and_shared(
    entries: list[tuple[str, Benchmark]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Detect high-similarity benchmark names/slugs and shared identifiers."""
    homonyms: list[dict[str, Any]] = []
    for i in range(len(entries)):
        scope_a, a = entries[i]
        for j in range(i + 1, len(entries)):
            scope_b, b = entries[j]
            sim_slug = difflib.SequenceMatcher(None, a.slug, b.slug).ratio()
            sim_name = difflib.SequenceMatcher(
                None, _norm_text(a.name), _norm_text(b.name)
            ).ratio()
            score = max(sim_slug, sim_name)
            if score >= 0.82:
                aid_a = _extract_arxiv_id(a)
                aid_b = _extract_arxiv_id(b)
                same_paper = bool(aid_a and aid_b and aid_a == aid_b)
                homonyms.append(
                    {
                        "a": f"{a.slug} ({scope_a})",
                        "b": f"{b.slug} ({scope_b})",
                        "similarity": round(score, 2),
                        "arxiv_a": aid_a or "none",
                        "arxiv_b": aid_b or "none",
                        "verdict": (
                            "Intentional split from same paper"
                            if same_paper
                            else "Distinct papers — homonym collision risk"
                        ),
                    }
                )

    by_arxiv: dict[str, list[str]] = {}
    for scope, b in entries:
        aid = _extract_arxiv_id(b)
        if aid:
            by_arxiv.setdefault(aid, []).append(f"{b.slug} ({scope})")
    shared = [
        {"identifier": f"arXiv:{aid}", "benchmarks": slugs}
        for aid, slugs in sorted(by_arxiv.items())
        if len(slugs) > 1
    ]
    return homonyms, shared


def _compute_warnings(
    bench: Benchmark,
    arxiv: ArxivRecord | None,
    crossref: CrossrefRecord | None,
    repo: RepoRecord,
) -> list[str]:
    warnings: list[str] = []
    primary_title = (arxiv.title if arxiv and arxiv.title else None) or (
        crossref.title if crossref and crossref.title else None
    )
    primary_pub = (arxiv.published if arxiv and arxiv.published else None) or (
        crossref.published if crossref and crossref.published else None
    )
    primary_authors = (arxiv.authors if arxiv and arxiv.authors else []) or (
        crossref.authors if crossref and crossref.authors else []
    )

    if arxiv and arxiv.error:
        warnings.append(f"ARXIV_ERROR ({arxiv.error})")
    if crossref and crossref.error:
        warnings.append(f"CROSSREF_ERROR ({crossref.error})")
    if repo.error:
        warnings.append(f"REPO_ERROR ({repo.error})")

    if primary_title:
        sim = difflib.SequenceMatcher(
            None, _norm_text(bench.citation.title), _norm_text(primary_title)
        ).ratio()
        if sim < 0.85:
            warnings.append("TITLE_MISMATCH")

    if primary_pub:
        try:
            pub_year = int(primary_pub[:4])
            if abs(bench.citation.year - pub_year) >= 1:
                warnings.append(f"YEAR_MISMATCH (yaml={bench.citation.year}, fetched={pub_year})")
        except ValueError:
            pass

    if any(a == "TODO_VERIFY" for a in bench.citation.authors):
        warnings.append("AUTHOR_PLACEHOLDER")
    elif primary_authors:
        first_surname = primary_authors[0].split()[-1].lower()
        joined_yaml_authors = " ".join(bench.citation.authors).lower()
        if first_surname not in joined_yaml_authors:
            warnings.append(f"AUTHOR_MISMATCH (first_fetched={primary_authors[0]})")

    if bench.license == "TODO_VERIFY" and repo.license_spdx:
        warnings.append(f"LICENSE_HINT ({repo.license_spdx} on GitHub)")

    if repo.archived:
        warnings.append("REPO_ARCHIVED")

    return warnings


def verify_citations(
    registry_dir: Path,
    out_path: Path,
    timeout: float = 15.0,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Verify all benchmark arXiv IDs, DOIs, and repo URLs and write Markdown report."""
    reg = load_registry(registry_dir)
    entries: list[tuple[str, Benchmark]] = [
        ("active", reg.benchmarks[k]) for k in sorted(reg.benchmarks.keys())
    ] + [("backlog", reg.backlog_benchmarks[k]) for k in sorted(reg.backlog_benchmarks.keys())]

    arxiv_ids = [aid for _, b in entries if (aid := _extract_arxiv_id(b))]
    dois = sorted({b.citation.doi for _, b in entries if b.citation.doi})
    repos = sorted({b.repo_url for _, b in entries if b.repo_url and b.repo_url != "TODO_VERIFY"})

    owns_client = client is None
    if client is None:
        client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "MedBenchAudit-CitationVerifier/1.0"},
        )

    try:
        _, arxiv_map = fetch_arxiv_batch(client, arxiv_ids)
        crossref_map = {doi: fetch_crossref(client, doi) for doi in dois}
        repo_map = {url: fetch_repo(client, url) for url in repos}
    finally:
        if owns_client:
            client.close()

    homonyms, shared_ids = detect_homonyms_and_shared(entries)

    rows: list[dict[str, Any]] = []
    total_warnings = 0
    for scope, bench in entries:
        aid = _extract_arxiv_id(bench)
        ax = arxiv_map.get(aid) if aid else None
        cr = crossref_map.get(bench.citation.doi) if bench.citation.doi else None
        if bench.repo_url is None:
            rp = RepoRecord(url="none", note="N/A (private / portal-only)")
        elif bench.repo_url in repo_map:
            rp = repo_map[bench.repo_url]
        else:
            rp = RepoRecord(url=bench.repo_url, note="MISSING (TODO_VERIFY)")
        warns = _compute_warnings(bench, ax, cr, rp)
        total_warnings += len(warns)
        rows.append(
            {
                "scope": scope,
                "bench": bench,
                "arxiv": ax,
                "crossref": cr,
                "repo": rp,
                "warnings": warns,
            }
        )

    arxiv_ok = sum(1 for r in arxiv_map.values() if r.http_status == 200 and not r.error)
    crossref_ok = sum(1 for r in crossref_map.values() if r.http_status == 200 and not r.error)
    repo_ok = sum(1 for r in repo_map.values() if r.http_status == 200 and not r.error)

    todo_repos = sum(1 for r in rows if r["bench"].repo_url == "TODO_VERIFY")
    today = datetime.date.today().isoformat()
    lines: list[str] = [
        f"# MedBench Audit — Citation & Repository Verification Report ({today})",
        "",
        "> **Read-only audit:** Generated by `python -m engine.cli verify-citations` "
        "without modifying any YAML files in `registry/`.",
        "",
        "## Summary",
        "",
        f"- **Benchmarks scanned:** {len(entries)} "
        f"({len(reg.benchmarks)} active + {len(reg.backlog_benchmarks)} backlog)",
        f"- **Unique arXiv IDs verified:** {arxiv_ok}/{len(arxiv_map)} HTTP 200",
        f"- **Unique Crossref DOIs verified:** {crossref_ok}/{len(crossref_map)} HTTP 200",
        f"- **Unique Repository URLs verified:** {repo_ok}/{len(repo_map)} HTTP 200 "
        f"({todo_repos} marked `TODO_VERIFY`)",
        f"- **Total mismatch / metadata warnings:** {total_warnings}",
        f"- **Near-duplicate / homonym pairs flagged:** {len(homonyms)}",
        "",
        "## 1. Duplicate & Homonym Collision Audit",
        "",
    ]

    if homonyms:
        lines.append("| Pair | Similarity | arXiv A | arXiv B | Verdict |")
        lines.append("|---|---:|---|---|---|")
        for h in homonyms:
            lines.append(
                f"| `{h['a']}` vs `{h['b']}` | {h['similarity']:.2f} | "
                f"`{h['arxiv_a']}` | `{h['arxiv_b']}` | {h['verdict']} |"
            )
    else:
        lines.append("_No high-similarity homonym pairs detected._")

    if shared_ids:
        lines.extend(["", "### Benchmarks Sharing a Primary Paper Identifier", ""])
        for s in shared_ids:
            lines.append(f"- `{s['identifier']}`: {', '.join(f'`{x}`' for x in s['benchmarks'])}")

    lines.extend(
        [
            "",
            "## 2. Benchmark-by-Benchmark Verification Matrix",
            "",
            "| Slug | Scope | arXiv HTTP | Crossref HTTP | Repo HTTP | "
            "Fetched Date | Fetched Title | Warnings |",
            "|---|---|---:|---:|---:|---|---|---|",
        ]
    )

    for item in rows:
        b = item["bench"]
        ax = item["arxiv"]
        cr = item["crossref"]
        rp = item["repo"]
        ax_col = f"`{ax.http_status}`" if ax else "—"
        cr_col = f"`{cr.http_status}`" if cr and cr.http_status is not None else "—"
        rp_col = (
            f"`{rp.http_status}`"
            if rp.http_status is not None
            else (rp.note or rp.error or "—")
        )
        fetched_date = (ax.published if ax and ax.published else None) or (
            cr.published if cr and cr.published else "—"
        )
        fetched_title = (ax.title if ax and ax.title else None) or (
            cr.title if cr and cr.title else "—"
        )
        warn_str = "; ".join(item["warnings"]) if item["warnings"] else "OK"
        lines.append(
            f"| `{b.slug}` | {item['scope']} | {ax_col} | {cr_col} | {rp_col} | "
            f"{fetched_date} | {fetched_title.replace('|', '/')} | {warn_str.replace('|', '/')} |"
        )

    lines.extend(["", "## 3. Detailed Fetched Metadata & Actionable Diffs", ""])
    for item in rows:
        b = item["bench"]
        ax = item["arxiv"]
        cr = item["crossref"]
        rp = item["repo"]
        if not ax and not cr and rp.http_status is None and not item["warnings"]:
            continue
        lines.append(f"### `{b.slug}` — {b.name} ({item['scope']})")
        yaml_authors = ", ".join(b.citation.authors)
        lines.append(
            f"- **YAML citation:** `{b.citation.title}` ({b.citation.year}) "
            f"· Authors: `{yaml_authors}`"
        )
        if ax:
            auth_preview = ", ".join(ax.authors[:5]) + (" et al." if len(ax.authors) > 5 else "")
            lines.append(
                f"- **arXiv (`{ax.arxiv_id}`, HTTP {ax.http_status}):** {ax.title or ax.error} "
                f"({ax.published or 'n/a'}) · Authors: {auth_preview or 'n/a'}"
            )
        if cr:
            auth_preview = ", ".join(cr.authors[:5]) + (" et al." if len(cr.authors) > 5 else "")
            lines.append(
                f"- **Crossref (`{cr.doi}`, HTTP {cr.http_status}):** {cr.title or cr.error} "
                f"({cr.published or 'n/a'}, {cr.venue or 'n/a'}) · Authors: {auth_preview or 'n/a'}"
            )
        if rp.url not in ("TODO_VERIFY", "none"):
            stars_s = rp.stars if rp.stars is not None else "n/a"
            lines.append(
                f"- **Repo (`{rp.url}`, HTTP {rp.http_status}):** "
                f"full_name={rp.full_name or 'n/a'}, license={rp.license_spdx or 'n/a'}, "
                f"stars={stars_s}, pushed={rp.pushed_at or 'n/a'}"
                + (f" ({rp.note})" if rp.note else "")
            )
        if item["warnings"]:
            lines.append(f"- **Warnings:** {', '.join(item['warnings'])}")
        lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")

    return {
        "benchmarks": len(entries),
        "arxiv_ok": arxiv_ok,
        "arxiv_total": len(arxiv_map),
        "crossref_ok": crossref_ok,
        "crossref_total": len(crossref_map),
        "repo_ok": repo_ok,
        "repo_total": len(repo_map),
        "warnings": total_warnings,
        "homonyms": len(homonyms),
        "out_path": str(out_path),
    }
