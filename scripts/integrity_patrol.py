"""Weekly Integrity Patrol: external link-rot checker, freshness auditor, and issue reporter."""

from __future__ import annotations

import argparse
import asyncio
import datetime
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import yaml

_HTTP_RE = re.compile(r"^https?://[^\s'\"]+$")
_REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_BOT_ALLOWLIST: frozenset[str] = frozenset(
    {
        "openai.com",
        "anthropic.com",
        "x.ai",
        "nature.com",
        "nejm.org",
        "jamanetwork.com",
        "thelancet.com",
        "sciencedirect.com",
        "kaggle.com",
        "medrxiv.org",
    }
)
_USER_AGENT = "MedBenchAudit-IntegrityPatrol/2.0 (+https://medbenchaudit.org)"
_ISSUE_TITLE = "Weekly Integrity Patrol — Link-Rot & Freshness Report"


def _collect_urls(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for val in obj.values():
            _collect_urls(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_urls(item, out)
    elif isinstance(obj, str) and _HTTP_RE.match(obj.strip()):
        out.add(obj.strip())


def extract_registry_urls(registry_dir: Path) -> dict[str, list[str]]:
    """Extract unique external http(s) URLs from active benchmark and model YAML files."""
    url_sources: dict[str, set[str]] = {}
    for sub in ("benchmarks", "models"):
        folder = registry_dir / sub
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            found: set[str] = set()
            _collect_urls(data, found)
            rel = f"{sub}/{path.name}"
            for url in found:
                url_sources.setdefault(url, set()).add(rel)
    return {url: sorted(srcs) for url, srcs in sorted(url_sources.items())}


def _is_allowlisted_host(url: str, allowlist: frozenset[str] = DEFAULT_BOT_ALLOWLIST) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == dom or host.endswith(f".{dom}") for dom in allowlist)


async def check_urls_async(
    url_map: dict[str, list[str]],
    *,
    timeout: float = 12.0,
    concurrency: int = 8,
    allowlist: frozenset[str] = DEFAULT_BOT_ALLOWLIST,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Check external URLs concurrently with HEAD->GET fallback and bot-block allowlisting."""
    sem = asyncio.Semaphore(max(1, concurrency))
    headers = {"User-Agent": _USER_AGENT}

    async def _probe(client: httpx.AsyncClient, url: str, sources: list[str]) -> dict[str, Any]:
        async with sem:
            try:
                resp = await client.head(url)
                if resp.status_code in (400, 403, 405, 501):
                    resp = await client.get(url)
                code = resp.status_code
                if code >= 400:
                    if code in (403, 429) and _is_allowlisted_host(url, allowlist):
                        outcome = "allowlisted_bot_block"
                    else:
                        outcome = "broken"
                else:
                    outcome = "ok"
                return {"url": url, "status": code, "outcome": outcome, "sources": sources}
            except Exception as exc:
                return {
                    "url": url,
                    "status": None,
                    "outcome": "broken",
                    "error": f"{type(exc).__name__}: {exc}",
                    "sources": sources,
                }

    client_kwargs: dict[str, Any] = {
        "timeout": timeout,
        "follow_redirects": True,
        "headers": headers,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        results = await asyncio.gather(
            *[_probe(client, url, srcs) for url, srcs in url_map.items()]
        )

    broken = [r for r in results if r["outcome"] == "broken"]
    allowlisted = [r for r in results if r["outcome"] == "allowlisted_bot_block"]
    ok_count = sum(1 for r in results if r["outcome"] == "ok")
    return {
        "checked": len(results),
        "ok": ok_count,
        "allowlisted_bot_blocks": len(allowlisted),
        "broken": broken,
        "allowlisted": allowlisted,
    }


def _parse_iso_date(value: Any) -> datetime.date | None:
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def check_freshness(
    registry_dir: Path,
    *,
    today: datetime.date | None = None,
    max_stale_days: int = 180,
    low_freshness_threshold: float = 4.0,
) -> list[dict[str, Any]]:
    """Scan active benchmark YAML records for aged audits or low freshness axis scores."""
    ref_day = today or datetime.date.today()
    bench_dir = registry_dir / "benchmarks"
    if not bench_dir.exists():
        return []

    findings: list[dict[str, Any]] = []
    for path in sorted(bench_dir.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        slug = str(data.get("slug") or path.stem)
        axes = data.get("axes") or {}
        fresh_score = (axes.get("freshness") or {}).get("score")
        last_audited = _parse_iso_date(data.get("last_audited"))
        age_days = (ref_day - last_audited).days if last_audited is not None else None

        reasons: list[str] = []
        if isinstance(fresh_score, (int, float)) and float(fresh_score) <= low_freshness_threshold:
            reasons.append(f"freshness={float(fresh_score):.1f} <= {low_freshness_threshold:.1f}")
        if age_days is not None and age_days > max_stale_days:
            reasons.append(f"last_audited={last_audited} ({age_days}d > {max_stale_days}d)")
        elif last_audited is None:
            reasons.append("missing or invalid last_audited")

        if reasons:
            findings.append(
                {
                    "slug": slug,
                    "file": f"benchmarks/{path.name}",
                    "freshness_score": fresh_score,
                    "last_audited": last_audited.isoformat() if last_audited else None,
                    "age_days": age_days,
                    "reasons": reasons,
                }
            )
    return findings


def format_patrol_markdown(report: dict[str, Any]) -> str:
    """Format integrity patrol summary and findings as GitHub Issue / artifact Markdown."""
    run_date = report["run_date"]
    link_summary = report["links"]
    stale = report["stale_benchmarks"]
    broken = link_summary["broken"]

    lines = [
        f"## Weekly Integrity Patrol ({run_date})",
        "",
        f"- **URLs checked:** {link_summary['checked']} "
        f"(`{link_summary['ok']}` HTTP 2xx/3xx, "
        f"`{link_summary['allowlisted_bot_blocks']}` allowlisted bot blocks, "
        f"`{len(broken)}` broken)",
        f"- **Staleness window:** `{report['max_stale_days']}` days "
        f"· low-freshness cutoff `<= {report['low_freshness_threshold']}`",
        f"- **Freshness flags:** `{len(stale)}` active benchmark(s)",
        "",
    ]
    if broken:
        lines.extend(["### Broken or Timed-Out External URLs", ""])
        for item in broken:
            status = item.get("status")
            detail = f"HTTP {status}" if status is not None else item.get("error", "request error")
            srcs = ", ".join(f"`{s}`" for s in item["sources"])
            lines.append(f"- `{detail}` — {item['url']} (referenced in {srcs})")
        lines.append("")

    if stale:
        lines.extend(["### Freshness & Audit-Age Findings", ""])
        for item in stale:
            reasons = "; ".join(item["reasons"])
            lines.append(f"- `{item['slug']}` ({item['file']}): {reasons}")
        lines.append("")

    if not broken and not stale:
        lines.append("All checked active citation URLs and freshness windows passed.")
        lines.append("")
    return "\n".join(lines)


def upsert_patrol_issue(
    report: dict[str, Any],
    *,
    repo: str,
    token: str,
    client: httpx.Client | None = None,
) -> str:
    """Create, update, or resolve a single open deduplicated `integrity-patrol` GitHub issue."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": _USER_AGENT,
    }
    has_findings = bool(report["links"]["broken"] or report["stale_benchmarks"])
    api_base = f"https://api.github.com/repos/{repo}"

    own_client = client is None
    http = client or httpx.Client(timeout=20.0, headers=headers)
    try:
        list_resp = http.get(
            f"{api_base}/issues",
            params={"state": "open", "labels": "integrity-patrol", "per_page": 10},
            headers=headers,
        )
        list_resp.raise_for_status()
        open_issues = list_resp.json()
        existing = open_issues[0] if open_issues else None

        if has_findings:
            body = format_patrol_markdown(report)
            if existing is None:
                create_resp = http.post(
                    f"{api_base}/issues",
                    json={"title": _ISSUE_TITLE, "body": body, "labels": ["integrity-patrol"]},
                    headers=headers,
                )
                create_resp.raise_for_status()
                return f"created#{create_resp.json().get('number')}"
            num = existing["number"]
            comment_resp = http.post(
                f"{api_base}/issues/{num}/comments",
                json={"body": body},
                headers=headers,
            )
            comment_resp.raise_for_status()
            return f"updated#{num}"

        if existing is not None:
            num = existing["number"]
            resolved_body = (
                f"## Weekly Integrity Patrol ({report['run_date']}) — Resolved\n\n"
                f"All `{report['links']['checked']}` external URLs and active freshness checks "
                "passed cleanly with zero findings."
            )
            comment_resp = http.post(
                f"{api_base}/issues/{num}/comments",
                json={"body": resolved_body},
                headers=headers,
            )
            comment_resp.raise_for_status()
            return f"resolved_comment#{num}"
        return "noop"
    finally:
        if own_client:
            http.close()


def run_patrol(
    *,
    registry_dir: Path,
    today: datetime.date | None = None,
    max_stale_days: int = 180,
    low_freshness_threshold: float = 4.0,
    timeout: float = 12.0,
    concurrency: int = 8,
    skip_links: bool = False,
) -> dict[str, Any]:
    """Execute link-rot + freshness checks and return structured patrol report."""
    ref_day = today or datetime.date.today()
    url_map = extract_registry_urls(registry_dir)
    if skip_links:
        link_summary: dict[str, Any] = {
            "checked": 0,
            "ok": 0,
            "allowlisted_bot_blocks": 0,
            "broken": [],
            "allowlisted": [],
        }
    else:
        link_summary = asyncio.run(
            check_urls_async(url_map, timeout=timeout, concurrency=concurrency)
        )
    stale = check_freshness(
        registry_dir,
        today=ref_day,
        max_stale_days=max_stale_days,
        low_freshness_threshold=low_freshness_threshold,
    )
    return {
        "run_date": ref_day.isoformat(),
        "max_stale_days": max_stale_days,
        "low_freshness_threshold": low_freshness_threshold,
        "links": link_summary,
        "stale_benchmarks": stale,
    }


def main(argv: list[str] | None = None) -> int:
    import os

    parser = argparse.ArgumentParser(description="Run MedBench Audit weekly integrity patrol.")
    parser.add_argument("--registry", type=Path, default=_REPO_ROOT / "registry")
    parser.add_argument("--max-stale-days", type=int, default=180)
    parser.add_argument("--low-freshness-threshold", type=float, default=4.0)
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--skip-links", action="store_true")
    parser.add_argument("--today", type=str, default=None)
    parser.add_argument("--repo", type=str, default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--upsert-issue", action="store_true")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--fail-on-findings", action="store_true")
    args = parser.parse_args(argv)

    ref_day = datetime.date.fromisoformat(args.today) if args.today else None
    report = run_patrol(
        registry_dir=args.registry,
        today=ref_day,
        max_stale_days=args.max_stale_days,
        low_freshness_threshold=args.low_freshness_threshold,
        timeout=args.timeout,
        concurrency=args.concurrency,
        skip_links=args.skip_links,
    )
    markdown = format_patrol_markdown(report)
    print(markdown)

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(markdown, encoding="utf-8")

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if args.upsert_issue and args.repo and token:
        action = upsert_patrol_issue(report, repo=args.repo, token=token)
        print(f"GITHUB ISSUE ACTION: {action}")

    has_findings = bool(report["links"]["broken"] or report["stale_benchmarks"])
    return 1 if (args.fail_on_findings and has_findings) else 0


if __name__ == "__main__":
    sys.exit(main())
