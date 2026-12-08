"""Unified privacy-first traffic reporter for Cloudflare Edge/RUM and GitHub."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

CF_GRAPHQL_URL = "https://api.cloudflare.com/client/v4/graphql"
DEFAULT_REPO = "MedBenchAudit/medbench-audit"
DEFAULT_ENV_FILE = Path(".env.analytics")

ZONE_DAILY_QUERY = """
query ZoneEdgeDaily($zoneTag: String!, $dateGeq: Date!, $dateLt: Date!) {
  viewer {
    zones(filter: { zoneTag: $zoneTag }) {
      httpRequests1dGroups(
        limit: 100
        filter: { date_geq: $dateGeq, date_lt: $dateLt }
        orderBy: [date_ASC]
      ) {
        dimensions { date }
        sum {
          requests
          pageViews
          bytes
          cachedBytes
          cachedRequests
          responseStatusMap { edgeResponseStatus requests }
          countryMap { clientCountryName requests bytes }
        }
        uniq { uniques }
      }
    }
  }
}
""".strip()

ZONE_ADAPTIVE_PATHS_QUERY = """
query ZoneAdaptivePaths($zoneTag: String!, $start: Time!, $end: Time!) {
  viewer {
    zones(filter: { zoneTag: $zoneTag }) {
      httpRequestsAdaptiveGroups(
        limit: 200
        filter: { datetime_geq: $start, datetime_lt: $end }
        orderBy: [count_DESC]
      ) {
        count
        sum { edgeResponseBytes }
        dimensions { clientRequestPath }
      }
    }
  }
}
""".strip()

RUM_PAGELOAD_QUERY_ALL = """
query RumPageloadsAll($accountTag: String!, $start: Time!, $end: Time!) {
  viewer {
    accounts(filter: { accountTag: $accountTag }) {
      rumPageloadEventsAdaptiveGroups(
        limit: 500
        filter: { datetime_geq: $start, datetime_lt: $end }
        orderBy: [count_DESC]
      ) {
        count
        sum { visits }
        dimensions {
          date
          requestPath
          refererHost
          countryName
          deviceType
        }
      }
    }
  }
}
""".strip()

RUM_PAGELOAD_QUERY_SITE = """
query RumPageloadsSite(
  $accountTag: String!
  $siteTag: String!
  $start: Time!
  $end: Time!
) {
  viewer {
    accounts(filter: { accountTag: $accountTag }) {
      rumPageloadEventsAdaptiveGroups(
        limit: 500
        filter: { siteTag: $siteTag, datetime_geq: $start, datetime_lt: $end }
        orderBy: [count_DESC]
      ) {
        count
        sum { visits }
        dimensions {
          date
          requestPath
          refererHost
          countryName
          deviceType
        }
      }
    }
  }
}
""".strip()

RUM_CWV_QUERY_ALL = """
query RumWebVitalsAll($accountTag: String!, $start: Time!, $end: Time!) {
  viewer {
    accounts(filter: { accountTag: $accountTag }) {
      rumWebVitalsEventsAdaptiveGroups(
        limit: 1
        filter: { datetime_geq: $start, datetime_lt: $end }
      ) {
        count
        quantiles {
          largestContentfulPaintP75
          cumulativeLayoutShiftP75
          interactionToNextPaintP75
        }
      }
    }
  }
}
""".strip()

RUM_CWV_QUERY_SITE = """
query RumWebVitalsSite(
  $accountTag: String!
  $siteTag: String!
  $start: Time!
  $end: Time!
) {
  viewer {
    accounts(filter: { accountTag: $accountTag }) {
      rumWebVitalsEventsAdaptiveGroups(
        limit: 1
        filter: { siteTag: $siteTag, datetime_geq: $start, datetime_lt: $end }
      ) {
        count
        quantiles {
          largestContentfulPaintP75
          cumulativeLayoutShiftP75
          interactionToNextPaintP75
        }
      }
    }
  }
}
""".strip()


class AnalyticsQueryError(RuntimeError):
    """Raised when an upstream Cloudflare or GitHub analytics query fails."""


def load_env_file(path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines from an env file if it exists."""
    if not path.exists():
        return {}
    parsed: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            parsed[key] = val
    return parsed


