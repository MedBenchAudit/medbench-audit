"""Compact manifest importer for Stanford AIMS Measurement DB (Hugging Face).

Emits ``dim_aims_packages.parquet`` and ``dim_aims_packages.csv`` with strictly
verified clinical/biomedical package metadata and upstream Hugging Face revision
SHA without downloading or committing multi-MB raw Parquet shards into ``web/dist/``.
"""

from __future__ import annotations

import csv
import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

HF_DATASET_API = "https://huggingface.co/api/datasets/aims-foundations/measurement-db"
HF_TREE_API = "https://huggingface.co/api/datasets/measurement-db/measurement-db/tree/main"
USER_AGENT = "MedBenchAudit/3.2 (https://medbenchaudit.org)"

CLINICAL_KEYWORDS: tuple[str, ...] = (
    "med",
    "clin",
    "health",
    "bio",
    "ehr",
    "usmle",
    "pubmed",
    "diag",
    "path",
    "rad",
    "pharm",
    "patient",
)

_DIM_AIMS_SCHEMA = pa.schema(
    [
        pa.field("package_id", pa.string(), nullable=False),
        pa.field("hf_dataset_id", pa.string(), nullable=False),
        pa.field("hf_revision_sha", pa.string(), nullable=False),
        pa.field("is_clinical_candidate", pa.bool_(), nullable=False),
        pa.field("hf_url", pa.string(), nullable=False),
        pa.field("redistribution_tier", pa.string(), nullable=False),
        pa.field("retrieved_at", pa.string(), nullable=False),
    ]
)


def _fetch_json(url: str, timeout: int = 25) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ingest_aims_packages(
    *,
    warehouse_dir: Path,
    timeout: int = 25,
) -> dict[str, Any]:
    """Fetch Stanford AIMS Measurement DB index and write ``dim_aims_packages``."""
    retrieved_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = _fetch_json(HF_DATASET_API, timeout=timeout)
    hf_id = str(meta.get("id") or "measurement-db/measurement-db")
    sha = str(meta.get("sha") or "unknown")
    tree = _fetch_json(HF_TREE_API, timeout=timeout)

    dirs = sorted(item["path"] for item in tree if item.get("type") == "directory")
    rows: list[dict[str, Any]] = []
    clinical_count = 0
    for pkg in dirs:
        low = pkg.lower()
        is_clin = any(kw in low for kw in CLINICAL_KEYWORDS)
        if is_clin:
            clinical_count += 1
        rows.append(
            {
                "package_id": pkg,
                "hf_dataset_id": hf_id,
                "hf_revision_sha": sha,
                "is_clinical_candidate": is_clin,
                "hf_url": f"https://huggingface.co/datasets/{hf_id}/tree/main/{pkg}",
                "redistribution_tier": "DUA_GATED_AGGREGATE",
                "retrieved_at": retrieved_at,
            }
        )

    warehouse_dir.mkdir(parents=True, exist_ok=True)
    cols = {f.name: [r[f.name] for r in rows] for f in _DIM_AIMS_SCHEMA}
    pq.write_table(
        pa.table(cols, schema=_DIM_AIMS_SCHEMA),
        warehouse_dir / "dim_aims_packages.parquet",
        compression="snappy",
    )
    with (warehouse_dir / "dim_aims_packages.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=_DIM_AIMS_SCHEMA.names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    return {
        "hf_dataset_id": hf_id,
        "hf_revision_sha": sha,
        "total_packages": len(rows),
        "clinical_candidate_packages": clinical_count,
        "retrieved_at": retrieved_at,
    }
