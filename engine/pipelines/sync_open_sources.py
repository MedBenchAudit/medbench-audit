"""Sync open CC-BY / Apache-2.0 benchmark metadata feeds into registry/_drafts/."""

from __future__ import annotations

import argparse
import datetime
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class OpenSourceFeed:
    name: str
    url: str
    license: str
    kind: str


SOURCES: list[OpenSourceFeed] = [
    OpenSourceFeed(
        name="huggingface-medical-datasets",
        url="https://huggingface.co/api/datasets?search=medical&limit=50",
        license="Mixed Open (per-dataset)",
        kind="json",
    ),
    OpenSourceFeed(
        name="epoch-ai-benchmark-data",
        url="TODO_VERIFY",
        license="CC-BY-4.0",
        kind="csv",
    ),
]


def _fetch_with_retry(client: httpx.Client, url: str, max_retries: int = 2) -> httpx.Response:
    for attempt in range(max_retries + 1):
        resp = client.get(url)
        if resp.status_code == 429 and attempt < max_retries:
            wait = float(resp.headers.get("Retry-After", "2"))
            time.sleep(min(wait, 10.0))
            continue
        resp.raise_for_status()
        return resp
    raise httpx.HTTPError(f"Rate limit exceeded for {url}")


def sync_sources(registry_dir: Path, dry_run: bool = False, timeout: float = 15.0) -> int:
    today = datetime.date.today().isoformat()
    out_path = registry_dir / "_drafts" / f"sync-{today}.yaml"

    if dry_run:
        print(f"DRY RUN: would sync {len(SOURCES)} open-source feeds -> {out_path}")
        for src in SOURCES:
            status = "SKIP (TODO_VERIFY)" if src.url == "TODO_VERIFY" else f"FETCH {src.url}"
            print(f"  - {src.name} [{src.license}]: {status}")
        return 0

    collected: list[dict[str, Any]] = []
    with httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": "MedBenchAudit-OpenSync/1.0"},
    ) as client:
        for src in SOURCES:
            if src.url == "TODO_VERIFY":
                print(f"SKIP: {src.name} (URL marked TODO_VERIFY)")
                continue
            try:
                resp = _fetch_with_retry(client, src.url)
                if src.kind == "json":
                    items = resp.json()
                    if isinstance(items, list):
                        for item in items[:50]:
                            collected.append(
                                {
                                    "source": src.name,
                                    "id": item.get("id", "unknown"),
                                    "downloads": item.get("downloads"),
                                    "verification_status": "needs_verification",
                                    "source_url": src.url,
                                }
                            )
            except (httpx.HTTPError, ValueError) as exc:
                print(f"WARN: failed to sync {src.name}: {exc}", file=sys.stderr)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_on": today,
        "verification_status": "needs_verification",
        "entries": collected,
    }
    out_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True, width=100),
        encoding="utf-8",
     newline="\n")
    print(f"WROTE {len(collected)} draft entries -> {out_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync open medical benchmark feeds into drafts")
    parser.add_argument("--registry", type=Path, default=_REPO_ROOT / "registry")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args(argv)
    return sync_sources(args.registry, dry_run=args.dry_run, timeout=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