def resolve_config(
    env_file: Path | None, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Load env file values and overlay process environment (environ wins)."""
    merged = load_env_file(env_file) if env_file is not None else {}
    src = os.environ if environ is None else environ
    for key, val in src.items():
        if val != "":
            merged[key] = val
    return merged


def _default_graphql_request(
    url: str, payload: bytes, headers: dict[str, str]
) -> dict[str, Any]:
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def cloudflare_graphql(
    query: str,
    variables: dict[str, Any],
    token: str,
    *,
    requester: Callable[[str, bytes, dict[str, str]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute a Cloudflare GraphQL Analytics API request cleanly."""
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    send = requester or _default_graphql_request
    try:
        body = send(CF_GRAPHQL_URL, payload, headers)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise AnalyticsQueryError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise AnalyticsQueryError(f"Request error: {exc}") from exc

    errors = body.get("errors") or []
    if errors:
        msgs = "; ".join(str(err.get("message") or err) for err in errors)
        raise AnalyticsQueryError(msgs)
    return body.get("data") or {}


def _sorted_kv(
    mapping: Mapping[str, int], *, key_name: str, limit: int = 10
) -> list[dict[str, Any]]:
    ordered = sorted(mapping.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return [{key_name: k, "requests": v} for k, v in ordered]


def fetch_cloudflare_edge(
    config: Mapping[str, str],
    since_date: str,
    until_date_excl: str,
    since_iso: str,
    until_iso: str,
    *,
    gql_fn: Callable[[str, dict[str, Any], str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fetch Layer 1 Cloudflare Zone HTTP edge analytics & non-JS API/export/badge hits."""
    token = config.get("CF_ANALYTICS_API_TOKEN", "").strip()
    zone_id = config.get("CF_ZONE_ID", "").strip()
    missing: list[str] = []
    if not token:
        missing.append("CF_ANALYTICS_API_TOKEN")
    if not zone_id:
        missing.append("CF_ZONE_ID")
    if missing:
        return {
            "status": "NOT CONFIGURED",
            "missing": missing,
            "required_permission": "Zone -> Analytics -> Read",
        }

    run_gql = gql_fn or cloudflare_graphql
    try:
        daily_data = run_gql(
            ZONE_DAILY_QUERY,
            {"zoneTag": zone_id, "dateGeq": since_date, "dateLt": until_date_excl},
            token,
        )
    except AnalyticsQueryError as exc:
        return {
            "status": "ERROR",
            "error": str(exc),
            "required_permission": "Zone -> Analytics -> Read",
        }

    zones = (daily_data.get("viewer") or {}).get("zones") or []
    groups = zones[0].get("httpRequests1dGroups", []) if zones else []

    total_req = 0
    total_pv = 0
    total_uniq = 0
    total_bytes = 0
    cached_bytes = 0
    cached_req = 0
    status_counts: dict[str, int] = defaultdict(int)
    country_counts: dict[str, int] = defaultdict(int)
    daily_rows: list[dict[str, Any]] = []

    for row in groups:
        date_val = str((row.get("dimensions") or {}).get("date") or "")
        s = row.get("sum") or {}
        req = int(s.get("requests") or 0)
        pv = int(s.get("pageViews") or 0)
        b = int(s.get("bytes") or 0)
        cb = int(s.get("cachedBytes") or 0)
        cr = int(s.get("cachedRequests") or 0)
        uniq = int((row.get("uniq") or {}).get("uniques") or 0)
        total_req += req
        total_pv += pv
        total_uniq += uniq
        total_bytes += b
        cached_bytes += cb
        cached_req += cr
        for st in s.get("responseStatusMap") or []:
            code = str(st.get("edgeResponseStatus") or "unknown")
            status_counts[code] += int(st.get("requests") or 0)
        for ct in s.get("countryMap") or []:
            cname = str(ct.get("clientCountryName") or "Unknown")
            country_counts[cname] += int(ct.get("requests") or 0)
        daily_rows.append(
            {
                "date": date_val,
                "requests": req,
                "pageviews": pv,
                "uniques": uniq,
                "bytes": b,
            }
        )

    cache_ratio = round(100.0 * cached_req / total_req, 2) if total_req else 0.0
    top_paths: list[dict[str, Any]] = []
    api_v2_paths: list[dict[str, Any]] = []
    export_paths: list[dict[str, Any]] = []
    badge_paths: list[dict[str, Any]] = []
    adaptive_note: str | None = None

    try:
        path_data = run_gql(
            ZONE_ADAPTIVE_PATHS_QUERY,
            {"zoneTag": zone_id, "start": since_iso, "end": until_iso},
            token,
        )
        p_zones = (path_data.get("viewer") or {}).get("zones") or []
        p_groups = p_zones[0].get("httpRequestsAdaptiveGroups", []) if p_zones else []
        path_agg: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for row in p_groups:
            p = str((row.get("dimensions") or {}).get("clientRequestPath") or "/")
            cnt = int(row.get("count") or 0)
            resp_bytes = int((row.get("sum") or {}).get("edgeResponseBytes") or 0)
            path_agg[p][0] += cnt
            path_agg[p][1] += resp_bytes

        sorted_paths = sorted(path_agg.items(), key=lambda kv: (-kv[1][0], kv[0]))
        for path_str, (cnt, resp_b) in sorted_paths:
            entry = {"path": path_str, "requests": cnt, "bytes": resp_b}
            if len(top_paths) < 15:
                top_paths.append(entry)
            if path_str.startswith("/api/v2/"):
                api_v2_paths.append(entry)
            if (
                path_str.endswith(".parquet")
                or path_str.endswith(".csv")
                or "/exports/" in path_str
            ):
                export_paths.append(entry)
            if path_str.startswith("/badges/") and path_str.endswith(".svg"):
                badge_paths.append(entry)
    except AnalyticsQueryError as exc:
        adaptive_note = f"Adaptive path query unavailable: {exc}"

    return {
        "status": "OK",
        "requests": total_req,
        "pageviews": total_pv,
        "uniques_sum": total_uniq,
        "bytes": total_bytes,
        "cached_bytes": cached_bytes,
        "cached_requests": cached_req,
        "cached_ratio_pct": cache_ratio,
        "status_codes": dict(sorted(status_counts.items())),
        "top_countries": _sorted_kv(country_counts, key_name="country", limit=10),
        "top_paths": top_paths,
        "non_js_hits": {
            "api_v2": api_v2_paths,
            "exports": export_paths,
            "badges": badge_paths,
        },
        "daily": daily_rows,
        "adaptive_paths_note": adaptive_note,
    }


def fetch_cloudflare_rum(
    config: Mapping[str, str],
    since_iso: str,
    until_iso: str,
    *,
    gql_fn: Callable[[str, dict[str, Any], str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fetch Layer 2 cookie-free Cloudflare Web Analytics RUM pageloads & CWV."""
    token = config.get("CF_ANALYTICS_API_TOKEN", "").strip()
    account_id = config.get("CF_ACCOUNT_ID", "").strip()
    site_tag = config.get("CF_WEB_ANALYTICS_SITE_TAG", "").strip()
    missing: list[str] = []
    if not token:
        missing.append("CF_ANALYTICS_API_TOKEN")
    if not account_id:
        missing.append("CF_ACCOUNT_ID")
    if missing:
        return {
            "status": "NOT CONFIGURED",
            "missing": missing,
            "required_permission": "Account -> Account Analytics -> Read",
        }

    run_gql = gql_fn or cloudflare_graphql
    query = RUM_PAGELOAD_QUERY_SITE if site_tag else RUM_PAGELOAD_QUERY_ALL
    variables: dict[str, Any] = {"accountTag": account_id, "start": since_iso, "end": until_iso}
    if site_tag:
        variables["siteTag"] = site_tag

    try:
        rum_data = run_gql(query, variables, token)
    except AnalyticsQueryError as exc:
        return {
            "status": "ERROR",
            "error": str(exc),
            "required_permission": "Account -> Account Analytics -> Read",
        }

    accounts = (rum_data.get("viewer") or {}).get("accounts") or []
    groups = accounts[0].get("rumPageloadEventsAdaptiveGroups", []) if accounts else []

    total_pageviews = 0
    total_visits = 0
    daily_visits: dict[str, int] = defaultdict(int)
    path_counts: dict[str, int] = defaultdict(int)
    ref_counts: dict[str, int] = defaultdict(int)
    country_counts: dict[str, int] = defaultdict(int)
    device_counts: dict[str, int] = defaultdict(int)

    for row in groups:
        cnt = int(row.get("count") or 0)
        visits = int((row.get("sum") or {}).get("visits") or 0)
        dims = row.get("dimensions") or {}
        d_str = str(dims.get("date") or "")
        path_str = str(dims.get("requestPath") or "/")
        ref = str(dims.get("refererHost") or "(direct)") or "(direct)"
        country = str(dims.get("countryName") or "Unknown")
        device = str(dims.get("deviceType") or "Unknown")

        total_pageviews += cnt
        total_visits += visits
        if d_str:
            daily_visits[d_str] += visits
        path_counts[path_str] += cnt
        ref_counts[ref] += cnt
        country_counts[country] += cnt
        device_counts[device] += cnt

    cwv: dict[str, Any] | None = None
    cwv_note: str | None = None
    cwv_query = RUM_CWV_QUERY_SITE if site_tag else RUM_CWV_QUERY_ALL
    try:
        cwv_data = run_gql(cwv_query, variables, token)
        cwv_accts = (cwv_data.get("viewer") or {}).get("accounts") or []
        cwv_groups = (
            cwv_accts[0].get("rumWebVitalsEventsAdaptiveGroups", []) if cwv_accts else []
        )
        if cwv_groups:
            q = cwv_groups[0].get("quantiles") or {}
            cwv = {
                "samples": int(cwv_groups[0].get("count") or 0),
                "lcp_p75_ms": q.get("largestContentfulPaintP75"),
                "cls_p75": q.get("cumulativeLayoutShiftP75"),
                "inp_p75_ms": q.get("interactionToNextPaintP75"),
            }
    except AnalyticsQueryError as exc:
        cwv_note = f"Core Web Vitals unavailable: {exc}"

    dossiers = {p: c for p, c in path_counts.items() if p.startswith("/benchmarks/")}
    return {
        "status": "OK",
        "site_tag": site_tag or "(all account sites)",
        "pageviews": total_pageviews,
        "visits": total_visits,
        "daily_visits": [{"date": d, "visits": v} for d, v in sorted(daily_visits.items())],
        "top_paths": [
            {"path": k, "pageviews": v}
            for k, v in sorted(path_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:15]
        ],
        "top_benchmark_dossiers": [
            {"path": k, "pageviews": v}
            for k, v in sorted(dossiers.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
        ],
        "top_referrers": [
            {"referrer": k, "pageviews": v}
            for k, v in sorted(ref_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
        ],
        "top_countries": [
            {"country": k, "pageviews": v}
            for k, v in sorted(country_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
        ],
        "devices": dict(sorted(device_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "core_web_vitals": cwv,
        "cwv_note": cwv_note,
    }


def _default_gh_runner(args: list[str]) -> str:
    proc = subprocess.run(args, capture_output=True, text=True, check=False, timeout=20)
    if proc.returncode != 0:
        msg = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
        raise AnalyticsQueryError(msg)
    return proc.stdout


def fetch_github_traffic(
    repo: str = DEFAULT_REPO,
    *,
    runner: Callable[[list[str]], str] | None = None,
) -> dict[str, Any]:
    """Fetch Layer 3 GitHub 14-day views, clones, referrers, and popular paths via gh api."""
    exec_cmd = runner or _default_gh_runner
    endpoints = {
        "views": f"repos/{repo}/traffic/views",
        "clones": f"repos/{repo}/traffic/clones",
        "referrers": f"repos/{repo}/traffic/popular/referrers",
        "paths": f"repos/{repo}/traffic/popular/paths",
    }
    raw: dict[str, Any] = {}
    for key, ep in endpoints.items():
        try:
            out = exec_cmd(["gh", "api", ep])
            raw[key] = json.loads(out)
        except (
            AnalyticsQueryError,
            OSError,
            subprocess.SubprocessError,
            json.JSONDecodeError,
        ) as e:
            return {
                "status": "ERROR",
                "repo": repo,
                "error": f"Failed fetching {ep}: {e}",
            }

    views = raw["views"]
    clones = raw["clones"]
    return {
        "status": "OK",
        "repo": repo,
        "views_total": int(views.get("count") or 0),
        "views_uniques": int(views.get("uniques") or 0),
        "clones_total": int(clones.get("count") or 0),
        "clones_uniques": int(clones.get("uniques") or 0),
        "top_referrers": raw["referrers"],
        "top_paths": raw["paths"],
        "daily_views": views.get("views") or [],
        "daily_clones": clones.get("clones") or [],
    }


def _fmt_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.2f} KB"
    return f"{num_bytes} B"


def format_markdown_report(report: dict[str, Any]) -> str:
    """Render the unified 3-layer traffic report as clean Markdown."""
    w = report["window"]
    lines: list[str] = [
        f"# MedBench Audit Traffic Report ({w['since_date']} to {w['until_date']}, {w['days']}d)",
        "",
    ]

    # Layer 1
    edge = report["cloudflare_edge"]
    lines.append("## Layer 1 — Cloudflare Edge HTTP Analytics")
    if edge["status"] == "NOT CONFIGURED":
        missing = ", ".join(edge["missing"])
        lines.append(
            f"- Status: **NOT CONFIGURED** (missing `{missing}`; "
            f"requires Cloudflare permission `{edge['required_permission']}`)"
        )
    elif edge["status"] == "ERROR":
        lines.append(
            f"- Status: **ERROR** ({edge['error']}; "
            f"requires `{edge['required_permission']}`)"
        )
    else:
        lines.extend(
            [
                f"- Status: **OK** | Requests: **{edge['requests']:,}** | "
                f"Pageviews: **{edge['pageviews']:,}** | "
                f"Daily Uniques (sum): **{edge['uniques_sum']:,}**",
                f"- Bandwidth: **{_fmt_bytes(edge['bytes'])}** | "
                f"Cached Requests: **{edge['cached_ratio_pct']}%** "
                f"({edge['cached_requests']:,}/{edge['requests']:,})",
                f"- HTTP Statuses: `{json.dumps(edge['status_codes'])}`",
            ]
        )
        if edge["top_countries"]:
            top_c = ", ".join(
                f"{c['country']} ({c['requests']})" for c in edge["top_countries"][:5]
            )
            lines.append(f"- Top Countries: {top_c}")
        non_js = edge["non_js_hits"]
        lines.append(
            "- Non-JS Edge Surfaces: "
            f"`/api/v2/*`={sum(x['requests'] for x in non_js['api_v2']):,}, "
            f"exports={sum(x['requests'] for x in non_js['exports']):,}, "
            f"`/badges/*.svg`={sum(x['requests'] for x in non_js['badges']):,}"
        )
        if edge["top_paths"]:
            lines.extend(["", "| Path | Requests | Bytes |", "| :--- | ---: | ---: |"])
            for p in edge["top_paths"][:10]:
                lines.append(f"| `{p['path']}` | {p['requests']:,} | {_fmt_bytes(p['bytes'])} |")
        if edge.get("adaptive_paths_note"):
            lines.append(f"- Note: {edge['adaptive_paths_note']}")
    lines.append("")

    # Layer 2
    rum = report["cloudflare_rum"]
    lines.append("## Layer 2 — Cloudflare Web Analytics RUM (Cookie-Free)")
    if rum["status"] == "NOT CONFIGURED":
        missing = ", ".join(rum["missing"])
        lines.append(
            f"- Status: **NOT CONFIGURED** (missing `{missing}`; "
            f"requires Cloudflare permission `{rum['required_permission']}`)"
        )
    elif rum["status"] == "ERROR":
        lines.append(
            f"- Status: **ERROR** ({rum['error']}; "
            f"requires `{rum['required_permission']}`)"
        )
    else:
        lines.append(
            f"- Status: **OK** (`{rum['site_tag']}`) | "
            f"Visits: **{rum['visits']:,}** | Pageviews: **{rum['pageviews']:,}**"
        )
        if rum.get("core_web_vitals"):
            cwv = rum["core_web_vitals"]
            lines.append(
                f"- Core Web Vitals (p75, n={cwv['samples']:,}): "
                f"LCP=`{cwv['lcp_p75_ms']}ms`, CLS=`{cwv['cls_p75']}`, "
                f"INP=`{cwv['inp_p75_ms']}ms`"
            )
        elif rum.get("cwv_note"):
            lines.append(f"- CWV Note: {rum['cwv_note']}")
        if rum["top_referrers"]:
            refs = ", ".join(
                f"{r['referrer']} ({r['pageviews']})" for r in rum["top_referrers"][:5]
            )
            lines.append(f"- Top Referrers: {refs}")
        if rum["top_benchmark_dossiers"]:
            doss = ", ".join(
                f"`{d['path']}` ({d['pageviews']})" for d in rum["top_benchmark_dossiers"][:5]
            )
            lines.append(f"- Top Benchmark Dossiers: {doss}")
        if rum["devices"]:
            lines.append(f"- Devices: `{json.dumps(rum['devices'])}`")
    lines.append("")

    # Layer 3
    gh = report["github_traffic"]
    lines.append(f"## Layer 3 — GitHub Repository Traffic (`{gh['repo']}`)")
    if gh["status"] != "OK":
        lines.append(f"- Status: **{gh['status']}** ({gh.get('error', 'unknown error')})")
    else:
        lines.extend(
            [
                f"- Status: **OK** | 14d Views: **{gh['views_total']:,}** "
                f"(**{gh['views_uniques']:,}** unique) | "
                f"14d Clones: **{gh['clones_total']:,}** "
                f"(**{gh['clones_uniques']:,}** unique)",
            ]
        )
        if gh["top_referrers"]:
            refs = ", ".join(
                f"{r['referrer']} ({r['count']}/{r['uniques']})" for r in gh["top_referrers"][:5]
            )
            lines.append(f"- Top GitHub Referrers: {refs}")
        else:
            lines.append("- Top GitHub Referrers: none recorded in window")
        if gh["top_paths"]:
            paths = ", ".join(f"`{p['path']}` ({p['count']})" for p in gh["top_paths"][:5])
            lines.append(f"- Top GitHub Paths: {paths}")
        else:
            lines.append("- Top GitHub Paths: none recorded in window")

    return "\n".join(lines)


def build_report(
    *,
    days: int = 14,
    env_file: Path | None = DEFAULT_ENV_FILE,
    repo: str = DEFAULT_REPO,
    environ: Mapping[str, str] | None = None,
    now_utc: dt.datetime | None = None,
    gql_fn: Callable[[str, dict[str, Any], str], dict[str, Any]] | None = None,
    gh_runner: Callable[[list[str]], str] | None = None,
) -> dict[str, Any]:
    """Build unified 3-layer traffic analytics payload."""
    now = now_utc or dt.datetime.now(dt.UTC)
    until_date = now.date()
    since_date = until_date - dt.timedelta(days=days - 1)
    until_excl = until_date + dt.timedelta(days=1)

    since_iso = f"{since_date.isoformat()}T00:00:00Z"
    until_iso = f"{until_excl.isoformat()}T00:00:00Z"

    config = resolve_config(env_file, environ=environ)
    return {
        "window": {
            "days": days,
            "since_date": since_date.isoformat(),
            "until_date": until_date.isoformat(),
            "since_iso": since_iso,
            "until_iso": until_iso,
        },
        "cloudflare_edge": fetch_cloudflare_edge(
            config,
            since_date.isoformat(),
            until_excl.isoformat(),
            since_iso,
            until_iso,
            gql_fn=gql_fn,
        ),
        "cloudflare_rum": fetch_cloudflare_rum(
            config, since_iso, until_iso, gql_fn=gql_fn
        ),
        "github_traffic": fetch_github_traffic(repo, runner=gh_runner),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Unified privacy-first traffic reporter (Cloudflare Edge/RUM + GitHub)."
    )
    parser.add_argument(
        "--days", type=int, default=14, help="Lookback window in days (default: 14)"
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit JSON output instead of Markdown"
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV_FILE,
        help="Path to optional local env file (default: .env.analytics)",
    )
    parser.add_argument(
        "--repo", default=DEFAULT_REPO, help=f"GitHub repo (default: {DEFAULT_REPO})"
    )
    args = parser.parse_args(argv)
    if args.days < 1:
        print("--days must be >= 1", file=sys.stderr)
        return 1

    report = build_report(days=args.days, env_file=args.env_file, repo=args.repo)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
