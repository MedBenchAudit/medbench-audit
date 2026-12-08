"""Unit tests for scripts/traffic_report.py & analytics secret gitignore rules."""

from __future__ import annotations

import datetime as dt
import io
import json
import subprocess
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from scripts import traffic_report as tr

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_env_analytics_is_gitignored_and_example_is_not() -> None:
    ignored = subprocess.run(
        ["git", "check-ignore", ".env.analytics", ".env.local", ".env.production.local"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ignored.returncode == 0
    out_lines = {line.strip() for line in ignored.stdout.splitlines()}
    assert {".env.analytics", ".env.local", ".env.production.local"} <= out_lines

    example = subprocess.run(
        ["git", "check-ignore", ".env.analytics.example"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert example.returncode == 1
    assert (REPO_ROOT / ".env.analytics.example").exists()


def test_load_env_file_and_resolve_config(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.env"
    assert tr.load_env_file(missing) == {}

    env_path = tmp_path / ".env.analytics"
    env_path.write_text(
        "# Comment line\n"
        "CF_ANALYTICS_API_TOKEN='file-token'\n"
        'CF_ACCOUNT_ID="acct-123"\n'
        "CF_ZONE_ID=zone-456\n"
        "EMPTY_VAL=\n",
        encoding="utf-8",
    )
    resolved = tr.resolve_config(env_path, environ={"CF_ZONE_ID": "env-zone-override"})
    assert resolved["CF_ANALYTICS_API_TOKEN"] == "file-token"
    assert resolved["CF_ACCOUNT_ID"] == "acct-123"
    assert resolved["CF_ZONE_ID"] == "env-zone-override"


def test_cloudflare_graphql_error_handling() -> None:
    def _ok_requester(_url: str, _payload: bytes, _headers: dict[str, str]) -> dict[str, Any]:
        return {"data": {"viewer": {"ok": True}}, "errors": None}

    assert tr.cloudflare_graphql("query { viewer { ok } }", {}, "tok", requester=_ok_requester) == {
        "viewer": {"ok": True}
    }

    def _gql_err(_url: str, _payload: bytes, _headers: dict[str, str]) -> dict[str, Any]:
        return {"data": None, "errors": [{"message": "not authorized for Zone Analytics"}]}

    with pytest.raises(tr.AnalyticsQueryError, match="not authorized"):
        tr.cloudflare_graphql("q", {}, "tok", requester=_gql_err)

    def _http_err(_url: str, _payload: bytes, _headers: dict[str, str]) -> dict[str, Any]:
        raise urllib.error.HTTPError(
            tr.CF_GRAPHQL_URL, 403, "Forbidden", {}, io.BytesIO(b"bad token")
        )

    with pytest.raises(tr.AnalyticsQueryError, match="HTTP 403: bad token"):
        tr.cloudflare_graphql("q", {}, "tok", requester=_http_err)


def test_full_three_layer_mocked_report_and_markdown() -> None:
    def _mock_gql(query: str, variables: dict[str, Any], _token: str) -> dict[str, Any]:
        if "httpRequests1dGroups" in query:
            return {
                "viewer": {
                    "zones": [
                        {
                            "httpRequests1dGroups": [
                                {
                                    "dimensions": {"date": "2026-12-07"},
                                    "sum": {
                                        "requests": 1200,
                                        "pageViews": 400,
                                        "bytes": 2_400_000,
                                        "cachedBytes": 1_800_000,
                                        "cachedRequests": 900,
                                        "responseStatusMap": [
                                            {"edgeResponseStatus": 200, "requests": 1150},
                                            {"edgeResponseStatus": 404, "requests": 50},
                                        ],
                                        "countryMap": [
                                            {
                                                "clientCountryName": "US",
                                                "requests": 700,
                                                "bytes": 0,
                                            },
                                            {
                                                "clientCountryName": "IN",
                                                "requests": 500,
                                                "bytes": 0,
                                            },
                                        ],
                                    },
                                    "uniq": {"uniques": 150},
                                }
                            ]
                        }
                    ]
                }
            }
        if "httpRequestsAdaptiveGroups" in query:
            return {
                "viewer": {
                    "zones": [
                        {
                            "httpRequestsAdaptiveGroups": [
                                {
                                    "count": 300,
                                    "sum": {"edgeResponseBytes": 600_000},
                                    "dimensions": {"clientRequestPath": "/observatory/"},
                                },
                                {
                                    "count": 85,
                                    "sum": {"edgeResponseBytes": 120_000},
                                    "dimensions": {"clientRequestPath": "/api/v2/true_index.json"},
                                },
                                {
                                    "count": 42,
                                    "sum": {"edgeResponseBytes": 420_000},
                                    "dimensions": {
                                        "clientRequestPath": (
                                            "/api/v2/exports/medbench-audit-v2-scores.parquet"
                                        )
                                    },
                                },
                                {
                                    "count": 64,
                                    "sum": {"edgeResponseBytes": 32_000},
                                    "dimensions": {"clientRequestPath": "/badges/medhelm.svg"},
                                },
                            ]
                        }
                    ]
                }
            }
        if "rumPageloadEventsAdaptiveGroups" in query:
            assert variables["siteTag"] == "site-xyz"
            return {
                "viewer": {
                    "accounts": [
                        {
                            "rumPageloadEventsAdaptiveGroups": [
                                {
                                    "count": 120,
                                    "sum": {"visits": 85},
                                    "dimensions": {
                                        "date": "2026-12-07",
                                        "requestPath": "/benchmarks/medhelm/",
                                        "refererHost": "github.com",
                                        "countryName": "United States",
                                        "deviceType": "desktop",
                                    },
                                },
                                {
                                    "count": 60,
                                    "sum": {"visits": 40},
                                    "dimensions": {
                                        "date": "2026-12-07",
                                        "requestPath": "/",
                                        "refererHost": "",
                                        "countryName": "India",
                                        "deviceType": "mobile",
                                    },
                                },
                            ]
                        }
                    ]
                }
            }
        return {
            "viewer": {
                "accounts": [
                    {
                        "rumWebVitalsEventsAdaptiveGroups": [
                            {
                                "count": 95,
                                "quantiles": {
                                    "largestContentfulPaintP75": 1120.5,
                                    "cumulativeLayoutShiftP75": 0.01,
                                    "interactionToNextPaintP75": 48.0,
                                },
                            }
                        ]
                    }
                ]
            }
        }

    def _mock_gh(args: list[str]) -> str:
        ep = args[-1]
        if ep.endswith("/views"):
            return json.dumps({"count": 210, "uniques": 48, "views": []})
        if ep.endswith("/clones"):
            return json.dumps({"count": 41, "uniques": 25, "clones": []})
        if ep.endswith("/referrers"):
            return json.dumps([{"referrer": "medbenchaudit.org", "count": 32, "uniques": 19}])
        return json.dumps([{"path": "/MedBenchAudit/medbench-audit", "count": 150, "uniques": 40}])

    report = tr.build_report(
        days=14,
        env_file=None,
        environ={
            "CF_ANALYTICS_API_TOKEN": "tok",
            "CF_ACCOUNT_ID": "acct",
            "CF_ZONE_ID": "zone",
            "CF_WEB_ANALYTICS_SITE_TAG": "site-xyz",
        },
        now_utc=dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.UTC),
        gql_fn=_mock_gql,
        gh_runner=_mock_gh,
    )

    edge = report["cloudflare_edge"]
    assert edge["status"] == "OK"
    assert edge["requests"] == 1200
    assert edge["cached_ratio_pct"] == 75.0
    assert edge["non_js_hits"]["api_v2"][0]["requests"] == 85
    assert edge["non_js_hits"]["exports"][0]["requests"] == 42
    assert edge["non_js_hits"]["badges"][0]["requests"] == 64

    rum = report["cloudflare_rum"]
    assert rum["status"] == "OK"
    assert rum["visits"] == 125
    assert rum["pageviews"] == 180
    assert rum["top_benchmark_dossiers"][0]["path"] == "/benchmarks/medhelm/"
    assert rum["core_web_vitals"]["lcp_p75_ms"] == 1120.5

    gh = report["github_traffic"]
    assert gh["status"] == "OK"
    assert gh["views_total"] == 210
    assert gh["clones_total"] == 41

    md = tr.format_markdown_report(report)
    assert "Layer 1 — Cloudflare Edge HTTP Analytics" in md
    assert "Layer 2 — Cloudflare Web Analytics RUM (Cookie-Free)" in md
    assert "Layer 3 — GitHub Repository Traffic" in md
    assert "`/api/v2/*`=127" in md
    assert "`/api/v2/true_index.json` | 85" in md
    assert "`/badges/*.svg`=64" in md
    assert "/benchmarks/medhelm/" in md


def test_graceful_degradation_unconfigured_and_partial_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tr.build_report(
        days=7,
        env_file=tmp_path / "missing.env",
        environ={},
        gh_runner=lambda _args: json.dumps(
            {"count": 0, "uniques": 0, "views": [], "clones": []}
        )
        if _args[-1].endswith(("/views", "/clones"))
        else "[]",
    )
    assert report["cloudflare_edge"]["status"] == "NOT CONFIGURED"
    assert "CF_ANALYTICS_API_TOKEN" in report["cloudflare_edge"]["missing"]
    assert "CF_ZONE_ID" in report["cloudflare_edge"]["missing"]
    assert report["cloudflare_rum"]["status"] == "NOT CONFIGURED"
    assert "CF_ACCOUNT_ID" in report["cloudflare_rum"]["missing"]

    md = tr.format_markdown_report(report)
    assert "NOT CONFIGURED" in md
    assert "Zone -> Analytics -> Read" in md
    assert "Account -> Account Analytics -> Read" in md

    # Adaptive / CWV partial permission errors shouldn't break Layer 1A / Layer 2A
    def _partial_gql(query: str, _vars: dict[str, Any], _tok: str) -> dict[str, Any]:
        if "httpRequests1dGroups" in query:
            return {"viewer": {"zones": [{"httpRequests1dGroups": []}]}}
        if "httpRequestsAdaptiveGroups" in query:
            raise tr.AnalyticsQueryError("Plan does not support adaptive dataset")
        if "rumPageloadEventsAdaptiveGroups" in query:
            return {"viewer": {"accounts": [{"rumPageloadEventsAdaptiveGroups": []}]}}
        raise tr.AnalyticsQueryError("CWV field permission denied")

    partial = tr.build_report(
        days=7,
        env_file=None,
        environ={"CF_ANALYTICS_API_TOKEN": "tok", "CF_ACCOUNT_ID": "a", "CF_ZONE_ID": "z"},
        gql_fn=_partial_gql,
        gh_runner=lambda _args: (_ for _ in ()).throw(tr.AnalyticsQueryError("gh auth failed")),
    )
    assert partial["cloudflare_edge"]["status"] == "OK"
    note = partial["cloudflare_edge"]["adaptive_paths_note"]
    assert "Plan does not support adaptive dataset" in note
    assert partial["cloudflare_rum"]["status"] == "OK"
    assert "CWV field permission denied" in partial["cloudflare_rum"]["cwv_note"]
    assert partial["github_traffic"]["status"] == "ERROR"
    partial_md = tr.format_markdown_report(partial)
    assert "Adaptive path query unavailable" in partial_md
    assert "CWV Note:" in partial_md

    # Test CLI main validation & --json output cleanly
    assert tr.main(["--days", "0"]) == 1
    monkeypatch.setattr(tr, "build_report", lambda **_kw: report)
    assert tr.main(["--days", "7", "--json", "--env-file", str(tmp_path / "missing.env")]) == 0
    parsed_stdout = json.loads(capsys.readouterr().out)
    assert parsed_stdout["window"]["days"] == 7
