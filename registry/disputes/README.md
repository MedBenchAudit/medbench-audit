# MedBench Audit Public Dispute Ledger (`registry/disputes/`)

This directory stores machine-readable audit disputes and evidentiary resolutions following the `schema_version: 2` [`DisputeRecord`](../../engine/schemas_v2.py) contract specified in [`docs/rfc-v2.md`](../../docs/rfc-v2.md).

- Each dispute lives in `<dispute_id>.yaml` (lowercase alphanumeric and hyphens, e.g. `disp-2026-001.yaml`).
- `target_slug` must match an active benchmark, backlog benchmark, or model slug in `registry/`.
- `verdict` must be one of: `accepted_updated`, `partially_accepted`, `rejected_with_evidence`, `under_review`.
- Every `DisputeRecord` is validated on every `uv run python -m engine.cli validate --strict` run (zero `TODO_VERIFY` placeholders permitted in strict mode).
