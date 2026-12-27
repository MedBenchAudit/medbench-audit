"""Scan arXiv and Europe PMC for contamination, leakage, label error, or saturation papers."""

from __future__ import annotations

import argparse
import datetime
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import httpx

from engine.schemas import load_registry

_REPO_ROOT = Path(__file__).resolve().parents[2]
ARXIV_ENDPOINT = "https://export.arxiv.org/api/query"
EPMC_ENDPOINT = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def build_arxiv_query(term: str) -> str:
    return (
        f'all:"{term}" AND '
        '(all:contamination OR all:leakage OR all:"label error" OR all:saturation OR all:audit)'
    )


def build_epmc_query(term: str) -> str:
    return (
        f'"{term}" AND '
        '(contamination OR leakage OR "label error" OR saturation OR audit)'
    )


def parse_arxiv_atom(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    items: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", _ATOM_NS):
        title_el = entry.find("atom:title", _ATOM_NS)
        id_el = entry.find("atom:id", _ATOM_NS)
        pub_el = entry.find("atom:published", _ATOM_NS)
        authors = [
            a.text.strip()
            for a in entry.findall("atom:author/atom:name", _ATOM_NS)
            if a.text
        ]
        items.append(
            {
                "source": "arXiv",
                "title": " ".join((title_el.text or "").split()) if title_el is not None else "",
                "url": (id_el.text or "").strip() if id_el is not None else "",
                "published": (pub_el.text or "")[:10] if pub_el is not None else "",
                "authors": authors,
            }
        )
    return items


def parse_epmc_json(obj: dict[str, Any]) -> list[dict[str, Any]]:
    results = obj.get("resultList", {}).get("result", [])
    items: list[dict[str, Any]] = []
    for rec in results:
        pmid = rec.get("pmid")
        doi = rec.get("doi")
        url = (
            f"https://doi.org/{doi}"
            if doi
            else (f"https://europepmc.org/article/MED/{pmid}" if pmid else "TODO_VERIFY")
        )
        items.append(
            {
                "source": "EuropePMC",
                "title": (rec.get("title") or "").strip(),
                "url": url,
                "published": str(rec.get("firstPublicationDate") or rec.get("pubYear") or ""),
                "authors": [rec.get("authorString") or "Unknown"],
            }
        )
    return items


def render_digest(results: dict[str, list[dict[str, Any]]]) -> str:
    today = datetime.date.today().isoformat()
    lines = [
        f"# MedBench Audit Weekly Literature Scan ({today})",
        "",
        "Automated scan of arXiv and Europe PMC for contamination, leakage, label error, "
        "saturation, and audit papers referencing tracked benchmarks.",
        "",
    ]
    total = sum(len(v) for v in results.values())
    if total == 0:
        lines.append("_No new candidate papers found in this scan window._")
        return "\n".join(lines) + "\n"

    for slug, entries in sorted(results.items()):
        if not entries:
            continue
        lines.append(f"## `{slug}` ({len(entries)} candidate(s))")
        lines.append("")
        for item in entries:
            lines.append(
                f"- **[{item['source']}]** [{item['title']}]({item['url']}) "
                f"({item['published']})"
            )
        lines.append("")
    return "\n".join(lines)


def scan_literature(
    registry_dir: Path,
    since_days: int = 7,
    sleep_seconds: float = 3.0,
    limit_benchmarks: int | None = None,
    out_path: Path | None = None,
    dry_run: bool = False,
) -> int:
    reg = load_registry(registry_dir)
    benchmarks = [reg.benchmarks[k] for k in sorted(reg.benchmarks.keys())]
    if limit_benchmarks is not None:
        benchmarks = benchmarks[:limit_benchmarks]

    if dry_run:
        print(f"DRY RUN: would scan {len(benchmarks)} benchmark(s) (since_days={since_days})")
        for b in benchmarks:
            print(f"  - {b.slug} arXiv: {build_arxiv_query(b.name)}")
            print(f"  - {b.slug} EPMC : {build_epmc_query(b.name)}")
        return 0

    results: dict[str, list[dict[str, Any]]] = {}
    with httpx.Client(
        timeout=15.0,
        follow_redirects=True,
        headers={"User-Agent": "MedBenchAudit-LitScan/1.0"},
    ) as client:
        for idx, b in enumerate(benchmarks):
            hits: list[dict[str, Any]] = []
            try:
                r_ax = client.get(
                    ARXIV_ENDPOINT,
                    params={
                        "search_query": build_arxiv_query(b.name),
                        "start": 0,
                        "max_results": 5,
                        "sortBy": "submittedDate",
                        "sortOrder": "descending",
                    },
                )
                r_ax.raise_for_status()
                hits.extend(parse_arxiv_atom(r_ax.text))
            except (httpx.HTTPError, ET.ParseError) as exc:
                print(f"WARN: arXiv query failed for {b.slug}: {exc}", file=sys.stderr)

            try:
                r_ep = client.get(
                    EPMC_ENDPOINT,
                    params={
                        "query": build_epmc_query(b.name),
                        "format": "json",
                        "pageSize": 5,
                        "sort": "P_PDATE_D desc",
                    },
                )
                r_ep.raise_for_status()
                hits.extend(parse_epmc_json(r_ep.json()))
            except (httpx.HTTPError, ValueError) as exc:
                print(f"WARN: EuropePMC query failed for {b.slug}: {exc}", file=sys.stderr)

            results[b.slug] = hits
            if idx < len(benchmarks) - 1 and sleep_seconds > 0:
                time.sleep(sleep_seconds)

    digest = render_digest(results)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(digest, encoding="utf-8", newline="\n")
        print(f"WROTE digest -> {out_path}")
    else:
        print(digest)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan arXiv & Europe PMC for benchmark audits")
    parser.add_argument("--registry", type=Path, default=_REPO_ROOT / "registry")
    parser.add_argument("--since-days", type=int, default=7)
    parser.add_argument("--sleep", type=float, default=3.0)
    parser.add_argument("--limit-benchmarks", type=int, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    return scan_literature(
        registry_dir=args.registry,
        since_days=args.since_days,
        sleep_seconds=args.sleep,
        limit_benchmarks=args.limit_benchmarks,
        out_path=args.out,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
