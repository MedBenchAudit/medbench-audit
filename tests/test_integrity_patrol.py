"""Unit tests for scripts/integrity_patrol.py."""

from __future__ import annotations

import asyncio
import datetime
import json
from pathlib import Path

import httpx
import yaml

from scripts.integrity_patrol import (
    check_freshness,
    check_urls_async,
    extract_registry_urls,
    format_patrol_markdown,
    main,
    upsert_patrol_issue,
)


def _write_yaml(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


def test_extract_registry_urls_and_freshness_checks(tmp_path: Path) -> None:
    _write_yaml(
        tmp_path / "benchmarks" / "fresh-suite.yaml",
        {
            "slug": "fresh-suite",
            "homepage_url": "https://example.org/fresh",
            "paper_url": "https://arxiv.org/abs/2601.00001",
            "last_audited": "2026-11-15",
            "axes": {"freshness": {"score": 8.5}},
        },
    )
    _write_yaml(
        tmp_path / "benchmarks" / "stale-suite.yaml",
        {
            "slug": "stale-suite",
            "homepage_url": "https://example.org/stale",
            "last_audited": "2025-01-01",
            "axes": {"freshness": {"score": 3.5}},
        },
    )
    _write_yaml(
        tmp_path / "models" / "m1.yaml",
        {"id": "m1", "homepage_url": "https://example.org/fresh"},
    )
    # Backlog suites must be excluded from active patrol URL extraction
    _write_yaml(
        tmp_path / "backlog" / "benchmarks" / "queued.yaml",
        {"slug": "queued", "homepage_url": "https://example.org/backlog-only"},
    )

    urls = extract_registry_urls(tmp_path)
    assert urls["https://example.org/fresh"] == ["benchmarks/fresh-suite.yaml", "models/m1.yaml"]
    assert "https://example.org/backlog-only" not in urls

    findings = check_freshness(
        tmp_path,
        today=datetime.date(2026, 12, 8),
        max_stale_days=180,
        low_freshness_threshold=4.0,
    )
    assert len(findings) == 1
    assert findings[0]["slug"] == "stale-suite"
    assert len(findings[0]["reasons"]) == 2


def test_check_urls_async_handles_fallbacks_allowlist_and_timeouts() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if u.endswith("/ok"):
            return httpx.Response(200)
        if u.endswith("/head-405"):
            if request.method == "HEAD":
                return httpx.Response(405)
            return httpx.Response(200)
        if "openai.com" in u:
            return httpx.Response(403)
        if u.endswith("/dead"):
            return httpx.Response(404)
        raise httpx.ReadTimeout("timed out", request=request)

    url_map = {
        "https://example.org/ok": ["benchmarks/a.yaml"],
        "https://example.org/head-405": ["benchmarks/b.yaml"],
        "https://openai.com/index/healthbench/": ["benchmarks/c.yaml"],
        "https://example.org/dead": ["benchmarks/d.yaml"],
        "https://example.org/slow": ["models/m.yaml"],
    }
    res = asyncio.run(
        check_urls_async(url_map, transport=httpx.MockTransport(_handler), concurrency=3)
    )
    assert res["checked"] == 5
    assert res["ok"] == 2
    assert res["allowlisted_bot_blocks"] == 1
    broken_urls = {b["url"] for b in res["broken"]}
    assert broken_urls == {"https://example.org/dead", "https://example.org/slow"}


def test_upsert_patrol_issue_lifecycle_and_cli(tmp_path: Path) -> None:
    dirty_report = {
        "run_date": "2026-12-08",
        "max_stale_days": 180,
        "low_freshness_threshold": 4.0,
        "links": {
            "checked": 2,
            "ok": 1,
            "allowlisted_bot_blocks": 0,
            "broken": [{"url": "https://example.org/dead", "status": 404, "sources": ["a.yaml"]}],
            "allowlisted": [],
        },
        "stale_benchmarks": [
            {"slug": "medqa", "file": "benchmarks/medqa.yaml", "reasons": ["freshness=2.0 <= 4.0"]}
        ],
    }
    md = format_patrol_markdown(dirty_report)
    assert "HTTP 404" in md and "medqa" in md

    calls: list[tuple[str, str, dict | None]] = []
    open_state: list[dict] = []

    def _gh_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else None
        calls.append((request.method, request.url.path, body))
        if request.method == "GET":
            return httpx.Response(200, json=open_state)
        if request.method == "POST" and request.url.path.endswith("/issues"):
            return httpx.Response(201, json={"number": 42})
        return httpx.Response(201, json={"id": 99})

    with httpx.Client(transport=httpx.MockTransport(_gh_handler)) as client:
        assert upsert_patrol_issue(dirty_report, repo="Org/repo", token="t", client=client) == (
            "created#42"
        )
        open_state.append({"number": 42})
        assert upsert_patrol_issue(dirty_report, repo="Org/repo", token="t", client=client) == (
            "updated#42"
        )

        clean_report = {
            "run_date": "2026-12-08",
            "max_stale_days": 180,
            "low_freshness_threshold": 4.0,
            "links": {
                "checked": 2,
                "ok": 2,
                "allowlisted_bot_blocks": 0,
                "broken": [],
                "allowlisted": [],
            },
            "stale_benchmarks": [],
        }
        assert upsert_patrol_issue(clean_report, repo="Org/repo", token="t", client=client) == (
            "resolved_comment#42"
        )
        open_state.clear()
        assert (
            upsert_patrol_issue(clean_report, repo="Org/repo", token="t", client=client) == "noop"
        )

    # CLI run with --skip-links writes markdown output cleanly
    _write_yaml(
        tmp_path / "benchmarks" / "ok-bench.yaml",
        {"slug": "ok-bench", "last_audited": "2026-12-01", "axes": {"freshness": {"score": 9.0}}},
    )
    out_md = tmp_path / "patrol.md"
    rc = main(
        [
            "--registry",
            str(tmp_path),
            "--skip-links",
            "--today",
            "2026-12-08",
            "--out",
            str(out_md),
        ]
    )
    assert rc == 0
    assert out_md.exists()
